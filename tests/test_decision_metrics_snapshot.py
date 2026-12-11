"""Decision visibility must never affect trading, cloud publication or live state."""
from copy import deepcopy
import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.services import decision_metrics_snapshot as snapshot


def metrics():
    return ({"engine": "central_p0", "counter_scope": "since_start",
             "unified_scheduler_enabled": True, "evidence_stop_rule_enabled": True,
             "sources": {"volatility_breakout": {
                 "evaluated": 41, "admitted": 40, "rejected": 1,
                 "last_code": "COST_EDGE_LOW", "last_evaluated_at_ms": 999000,
                 "budget_code": "STOP_NO_EDGE", "budget_evaluated_at_ms": 980000,
                 "budget_n": 40, "budget_mean_net_bps": -9.2, "budget_upper_bound_bps": -1.7}}},
            {"stonkfly_enabled": True, "stonkfly_variant": "paired", "stonkfly_mode": "shadow",
             "stonkfly_execution_allowed": False, "stonkfly_pairs_total": 2,
             "stonkfly_frozen_KC_spikes": None, "stonkfly_plastic_changed_edges": 0,
             "stonkfly_last_observation_age": 42.0, "stonkfly_difference_hz": -2.0})


def write_fixture(tmp_path):
    path = tmp_path / "decision.json"
    writer = snapshot.SnapshotWriter(path, clock=lambda: 1000.0, monotonic=lambda: 1.0)
    assert writer.write(*metrics())
    return path


def test_roundtrip_preserves_source_verdict_times_and_separated_neural_counters(tmp_path):
    path = write_fixture(tmp_path)
    result = snapshot.read_snapshot(path, now=1010)
    assert result["known"] and not result["stale"]
    assert result["snapshot_age_s"] == 10
    assert result["writer_pid"] == os.getpid()
    engine, neural = metrics()
    assert result["decision_engine"] == engine
    assert result["stonkfly"] == neural
    assert path.stat().st_size < snapshot.MAX_BYTES
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o640


def test_allowlist_strips_untrusted_payload_and_arrays_without_mutating_input(tmp_path):
    engine, neural = metrics()
    engine["sources"]["volatility_breakout"]["secret"] = "private"
    engine["api_key"] = "private"
    neural.update(stonkfly_raw_spikes=list(range(10000)), stonkfly_checkpoint_path="private")
    original = deepcopy((engine, neural))
    path = tmp_path / "decision.json"
    snapshot.SnapshotWriter(path, clock=lambda: 1000).write(engine, neural)
    raw = path.read_text()
    assert "private" not in raw and "raw_spikes" not in raw
    assert (engine, neural) == original


@pytest.mark.parametrize("field,value", [
    ("evaluated", -1), ("evaluated", True), ("evaluated", 1.5),
    ("budget_mean_net_bps", float("nan")), ("budget_mean_net_bps", float("inf")),
    ("last_code", "<script>"), ("last_code", "x" * 81),
])
def test_invalid_source_scalar_rejected(tmp_path, field, value):
    engine, neural = metrics()
    engine["sources"]["volatility_breakout"][field] = value
    with pytest.raises(ValueError):
        snapshot.SnapshotWriter(tmp_path / "never.json").write(engine, neural)
    assert not (tmp_path / "never.json").exists()


@pytest.mark.parametrize("field,value", [
    ("stonkfly_enabled", "true"), ("stonkfly_pairs_total", None),
    ("stonkfly_last_observation_age", -1), ("stonkfly_last_compute_seconds", float("inf")),
    ("stonkfly_gate_spikes", -3),
])
def test_invalid_neural_scalar_rejected(field, value):
    engine, neural = metrics()
    neural[field] = value
    with pytest.raises(ValueError):
        snapshot.sanitize_metrics(engine, neural)


def test_sources_bounded_and_unknown_engine_rejected():
    engine, neural = metrics()
    engine["sources"] = {f"source{i}": {} for i in range(snapshot.MAX_SOURCES + 1)}
    with pytest.raises(ValueError):
        snapshot.sanitize_metrics(engine, neural)
    engine["sources"] = {}
    engine["engine"] = "alternate_executor"
    with pytest.raises(ValueError):
        snapshot.sanitize_metrics(engine, neural)


