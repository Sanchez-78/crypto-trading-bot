"""Live-open pipeline for the P0.8+ strategies -- Evidence-First Strategy
Expansion v2, Gate G7 final wiring step.

Completes the work `_workspace/18_live_wiring_plan.md` scoped and
deliberately stopped short of ("the actual decision to wire a real
open_paper_position() call still needs... a dedicated review cycle before
flipping anything live"). That review cycle is this patch, going through
the full evidence-based-patch-orchestrator (trading-safety-agent,
reviewer-agent, test-regression-agent) before any deploy.

STRUCTURALLY BOUNDED, not unrestricted: this module does NOT flip
`evidence_only` on any strategy registration (that stays True -- see each
strategy_*.py's own docstring, §2.4). What it adds is call site #7 (per
docs/P0_7_P1_3_REPOSITORY_ARCHITECTURE.md §3's entry-path inventory) for
the ALREADY-EXISTING P0_ADMIT_EVIDENCE_COLLECTION admission path --
signal_router.py's own architecture (§2.4) explicitly allows a strategy
marked evidence_only=True to still be admitted into bounded evidence
collection (never strict_ev/scaled admission) once P0SegmentEVGate agrees
the symbol/regime segment is in-scope for it. This module is the caller
that finally acts on that existing, already-reviewed admission decision --
it does not create a new admission pathway, it activates one that was
already designed and tested but never had a caller.

Safety properties, all inherited rather than reimplemented:
  - Cost/edge gate: cost_model.evaluate_edge() (signal_router.py step 5-6)
  - P0 segment eligibility: P0SegmentEVGate, same class the legacy path
    already uses (signal_router.py step 7-8). 2026-08-17 correction
    (reviewer-agent finding C4 -- an earlier version of this docstring
    claimed BULL_TREND/BEAR_TREND were both in scope; verified against
    p0_segment_ev_gate.py, that is false): `is_quarantined_for_strict_ev`
    is checked BEFORE `EVIDENCE_COLLECTION_REGIMES` and unconditionally
    rejects (P0_REJECT_QUARANTINED, regardless of evidence-collection
    eligibility) when `regime in QUARANTINED_REGIMES = {"BEAR_TREND"}`
    ("paper trading is long-only" per that constant's own comment) or
    `symbol in QUARANTINED_SYMBOLS = {"BTCUSDT", "SOLUSDT"}`. Real scope:
    BULL_TREND only, and never BTCUSDT/SOLUSDT regardless of regime. This
    also means sideways_mean_reversion_v1 and volatility_breakout_v1
    candidates will typically evaluate admitted=False (neither strategy's
    core setup is BULL_TREND-only by design) until a SEPARATE, deliberate
    decision widens these shared, pre-existing constants -- which also
    affect the legacy signal path, so out of scope for this patch.
    Disclosed, not worked around, here.
  - Risk guard: p0_risk_guard_v1.py (signal_router.py step 9)
  - Position caps: paper_trade_executor._check_exploration_exposure_caps
    (max 1 open per symbol across ALL exploration buckets, max 2 per
    bucket, max 1 per symbol+bucket) -- applies automatically because
    every position this module opens sets extra["explore_bucket"]=BUCKET.
  - Cost-floor TP/SL clamp: paper_trade_executor's existing
    _min_valid_tp_bps() clamp on the extra["tp_from_executor"] path.
  - Real-price requirement: this module only opens a position when
    quote_source == "live" (see _resolve_best_bid_ask in the shadow
    evaluator), AND re-fetches that same live_quote_cache_v1 quote itself
    to book the fill (crossing the ask on a long, the bid on a short) --
    2026-08-17 fix (trading-safety-agent review): an earlier version of
    this module passed r.signal.reference_price (always the strategy's
    candle-close reference, even when quote_source=="live") as the open
    price, which technically satisfied open_paper_position()'s "must be a
    real traded price" requirement but silently ignored the live quote the
    "live" label promised, biasing evidence quality without any actual
    real-money risk. Fixed to actually use the live bid/ask; falls closed
    (skips, does not fall back to the candle close) if the quote happens to
    age out between evaluate_symbol()'s check and this call.

What is NOT wired by this module (disclosed gaps, not oversights):
  - dynamic_trend_exit_v1.py (P1.0's custom exit hierarchy) is still not
    called anywhere -- positions opened here exit through the SAME
    existing generic TP/SL/timeout exit machinery every other paper
    position uses, seeded with the strategy's own initial_stop_price/
    target_reference_price where available. Wiring P1.0's exit hierarchy
    itself is a separate, later phase.
  - No new bucket-specific dashboard visualization; positions are visible
    via the standard bucket/explore_bucket fields already surfaced.
"""
from __future__ import annotations

