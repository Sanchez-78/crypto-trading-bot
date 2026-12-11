from __future__ import annotations

import ast
from dataclasses import replace
import json
from pathlib import Path
import queue
from types import SimpleNamespace

import pytest

from src.services.stonkfly.backend import decode, neural_measurements, preflight
from src.services.stonkfly.checkpoint import CheckpointStore, strict_child
from src.services.stonkfly.config import StonkflyConfig, assert_paper_environment
from src.services.stonkfly.frame import render_frame
from src.services.stonkfly.runtime import StonkflyRuntime
from src.services.stonkfly.signals import build_signal, registration
from src.services.strategy_registry import StrategyRegistry
from src.services.signal_router import evaluate_signal_for_paper_entry
from src.services.shadow_excursion_recorder import ShadowExcursionRecorder


def candles(n=101):
    return [{"open_time": 1_700_000_000_000 + i * 60000, "close": 100 + i} for i in range(n)]


def make_signal(variant="frozen", label="SELL", age=1, price=201.0):
    config = StonkflyConfig(variant=variant)
    data = candles()
    observed = data[-1]["open_time"] + 60000
    frame = replace(render_frame(data, observed), reference_price=201.0)
    raw = {"left_hz": 5.0 if label == "SELL" else 0.0,
           "right_hz": 5.0 if label == "BUY" else 0.0,
           "difference_hz": {"SELL": -5.0, "BUY": 5.0, "HOLD": 0.0}[label], "gate_spikes": 1}
    prov = {key: "a" * 64 for key in ("source_hash", "model_hash", "dataset_hash", "checkpoint_hash")}
    prov.update(config_signature=config.signature, connectome_version="MaleCNS v1.0")
    return build_signal(config, frame, raw, regime="BULL_TREND", decision_ms=observed + age * 1000,
                        current_price=price, current_market_ms=observed + age * 1000,
                        compute_seconds=float(age), provenance=prov)


def evaluate(signal, registry=None):
    return evaluate_signal_for_paper_entry(
        signal, best_bid=200, best_ask=201, requested_notional=25, visible_top_notional=1000,
        realized_volatility_bps=5, realized_volatility_bps_per_second=0.1, decision_latency_ms=1,
        registry=registry, quarantine_fn=lambda *a: (False, "allow"),
        evidence_eligibility_fn=lambda *a: (True, "allow"), risk_guard_fn=lambda *a, **k: pytest.fail("risk bypass"))


def test_safe_default_has_no_worker(monkeypatch):
    monkeypatch.setattr("src.services.stonkfly.runtime.preflight", lambda *a: pytest.fail("disabled probe"))
    runtime = StonkflyRuntime(StonkflyConfig.from_env({}))
    runtime.start()
    assert runtime._process is None and runtime._thread is None
    assert runtime.metrics()["stonkfly_enabled"] is False


@pytest.mark.parametrize("env", [
    {"TRADING_MODE": "real"}, {"TRADING_MODE": "typo"}, {},
    {"TRADING_MODE": "paper_train", "ENABLE_REAL_ORDERS": "true"},
    {"TRADING_MODE": "paper_train", "REAL_ORDERS_ALLOWED": "1"},
    {"TRADING_MODE": "paper_train", "LIVE_TRADING_CONFIRMED": "yes"},
    {"TRADING_MODE": "paper_train", "PAPER_ONLY_MODE": "false"},
])
def test_paper_only_invariant(env):
    with pytest.raises(ValueError):
        assert_paper_environment(env)


@pytest.mark.parametrize("overrides", [
    {"symbols": ("ETHUSDT",)}, {"symbols": ("BTCUSDT", "ETHUSDT")},
    {"mode": "execute"}, {"direction_mode": "futures"}, {"variant": "random"},
    {"reward_mode": "attributable_trade_outcome"}, {"frame_profile": "stonkfly_mirror_v1"},
    {"interval_seconds": float("nan")}, {"neural_bin_ms": 50},
])
def test_invalid_configuration_disables_integration(overrides):
    with pytest.raises(ValueError):
        StonkflyConfig(**overrides)


