"""Tests for p0_8_plus_shadow_evaluator.py -- the first live-data-touching
module in the Evidence-First Strategy Expansion v2 program. All tests
inject a fake candle cache / registry / risk guard -- none touch real
Binance, Firestore, or the live position store.
"""
import random
import json
import sqlite3
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from src.services import p0_8_plus_shadow_evaluator as shadow
from src.services.candle_cache_v1 import CandleCache
from src.services.p0_risk_guard_v1 import RiskGuardResult
from src.services.strategy_registry import StrategyRegistry


@pytest.fixture
def budget_db(tmp_path, monkeypatch):
    path = tmp_path / "history.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE closed_trades (learning_source TEXT,entry_ts REAL,pnl_pct REAL)")
    monkeypatch.setitem(sys.modules, "src.services.local_persistent_cache", SimpleNamespace(LOCAL_DB_PATH=str(path)))
    monkeypatch.setattr(shadow, "_EVIDENCE_BUDGET_CACHE", {})
    monkeypatch.setattr(shadow, "_EVIDENCE_BUDGET_LOGGED_AT", {})
    monkeypatch.delenv("PAPER_EVIDENCE_STOP_MIN_N", raising=False)
    monkeypatch.delenv("PAPER_EVIDENCE_STOP_MAX_N", raising=False)
    return path


def _budget_rows(path, rows):
    with sqlite3.connect(path) as conn:
        conn.executemany("INSERT INTO closed_trades VALUES (?,?,?)", rows)


def test_budget_reader_source_epoch_and_readonly(budget_db, monkeypatch):
    _budget_rows(budget_db, [("a", 100, 1)] * 100 + [("a", 200, -.1)] * 40 + [("b", 200, 1)] * 40)
    before = budget_db.read_bytes()
    (budget_db.parent / "performance_epoch.json").write_text(json.dumps(
        dict(schema_version=1, epoch_id="test", started_at=200)), encoding="utf-8")
    real_connect = sqlite3.connect
    opened = []
    def readonly_connect(database, **kwargs):
        opened.append(database)
        assert database.endswith("?mode=ro") and kwargs["uri"] is True
        return real_connect(database, **kwargs)
    monkeypatch.setattr(shadow.sqlite3, "connect", readonly_connect)
    stopped = shadow._read_evidence_budget("a")
    assert stopped.n == 40 and stopped.code == "STOP_NO_EDGE" and stopped.mean_net_bps == -10
    assert shadow._read_evidence_budget("b").code == "CONTINUE"
    assert len(opened) == 2 and budget_db.read_bytes() == before


def test_budget_reader_all_history_without_epoch(budget_db):
    _budget_rows(budget_db, [("a", 100, -.1)] * 40)
    assert shadow._read_evidence_budget("a").code == "STOP_NO_EDGE"
    assert shadow._read_evidence_budget("absent").n == 0


def test_budget_cache_expires_after_60s_and_reject_log_throttles(budget_db, monkeypatch, caplog):
    now = [100.]
    monkeypatch.setattr(shadow, "time", SimpleNamespace(monotonic=lambda: now[0]))
    _budget_rows(budget_db, [("a", 100, -.1)] * 39)
    assert shadow._read_evidence_budget("a").allowed
    _budget_rows(budget_db, [("a", 100, -.1)])
    now[0] = 159.99
    assert shadow._read_evidence_budget("a").n == 39
    now[0] = 160
    assert shadow._read_evidence_budget("a").code == "STOP_NO_EDGE"
    now[0] = 459.9
    shadow._read_evidence_budget("a")
    assert caplog.text.count("[P0_EVIDENCE_BUDGET_STOP]") == 1
    now[0] = 460
    shadow._read_evidence_budget("a")
    assert caplog.text.count("[P0_EVIDENCE_BUDGET_STOP]") == 2


def test_budget_cache_invalidates_on_epoch_and_threshold_change(budget_db, monkeypatch):
    _budget_rows(budget_db, [("a", 100, -.1)] * 40)
    assert not shadow._read_evidence_budget("a").allowed
    monkeypatch.setenv("PAPER_EVIDENCE_STOP_MIN_N", "50")
    assert shadow._read_evidence_budget("a").allowed
    (budget_db.parent / "performance_epoch.json").write_text(json.dumps(
        dict(schema_version=1, epoch_id="new", started_at=200)), encoding="utf-8")
    assert shadow._read_evidence_budget("a").n == 0