import logging
import math
import os
import threading
import time
from typing import List, Optional, Sequence, Tuple

from src.services import candle_cache_v1
from src.services import live_quote_cache_v1
from src.services import p0_8_plus_shadow_evaluator as live_evaluator
from src.services.p0_8_plus_shadow_evaluator import (
    CandidateEvaluation,
    _env_symbols,
    ensure_registered,
    evaluate_symbol,
)

log = logging.getLogger(__name__)

# Decision journal (PAPER research, design rev. 16 §A2/§A3). Import has no side effects and a failed import
# leaves _pdj = None (no hook acts); every hook below is wrapped and only acts while the journal is enabled.
# _PDJ_SEQ = [run_id, attempt_seq] of this process.
try:
    from src.services import paper_decision_journal_v1 as _pdj
except Exception:
    _pdj = None
_PDJ_SEQ = [0, 0]


def _pdj_fault() -> None:
    try:
        _pdj.hook_fault()
    except Exception:
        pass


_PDJ_EVAL_KEYS = ("admitted", "decision_code", "gross_expected_move_bps", "expected_cost_bps",
                  "uncertainty_buffer_bps", "net_expected_edge_bps", "p0_segment_key", "p0_strict_ev",
                  "p0_readiness_eligible", "risk_allowed", "risk_reason", "evaluated_at_ms")


def _pdj_next_attempt():
    """attempt_seq for one returned candidate while the journal is enabled (A2), else None."""
    try:
        if _pdj is not None and _pdj._ENABLED:
            _PDJ_SEQ[1] += 1
            return _PDJ_SEQ[1]
    except Exception:
        _pdj_fault()
    return None


def _pdj_eval_copy(r):
    """Evaluation values copied as scalars now (A2: before / after revalidation, independent of object
    identity); the router's placeholder zeros of an unexecuted stage become None. Never raises."""
    try:
        ev = r.evaluation
        out = {k: _pdj.scalar(getattr(ev, k, None)) for k in _PDJ_EVAL_KEYS}
        if out["admitted"] is False and out["p0_segment_key"] == "" and out["expected_cost_bps"] == 0.0 \
                and out["net_expected_edge_bps"] == 0.0:
            out["expected_cost_bps"] = out["net_expected_edge_bps"] = None
        return out
    except Exception:
        return None


def _pdj_quote(q):
    if q is None:
        return None
    return {k: _pdj.scalar(getattr(q, k, None)) for k in ("bid", "ask", "received_at_s")}


def _pdj_audit(seq, r0, pre, post, coll, stage, outcome, reason, quote=None):
    """Final record of a returned candidate that did not open (A2) + optional late boundary. Never raises;
    reason may be a zero-argument callable so that even reading it happens inside this wrapper."""
    if seq is None:
        return
    try:
        if callable(reason):
            reason = reason()
        sid = getattr(r0.signal, "signal_id", None)
        rec = {"run_id": _PDJ_SEQ[0], "attempt_seq": seq, "symbol": r0.symbol, "strategy_id": r0.strategy_id,
               "signal_id": _pdj.scalar(sid), "stage": stage, "outcome": outcome, "reason": _pdj.scalar(reason),
               "quote_source": _pdj.scalar(r0.quote_source), "eval_pre": pre, "eval_post": post,
               "learning": _pdj.take_learning(coll, sid), "entry_quote": _pdj_quote(quote)}
        if stage != "open":                        # an open stage already placed its boundary mark
            _pdj.boundary_late(r0.symbol, {"run_id": _PDJ_SEQ[0], "attempt_seq": seq,
                                           "signal_id": rec["signal_id"],
                                           "side_sign": 1 if _normalize_side(r0.side) == "BUY" else -1})
        _pdj.put_attempt(rec)
    except Exception:
        _pdj_fault()


