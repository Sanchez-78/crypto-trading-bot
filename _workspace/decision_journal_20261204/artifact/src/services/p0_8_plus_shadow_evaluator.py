"""Shadow evaluator for the P0.8+ pipeline (Evidence-First Strategy
Expansion v2, Gate G7 -- first live-data-touching phase of this program).

STRUCTURALLY CANNOT open a position: this module never imports
open_paper_position, trade_executor, or any entry primitive (verified by
tests/test_p0_8_plus_shadow_evaluator_bypass.py). Its only output is a
CandidateEvaluation record per (symbol, strategy, side) that a caller may
log or inspect -- nothing here mutates trading state.

Why evaluation-only, not the full open-a-position wiring
_workspace/18_live_wiring_plan.md originally scoped: reconnaissance this
same session found two real gaps that make a genuine open decision
premature, disclosed rather than papered over:

  1. UPDATE 2026-08-10 (same session, later): a real live bid/ask feed is
     now available via live_quote_cache_v1.py, a thin event_bus subscriber
     on market_stream.py's existing "price_tick" publication -- resolved,
     not just approximated, per CLAUDE.md's "always use the standard
     event_bus" rule. This module now uses the real quote whenever one is
     fresh (QUOTE_MAX_AGE_S) and cost_model's spread-cost/slippage terms
     are computed from it; it falls back to the candle-close-based
     synthetic approximation (SYNTHETIC_SPREAD_BPS) only when no live
     quote exists yet (e.g. immediately at process startup, before the
     WebSocket feed's first tick for that symbol arrives, or in a process
     where market_stream.py never started -- such as this module's own
     test suite). Every CandidateEvaluation records which source was used
     (`quote_source`, "live" or "synthetic") so evidence collected while
     falling back is distinguishable, not silently blended with real-quote
     evidence.
  2. regime_classifier_v1.py (built this same session) is a new,
     minimally-validated classifier, not yet cross-checked against real
     time-series behavior. Still open.

Given both, this phase stops at "evaluate and log what the pipeline WOULD
do" -- §11.7 Pattern A's shadow-counterfactual spirit, extended from just
OFI to the whole pipeline. Wiring the actual open_paper_position() call is
explicitly deferred to a follow-up, separately reviewed phase once (1) a
majority of evidence is collected against `quote_source="live"` rather than
falling back to synthetic, and (2) shadow-mode evidence exists to
sanity-check the regime classifier and admission rate against reality.
"""
from __future__ import annotations

import dataclasses
import logging
import math
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time
from dataclasses import dataclass
from threading import Lock
from typing import Callable, List, Mapping, Optional, Sequence, Tuple

from src.services import candle_cache_v1
from src.services import live_quote_cache_v1
from src.services import regime_classifier_v1
from src.services import signal_router

# Decision journal audit counters (design rev. 16 §A2): count only into the run_live_tick collector
# (ContextVar); the shadow loop has none. A failed import leaves them inert.
try:
    from src.services import paper_decision_journal_v1 as _pdj
except Exception:
    _pdj = None


def _pdj_count(name: str) -> None:
    if _pdj is not None:
        try:
            _pdj.eval_count(name)
        except Exception:
            try:
                _pdj.hook_fault()
            except Exception:
                pass
from src.services import strategy_contracts as sc
from src.services import performance_epoch
from src.services.evidence_budget import EvidenceBudgetDecision, decide_evidence_budget
from src.services import strategy_sideways_mean_reversion_v1 as mean_reversion_strategy
from src.services import strategy_trend_cost_aware_v1 as trend_strategy
from src.services import strategy_volatility_breakout_v1 as breakout_strategy
from src.services.strategy_registry import StrategyRegistry, get_default_registry

log = logging.getLogger(__name__)

_EVIDENCE_BUDGET_LOCK = Lock()
_EVIDENCE_BUDGET_CACHE = {}
_EVIDENCE_BUDGET_LOGGED_AT = {}


def _evidence_budget_thresholds() -> Tuple[int, int]:
    def _threshold(name: str, default: int) -> int:
        try:
            value = int(os.getenv(name, str(default)))
            return value if value >= 2 else default
        except (ValueError, TypeError):
            return default

    minimum = _threshold("PAPER_EVIDENCE_STOP_MIN_N", 40)
    maximum = _threshold("PAPER_EVIDENCE_STOP_MAX_N", 150)
    return (minimum, maximum) if minimum <= maximum else (40, 150)


