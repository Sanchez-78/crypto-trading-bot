"""Paired research follows the one router and cannot contaminate execution/evidence."""
from dataclasses import asdict, replace
import json
from types import SimpleNamespace

import pytest

from src.services.shadow_excursion_recorder import ShadowExcursionRecorder
from src.services.stonkfly.config import StonkflyConfig, UPSTREAM_COMMIT, canonical_hash
from src.services.stonkfly.frame import render_frame
from src.services.stonkfly.runtime import StonkflyRuntime
from src.services.stonkfly.signals import build_signal


def test_paired_opt_in_preserves_single_identity():
    config = StonkflyConfig.from_env({})
    legacy = asdict(config)
    legacy.pop("paired_enabled")
    assert not config.paired_enabled
    assert config.signature == canonical_hash({**legacy, "upstream_commit": UPSTREAM_COMMIT})
    paired = StonkflyConfig.from_env({"STONKFLY_PAIRED_ENABLED": "true"})
    assert not paired.enabled
    assert paired.strategy_id == "stonkfly_frozen_paired_v1"
    assert replace(paired, variant="plastic").strategy_id == "stonkfly_plastic_paired_v1"
    assert len({config.signature, paired.signature, replace(paired, variant="plastic").signature}) == 3


@pytest.mark.parametrize("overrides", [
    {"paired_enabled": 1}, {"paired_enabled": "false"},
    {"paired_enabled": True, "variant": "plastic", "reward_mode": "attributable_trade_outcome"},
    {"paired_enabled": True, "mode": "execute"},
    {"paired_enabled": True, "symbols": ("ETHUSDT",)},
    {"paired_enabled": True, "direction_mode": "futures"},
])
def test_paired_invalid_config_fails_closed(overrides):
    with pytest.raises(ValueError):
        StonkflyConfig(**overrides)


def test_paired_runtime_has_single_frozen_base_owner():
    with pytest.raises(ValueError, match="paired_base"):
        StonkflyRuntime(StonkflyConfig(paired_enabled=True, variant="plastic"))


@pytest.fixture
def pair(monkeypatch, tmp_path):
    config = StonkflyConfig(paired_enabled=True)
    observed_ms = 1_700_000_000_000
    frame = replace(render_frame([
        {"open_time": observed_ms - (4-i)*60000, "close": 100+i} for i in range(4)
    ], observed_ms), reference_price=103.0)
    monkeypatch.setattr("src.services.stonkfly.runtime.time.time", lambda: (observed_ms+1000)/1000)
    monkeypatch.setattr("src.services.live_quote_cache_v1.get_last_quote",
                        lambda *a, **kw: SimpleNamespace(price=103.0, received_at_s=(observed_ms+1000)/1000))
    rows = []
    for variant in ("frozen", "plastic"):
        cfg = replace(config, variant=variant)
        provenance = {k: "a"*64 for k in ("source_hash", "model_hash", "dataset_hash", "checkpoint_hash")}
        provenance.update(strategy_id=cfg.strategy_id, config_signature=cfg.signature,
                          connectome_version="MaleCNS v1.0", experiment_protocol="paired_intrinsic_v1",
                          pair_sequence=0)
        raw = dict(left_hz=0, right_hz=4, difference_hz=4, gate_spikes=1,
                   KC_spikes=0, changed_edges=0, mean_efficacy=1)
        rows.append((variant, raw, provenance, 0.4))
    response = ("paired_result", tuple(rows), 0.9,
                {"sha256": "b"*64, "created_at": observed_ms/1000, "pair_sequence": 1}, {})
    runtime = StonkflyRuntime(config)
    runtime._last_provenance = {**rows[0][2], "strategy_id": "stonkfly_paired_intrinsic_v1",
                               "config_signature": canonical_hash({v: replace(config, variant=v).signature
                                                                   for v in ("frozen", "plastic")})}
    recorder = ShadowExcursionRecorder(
        db_path=str(tmp_path/"shadow.sqlite"), horizon_s=1, source=config.strategy_id,
        research_sources=tuple(c.strategy_id for c in runtime._variant_configs))
    runtime._recorder = recorder
    runtime._sink = recorder.record_prediction
    yield runtime, frame, response
    recorder.close()