def _pdj_audit_open(seq, r0, pre, post, coll, att, result, anchor, quote):
    """Attempt record of a candidate that reached open_paper_position (2a fields first: identity, executor
    result, anchor). The audit enrichment is separate: its failure keeps the 2a record. Never raises."""
    try:
        rec = {"attempt_seq": att["attempt_seq"], "run_id": att["run_id"], "symbol": r0.symbol,
               "strategy_id": r0.strategy_id, "decision_id": att["decision_id"],
               "decision_namespace": att["decision_namespace"], "decision_trade_id": att["decision_trade_id"],
               "status": result.get("status"), "reason": result.get("reason"),
               "trade_id": result.get("trade_id"), "anchor": anchor}
    except Exception:
        _pdj_fault()
        return
    try:
        sid = att.get("signal_id")
        rec.update({"signal_id": _pdj.scalar(sid), "stage": "open",
                    "outcome": "pass" if rec["status"] == "opened" else "reject",
                    "quote_source": _pdj.scalar(r0.quote_source), "eval_pre": pre, "eval_post": post,
                    "learning": _pdj.take_learning(coll, sid), "entry_quote": _pdj_quote(quote)})
    except Exception:
        rec["audit_incomplete"] = True
    try:
        _pdj.put_attempt(rec)
    except Exception:
        _pdj_fault()


def _pdj_fail_kind(stage, exc):
    """Revalidation rejects by ValueError (A2: own reason); anything else is an error of that stage."""
    try:
        if isinstance(exc, ValueError) and stage in ("neural", "probe"):
            return "reject", str(exc)[:120]
        return "error", type(exc).__name__
    except Exception:
        return "error", None

# Distinct identifiers for this pipeline's positions in dashboards, segment
# stats, and the audit trail. NEVER reuse "PAPER_STARVATION_DISCOVERY" --
# that is the unrelated legacy starvation-exploration mechanism this same
# session spent multiple cycles getting right (_workspace/24, /27); mixing
# the two evidence streams would corrupt both.
PAPER_SOURCE = "p0_8_plus_evidence_collection"
BUCKET = "P0_8_PLUS_EVIDENCE_COLLECTION"


def _normalize_side(side: str) -> str:
    s = side.upper()
    if s == "LONG":
        return "BUY"
    if s == "SHORT":
        return "SELL"
    return s