def test_valid_runtime_preflight_error_does_not_hide_other_source_decisions(tmp_path):
    engine, neural = metrics()
    neural["stonkfly_status"] = "preflight:dataset_missing,checkpoint_config_mismatch"
    for variant in ("frozen", "plastic"):
        neural[f"stonkfly_{variant}_KC_spikes"] = 0.0
        neural[f"stonkfly_{variant}_changed_edges"] = 2.0
    path = tmp_path / "state.json"
    snapshot.SnapshotWriter(path, clock=lambda: 1000).write(engine, neural)
    result = snapshot.read_snapshot(path, now=1000)
    assert result["known"] and result["decision_engine"] == engine
    assert result["stonkfly"]["stonkfly_status"] == neural["stonkfly_status"]
    assert type(result["stonkfly"]["stonkfly_frozen_KC_spikes"]) is int
    assert result["stonkfly"]["stonkfly_plastic_changed_edges"] == 2


@pytest.mark.parametrize("key,value", [("stonkfly_status", "bad\nstatus"),
    ("stonkfly_status", "x" * 501), ("stonkfly_frozen_KC_spikes", 0.5),
    ("stonkfly_plastic_changed_edges", float("nan"))])
def test_invalid_runtime_status_and_neural_counts_rejected(key, value):
    engine, neural = metrics()
    neural[key] = value
    with pytest.raises(ValueError):
        snapshot.sanitize_metrics(engine, neural)


@pytest.mark.parametrize("now,known", [(995, True), (994, False), (1900, True), (1901, False)])
def test_freshness_boundary(tmp_path, now, known):
    result = snapshot.read_snapshot(write_fixture(tmp_path), now=now)
    assert result["known"] is known
    if not known:
        assert result["decision_engine"] == {} and result["stonkfly"] == {}


@pytest.mark.parametrize("kind", ["absent", "oversize", "invalid_json", "invalid_utf8", "wrong_version", "future_source", "boolean_version"])
def test_bad_file_fails_to_unknown(tmp_path, kind):
    path = write_fixture(tmp_path)
    if kind == "absent":
        path.unlink()
    elif kind == "oversize":
        path.write_bytes(b" " * (snapshot.MAX_BYTES + 1))
    elif kind == "invalid_json":
        path.write_text("{")
    elif kind == "invalid_utf8":
        path.write_bytes(b"\xff")
    else:
        data = json.loads(path.read_bytes())
        if kind == "future_source":
            data["decision_engine"]["sources"]["volatility_breakout"]["last_evaluated_at_ms"] = 1006000
        else:
            data["schema_version"] = True if kind == "boolean_version" else 2
        path.write_text(json.dumps(data))
    result = snapshot.read_snapshot(path, now=1000)
    assert result["known"] is False and result["decision_engine"] == {}


def test_success_and_failure_attempts_throttled(tmp_path, monkeypatch):
    tick = [0.0]
    writer = snapshot.SnapshotWriter(tmp_path / "state.json", clock=lambda: 1000, monotonic=lambda: tick[0])
    assert writer.write(*metrics())
    assert not writer.write(*metrics())
    tick[0] = 59.99
    assert not writer.write(*metrics())
    tick[0] = 60
    failed = Mock(side_effect=OSError("disk error"))
    monkeypatch.setattr(snapshot.os, "replace", failed)
    with pytest.raises(OSError):
        writer.write(*metrics())
    tick[0] = 119.99
    assert not writer.write(*metrics())
    assert failed.call_count == 1
    assert list(tmp_path.glob(".decision-snapshot-*")) == []


@pytest.mark.parametrize("step", ["fsync", "replace"])
def test_interrupted_write_keeps_previous_complete_snapshot(tmp_path, monkeypatch, step):
    path = write_fixture(tmp_path)
    before = path.read_bytes()
    monkeypatch.setattr(snapshot.os, step, Mock(side_effect=OSError("failure")))
    writer = snapshot.SnapshotWriter(path, clock=lambda: 1010)
    with pytest.raises(OSError):
        writer.write(*metrics())
    assert path.read_bytes() == before
    assert snapshot.read_snapshot(path, now=1010)["known"]
    assert not list(tmp_path.glob(".decision-snapshot-*"))