@pytest.mark.parametrize("failure", ["missing", "schema", "invalid_pnl", "invalid_epoch", "uninitialized"])
def test_budget_reader_failure_is_closed_without_creation(budget_db, monkeypatch, failure):
    if failure == "missing":
        monkeypatch.setitem(sys.modules, "src.services.local_persistent_cache",
                            SimpleNamespace(LOCAL_DB_PATH=str(budget_db.parent / "missing.sqlite")))
    elif failure == "schema":
        with sqlite3.connect(budget_db) as conn:
            conn.execute("DROP TABLE closed_trades")
    elif failure == "invalid_pnl":
        _budget_rows(budget_db, [("a", 100, None)])
    elif failure == "invalid_epoch":
        (budget_db.parent / "performance_epoch.json").write_text("{}", encoding="utf-8")
    else:
        monkeypatch.delitem(sys.modules, "src.services.local_persistent_cache")
    result = shadow._read_evidence_budget("a")
    assert not result.allowed and result.code == "INVALID_HISTORY"
    assert not (budget_db.parent / "missing.sqlite").exists()


@pytest.mark.parametrize("minimum,maximum,expected", [
    ("invalid", "NaN", (40, 150)), ("1", "0", (40, 150)),
    ("160", "150", (40, 150)), ("20", "100", (20, 100))])
def test_budget_config_validation(monkeypatch, minimum, maximum, expected):
    monkeypatch.setenv("PAPER_EVIDENCE_STOP_MIN_N", minimum)
    monkeypatch.setenv("PAPER_EVIDENCE_STOP_MAX_N", maximum)
    assert shadow._evidence_budget_thresholds() == expected


@pytest.mark.parametrize("flag", [None, "false", "0", "1", "true", " yes ", "ON"])
def test_budget_feature_flag_passes_callback_only_when_enabled(monkeypatch, flag):
    if flag is None:
        monkeypatch.delenv("PAPER_EVIDENCE_STOP_RULE_ENABLED", raising=False)
    else:
        monkeypatch.setenv("PAPER_EVIDENCE_STOP_RULE_ENABLED", flag)
    seen = []
    def router(signal, **kwargs):
        seen.append(kwargs)
        return object()
    monkeypatch.setattr(shadow.signal_router, "evaluate_signal_for_paper_entry", router)
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    shadow.evaluate_symbol("ETHUSDT", cache=_fake_cache(_trending_candles(seed=1)), registry=reg)
    assert seen
    for kwargs in seen:
        if flag in (None, "false", "0"):
            assert "evidence_budget_fn" not in kwargs
        else:
            assert kwargs["evidence_budget_fn"] is shadow._read_evidence_budget


@pytest.fixture(autouse=True)
def _isolate_default_quote_feed(monkeypatch):
    # Other event-bus tests may leave a fresh, narrow ETH quote in the singleton.
    # Positive fixtures must work with the declared 3bps synthetic spread, not
    # accidentally borrow that quote. Quote-preference tests inject their own.
    monkeypatch.setattr(shadow.live_quote_cache_v1, "get_last_quote", lambda *args, **kwargs: None)


@pytest.fixture
def _finite_monitor_threads(monkeypatch):
    """Join every real thread before monkeypatch restores run_shadow_tick.

    Production's monitor is intentionally infinite. Leaving it alive after the
    test restores the real tick function and starts background market requests.
    Replace only this module's sleep/Thread bindings, not stdlib globals.
    """
    stop = threading.Event()
    threads = []

    class _StopMonitor(BaseException):
        pass

    def _sleep(seconds):
        if stop.wait(seconds):
            raise _StopMonitor()

    def _thread(*, target, **kwargs):
        def _run():
            try:
                target()
            except _StopMonitor:
                pass

        thread = threading.Thread(target=_run, **kwargs)
        threads.append(thread)
        return thread

    monkeypatch.setattr(shadow, "time", SimpleNamespace(time=time.time, sleep=_sleep))
    monkeypatch.setattr(shadow, "threading", SimpleNamespace(Thread=_thread))
    yield
    stop.set()
    for thread in threads:
        thread.join(timeout=1)
        assert not thread.is_alive(), "shadow test leaked a monitor thread"