def _map_to_legacy_signal(candidate: CandidateEvaluation, booked_price: float) -> Tuple[dict, dict]:
    """Map a CandidateEvaluation (StrategySignal + SignalEvaluation) into
    the (signal, extra) dict pair open_paper_position() expects. Explicit
    field-by-field mapping, not a **kwargs passthrough, so any future
    StrategySignal field addition is a conscious decision here (mirrors
    _try_discovery_admission's extraction discipline in
    realtime_decision_engine.py).

    `booked_price` is the ACTUAL live price the position will open at
    (ask/bid crossed from live_quote_cache_v1, resolved by the caller) --
    used to re-anchor the strategy's TP/SL geometry (reviewer-agent finding
    C3, _workspace/33): the strategy computed target_reference_price/
    initial_stop_price as absolute prices against its own candle-close
    reference_price, which is a DIFFERENT price than what actually gets
    booked once a live quote is available. Passing those absolute prices
    through unchanged would silently skew the strategy's intended
    risk:reward around whatever the entry/reference gap happens to be.
    Re-deriving the absolute-price *offset* (target/stop minus the
    strategy's own reference_price) and reapplying it to the booked price
    preserves the intended geometry.

    NOTE ON ATTRIBUTION (reviewer-agent finding C6, FIXED 2026-08-18,
    _workspace/38_admission_path_unification.md): open_paper_position()
    used to run its own internal P0.3B/P0.3C gate a second time on every
    P0.8+ position (a different, underscore-separated segment-key format,
    its own closed-trade history lookup) -- independent of, and redundant
    with, signal_router.py's already-applied decision. For a brand-new
    evidence-only strategy with no history under that legacy shape, this
    ALWAYS found reject_p0=True and rerouted, unconditionally overwriting
    signal["learning_source"]/["p0_gate_reason"]/["segment_key"] and
    extra["paper_source"] on the way to storage. This is now bypassed
    entirely for the "P0_8_PLUS_EVIDENCE_COLLECTION" bucket specifically
    (paper_trade_executor.py's own comment at that bypass explains the
    scoping) -- every field set below now survives onto the stored
    position unchanged, and this pipeline has a genuinely single central
    admission path, not two independently-decided ones. The legacy signal
    path (every other bucket) is completely unaffected."""
    sig = candidate.signal
    ev = candidate.evaluation
    side = _normalize_side(sig.side)
    from src.services import paper_source_learning as learning, cost_model
    is_probe = sig.learning_source in learning.PROBE_SOURCES
    cost_ok = bool(ev.net_expected_edge_bps > max(cost_model.MINIMUM_NET_EDGE_BPS, cost_model.MINIMUM_EDGE_BUFFER_BPS))

    signal_dict = {
        "symbol": candidate.symbol,
        "side": side,
        "action": side,
        "regime": candidate.regime,
        "confidence": sig.confidence,
        # P0.8+ signals are already admitted via signal_router.py's
        # purpose-built cost_model.evaluate_edge() + net-edge gate (bps
        # scale) before ever reaching here -- the legacy weak-EV floor
        # (_MIN_EV_THRESHOLD=0.01) was tuned for a different, fractional
        # "ev" concept computed elsewhere in this file. Converting
        # bps->fraction keeps this field honest for display without
        # re-deriving a second, competing edge estimate. BUCKET is
        # explicitly exempted from that floor in paper_trade_executor.py
        # (mirrors the existing PAPER_STARVATION_DISCOVERY exemption)
        # precisely because the floor's threshold assumes the other scale.
        # KNOWN CONSEQUENCE (reviewer-agent finding C7): at typical
        # net_expected_edge_bps (single/low-double-digit bps), this
        # fraction is always well under _calculate_dynamic_position_size's
        # 0.03 floor, so every P0.8+ evidence-collection position sizes at
        # the smallest 0.3x multiplier. Conservative, not unsafe, but
        # deliberate and disclosed here rather than an accidental side
        # effect of the unit conversion.
        "ev": ev.net_expected_edge_bps / 10000.0 if is_probe else max(0.0, ev.net_expected_edge_bps / 10000.0),
        "score": sig.confidence,
        "learning_source": sig.learning_source,
        "strict_ev": ev.p0_strict_ev,
        "readiness_eligible": ev.p0_readiness_eligible,
        "segment_key": ev.p0_segment_key,
        "p0_gate_reason": ev.decision_code,
        "trade_id": sig.signal_id,
    }

    extra = {
        "paper_source": PAPER_SOURCE,
        "explore_bucket": BUCKET,
        "training_bucket": BUCKET,
        "tp_sl_profile": sig.exit_profile,
        "admission_reason": ev.decision_code,
        "cost_edge_ok": True,
        "cost_edge_bypassed": False,
        "expected_move_pct": sig.gross_expected_move_bps / 10000.0,
        "expected_move_src": candidate.strategy_id,
        "strategy_id": candidate.strategy_id,
        "strategy_version": sig.strategy_version,
        "quote_source": candidate.quote_source,
    }
    if is_probe:
        extra.update(cost_edge_ok=cost_ok, cost_edge_bypassed=not cost_ok,
                     cost_edge_bypass_reason="bounded_paper_cost_learning" if not cost_ok else "none")
    if ev.learning_metadata:
        from src.services.paper_source_learning import encode_tag
        extra["tags"] = [encode_tag(ev.learning_metadata)]
    # Only pass strategy-supplied TP/SL through when BOTH are present --
    # open_paper_position() only honors this pair when both keys exist
    # together (paper_trade_executor.py); a lone target with no stop (or
    # vice versa) falls back to the executor's own default geometry rather
    # than risk an incomplete override. Re-anchored to booked_price (see
    # docstring) rather than passed through as the strategy's raw absolute
    # prices.
    if sig.target_reference_price is not None:
        tp_offset = sig.target_reference_price - sig.reference_price
        sl_offset = sig.initial_stop_price - sig.reference_price
        extra["tp_from_executor"] = booked_price + tp_offset
        extra["sl_from_executor"] = booked_price + sl_offset

    return signal_dict, extra


