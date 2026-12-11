"""One scheduler and one bounded telemetry view of the central PAPER router."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from src.services import signal_router as router
from src.services import p0_8_plus_shadow_evaluator as shadow
from src.services.evidence_budget import decide_evidence_budget
from src.services.stonkfly.config import StonkflyConfig
from src.services.stonkfly.signals import registration
from src.services.strategy_registry import StrategyRegistry
from tests.test_signal_router import _signal, _registry, _market_kwargs, _allow_risk
from tests.test_stonkfly_integration import make_signal


@pytest.fixture(autouse=True)
def isolated_metrics(monkeypatch):
    monkeypatch.setattr(router, "_source_metrics", {})


@pytest.mark.parametrize("unified,live,expected", [("true", "true", 0), ("1", "YES", 0),
                                                  ("true", "false", 1), ("false", "true", 1)])
def test_one_scheduler_when_unified_paper_enabled(monkeypatch, unified, live, expected):
    monkeypatch.setenv("PAPER_UNIFIED_ENGINE_ENABLED", unified)
    monkeypatch.setenv("PAPER_P0_8_PLUS_LIVE_ENABLED", live)
    monkeypatch.setenv("PAPER_P0_8_PLUS_SHADOW_ENABLED", "true")
    calls = []
    monkeypatch.setattr(shadow.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: calls.append(kw)))
    thread = shadow.start_shadow_monitoring_thread()
    assert len(calls) == expected
    assert (thread is None) == (expected == 0)
    assert router.get_decision_metrics()["unified_scheduler_enabled"] == (expected == 0)


def test_unified_default_does_not_change_scheduling(monkeypatch):
    monkeypatch.delenv("PAPER_UNIFIED_ENGINE_ENABLED", raising=False)
    assert not router.get_decision_metrics()["unified_scheduler_enabled"]


def test_router_tracks_cost_budget_and_risk_results_without_changing_admission():
    reg = _registry()
    kwargs = dict(registry=reg, risk_guard_fn=_allow_risk, **_market_kwargs())
    assert not router.evaluate_signal_for_paper_entry(_signal(gross_expected_move_bps=0.01), **kwargs).admitted
    assert router.evaluate_signal_for_paper_entry(_signal(), **kwargs).admitted
    stopped = router.evaluate_signal_for_paper_entry(
        _signal(), evidence_budget_fn=lambda _: decide_evidence_budget([-5.] * 40), **kwargs)
    assert not stopped.admitted
    row = router.get_decision_metrics()["sources"][_signal().strategy_id]
    assert (row["evaluated"], row["admitted"], row["rejected"]) == (3, 1, 2)
    assert row["evidence_budget_rejected"] == 1
    assert row["budget_code"] == "STOP_NO_EDGE" and row["budget_n"] == 40
    assert row["budget_mean_net_bps"] == -5
    old_time = row["budget_evaluated_at_ms"]
    kwargs["now_ms"] += 1
    router.evaluate_signal_for_paper_entry(_signal(gross_expected_move_bps=.01), **kwargs)
    row = router.get_decision_metrics()["sources"][_signal().strategy_id]
    assert row["budget_evaluated_at_ms"] == old_time
    assert row["last_evaluated_at_ms"] == old_time + 1


def test_frozen_plastic_share_router_but_never_evidence_or_execution():
    reg = StrategyRegistry()
    for variant in ("frozen", "plastic"):
        reg.register(registration(StonkflyConfig(variant=variant)))
        decision = router.evaluate_signal_for_paper_entry(make_signal(variant), registry=reg,
                    risk_guard_fn=lambda **kw: pytest.fail("shadow reached risk"), **_market_kwargs())
        assert not decision.admitted
    sources = router.get_decision_metrics()["sources"]
    assert set(sources) == {"stonkfly_frozen_v1", "stonkfly_plastic_v1"}
    assert all(row["shadow_rejected"] == 1 and row["admitted"] == 0 for row in sources.values())
    assert "raw_spikes" not in json.dumps(sources)


def test_metrics_are_thread_safe_and_snapshots_cannot_mutate_them():
    reg = _registry()
    def evaluate(_):
        return router.evaluate_signal_for_paper_entry(_signal(), registry=reg, risk_guard_fn=_allow_risk, **_market_kwargs())
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(r.admitted for r in pool.map(evaluate, range(100)))
    snapshot = router.get_decision_metrics()
    row = snapshot["sources"][_signal().strategy_id]
    assert row["evaluated"] == 100
    row["evaluated"] = -1
    assert router.get_decision_metrics()["sources"][_signal().strategy_id]["evaluated"] == 100


def test_unregistered_identifiers_and_features_never_become_cloud_labels():
    for n in range(50):
        signal = replace(_signal(), strategy_id="untrusted-" + str(n))
        router.evaluate_signal_for_paper_entry(signal, registry=StrategyRegistry(), **_market_kwargs())
    snapshot = router.get_decision_metrics()
    assert set(snapshot["sources"]) == {"unregistered"}
    assert snapshot["sources"]["unregistered"]["evaluated"] == 50
    assert "sig-1" not in json.dumps(snapshot)


def test_registered_sources_have_a_hard_cardinality_limit():
    reg = StrategyRegistry()
    base = registration(StonkflyConfig())
    for i in range(100):
        name = "research_" + str(i)
        reg.register(replace(base, strategy_id=name))
        router.evaluate_signal_for_paper_entry(replace(make_signal(), strategy_id=name), registry=reg, **_market_kwargs())
    rows = router.get_decision_metrics()["sources"]
    assert len(rows) <= 16 and "other" in rows
    assert sum(row["evaluated"] for row in rows.values()) == 100


def test_existing_dashboard_payload_contains_common_engine_without_a_writer(monkeypatch):
    from src.services.v5_legacy_bridge.metrics_publisher import V5MetricsPublisher
    publisher = V5MetricsPublisher(quota_guard=SimpleNamespace())
    reg = StrategyRegistry()
    for i in range(30):
        name = str(i) + "x" * (75 if i < 20 else 20000)
        reg.register(replace(registration(StonkflyConfig()), strategy_id=name))
        router.evaluate_signal_for_paper_entry(replace(make_signal(), strategy_id=name), registry=reg, **_market_kwargs())
    result = publisher.build_dashboard_metrics({}, {}, {}, {})
    assert result["decision_engine"]["engine"] == "central_p0"
    assert "stonkfly" in result
    assert len(result["decision_engine"]["sources"]) == 16
    assert max(map(len, result["decision_engine"]["sources"])) <= 80
    assert len(json.dumps(result, allow_nan=False)) < 12000


def test_runtime_recorder_uses_wal_for_prediction_and_path(tmp_path, monkeypatch):
    from src.services.stonkfly.runtime import StonkflyRuntime
    monkeypatch.setenv("SHADOW_DB_PATH", str(tmp_path / "research.sqlite"))
    runtime = StonkflyRuntime(StonkflyConfig())
    signal = make_signal()
    assert runtime._accept(signal)
    try:
        assert runtime._recorder._db().execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        runtime._recorder._conn.close()