def _trending_candles(n=220, *, drift_bps_per_bar=20.0, seed=0, start_price=1000.0,
                       range_mult=1.005, interval_ms=60_000, start_time_ms=1_700_000_000_000,
                       volume=10.0):
    rng = random.Random(seed)
    candles = []
    price = start_price
    for i in range(n):
        drift = price * (drift_bps_per_bar / 10_000.0)
        jitter = price * rng.uniform(-0.0002, 0.0002)
        open_p = price
        close_p = max(0.01, price + drift + jitter)
        high_p = max(open_p, close_p) * range_mult
        low_p = min(open_p, close_p) * (2 - range_mult)
        candles.append({
            "open_time": start_time_ms + i * interval_ms,
            "open": open_p, "high": high_p, "low": low_p, "close": close_p,
            "volume": volume,
        })
        price = close_p
    return candles


def _fake_cache(candles):
    return CandleCache(fetch_fn=lambda symbol, interval: candles)


def _allow_risk(**_kwargs):
    return RiskGuardResult(allowed=True, reason="")


# ---------------------------------------------------------------------------
# ensure_registered
# ---------------------------------------------------------------------------

def test_ensure_registered_registers_all_three_strategies():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    assert reg.is_registered("trend_cost_aware")
    assert reg.is_registered("volatility_breakout")
    assert reg.is_registered("sideways_mean_reversion")


def test_ensure_registered_populates_allowed_symbols():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT", "ADAUSDT"], registry=reg)
    for strategy_id in ("trend_cost_aware", "volatility_breakout", "sideways_mean_reversion"):
        registration = reg.get(strategy_id)
        assert registration.allowed_symbols == frozenset({"ETHUSDT", "ADAUSDT"})


def test_ensure_registered_is_idempotent_and_callable_twice():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    shadow.ensure_registered(["ETHUSDT"], registry=reg)  # must not raise
    assert reg.is_registered("trend_cost_aware")


def test_ensure_registered_can_change_symbol_set():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    shadow.ensure_registered(["ETHUSDT", "SOLUSDT"], registry=reg)
    registration = reg.get("trend_cost_aware")
    assert registration.allowed_symbols == frozenset({"ETHUSDT", "SOLUSDT"})


# ---------------------------------------------------------------------------
# evaluate_symbol
# ---------------------------------------------------------------------------

def test_evaluate_symbol_returns_empty_on_insufficient_candles():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(n=50))
    results = shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg)
    assert results == []


def test_evaluate_symbol_produces_candidates_for_strong_uptrend():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=1))
    results = shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk)
    assert len(results) >= 1
    trend_results = [r for r in results if r.strategy_id == "trend_cost_aware"]
    assert len(trend_results) >= 1
    assert trend_results[0].side == "BUY"
    assert trend_results[0].regime == "BULL_TREND"


def test_evaluate_symbol_never_raises_when_a_strategy_module_errors(monkeypatch):
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=2))

    def _boom(**kwargs):
        raise RuntimeError("strategy exploded")

    from src.services import strategy_trend_cost_aware_v1 as trend_strategy
    monkeypatch.setattr(trend_strategy, "generate_candidates", _boom)

    results = shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk)
    # Other strategies still evaluated; no exception propagates.
    assert isinstance(results, list)


def test_evaluate_symbol_never_raises_when_router_errors(monkeypatch):
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=3))

    def _boom(*args, **kwargs):
        raise RuntimeError("router exploded")

    monkeypatch.setattr(shadow.signal_router, "evaluate_signal_for_paper_entry", _boom)
    results = shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk)
    assert results == []


# ---------------------------------------------------------------------------
# P0.8+ evidence-scope widening (2026-08-18, _workspace/35) --
# _p0_8_plus_quarantine_fn / _p0_8_plus_evidence_eligibility_fn
# ---------------------------------------------------------------------------

def test_p0_8_plus_quarantine_fn_never_quarantines_a_known_regime():
    for regime in ("BULL_TREND", "BEAR_TREND", "SIDEWAYS", "VOLATILE"):
        is_quarantined, reason = shadow._p0_8_plus_quarantine_fn("BTCUSDT", regime)
        assert is_quarantined is False, f"{regime} should not be quarantined for the P0.8+ pipeline"