def _revalidate_paper_probe(candidate, quote, *, now_ms: int):
    """Final budget/cost check in the sole entry owner, immediately before open."""
    from dataclasses import replace
    import math
    from src.services import paper_source_learning as learning, paper_learning_budget, cost_model
    signal = candidate.signal
    if signal.learning_source not in learning.PROBE_SOURCES:
        return candidate
    started = time.monotonic()
    if (not learning.probe_signal_valid(signal) or not candidate.evaluation.admitted
            or candidate.evaluation.p0_strict_ev or candidate.evaluation.p0_readiness_eligible
            or not candidate.evaluation.learning_metadata
            or not 0 <= now_ms - signal.market_data_event_time_ms <= live_evaluator.SHADOW_MAX_DATA_AGE_MS):
        raise ValueError("paper_probe_final_invariant")
    reason = paper_learning_budget.current_reason(signal.symbol, now_ms=now_ms)
    if reason != "allow":
        raise ValueError("paper_probe_" + reason)
    checked_ms = now_ms + int(max(0.0, time.monotonic() - started) * 1000)
    quote_time = getattr(quote, "received_at_s", None)
    if (type(quote_time) not in (float, int) or not math.isfinite(quote_time)
            or not 0 <= checked_ms - quote_time * 1000 <= 5000
            or not 0 <= checked_ms - signal.market_data_event_time_ms <= live_evaluator.SHADOW_MAX_DATA_AGE_MS):
        raise ValueError("paper_probe_final_freshness")
    edge = cost_model.evaluate_edge(
        side=signal.side, gross_expected_move_bps=signal.gross_expected_move_bps,
        best_bid=quote.bid, best_ask=quote.ask, requested_notional=25.0,
        visible_top_notional=1000.0, realized_volatility_bps=10.0,
        realized_volatility_bps_per_second=0.1, decision_latency_ms=50.0,
        expected_horizon_seconds=float(signal.expected_horizon_seconds),
        uncertainty_buffer_bps=signal.uncertainty_buffer_bps,
    )
    if not learning.probe_cost_allowed(signal, edge):
        raise ValueError("paper_probe_final_cost_budget")
    return replace(candidate, evaluation=replace(candidate.evaluation,
        expected_cost_bps=edge.all_in_cost_bps, net_expected_edge_bps=edge.net_expected_edge_bps))