def test_pair_has_separate_neural_evidence_and_shared_router(pair):
    runtime, frame, response = pair
    runtime._accept_pair_result(frame, "SIDEWAYS", response)
    db = runtime._recorder._db()
    rows = db.execute("SELECT strategy_id,metadata_json,readiness_eligible "
                      "FROM shadow_strategy_predictions ORDER BY strategy_id").fetchall()
    assert len(rows) == 2
    assert {r[0] for r in rows} == {c.strategy_id for c in runtime._variant_configs}
    assert all(r[2] == 0 for r in rows)
    features = [json.loads(r[1]) for r in rows]
    assert all(f["execution_allowed"] is False and f["strict_ev"] is False for f in features)
    assert features[0]["input_sha256"] == features[1]["input_sha256"] == frame.input_sha256
    assert all(f["pair_sequence"] == 0 and f["reward_type"] == "disabled" for f in features)
    timestamp = frame.observation_timestamp+1000
    runtime._recorder.on_tick("BTCUSDT", 103, timestamp+100)
    runtime._recorder.on_tick("BTCUSDT", 104, timestamp+1001)
    paths = db.execute("SELECT source,side FROM shadow_excursion_observations").fetchall()
    assert set(paths) == {(c.strategy_id, "OBSERVE") for c in runtime._variant_configs}
    metrics = runtime.metrics()
    assert metrics["stonkfly_pairs_total"] == 1
    assert metrics["stonkfly_signals_total"] == 2
    assert metrics["stonkfly_frozen_signals_total"] == metrics["stonkfly_plastic_signals_total"] == 1
    assert metrics["stonkfly_plastic_changed_edges"] == 0
    assert not metrics["stonkfly_execution_allowed"]
    assert all(v is None or isinstance(v, (str, int, float, bool)) for v in metrics.values())
    assert len(json.dumps(metrics, allow_nan=False)) < 8192
    with pytest.raises(ValueError, match="invalid_paired_checkpoint_or_timing"):
        runtime._accept_pair_result(frame, "SIDEWAYS", response)
    assert runtime.metrics()["stonkfly_pairs_total"] == 1
    assert runtime._recorder.active_count == 0
    from scripts.stonkfly_research import report
    from pathlib import Path
    summary = report(Path(runtime._recorder.db_path))
    assert summary["paired_controls"]["complete_pairs"] == 1
    assert summary["paired_controls"]["identical_label_pairs"] == 1
    assert summary["economic_verdict"] == "NOT_EVALUATED"
    assert summary["closed_hypothetical_trades"] == 0
    db.execute("DELETE FROM shadow_strategy_predictions WHERE strategy_id=?", (rows[0][0],))
    db.commit()
    summary = report(Path(runtime._recorder.db_path))
    assert summary["paired_controls"]["complete_pairs"] == 0
    assert summary["paired_controls"]["incomplete_or_ambiguous_pairs"] == 1


@pytest.mark.parametrize("key,value", [
    ("pair_sequence", 1), ("checkpoint_hash", "c"*64), ("model_hash", "c"*64),
    ("config_signature", "c"*64), ("strategy_id", "stonkfly_frozen_paired_v1"),
    ("experiment_protocol", "wrong"), ("pair_sequence", True),
])
def test_bad_second_result_never_publishes_first(pair, key, value):
    runtime, frame, response = pair
    rows = list(response[1])
    variant, raw, prov, seconds = rows[1]
    rows[1] = (variant, raw, {**prov, key: value}, seconds)
    with pytest.raises(ValueError):
        runtime._accept_pair_result(frame, "SIDEWAYS", (response[0], tuple(rows), *response[2:]))
    assert runtime.metrics()["stonkfly_signals_total"] == 0
    assert runtime._recorder.active_count == 0


@pytest.mark.parametrize("mutate", [
    lambda r: (r[0], r[1][:1], *r[2:]),
    lambda r: (r[0], tuple(reversed(r[1])), *r[2:]),
    lambda r: (r[0], r[1], float("nan"), *r[3:]),
    lambda r: (r[0], r[1], r[2], None, r[4]),
    lambda r: ("error", "ValueError"),
])
def test_broken_pair_is_no_signal(pair, mutate):
    runtime, frame, response = pair
    with pytest.raises(ValueError):
        runtime._accept_pair_result(frame, "SIDEWAYS", mutate(response))
    assert runtime.metrics()["stonkfly_signals_total"] == 0