def _read_evidence_budget(learning_source: str) -> EvidenceBudgetDecision:
    """Read canonical history without importing the cache's DB initializer.

    Startup owns cache initialization. Until it has loaded the module, or when
    the DB/epoch is unreadable, evidence admission fails closed. A cache entry
    lasts 60 seconds but cannot cross a database, epoch, or threshold change.
    """
    with _EVIDENCE_BUDGET_LOCK:
        now = time.monotonic()
        try:
            if not isinstance(learning_source, str) or not learning_source.strip():
                raise ValueError("Missing learning source")
            cache_module = sys.modules.get("src.services.local_persistent_cache")
            cache_path = Path(cache_module.LOCAL_DB_PATH).resolve()
            db_stat = cache_path.stat()
            epoch = performance_epoch.load_epoch(str(cache_path))
            epoch_key = None if epoch is None else (epoch["epoch_id"], float(epoch["started_at"]))
            minimum, maximum = _evidence_budget_thresholds()
            identity = (str(cache_path), db_stat.st_dev, db_stat.st_ino, epoch_key, minimum, maximum)
            cached = _EVIDENCE_BUDGET_CACHE.get(learning_source)
            if cached is not None and cached[0] == identity and 0 <= now - cached[1] < 60:
                decision = cached[2]
            else:
                connection = sqlite3.connect(cache_path.as_uri() + "?mode=ro", uri=True, timeout=2)
                try:
                    query = "SELECT pnl_pct,entry_ts FROM closed_trades WHERE learning_source=?"
                    params = [learning_source]
                    if epoch is not None:
                        query += " AND entry_ts>=?"
                        params.append(float(epoch["started_at"]))
                    rows = connection.execute(query, params).fetchall()
                finally:
                    connection.close()
                if performance_epoch.load_epoch(str(cache_path)) != epoch:
                    raise ValueError("Performance epoch changed during history read")
                values = []
                for pnl_pct, entry_ts in rows:
                    if epoch is not None and (not isinstance(entry_ts, (int, float))
                            or not math.isfinite(entry_ts) or entry_ts < float(epoch["started_at"])):
                        raise ValueError("Invalid epoch entry timestamp")
                    values.append(pnl_pct * 100 if isinstance(pnl_pct, (int, float)) else None)
                decision = decide_evidence_budget(values, min_n=minimum, max_n=maximum)
                _EVIDENCE_BUDGET_CACHE[learning_source] = (identity, now, decision)
        except Exception:
            _EVIDENCE_BUDGET_CACHE.pop(learning_source, None)
            decision = EvidenceBudgetDecision(False, "INVALID_HISTORY", 0, None, None, None)

        if not decision.allowed:
            last = _EVIDENCE_BUDGET_LOGGED_AT.get(learning_source)
            if last is None or now - last >= 300 or now < last:
                log.warning("[P0_EVIDENCE_BUDGET_STOP] learning_source=%s code=%s n=%s mean_bps=%s upper_bps=%s",
                            learning_source, decision.code, decision.n, decision.mean_net_bps, decision.upper_bound_bps)
                _EVIDENCE_BUDGET_LOGGED_AT[learning_source] = now
        return decision

# §15A.2 spirit: a real long fill crosses the ask, a real short fill
# crosses the bid -- this synthetic approximation applies the same
# convention around the last close so downstream cost math stays
# directionally correct even though the magnitude is not a real quote.
SYNTHETIC_SPREAD_BPS = float(os.getenv("PAPER_P0_8_PLUS_SYNTHETIC_SPREAD_BPS", "3.0"))

# signal_router.py's DEFAULT_MAX_DATA_AGE_MS (5_000ms) is sized for a true
# live tick feed, where market_data_event_time_ms is the age of the last
# bookTicker/aggTrade event. This module stamps market_data_event_time_ms
# from the fetched candle's own open_time (each strategy's
# `latest_open_time_ms`) -- for a 1m REST-polled candle, the in-progress
# bar's open_time can legitimately be up to ~60s old by the time it's
# evaluated, which is *correct* data, not stale data, for this source.
# Found via independent audit (trading-safety-agent, 2026-08-10): with the
# router's tight default, ~92% of ticks were rejected as
# REJECT_STALE_MARKET_DATA purely from this clock-phase mismatch, not from
# any strategy or risk decision -- making the shadow evidence collected
# meaningless (it would mostly show "stale", not real admission behavior).
# 90s covers a full candle interval plus fetch/processing latency with
# margin, while still catching a genuinely stuck/frozen candle cache
# (candle_cache_v1's own refresh_seconds=60 default would otherwise serve
# progressively staler data past this point on a persistent fetch failure).
SHADOW_MAX_DATA_AGE_MS = int(os.getenv("PAPER_P0_8_PLUS_MAX_DATA_AGE_MS", "90000"))