def run_live_tick(
    symbols: Optional[Sequence[str]] = None,
    *,
    cache: Optional[candle_cache_v1.CandleCache] = None,
) -> List[dict]:
    """One live-open pass. Reuses evaluate_symbol() verbatim (the shadow
    evaluator's already-reviewed candle fetch / regime classify / candidate
    generation / router evaluation) -- the only new behavior here is: for
    each admitted CandidateEvaluation backed by a real (not synthetic)
    quote, call open_paper_position(). Everything upstream of that call is
    the identical function the pure-shadow path already uses and has been
    logging for days, so this can never silently diverge from what shadow
    evidence has already shown.

    Never raises -- one symbol's or one candidate's failure is logged and
    skipped, matching evaluate_symbol()'s own per-strategy exception
    discipline (§8.1 spirit)."""
    if _pdj is not None:
        try:
            _pdj.note_pipeline_tick()
            _PDJ_SEQ[0] += 1
        except Exception:
            pass
    from src.services.paper_trade_executor import open_paper_position

    # 2026-08-17 (reviewer-agent finding C2): the shadow evaluator's own
    # run_shadow_tick() calls this before its loop (p0_8_plus_shadow_
    # evaluator.py:262) -- this function reads the same cache directly
    # (evaluate_symbol -> _resolve_best_bid_ask, and again below for the
    # booked price) and must not silently depend on the shadow thread
    # staying enabled to keep the subscription alive. Idempotent.
    live_quote_cache_v1.ensure_subscribed()

    syms = tuple(symbols) if symbols is not None else _env_symbols()
    ensure_registered(syms)
    opened: List[dict] = []
    for symbol in syms:
        _pdj_coll = _pdj_tok = None
        if _pdj is not None:
            try:
                _pdj_coll, _pdj_tok = _pdj.eval_begin()
            except Exception:
                _pdj_fault()
        try:
            try:
                results = evaluate_symbol(symbol, cache=cache)
            finally:
                if _pdj_tok is not None:
                    try:
                        _pdj.eval_reset(_pdj_tok)
                    except Exception:
                        _pdj_fault()
        except Exception as exc:
            if _pdj_coll is not None:
                try:
                    _pdj.put_eval(symbol, _pdj_coll, type(exc).__name__)
                except Exception:
                    _pdj_fault()
            log.warning("[P0_8_PLUS_LIVE] evaluate_symbol failed for %s: %r", symbol, exc)
            continue
        if _pdj_coll is not None:
            try:
                _pdj.put_eval(symbol, _pdj_coll, None)
            except Exception:
                _pdj_fault()
        for r in results:
            _pdj_seq = _pdj_next_attempt()
            _pdj_r0 = r
            _pdj_pre = _pdj_eval_copy(r) if _pdj_seq is not None else None
            _pdj_post = None
            log.info(
                "[P0_8_PLUS_LIVE] %s %s %s regime=%s quote=%s admitted=%s code=%s net_edge=%.2fbps data_age_ms=%d",
                r.symbol, r.strategy_id, r.side, r.regime, r.quote_source,
                r.evaluation.admitted, r.evaluation.decision_code, r.evaluation.net_expected_edge_bps,
                r.evaluation.evaluated_at_ms - r.signal.market_data_event_time_ms,
            )
            if not r.evaluation.admitted:
                _pdj_audit(_pdj_seq, _pdj_r0, _pdj_pre, None, _pdj_coll, "router", "reject",
                           lambda: r.evaluation.decision_code)
                continue
            if r.quote_source != "live":
                # A synthetic candle-close spread is good enough for shadow
                # logging but not for committing paper capital -- see
                # module docstring's "Real-price requirement".
                log.info(
                    "[P0_8_PLUS_LIVE_SKIP] %s %s admitted but quote_source=synthetic -- "
                    "waiting for a real quote, not opening",
                    r.symbol, r.strategy_id,
                )
                _pdj_audit(_pdj_seq, _pdj_r0, _pdj_pre, None, _pdj_coll, "quote", "reject", "quote_synthetic")
                continue
            # 2026-08-17 (trading-safety-agent review, _workspace/33): the
            # evaluated CandidateEvaluation only records that a live quote
            # WAS used for the cost gate (r.quote_source) -- it does not
            # carry the quote itself. r.signal.reference_price is always
            # the strategy's candle-close reference, even when
            # quote_source=="live", which would silently commit paper
            # capital at a stale/approximate price despite the "live" gate
            # above. Re-fetch the same live quote and cross it properly
            # (long crosses the ask, short crosses the bid -- same §15A.2
            # convention the shadow evaluator's synthetic fallback already
            # follows) so the price actually booked matches what the "live"
            # label promises.
            try:
                live_quote = live_quote_cache_v1.get_last_quote(r.symbol, max_age_s=live_evaluator.QUOTE_MAX_AGE_S)
            except Exception as _pdj_exc:      # final record, then the original exception exactly as before
                _pdj_audit(_pdj_seq, _pdj_r0, _pdj_pre, None, _pdj_coll, "quote", "error",
                           lambda: type(_pdj_exc).__name__)
                raise
            if live_quote is None:
                # Aged out between evaluate_symbol()'s check and here (race,
                # expected to be rare given the calls are back-to-back) --
                # fail closed rather than fall back to the candle close.
                log.info(
                    "[P0_8_PLUS_LIVE_SKIP] %s %s live quote aged out between evaluation and open -- not opening",
                    r.symbol, r.strategy_id,
                )
                _pdj_audit(_pdj_seq, _pdj_r0, _pdj_pre, None, _pdj_coll, "quote", "reject", "quote_aged_out")
                continue
            price = live_quote.ask if _normalize_side(r.side) == "BUY" else live_quote.bid
            _pdj_stage = "neural"
            try:
                if r.evaluation.learning_metadata.get("neural_version"):
                    from src.services.paper_neural_context import FIELDS, revalidate
                    revalidate({key: r.evaluation.learning_metadata[key] for key in FIELDS},
                               quote=live_quote, now_ms=int(time.time() * 1000))
                _pdj_stage = "probe"
                r = _revalidate_paper_probe(r, live_quote, now_ms=int(time.time() * 1000))
                _pdj_post = _pdj_eval_copy(r) if _pdj_seq is not None else None
                _pdj_stage = "map"
                signal_dict, extra = _map_to_legacy_signal(r, price)
                _pdj_att = None
                try:
                    if _pdj_seq is not None:
                        _sg = r.signal
                        try:  # same identity rule as the executor; invalid identity -> executor blocks
                            from src.services.paper_trade_executor import _paper_decision_identity
                            _pdj_ident = _paper_decision_identity(signal_dict, extra) or {}
                        except ValueError:
                            _pdj_ident = {}
                        _pdj_att = {"run_id": _PDJ_SEQ[0], "attempt_seq": _pdj_seq,
                                    "decision_id": _pdj_ident.get("decision_id"),
                                    "decision_namespace": _pdj_ident.get("decision_namespace"),
                                    "decision_trade_id": _pdj_ident.get("trade_id"),
                                    "side_sign": 1 if _normalize_side(r.side) == "BUY" else -1,
                                    "reference_price": getattr(_sg, "reference_price", None),
                                    "signal_id": getattr(_sg, "signal_id", None),
                                    "learning_source": getattr(_sg, "learning_source", None),
                                    "regime": r.regime,
                                    "gross_expected_move_bps": getattr(_sg, "gross_expected_move_bps", None),
                                    "uncertainty_buffer_bps": getattr(_sg, "uncertainty_buffer_bps", None)}
                        _pdj_rref = _pdj.boundary(r.symbol, _pdj_att)
                        if _pdj_rref is not None:
                            extra["research_ref"] = _pdj_rref
                except Exception:
                    _pdj_fault()
                _pdj_m0 = _pdj_m1 = None
                try:
                    _pdj_m0 = time.monotonic_ns() if _pdj_att is not None else None
                except Exception:
                    _pdj_fault()
                _entry_wall = time.time()
                try:
                    _pdj_m1 = time.monotonic_ns() if _pdj_att is not None else None
                except Exception:
                    _pdj_fault()
                _pdj_stage = "open"
                result = open_paper_position(
                    signal_dict, price, _entry_wall,
                    reason="P0_8_PLUS_EVIDENCE_COLLECTION",
                    extra=extra,
                )
                if _pdj_att is not None:
                    _pdj_audit_open(_pdj_seq, _pdj_r0, _pdj_pre, _pdj_post, _pdj_coll, _pdj_att, result,
                                    {"m0": _pdj_m0, "m1": _pdj_m1, "entry_wall": _entry_wall}, live_quote)
                log.warning(
                    "[P0_8_PLUS_LIVE_OPEN] %s %s strategy=%s status=%s reason=%s",
                    r.symbol, r.side, r.strategy_id,
                    result.get("status"), result.get("reason"),
                )
                if result.get("status") == "opened":
                    opened.append(result)
            except Exception as exc:
                if _pdj_seq is not None:
                    _pdj_o, _pdj_why = _pdj_fail_kind(_pdj_stage, exc)
                    _pdj_audit(_pdj_seq, _pdj_r0, _pdj_pre, _pdj_post, _pdj_coll, _pdj_stage, _pdj_o, _pdj_why,
                               quote=live_quote)
                log.warning(
                    "[P0_8_PLUS_LIVE] open_paper_position failed for %s/%s: %r",
                    symbol, r.strategy_id, exc,
                )
                continue
    # 2026-08-17 (found during the first post-enable monitoring cycle,
    # _workspace/33_p0_8_plus_live_wiring.md): the shadow evaluator's
    # run_shadow_tick() logs a "tick complete" summary even on 0 candidates
    # -- this function only logged per-candidate lines, so a tick with 0
    # candidates (the common case) produced NO log output at all. That made
    # "thread is alive and found nothing" indistinguishable from "thread
    # silently died" from journalctl alone -- exactly the observability gap
    # that let SKIP_SCORE_HARD's discovery bypass go unnoticed for 66+
    # hours earlier this session (_workspace/28). Added for the same reason
    # the shadow evaluator already has it: liveness must never depend on
    # something interesting having happened.
    log.info(
        "[P0_8_PLUS_LIVE] tick complete: %d opened across %d symbol(s)",
        len(opened), len(syms),
    )
    return opened