def test_real_environment_cannot_start_enabled_source(monkeypatch):
    monkeypatch.setenv("TRADING_MODE", "real")
    with pytest.raises(ValueError):
        StonkflyRuntime(StonkflyConfig(enabled=True)).start()


@pytest.mark.parametrize("label", ["BUY", "SELL", "HOLD"])
@pytest.mark.parametrize("variant", ["frozen", "plastic"])
def test_shadow_signal_cannot_bypass_p0_even_with_permissive_config(label, variant):
    signal = make_signal(variant=variant, label=label)
    registry = StrategyRegistry()
    registry.register(replace(registration(StonkflyConfig(variant=variant)),
                              evidence_only=False, shadow_only=False, allowed_sides=frozenset({"BUY", "SELL"})))
    if label != "HOLD":
        signal = replace(signal, shadow_only=False, evidence_only=False)
    decision = evaluate(signal, registry)
    assert not decision.admitted and not decision.p0_strict_ev and not decision.p0_readiness_eligible
    assert decision.decision_code == "REJECT_SHADOW_ONLY"
    assert signal.side == label  # SELL remains a spot prediction label, never SHORT.


def test_p0_source_guard_even_with_sufficient_positive_evidence():
    from src.services.p0_segment_ev_gate import P0SegmentEVGate, SegmentStats
    key = P0SegmentEVGate.build_segment_key("ETHUSDT", "BUY", "BULL_TREND", "stonkfly_plastic_v1", "x")
    stats = SegmentStats(key, 100, 100, 0, 100, 0, 100, 1, 999, 0, 0)
    assert not P0SegmentEVGate.evaluate_segment_for_strict_ev(stats).strict_ev_allowed
    assert P0SegmentEVGate.decide_segment_gate("ETHUSDT", "BUY", "BULL_TREND", key.source, "x", []).reason == "research_shadow_only"


@pytest.mark.parametrize("field", ["future_candle", "future_trade", "future_bid", "future_ask",
                                  "future_pnl", "future_regime", "future_exit_outcome"])
def test_deterministic_frame_has_no_future_leakage(field):
    history = candles()
    when = history[-1]["open_time"]  # last row is still in progress and must be excluded
    original = render_frame(history, when)
    changed = [dict(c, **{field: "secret_future_label"}) for c in history]
    changed[-1]["close"] = 999999
    changed.append({"open_time": when + 10000, "close": 999999})
    result = render_frame(changed, when)
    assert result.rgb == original.rgb and result.input_sha256 == original.input_sha256
    assert len(result.rgb) == 320 * 180 * 3 and result.history_end <= when and result.points <= 100


def test_in_progress_and_conflicting_candles_rejected():
    with pytest.raises(ValueError):
        render_frame(candles(1), candles(1)[0]["open_time"])
    data = candles(3)
    data.append({**data[0], "close": 999})
    with pytest.raises(ValueError):
        render_frame(data, data[2]["open_time"] + 60000)


def test_mirror_is_explicit_offline_only():
    data = candles(4)
    when = data[-1]["open_time"] + 60000
    with pytest.raises(ValueError):
        render_frame(data, when, frame_profile="stonkfly_mirror_v1")
    assert render_frame(data, when, frame_profile="stonkfly_mirror_v1", offline=True).input_sha256 != render_frame(data, when).input_sha256


@pytest.mark.parametrize("age,price", [(20, 201), (1, 205), (1, None)])
def test_stale_inference_is_recordable_but_never_eligible(age, price):
    signal = make_signal(age=age, price=price)
    assert signal.feature_snapshot["stale"]
    assert not evaluate(signal).admitted


def test_old_candle_history_is_stale_even_with_fresh_quote():
    config = StonkflyConfig()
    data = candles(3)
    when = data[-1]["open_time"] + 60000 + 3600000
    frame = render_frame(data, when)
    signal = make_signal()
    result = build_signal(config, frame, dict(signal.feature_snapshot), regime="SIDEWAYS", decision_ms=when,
                          current_price=frame.reference_price, current_market_ms=when, compute_seconds=0,
                          provenance=dict(signal.feature_snapshot))
    assert result.feature_snapshot["stale"]
    assert result.feature_snapshot["history_age_seconds"] > 90