# How old a cached live quote (live_quote_cache_v1) may be and still be
# trusted over the synthetic candle-close approximation. market_stream.py
# publishes on every WebSocket update -- for a liquid symbol that is
# sub-second; 30s is generous margin for a quiet moment while still much
# tighter than the candle-based fallback's own inherent staleness.
QUOTE_MAX_AGE_S = float(os.getenv("PAPER_P0_8_PLUS_QUOTE_MAX_AGE_S", "30.0"))

_STRATEGY_MODULES = (trend_strategy, breakout_strategy, mean_reversion_strategy)

# 2026-08-14: widened from the original 3-symbol MVP subset ("ETHUSDT",
# "ADAUSDT", "SOLUSDT") to match config.py's full live-trading SYMBOLS list.
# Evidence: journalctl showed 0 candidates across every single 60s tick for
# 24h+ straight -- traced to genuinely selective strategy-internal pattern
# thresholds (compression/z-score), not a pipeline bug (verified live: the
# candle cache, regime classifier, and all 3 strategy modules are wired and
# executing correctly end to end, they just haven't seen a qualifying setup
# on these 3 symbols in the observed window). Watching 7 symbols instead of
# 3 more than doubles the chances of observing one, at effectively zero
# added cost or risk: still shadow-only (never opens a position -- module
# docstring), and candle_cache_v1 already rate-limits to one REST poll per
# symbol per 60s regardless of how many symbols are configured.
_DEFAULT_SYMBOLS: Tuple[str, ...] = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT")


def _env_symbols() -> Tuple[str, ...]:
    raw = os.getenv("PAPER_P0_8_PLUS_SYMBOLS", "")
    symbols = tuple(s.strip().upper() for s in raw.split(",") if s.strip())
    return symbols if symbols else _DEFAULT_SYMBOLS


# 2026-08-18 (_workspace/35_p0_8_plus_evidence_scope_widening.md): the full
# set of regimes regime_classifier_v1.py can emit -- kept in sync with the
# standalone copy in paper_trade_executor.py's own bucket-scoped exemption
# (see that module's comment for why it isn't imported from here).
_P0_8_PLUS_KNOWN_REGIMES = frozenset({"BULL_TREND", "BEAR_TREND", "SIDEWAYS", "VOLATILE"})


def _p0_8_plus_quarantine_fn(symbol: str, regime: str) -> Tuple[bool, str]:
    """signal_router.py's quarantine_fn override for this pipeline only.

    P0SegmentEVGate.is_quarantined_for_strict_ev (the shared default)
    blocks QUARANTINED_SYMBOLS={"BTCUSDT","SOLUSDT"} and
    QUARANTINED_REGIMES={"BEAR_TREND"} -- both tuned for the LEGACY signal
    path (the BEAR_TREND block's own comment says "paper trading is
    long-only", i.e. that path cannot short). That premise does not hold
    for the P0.8+ pipeline: trend_cost_aware_v1 explicitly supports SHORT
    entries in BEAR_TREND via its own ALLOWED_SHORT_REGIMES, and every
    strategy's per-symbol/per-regime scope is already enforced earlier
    (signal_router.py step 1-2, StrategyRegistration.allowed_symbols/
    allowed_regimes) before this function is ever consulted. The only
    thing left to guard against here is a genuinely unrecognized regime
    string (a classifier bug/drift), not a specific symbol or regime this
    pipeline's own strategies weren't already scoped to.
    """
    if regime not in _P0_8_PLUS_KNOWN_REGIMES:
        return True, f"unknown_regime:{regime}"
    return False, "not_quarantined"