def _run_neural_scheduler(symbols, interval_s: float, *, run_tick=run_live_tick,
                          monotonic=time.monotonic, sleep=time.sleep, wait_fn=None) -> None:
    """One entry owner, fixed regular deadlines, coalesced BTC notifications."""
    if not math.isfinite(interval_s) or interval_s <= 0:
        raise ValueError("invalid_paper_scheduler_interval")
    from src.services.paper_neural_context import wait
    wait_fn = wait_fn or wait
    deadline = monotonic()
    last_neural = -float("inf")
    while True:
        now = monotonic()
        if now >= deadline:
            try:
                run_tick(symbols=symbols)
            except Exception as exc:
                log.warning("[P0_8_PLUS_LIVE] tick failed type=%s", type(exc).__name__)
            now = monotonic()
            # Skip missed slots without a backlog; neural wakes never defer other symbols.
            deadline += (math.floor(max(0, now - deadline) / interval_s) + 1) * interval_s
        try:
            awakened = wait_fn(max(0, deadline - monotonic()))
        except Exception as exc:
            log.warning("[STONKFLY_CONTEXT] wake unavailable type=%s", type(exc).__name__)
            sleep(max(0, deadline - monotonic()))
            continue
        now = monotonic()
        if not awakened or now >= deadline:
            continue
        if now - last_neural < 1:
            sleep(min(1 - (now - last_neural), max(0, deadline - now)))
            continue
        if "BTCUSDT" not in (tuple(symbols) if symbols is not None else _env_symbols()):
            continue
        last_neural = now
        try:
            run_tick(symbols=("BTCUSDT",))
        except Exception as exc:
            log.warning("[STONKFLY_CONTEXT] decision tick failed type=%s", type(exc).__name__)