def test_replayed_neural_pair_cannot_be_relabelled_with_fresh_checkpoint(pair):
    runtime, frame, response = pair
    runtime._accept_pair_result(frame, "SIDEWAYS", response)
    forged_checkpoint = {**response[3], "sha256": "c"*64, "pair_sequence": 2}
    with pytest.raises(ValueError, match="paired_checkpoint_chain_mismatch"):
        runtime._accept_pair_result(frame, "SIDEWAYS", (*response[:3], forged_checkpoint, response[4]))
    assert runtime.metrics()["stonkfly_signals_total"] == 2


def test_future_checkpoint_must_close_exactly_one_pair(pair):
    runtime, frame, response = pair
    forged_checkpoint = {**response[3], "pair_sequence": 2}
    with pytest.raises(ValueError, match="invalid_paired_checkpoint_or_timing"):
        runtime._accept_pair_result(frame, "SIDEWAYS", (*response[:3], forged_checkpoint, response[4]))
    assert runtime.metrics()["stonkfly_signals_total"] == 0


def test_slow_pair_persists_labels_without_starting_paths(pair, monkeypatch):
    runtime, frame, response = pair
    monkeypatch.setattr("src.services.stonkfly.runtime.time.time", lambda: frame.observation_timestamp/1000+20)
    runtime._accept_pair_result(frame, "SIDEWAYS", response)
    assert runtime._recorder.active_count == 0
    assert runtime._recorder._db().execute("SELECT SUM(stale) FROM shadow_strategy_predictions").fetchone()[0] == 2


def test_single_and_paired_provenance_cannot_mix(pair):
    runtime, frame, response = pair
    row = response[1][0]
    with pytest.raises(ValueError, match="provenance_config_mismatch"):
        build_signal(StonkflyConfig(), frame, row[1], regime="SIDEWAYS",
                     decision_ms=frame.observation_timestamp+1000, current_price=103,
                     current_market_ms=frame.observation_timestamp+1000,
                     compute_seconds=0.4, provenance=row[2])


def test_market_tick_cannot_split_pair_registration(pair):
    import threading
    runtime, frame, response = pair
    first_written = threading.Event()
    resume = threading.Event()
    processed = threading.Event()
    seen = []
    calls = []
    def sink(signal, evaluation):
        value = runtime._recorder.record_prediction(signal, evaluation)
        calls.append(signal.signal_id)
        if len(calls) == 1:
            first_written.set()
            assert resume.wait(3)
        return value
    runtime._sink = sink
    original_tick = runtime._recorder.on_tick
    def on_tick(*args):
        seen.append(set(runtime._recorder._active))
        original_tick(*args)
        processed.set()
    runtime._recorder.on_tick = on_tick
    accepter = threading.Thread(target=runtime._accept_pair_result, args=(frame, "SIDEWAYS", response))
    runtime._evidence_thread = threading.Thread(target=runtime._record_ticks)
    accepter.start()
    try:
        assert first_written.wait(2)
        runtime._ticks.put(("BTCUSDT", 104, frame.observation_timestamp+1100, None, None))
        runtime._evidence_thread.start()
        assert not processed.wait(0.1)
        resume.set()
        accepter.join(2)
        assert not accepter.is_alive()
        assert processed.wait(2)
        assert seen == [set(calls)] and len(calls) == 2
        active = list(runtime._recorder._active.values())
        assert len(active) == 2 and active[0].path_rows() == active[1].path_rows()
    finally:
        resume.set()
        accepter.join(3)
        runtime.stop()


def test_recorder_rejects_source_contamination(tmp_path):
    source = "stonkfly_frozen_paired_v1"
    recorder = ShadowExcursionRecorder(db_path=str(tmp_path/"s.sqlite"), source=source,
                                      research_sources=(source, "stonkfly_plastic_paired_v1"))
    with pytest.raises(ValueError, match="unregistered_shadow_source"):
        recorder.record_signal("x", "BTCUSDT", "OBSERVE", "SIDEWAYS", 1000, 100, source="legacy")
    assert recorder.active_count == 0
    with pytest.raises(ValueError, match="invalid_shadow_research_sources"):
        ShadowExcursionRecorder(source=source, research_sources=(source, "legacy"))