def _p0_8_plus_evidence_eligibility_fn(symbol: str, regime: str) -> Tuple[bool, str]:
    """signal_router.py's evidence_eligibility_fn override for this
    pipeline only -- see _p0_8_plus_quarantine_fn's docstring for the
    same rationale. P0SegmentEVGate.is_eligible_for_evidence_collection's
    shared default only allows BULL_TREND/BEAR_TREND, which structurally
    excludes sideways_mean_reversion_v1 (targets SIDEWAYS) and
    volatility_breakout_v1 (targets VOLATILE) from ever being admitted,
    regardless of how good their signals are."""
    if regime not in _P0_8_PLUS_KNOWN_REGIMES:
        return False, f"unknown_regime:{regime}"
    return True, "allowed_for_evidence_collection_p0_8_plus"


@dataclass(frozen=True)
class CandidateEvaluation:
    symbol: str
    strategy_id: str
    side: str
    regime: str
    regime_confidence: float
    signal: sc.StrategySignal
    evaluation: sc.SignalEvaluation
    quote_source: str  # "live" or "synthetic" -- see module docstring point 1


_registered_symbols: Optional[frozenset] = None
_registered_profile: Optional[str] = None


def ensure_registered(symbols: Sequence[str], *, registry: Optional[StrategyRegistry] = None) -> None:
    """Idempotent: registers (or re-registers, if the allowed-symbol set
    changed) each strategy's build_registration() with allowed_symbols
    populated from deployment config -- exactly the "populated by the
    caller/deployment config, not hardcoded" hook every strategy module's
    build_registration() docstring already calls out."""
    global _registered_symbols, _registered_profile
    from src.services import paper_source_learning as learning
    profile = learning.candidate_version() if learning.completed_candles_enabled() else "legacy"
    if profile != "legacy":
        learning.validate_config()
    reg = registry if registry is not None else get_default_registry()
    symbol_set = frozenset(symbols)
    if registry is None and _registered_symbols == symbol_set and _registered_profile == profile:
        return  # already registered with this exact symbol set on the default registry
    for mod in _STRATEGY_MODULES:
        registration = mod.build_registration()
        registration = dataclasses.replace(registration, allowed_symbols=symbol_set)
        if profile != "legacy":
            registration = dataclasses.replace(registration, current_version=profile)
        reg.unregister(registration.strategy_id)
        reg.register(registration)
    if registry is None:
        _registered_symbols = symbol_set
        _registered_profile = profile


def _signal_id_factory(symbol: str, side: str, regime: str, ts: int) -> str:
    return f"p0_8_plus_shadow:{symbol}:{side}:{regime}:{ts}"


def _synthetic_best_bid_ask(candles: Sequence[Mapping]) -> Tuple[float, float]:
    close = float(candles[-1]["close"])
    half_spread = close * (SYNTHETIC_SPREAD_BPS / 2.0) / 10_000.0
    return close - half_spread, close + half_spread


def _resolve_best_bid_ask(
    symbol: str,
    candles: Sequence[Mapping],
    *,
    get_quote_fn: Optional[Callable[..., Optional[live_quote_cache_v1.LastQuote]]] = None,
) -> Tuple[float, float, str]:
    """Prefer a real live quote (live_quote_cache_v1); fall back to the
    candle-close synthetic approximation only when none is fresh enough.
    Returns (best_bid, best_ask, quote_source)."""
    get_quote = get_quote_fn if get_quote_fn is not None else live_quote_cache_v1.get_last_quote
    try:
        quote = get_quote(symbol, max_age_s=QUOTE_MAX_AGE_S)
    except Exception as exc:
        log.warning("[P0_8_PLUS_SHADOW] live quote lookup failed for %s: %r", symbol, exc)
        quote = None
    if quote is not None:
        return quote.bid, quote.ask, "live"
    best_bid, best_ask = _synthetic_best_bid_ask(candles)
    return best_bid, best_ask, "synthetic"