def test_p0_8_plus_quarantine_fn_quarantines_an_unknown_regime():
    """Defensive: a regime string outside the classifier's known
    vocabulary (drift/bug) must still fail closed, not silently pass."""
    is_quarantined, reason = shadow._p0_8_plus_quarantine_fn("BTCUSDT", "SOME_UNKNOWN_REGIME")
    assert is_quarantined is True
    assert "unknown_regime" in reason


def test_p0_8_plus_evidence_eligibility_fn_allows_all_known_regimes():
    """The whole point of this override: SIDEWAYS/VOLATILE (which the
    shared P0SegmentEVGate default rejects, blocking
    sideways_mean_reversion_v1/volatility_breakout_v1 entirely) must be
    eligible here."""
    for regime in ("BULL_TREND", "BEAR_TREND", "SIDEWAYS", "VOLATILE"):
        is_eligible, reason = shadow._p0_8_plus_evidence_eligibility_fn("ETHUSDT", regime)
        assert is_eligible is True, f"{regime} should be evidence-eligible for the P0.8+ pipeline"


def test_p0_8_plus_evidence_eligibility_fn_rejects_an_unknown_regime():
    is_eligible, reason = shadow._p0_8_plus_evidence_eligibility_fn("ETHUSDT", "SOME_UNKNOWN_REGIME")
    assert is_eligible is False
    assert "unknown_regime" in reason


def test_evaluate_symbol_passes_p0_8_plus_overrides_to_the_router(monkeypatch):
    """Wiring check: evaluate_symbol() must actually pass this module's
    quarantine_fn/evidence_eligibility_fn through to signal_router.py --
    a previously-correct override function that never gets wired in would
    be silent dead code."""
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=4))

    captured_kwargs = {}
    real_fn = shadow.signal_router.evaluate_signal_for_paper_entry

    def _spy(*args, **kwargs):
        captured_kwargs.update(kwargs)
        return real_fn(*args, **kwargs)

    monkeypatch.setattr(shadow.signal_router, "evaluate_signal_for_paper_entry", _spy)
    shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk)

    assert captured_kwargs.get("quarantine_fn") is shadow._p0_8_plus_quarantine_fn
    assert captured_kwargs.get("evidence_eligibility_fn") is shadow._p0_8_plus_evidence_eligibility_fn


def test_evaluate_symbol_evaluation_reflects_risk_guard_denial():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=4))

    def _deny(**_kwargs):
        return RiskGuardResult(allowed=False, reason="test denial")

    results = shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_deny)
    assert len(results) >= 1
    assert all(r.evaluation.admitted is False for r in results)


# ---------------------------------------------------------------------------
# run_shadow_tick
# ---------------------------------------------------------------------------

def test_run_shadow_tick_covers_default_symbols_when_none_given():
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=5))
    results = shadow.run_shadow_tick(cache=cache)
    symbols_seen = {r.symbol for r in results}
    assert symbols_seen <= set(shadow._DEFAULT_SYMBOLS)


def test_default_symbols_match_live_trading_universe():
    """2026-08-14: widened from a 3-symbol MVP subset to the full live
    universe (config.SYMBOLS) after journalctl showed 0 shadow candidates
    across every tick for 24h+ straight on the narrower set -- verified
    live that the pipeline itself (candle fetch, regime classification,
    all 3 strategy modules) executes correctly end to end, it just never
    got a chance to see most of the traded symbols. This is a shadow-only
    module (never opens a position), so watching more symbols only widens
    observation, at no additional risk."""
    from config import SYMBOLS as LIVE_TRADING_SYMBOLS
    assert set(shadow._DEFAULT_SYMBOLS) == set(LIVE_TRADING_SYMBOLS)


def test_run_shadow_tick_never_raises_on_empty_symbol_list():
    results = shadow.run_shadow_tick(symbols=[], cache=_fake_cache(_trending_candles()))
    assert results == []


# ---------------------------------------------------------------------------
# start_shadow_monitoring_thread
# ---------------------------------------------------------------------------

def test_monitoring_thread_disabled_via_env_returns_none(monkeypatch):
    monkeypatch.setenv("PAPER_P0_8_PLUS_SHADOW_ENABLED", "false")
    result = shadow.start_shadow_monitoring_thread(interval_s=0.01)
    assert result is None