def test_missing_neural_values_and_nonfinite_reject():
    for raw in ({}, {"left_hz": float("nan")},
                {"left_hz": 0, "right_hz": 5, "difference_hz": -5, "gate_spikes": 1}):
        with pytest.raises(ValueError):
            neural_measurements(raw)


def test_neural_whitelist_removes_arrays_and_labels():
    result = neural_measurements({"left_hz": 0, "right_hz": 5, "difference_hz": 5, "gate_spikes": 1,
                                  "raw_spikes": [0] * 100, "weights": [1], "cell_ids": [42],
                                  "memory": {"changed_edges": 0, "mean_efficacy": 1, "matrix": [42]}})
    assert set(result) == {"left_hz", "right_hz", "difference_hz", "gate_spikes", "changed_edges", "mean_efficacy"}
    assert decode(result) == "BUY"


def test_queue_overflow_replaces_old_observation_and_is_bounded(monkeypatch):
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._metrics["stonkfly_enabled"] = True
    data = candles(3)
    for i in range(5):
        runtime._last_offer = -100
        quote = SimpleNamespace(received_at_s=100 + i, price=200)
        assert runtime.offer(symbol="BTCUSDT", candles=data, regime="SIDEWAYS", observation_ms=(100 + i) * 1000, quote=quote)
    assert runtime._pending.qsize() == 1
    assert runtime._pending.get()[2] == 104000
    assert runtime.metrics()["stonkfly_queue_dropped_total"] == 4
    assert not runtime.offer(symbol="ETHUSDT", candles=data, regime="SIDEWAYS", observation_ms=104000, quote=quote)


def test_worker_crash_returns_no_previous_signal():
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._responses = queue.Queue()
    runtime._process = SimpleNamespace(is_alive=lambda: False)
    with pytest.raises(RuntimeError, match="worker_crashed"):
        runtime._receive(1)
    assert runtime.metrics()["stonkfly_signals_total"] == 0


def test_worker_initialization_error_opens_circuit_without_reusing_signal(monkeypatch):
    def fail_context(*args):
        raise OSError("fixture worker startup failure")
    monkeypatch.setattr("src.services.stonkfly.runtime.multiprocessing.get_context", fail_context)
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._metrics["stonkfly_enabled"] = True
    runtime._run()
    assert runtime.metrics()["stonkfly_worker_errors_total"] == 1
    assert runtime.metrics()["stonkfly_enabled"] is False
    assert runtime.metrics()["stonkfly_signals_total"] == 0
    assert runtime._stop.is_set()


def test_partial_startup_stops_original_runtime(monkeypatch):
    from src.services.stonkfly import runtime as module
    monkeypatch.setattr(module, "_runtime", None)
    stopped = []
    def fail_start(self):
        raise RuntimeError("partial startup")
    monkeypatch.setattr(module.StonkflyRuntime, "start", fail_start)
    monkeypatch.setattr(module.StonkflyRuntime, "stop", lambda self: stopped.append(self))
    result = module.initialize()
    assert len(stopped) == 1 and result is not stopped[0]
    assert result.metrics()["stonkfly_enabled"] is False


def test_worker_evidence_shutdown_flushes_partial_path_and_closes_db(tmp_path):
    runtime = StonkflyRuntime(StonkflyConfig())
    recorder = ShadowExcursionRecorder(db_path=str(tmp_path / "s.sqlite"), horizon_s=600)
    runtime._recorder = recorder
    recorder.record_signal("unfinished", "BTCUSDT", "OBSERVE", "SIDEWAYS", 1000, 100)
    runtime._stop.set()
    runtime._record_ticks()
    assert recorder.active_count == 0 and recorder._conn is None
    import sqlite3
    with sqlite3.connect(recorder.db_path) as con:
        assert con.execute("SELECT data_quality FROM shadow_excursion_observations").fetchone()[0] != "ok"