def publisher_fixture(monkeypatch):
    from src.services.v5_legacy_bridge.metrics_publisher import V5MetricsPublisher
    quota = SimpleNamespace(snapshot=lambda: {})
    outbox = Mock()
    publisher = V5MetricsPublisher(quota_guard=quota, outbox=outbox)
    engine, neural = metrics()
    dashboard = {"decision_engine": engine, "stonkfly": neural}
    monkeypatch.setattr(publisher, "build_dashboard_metrics", lambda *a, **kw: dashboard)
    monkeypatch.setattr(publisher, "build_readiness_metrics", lambda *a, **kw: {})
    monkeypatch.setattr(publisher, "build_quota_metrics", lambda: {})
    publisher._decision_snapshot_writer = Mock()
    return publisher, outbox


@pytest.mark.parametrize("flag", [None, "false", "0", "garbage"])
def test_default_disabled_has_no_write_or_cloud_side_effect(monkeypatch, flag):
    monkeypatch.delenv("PAPER_DECISION_SNAPSHOT_ENABLED", raising=False)
    if flag is not None:
        monkeypatch.setenv("PAPER_DECISION_SNAPSHOT_ENABLED", flag)
    publisher, outbox = publisher_fixture(monkeypatch)
    payload = publisher.prepare_publish_payload(quota_snapshot={})
    assert "error" not in payload
    publisher._decision_snapshot_writer.write.assert_not_called()
    assert outbox.mock_calls == []


def test_snapshot_receives_same_captured_cloud_maps(monkeypatch):
    monkeypatch.setenv("PAPER_DECISION_SNAPSHOT_ENABLED", "true")
    publisher, outbox = publisher_fixture(monkeypatch)
    payload = publisher.prepare_publish_payload(quota_snapshot={})
    engine, neural = publisher._decision_snapshot_writer.write.call_args.args
    assert engine is payload["dashboard"]["decision_engine"]
    assert neural is payload["dashboard"]["stonkfly"]
    assert outbox.mock_calls == []


def test_snapshot_failure_does_not_fail_cloud_payload_or_log_secret(monkeypatch, caplog):
    monkeypatch.setenv("PAPER_DECISION_SNAPSHOT_ENABLED", "true")
    publisher, outbox = publisher_fixture(monkeypatch)
    publisher._decision_snapshot_writer.write.side_effect = OSError("secret value")
    payload = publisher.prepare_publish_payload(quota_snapshot={})
    assert "error" not in payload and payload["dashboard"]["decision_engine"] == metrics()[0]
    assert "DECISION_SNAPSHOT_ERROR" in caplog.text and "secret value" not in caplog.text
    assert outbox.mock_calls == []


@pytest.mark.parametrize("group", ["", "cryptomaster-dashboard"])
def test_group_permission_only_changes_new_file_descriptor(monkeypatch, group):
    fake_os = SimpleNamespace(name="posix", getenv=lambda *args: group, fchmod=Mock(), fchown=Mock())
    fake_grp = SimpleNamespace(getgrnam=Mock(return_value=SimpleNamespace(gr_gid=1234)))
    monkeypatch.setattr(snapshot, "os", fake_os)
    monkeypatch.setitem(sys.modules, "grp", fake_grp)
    snapshot._secure_file_permissions(37)
    fake_os.fchmod.assert_called_once_with(37, 0o640)
    if group:
        fake_grp.getgrnam.assert_called_once_with(group)
        fake_os.fchown.assert_called_once_with(37, -1, 1234)
    else:
        fake_grp.getgrnam.assert_not_called()
        fake_os.fchown.assert_not_called()


def test_invalid_group_never_changes_owner(monkeypatch):
    fake_os = SimpleNamespace(name="posix", getenv=lambda *args: "../../root", fchmod=Mock(), fchown=Mock())
    monkeypatch.setattr(snapshot, "os", fake_os)
    with pytest.raises(ValueError):
        snapshot._secure_file_permissions(37)
    fake_os.fchown.assert_not_called()


def test_group_failure_keeps_previous_snapshot(tmp_path, monkeypatch):
    path = write_fixture(tmp_path)
    before = path.read_bytes()
    monkeypatch.setattr(snapshot, "_secure_file_permissions", Mock(side_effect=KeyError("group_missing")))
    with pytest.raises(KeyError):
        snapshot.SnapshotWriter(path, clock=lambda: 1000).write(*metrics())
    assert path.read_bytes() == before
    assert not list(tmp_path.glob(".decision-snapshot-*"))