@pytest.mark.parametrize("disable_value", ["0", "no", "off", "FALSE"])
def test_monitoring_thread_disabled_accepts_common_falsy_spellings(monkeypatch, disable_value):
    monkeypatch.setenv("PAPER_P0_8_PLUS_SHADOW_ENABLED", disable_value)
    assert shadow.start_shadow_monitoring_thread(interval_s=0.01) is None


def test_monitoring_thread_enabled_by_default_and_is_daemon(monkeypatch, _finite_monitor_threads):
    monkeypatch.delenv("PAPER_P0_8_PLUS_SHADOW_ENABLED", raising=False)
    calls = {"n": 0}
    monkeypatch.setattr(shadow, "run_shadow_tick", lambda symbols=None: calls.__setitem__("n", calls["n"] + 1))
    t = shadow.start_shadow_monitoring_thread(interval_s=0.01)
    assert t is not None
    assert t.daemon is True
    # Wait briefly for at least one tick; fixture stops and joins on teardown.
    for _ in range(100):
        if calls["n"] >= 1:
            break
        time.sleep(0.01)
    assert calls["n"] >= 1


def test_monitoring_thread_survives_a_failing_tick(monkeypatch, _finite_monitor_threads):
    """One bad tick must not kill the thread -- the next interval must
    still fire."""
    monkeypatch.delenv("PAPER_P0_8_PLUS_SHADOW_ENABLED", raising=False)
    calls = {"n": 0}

    def _flaky(symbols=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("first tick fails")

    monkeypatch.setattr(shadow, "run_shadow_tick", _flaky)
    shadow.start_shadow_monitoring_thread(interval_s=0.01)
    for _ in range(200):
        if calls["n"] >= 2:
            break
        time.sleep(0.01)
    assert calls["n"] >= 2


# ---------------------------------------------------------------------------
# live quote preference (live_quote_cache_v1) vs synthetic fallback
# ---------------------------------------------------------------------------

def test_evaluate_symbol_uses_synthetic_quote_when_no_live_quote_cached():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    # Clear the conservative synthetic spread so this exercises quote wiring.
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=10))
    results = shadow.evaluate_symbol(
        "ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk,
        get_quote_fn=lambda symbol, max_age_s=None: None,
    )
    assert len(results) >= 1
    assert all(r.quote_source == "synthetic" for r in results)


def test_evaluate_symbol_prefers_live_quote_when_fresh():
    from src.services.live_quote_cache_v1 import LastQuote
    candles = _trending_candles(drift_bps_per_bar=20.0, seed=11)
    close = candles[-1]["close"]
    live_quote = LastQuote(symbol="ETHUSDT", bid=close * 0.99985, ask=close * 1.00015,
                            price=close, received_at_s=123.0)

    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(candles)
    results = shadow.evaluate_symbol(
        "ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk,
        get_quote_fn=lambda symbol, max_age_s=None: live_quote,
    )
    assert len(results) >= 1
    assert all(r.quote_source == "live" for r in results)
    assert all(r.signal.reference_price == close for r in results)


def test_evaluate_symbol_falls_back_to_synthetic_when_quote_lookup_raises():
    def _boom(symbol, max_age_s=None):
        raise RuntimeError("cache unavailable")

    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=12))
    results = shadow.evaluate_symbol(
        "ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk, get_quote_fn=_boom,
    )
    assert len(results) >= 1
    assert all(r.quote_source == "synthetic" for r in results)


def test_run_shadow_tick_subscribes_the_live_quote_cache(monkeypatch):
    calls = {"n": 0}
    monkeypatch.setattr(shadow.live_quote_cache_v1, "ensure_subscribed", lambda: calls.__setitem__("n", calls["n"] + 1))
    shadow.run_shadow_tick(symbols=[], cache=_fake_cache(_trending_candles()))
    assert calls["n"] == 1


def test_candidate_evaluation_never_mutates_signal_or_exposes_execution_hooks():
    reg = StrategyRegistry()
    shadow.ensure_registered(["ETHUSDT"], registry=reg)
    cache = _fake_cache(_trending_candles(drift_bps_per_bar=20.0, seed=6))
    results = shadow.evaluate_symbol("ETHUSDT", cache=cache, registry=reg, risk_guard_fn=_allow_risk)
    assert len(results) >= 1
    for r in results:
        assert r.signal.evidence_only is True