def evaluate_symbol(
    symbol: str,
    *,
    cache: Optional[candle_cache_v1.CandleCache] = None,
    registry: Optional[StrategyRegistry] = None,
    risk_guard_fn: Optional[Callable] = None,
    get_quote_fn: Optional[Callable[..., Optional[live_quote_cache_v1.LastQuote]]] = None,
    now_ms: Optional[int] = None,
) -> List[CandidateEvaluation]:
    """Fetch candles for `symbol`, classify regime, generate candidates from
    every registered P0.8+ strategy, and evaluate each through
    signal_router.evaluate_signal_for_paper_entry(). Never opens a position
    (module docstring) -- returns the evaluations for the caller to
    log/inspect. A strategy or router exception for one candidate is caught
    and logged, not allowed to abort the whole symbol's tick (§8.1 spirit:
    "Do not crash the main loop because of one malformed event.")."""
    cache = cache if cache is not None else candle_cache_v1.get_default_cache()
    from src.services import paper_source_learning
    completed_only = paper_source_learning.completed_candles_enabled()
    if completed_only:
        paper_source_learning.validate_config()
        candles = cache.get_candles(symbol, completed_only=True)
    else:
        candles = cache.get_candles(symbol)
    if len(candles) < regime_classifier_v1.MIN_CANDLES:
        _pdj_count("insufficient_candles")
        return []

    regime, regime_confidence = regime_classifier_v1.classify_regime(candles)
    best_bid, best_ask, quote_source = _resolve_best_bid_ask(symbol, candles, get_quote_fn=get_quote_fn)
    now_ms_val = now_ms if now_ms is not None else int(time.time() * 1000)
    budget_kwargs = {}
    if os.getenv("PAPER_EVIDENCE_STOP_RULE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on"):
        budget_kwargs["evidence_budget_fn"] = _read_evidence_budget
    if paper_source_learning.enabled():
        budget_kwargs["paper_learning_fn"] = paper_source_learning.evaluate

    # Feed the experimental source from the SAME normalized cache and live quote.
    # The cheap bounded offer has no result in this executable candidate list.
    try:
        from src.services.stonkfly.runtime import offer_market
        offer_market(symbol=symbol, candles=candles, regime=regime, observation_ms=now_ms_val,
                     quote=live_quote_cache_v1.get_last_quote(symbol, max_age_s=5))
    except Exception as exc:
        log.warning("[STONKFLY_ERROR] phase=market_offer type=%s", type(exc).__name__)

    results: List[CandidateEvaluation] = []
    for mod in _STRATEGY_MODULES:
        try:
            generation_kwargs = {}
            if paper_source_learning.cost_exploration_enabled():
                generation_kwargs["include_cost_rejected"] = True
            signals = mod.generate_candidates(
                candles=candles,
                symbol=symbol,
                regime=regime,
                regime_confidence=regime_confidence,
                best_bid=best_bid,
                best_ask=best_ask,
                signal_id_factory=_signal_id_factory,
                now_ms=now_ms_val,
                **generation_kwargs,
            )
        except Exception as exc:
            log.warning("[P0_8_PLUS_SHADOW] %s.generate_candidates failed for %s: %r", mod.__name__, symbol, exc)
            _pdj_count("generator_error")
            continue
        for signal in signals:
            if completed_only:
                # Preserve the generators' economics, but separate the input
                # experiment from legacy partial-bar evidence. IDs are stable
                # across scheduler/neural wakes and restarts, never time-now.
                close_ms = int(candles[-1]["open_time"]) + 60_000
                profile = paper_source_learning.candidate_version()
                source_suffix = "paper_probe_v2" if profile == paper_source_learning.PROBE_VERSION else "closed_v2"
                signal = dataclasses.replace(
                    signal,
                    signal_id=(f"p0_8_plus:{profile}:"
                               f"{mod.STRATEGY_ID}:{symbol}:{signal.side}:{regime}:{close_ms}"),
                    strategy_version=profile,
                    learning_source=f"{mod.STRATEGY_ID}_{source_suffix}",
                    generated_event_time_ms=close_ms,
                    market_data_event_time_ms=close_ms,
                    feature_snapshot_time_ms=close_ms,
                    reason_codes=(("PAPER_RESEARCH_CANDIDATE",) if profile == paper_source_learning.PROBE_VERSION
                                  else signal.reason_codes),
                )
            try:
                evaluation = signal_router.evaluate_signal_for_paper_entry(
                    signal,
                    best_bid=best_bid,
                    best_ask=best_ask,
                    requested_notional=25.0,
                    visible_top_notional=1000.0,
                    realized_volatility_bps=10.0,
                    realized_volatility_bps_per_second=0.1,
                    decision_latency_ms=50.0,
                    now_ms=now_ms_val,
                    max_data_age_ms=SHADOW_MAX_DATA_AGE_MS,
                    registry=registry,
                    risk_guard_fn=risk_guard_fn,
                    quarantine_fn=_p0_8_plus_quarantine_fn,
                    evidence_eligibility_fn=_p0_8_plus_evidence_eligibility_fn,
                    **budget_kwargs,
                )
            except Exception as exc:
                log.warning("[P0_8_PLUS_SHADOW] router evaluation failed for %s/%s: %r", symbol, mod.STRATEGY_ID, exc)
                _pdj_count("router_error")
                continue
            results.append(CandidateEvaluation(
                symbol=symbol, strategy_id=mod.STRATEGY_ID, side=signal.side,
                regime=regime, regime_confidence=regime_confidence,
                signal=signal, evaluation=evaluation, quote_source=quote_source,
            ))
    return results