def test_shutdown_cannot_register_path_after_final_flush(tmp_path):
    import threading
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._recorder = ShadowExcursionRecorder(db_path=str(tmp_path / "s.sqlite"), horizon_s=600)
    committed = threading.Event()
    resume = threading.Event()
    def sink(signal, evaluation):
        result = runtime._recorder.record_prediction(signal, evaluation)
        committed.set()
        assert resume.wait(3)
        return result
    runtime._sink = sink
    runtime._evidence_thread = threading.Thread(target=runtime._record_ticks, daemon=True)
    runtime._evidence_thread.start()
    accept = threading.Thread(target=runtime.accept, args=(make_signal(),))
    accept.start()
    assert committed.wait(2)
    runtime.stop()
    resume.set()
    accept.join(2)
    runtime._evidence_thread.join(2)
    assert not accept.is_alive() and not runtime._evidence_thread.is_alive()
    assert runtime._recorder.active_count == 0
    assert runtime._recorder._conn is None
    assert not runtime.accept(make_signal())


def test_bytecode_cannot_bypass_source_pin_validation(tmp_path):
    from src.services.stonkfly.backend import verify_manifest
    package = tmp_path / "stonkfly"
    package.mkdir()
    (package / "controller.pyc").write_bytes(b"untrusted executable bytecode")
    with pytest.raises(ValueError, match="cached_bytecode"):
        verify_manifest(StonkflyConfig(data_dir=str(tmp_path / "data")), package)


@pytest.mark.skipif(__import__("os").name != "posix", reason="POSIX process group contract")
def test_worker_shutdown_kills_owned_compiler_group(monkeypatch):
    import signal
    calls = []
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._process = SimpleNamespace(pid=54321, is_alive=lambda: False, join=lambda **k: None)
    monkeypatch.setattr("os.killpg", lambda pgid, sig: calls.append((pgid, sig)))
    runtime._terminate_worker()
    assert calls == [(54321, signal.SIGTERM), (54321, signal.SIGKILL)]
    runtime._terminate_worker()
    assert calls == [(54321, signal.SIGTERM), (54321, signal.SIGKILL)]
    assert runtime._process is None


def test_checkpoint_atomic_recovery_and_mismatch(tmp_path):
    store = CheckpointStore(tmp_path, {"strategy": "stonkfly_plastic_v1", "config": "a"})
    assert store.load() is None
    saved = store.save(lambda p: p.write_bytes(b"fixture-state-1"))
    assert store.load()["sha256"] == saved["sha256"]
    def crash(path):
        path.write_bytes(b"partial")
        raise RuntimeError("crash")
    with pytest.raises(RuntimeError):
        store.save(crash)
    assert store.load()["sha256"] == saved["sha256"]
    for identity in ({"strategy": "stonkfly_frozen_v1", "config": "a"}, {"strategy": "stonkfly_plastic_v1", "config": "b"}):
        with pytest.raises(ValueError, match="mismatch"):
            CheckpointStore(tmp_path, identity).load()
    store.load()["path"].write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="corrupt"):
        store.load()


def test_checkpoint_paths_reject_traversal(tmp_path):
    with pytest.raises(ValueError):
        strict_child(tmp_path, "../outside.npz")


def test_predictions_durable_dedup_and_variant_separation(tmp_path):
    path = str(tmp_path / "shadow.sqlite")
    recorder = ShadowExcursionRecorder(db_path=path)
    frozen, plastic = make_signal(), make_signal("plastic")
    runtime = StonkflyRuntime(StonkflyConfig(), sink=recorder.record_prediction)
    assert runtime.accept(frozen)
    assert not runtime.accept(frozen)
    assert recorder.record_prediction(plastic, evaluate(plastic))
    restarted = ShadowExcursionRecorder(db_path=path)
    assert not restarted.record_prediction(frozen, evaluate(frozen))
    assert frozen.signal_id != plastic.signal_id
    with recorder._db() as con:
        rows = con.execute("SELECT strategy_id,readiness_eligible FROM shadow_strategy_predictions").fetchall()
    assert set(rows) == {("stonkfly_frozen_v1", 0), ("stonkfly_plastic_v1", 0)}
    from scripts.stonkfly_research import report
    summary = report(Path(path))
    assert summary["status"] == "OBSERVATIONS_ONLY"
    assert summary["economic_verdict"] == "NOT_EVALUATED"
    assert summary["closed_hypothetical_trades"] == 0
    assert set(summary["strategies"]) == {"stonkfly_frozen_v1", "stonkfly_plastic_v1"}