def start_live_pipeline_thread(
    interval_s: float = 60.0,
    symbols: Optional[Sequence[str]] = None,
) -> Optional[threading.Thread]:
    """Start a daemon background thread that calls run_live_tick() every
    `interval_s` seconds -- same pattern as
    p0_8_plus_shadow_evaluator.start_shadow_monitoring_thread().

    Gated by PAPER_P0_8_PLUS_LIVE_ENABLED (default 'false' -- unlike the
    shadow evaluator, this thread CAN open real paper positions, so it
    ships opt-in pending the full orchestrator review's verdict on the
    default, not opt-out). Set to 'true'/'1'/'yes'/'on' to enable via the
    systemd overlay once that review has run.

    Returns the Thread if started, or None if disabled.
    """
    enabled = os.getenv("PAPER_P0_8_PLUS_LIVE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        log.info("[P0_8_PLUS_LIVE] pipeline thread disabled (default) via PAPER_P0_8_PLUS_LIVE_ENABLED")
        return None
    if _pdj is not None:
        try:
            if _pdj.flag_enabled():
                _pdj.activate_runtime()
        except Exception:
            _pdj_fault()

    def _loop() -> None:
        from src.services import paper_neural_context
        if paper_neural_context.enabled():
            try:
                paper_neural_context.initialize()
            except Exception as exc:
                log.warning("[STONKFLY_CONTEXT] startup unavailable type=%s", type(exc).__name__)
            else:
                return _run_neural_scheduler(symbols, interval_s)
        while True:
            try:
                run_live_tick(symbols=symbols)
            except Exception as exc:  # never let one bad tick kill the thread
                log.warning("[P0_8_PLUS_LIVE] tick failed: %r", exc)
            time.sleep(interval_s)

    t = threading.Thread(target=_loop, name="p0-8-plus-live-pipeline", daemon=True)
    t.start()
    log.info(
        "[P0_8_PLUS_LIVE] pipeline thread started (interval=%.0fs, symbols=%s)",
        interval_s, list(symbols) if symbols is not None else list(_env_symbols()),
    )
    return t