def run_shadow_tick(
    symbols: Optional[Sequence[str]] = None,
    *,
    cache: Optional[candle_cache_v1.CandleCache] = None,
) -> List[CandidateEvaluation]:
    """One shadow-evaluation pass over `symbols` (default: deployment
    config via PAPER_P0_8_PLUS_SYMBOLS env, else _DEFAULT_SYMBOLS). Logs a
    summary line per candidate evaluated. Never opens a position (module
    docstring). Safe to call on any cadence -- the candle cache internally
    rate-limits the underlying REST fetches regardless of call frequency."""
    live_quote_cache_v1.ensure_subscribed()
    syms = tuple(symbols) if symbols is not None else _env_symbols()
    ensure_registered(syms)
    all_results: List[CandidateEvaluation] = []
    for symbol in syms:
        results = evaluate_symbol(symbol, cache=cache)
        all_results.extend(results)
        for r in results:
            log.info(
                "[P0_8_PLUS_SHADOW] %s %s %s regime=%s(%.2f) quote=%s admitted=%s code=%s net_edge=%.2fbps",
                r.symbol, r.strategy_id, r.side, r.regime, r.regime_confidence, r.quote_source,
                r.evaluation.admitted, r.evaluation.decision_code, r.evaluation.net_expected_edge_bps,
            )
    if not all_results:
        log.info("[P0_8_PLUS_SHADOW] tick complete: 0 candidates across %d symbol(s)", len(syms))
    return all_results


def start_shadow_monitoring_thread(
    interval_s: float = 60.0,
    symbols: Optional[Sequence[str]] = None,
) -> Optional[threading.Thread]:
    """Start a daemon background thread that calls run_shadow_tick() every
    `interval_s` seconds -- same pattern as
    emergency_health_monitor.start_monitoring_thread() (a daemon thread on
    a fixed interval, no external event loop needed), and the same
    try/except-per-call discipline as evaluate_symbol() itself: one failed
    tick logs and retries next interval, it never kills the thread (§8.1
    spirit: don't crash the main loop over one bad cycle -- extended here
    to "don't crash the monitoring thread over one bad tick").

    Gated by PAPER_P0_8_PLUS_SHADOW_ENABLED (default 'true'). Safe to leave
    on by default: this thread never reaches the paper-entry primitive or
    any other entry primitive (module docstring, bypass-tested), makes no Firestore
    calls, and its only network activity is the same bounded, rate-limited
    REST candle fetch candle_cache_v1.py already rate-limits internally
    regardless of how often this thread ticks. Set to 'false'/'0'/'no'/'off'
    to disable without a code change (e.g. via the systemd overlay).

    Returns the Thread if started, or None if disabled.
    """
    unified = os.getenv("PAPER_UNIFIED_ENGINE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
    live = os.getenv("PAPER_P0_8_PLUS_LIVE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
    if unified and live:
        # The paper pipeline already calls evaluate_symbol, including Stonkfly.
        # One scheduler owns candidate generation and the shared risk decisions.
        log.info("[P0_8_PLUS_SHADOW] evaluation owned by canonical paper pipeline")
        return None
    enabled = os.getenv("PAPER_P0_8_PLUS_SHADOW_ENABLED", "true").strip().lower() not in ("0", "false", "no", "off")
    if not enabled:
        log.info("[P0_8_PLUS_SHADOW] monitoring thread disabled via PAPER_P0_8_PLUS_SHADOW_ENABLED")
        return None

    def _loop() -> None:
        while True:
            try:
                run_shadow_tick(symbols=symbols)
            except Exception as exc:  # never let one bad tick kill the thread
                log.warning("[P0_8_PLUS_SHADOW] tick failed: %r", exc)
            time.sleep(interval_s)

    t = threading.Thread(target=_loop, name="p0-8-plus-shadow-evaluator", daemon=True)
    t.start()
    log.info("[P0_8_PLUS_SHADOW] monitoring thread started (interval=%.0fs, symbols=%s)",
              interval_s, list(symbols) if symbols is not None else list(_env_symbols()))
    return t