def test_prediction_rejects_raw_arrays(tmp_path):
    signal = make_signal()
    signal = replace(signal, feature_snapshot={**signal.feature_snapshot, "weights": [1, 2]})
    with pytest.raises(ValueError, match="raw_neural"):
        ShadowExcursionRecorder(db_path=str(tmp_path / "shadow.sqlite")).record_prediction(signal, evaluate(signal))


def test_stonkfly_has_no_direct_execution_or_cloud_writer():
    root = Path("src/services/stonkfly")
    forbidden = {"open_paper_position", "open_position", "place_order", "record_trade", "write_open", "write_close"}
    for path in root.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                assert name not in forbidden, (path, name)
            if isinstance(node, ast.ImportFrom):
                assert not any(x in (node.module or "") for x in ("executor", "firebase", "coinbase", "binance"))


def test_shadow_path_retained_when_persistence_fails(tmp_path, monkeypatch):
    recorder = ShadowExcursionRecorder(db_path=str(tmp_path / "s.sqlite"), horizon_s=1)
    recorder.record_signal("x", "BTCUSDT", "OBSERVE", "SIDEWAYS", 1000, 100)
    monkeypatch.setattr(recorder, "_persist", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        recorder.on_tick("BTCUSDT", 101, 3000)
    assert "x" in recorder._active


def test_dropped_market_ticks_exclude_path_from_research(tmp_path):
    recorder = ShadowExcursionRecorder(db_path=str(tmp_path / "s.sqlite"), horizon_s=1)
    recorder.record_signal("x", "BTCUSDT", "OBSERVE", "SIDEWAYS", 1000, 100)
    recorder.mark_data_loss()
    recorder.on_tick("BTCUSDT", 101, 1100)
    recorder.on_tick("BTCUSDT", 101, 2100)
    assert recorder._db().execute("SELECT data_quality FROM shadow_excursion_observations").fetchone()[0] == "dropped"


def test_shadow_path_never_records_before_entry_or_backwards_ticks(tmp_path):
    recorder = ShadowExcursionRecorder(db_path=str(tmp_path / "s.sqlite"), horizon_s=2)
    recorder.record_signal("x", "BTCUSDT", "OBSERVE", "SIDEWAYS", 10000, 100)
    for price, ts in [(200, 9000), (101, 11000), (90, 10500), (102, 11999), (102, 12001)]:
        recorder.on_tick("BTCUSDT", price, ts)
    db = recorder._db()
    assert all(row[0] >= 0 for row in db.execute("SELECT second_offset FROM shadow_path_1s"))
    assert all(row[0] >= 10000 for row in db.execute("SELECT first_cross_ms FROM shadow_first_crossing"))
    assert db.execute("SELECT MIN(low_bps) FROM shadow_path_1s").fetchone()[0] >= 0


def test_preflight_resource_block_no_neural_import(monkeypatch, tmp_path):
    monkeypatch.setattr("src.services.stonkfly.backend.memory_gib", lambda: (4.0, 3.0))
    config = StonkflyConfig(data_dir=str(tmp_path))
    reasons = preflight(config)
    assert "insufficient_memory_budget" in reasons
    assert "dataset_missing:graph.npz" in reasons


def test_cloud_summary_is_bounded_scalars_with_no_decision_labels():
    runtime = StonkflyRuntime(StonkflyConfig(), sink=lambda *a: True)
    runtime.accept(make_signal())
    metrics = runtime.metrics()
    assert len(json.dumps(metrics, allow_nan=False)) < 4096
    assert all(value is None or isinstance(value, (str, int, float, bool)) for value in metrics.values())
    assert not any("decision_id" in key or "weights" in key or "input_sha" in key for key in metrics)
