"""Close provenance reaches the existing Firebase projection without raw payloads."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.services.v5_legacy_bridge import V5LegacyBridge
from src.services.v5_legacy_bridge.event_models import LegacyPaperCloseEvent
from src.services.v5_legacy_bridge.learning_bridge import V5LearningBridge, build_close_metadata


def _metadata(**overrides):
    result = dict(decision_id="decision-7", decision_namespace="trend:2", strategy_id="trend_cost_aware",
                  strategy_version="2", learning_source="trend_cost_aware_v1", paper_source="paper_evidence_collection",
                  source="strategy_pipeline", regime="BULL_TREND", entry_ts=1000.0, entry_price=100.0,
                  tp_sl_profile="dynamic_trend_exit_v1", readiness_eligible=True,
                  real_readiness_eligible=True, strict_ev=True)
    result.update(overrides)
    return result


def _event(metadata=None, **overrides):
    values = dict(trade_id="trade-7", symbol="ETHUSDT", side="BUY", exit_ts=1600.0,
                  exit_price=101.0, net_pnl=.8, net_pnl_pct=.8, duration_seconds=600,
                  learning_eligible=True, readiness_eligible=True, real_orders_allowed=False,
                  metadata=_metadata() if metadata is None else metadata)
    values.update(overrides)
    return LegacyPaperCloseEvent(**values)


def test_projection_preserves_identity_units_and_origin_without_changing_publisher():
    metadata = _metadata()
    update = V5LearningBridge().build_learning_update(_event(metadata))
    for key in ("decision_id", "decision_namespace", "strategy_id", "strategy_version", "learning_source",
                "paper_source", "regime", "entry_ts", "entry_price", "tp_sl_profile"):
        assert update[key] == metadata[key]
    assert update["trade_id"] == "trade-7"
    assert update["exit_profile"] == "dynamic_trend_exit_v1"
    assert update["source"] == "legacy_v5_bridge"
    assert update["origin_source"] == "strategy_pipeline"
    assert update["net_pnl_pct"] == .8
    assert update["readiness_eligible"] is True


@pytest.mark.parametrize("changes,callback", [
    ({"readiness_eligible": False}, None),
    ({"real_readiness_eligible": None}, None),
    ({"evidence_only": True}, None),
    ({"learning_source": "stonkfly_frozen_v1"}, None),
    ({}, lambda _: False),
    ({}, None),
])
def test_close_and_learning_writer_share_one_readiness_decision(changes, callback):
    bridge = V5LegacyBridge.__new__(V5LegacyBridge)
    bridge.firebase_writer = Mock()
    bridge.firebase_writer.write_close.return_value = True
    bridge.learning_bridge = V5LearningBridge(callback)
    incoming = _event(_metadata(**changes))
    expected = bridge.learning_bridge.build_learning_update(incoming)["readiness_eligible"]
    assert bridge.record_close(incoming)
    sent_event = bridge.firebase_writer.write_close.call_args.args[0]
    sent_learning = bridge.firebase_writer.write_learning_update.call_args.args[1]
    assert sent_event.to_dict()["readiness_eligible"] is expected
    assert sent_event.metadata["readiness_eligible"] is expected
    assert sent_event.metadata["real_readiness_eligible"] is expected
    assert sent_learning["readiness_eligible"] is expected
    assert incoming.readiness_eligible is True  # the caller's event stays unchanged
    assert bridge.firebase_writer.write_close.call_count == 1
    assert bridge.firebase_writer.write_learning_update.call_count == 1


def test_close_without_learning_policy_is_persisted_ineligible():
    bridge = V5LegacyBridge.__new__(V5LegacyBridge)
    bridge.firebase_writer = Mock()
    bridge.learning_bridge = None
    bridge.record_close(_event())
    assert bridge.firebase_writer.write_close.call_args.args[0].readiness_eligible is False
    bridge.firebase_writer.write_learning_update.assert_not_called()


def test_allowlist_excludes_arrays_secrets_and_untrusted_identity_overrides():
    raw = _metadata(features=[1, 2], feature_snapshot={"secret": "omit"}, token="omit", api_key="omit",
                    raw_neural_array=[1, 2, 3], trade_id="forged", net_pnl=999, real_orders_allowed=True)
    before = deepcopy(raw)
    update = V5LearningBridge().build_learning_update(_event(raw))
    assert not {"features", "feature_snapshot", "token", "api_key", "raw_neural_array"} & update.keys()
    assert update["trade_id"] == "trade-7" and update["net_pnl"] == .8
    assert update["real_orders_allowed"] is False
    assert all(value is None or type(value) in (str, bool, int, float) for value in update.values())
    assert raw == before


@pytest.mark.parametrize("field,value", [("decision_id", [1]), ("regime", {"bad": 1}),
    ("strategy_version", "x" * 513), ("entry_ts", float("inf")), ("entry_price", 10**1000),
    ("evidence_only", "true"), ("strict_ev", "true"), ("readiness_eligible", 1)])
def test_malformed_declared_provenance_cannot_grant_readiness(field, value):
    raw = _metadata(**{field: value})
    metadata = build_close_metadata(raw)
    assert metadata.get(field) != value
    assert metadata["readiness_eligible"] is False
    assert V5LearningBridge().build_learning_update(_event(raw))["readiness_eligible"] is False


@pytest.mark.parametrize("changes", [
    {"learning_source": "stonkfly_frozen"}, {"strategy_id": "stonkfly_plastic"},
    {"source": "Stonkfly_shadow"}, {"shadow_only": True}, {"learning_shadow_only": True},
    {"evidence_only": True}, {"strict_ev": False}, {"execution_allowed": False},
    {"p0_gate_reason": "P0_ADMIT_EVIDENCE_COLLECTION"},
    {"learning_source": "paper_evidence_collection"}, {"paper_learning_only": True},
    {"bucket": "P0_8_PLUS_EVIDENCE_COLLECTION"}, {"explore_bucket": "D_NEG_EV_CONTROL"},
    {"readiness_eligible": False}, {"real_readiness_eligible": False},
])
def test_nonqualifying_provenance_cannot_be_overridden_by_callback(changes):
    bridge = V5LearningBridge(readiness_eligible_callback=lambda event: True)
    update = bridge.build_learning_update(_event(_metadata(**changes)))
    assert update["readiness_eligible"] is False
    assert update["real_readiness_eligible"] is False


@pytest.mark.parametrize("missing", ["readiness_eligible", "real_readiness_eligible", "entry_ts"])
def test_missing_readiness_or_entry_stays_ineligible(missing):
    metadata = _metadata()
    metadata.pop(missing)
    assert V5LearningBridge().check_readiness_eligible(_event(metadata)) is False


@pytest.mark.parametrize("pnl", [.1, -.1, 0])
def test_predeclared_readiness_does_not_select_only_winners(pnl):
    assert V5LearningBridge().check_readiness_eligible(_event(net_pnl=pnl, net_pnl_pct=pnl)) is True


def test_legacy_empty_metadata_does_not_invent_strategy_or_readiness():
    result = V5LearningBridge().build_learning_update(_event({}))
    assert result["learning_source"] == result["regime"] == "unknown"
    assert result["readiness_eligible"] is False
    assert "decision_id" not in result and "strategy_id" not in result


def test_bridge_keeps_existing_two_write_requests_and_same_trade_key():
    bridge = V5LegacyBridge.__new__(V5LegacyBridge)
    bridge.firebase_writer = Mock()
    bridge.firebase_writer.write_close.return_value = True
    bridge.learning_bridge = V5LearningBridge()
    event = _event()
    assert bridge.record_close(event) is True
    bridge.firebase_writer.write_close.assert_called_once_with(
        replace(event, metadata=build_close_metadata(event.metadata)))
    bridge.firebase_writer.write_learning_update.assert_called_once()
    key, payload = bridge.firebase_writer.write_learning_update.call_args.args
    assert key == event.trade_id == payload["trade_id"]
    assert payload["decision_id"] == "decision-7"


def test_canonical_close_metadata_overrides_position_without_mutation():
    position = _metadata(decision_id="old", readiness_eligible=True)
    closed = _metadata(decision_id="canonical", readiness_eligible=False)
    before = deepcopy((position, closed))
    metadata = build_close_metadata(closed, position)
    assert metadata["decision_id"] == "canonical"
    assert metadata["readiness_eligible"] is False
    assert (position, closed) == before


def test_executor_passes_scalar_provenance_to_existing_close_event(monkeypatch):
    from src.services import paper_trade_executor as pte
    from src.services import canonical_state

    calls = []
    monkeypatch.setattr(pte, "_get_v5_bridge", lambda: SimpleNamespace(record_close=calls.append))
    monkeypatch.setattr(pte, "_is_eligible_canonical_paper_learning_trade", lambda *args: (True, ""))
    for name in ("_log_quality_exit_once", "_safe_learning_update_for_paper_trade",
                 "_record_adaptive_learning_close", "_safe_bucket_metrics_update_for_paper_trade",
                 "_maybe_log_paper_quality_summary"):
        monkeypatch.setattr(pte, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(pte, "_is_training_position", lambda *args: False)
    monkeypatch.setattr(pte, "_PAPER_CLOSED_TRADES_BUFFER", [])
    monkeypatch.setattr(canonical_state, "record_trade_outcome", lambda *args: None)
    monkeypatch.delenv("PAPER_CANONICAL_PIPELINE", raising=False)
    pos = {**_metadata(), "symbol": "ETHUSDT", "side": "BUY", "size_usd": 20}
    closed = {**pos, "trade_id": "trade-7", "exit_price": 101, "exit_ts": 1600,
              "duration_s": 600, "exit_reason": "TP", "decision_id": "canonical",
              "feature_snapshot": {"raw": [1, 2], "api_key": "omit"}}
    pnl = dict(net_pnl_pct=.8, outcome="WIN")
    pte._apply_paper_close_effects(closed, pos, pnl)
    assert len(calls) == 1
    event = calls[0]
    assert event.metadata["decision_id"] == "canonical"
    assert event.metadata["learning_source"] == "trend_cost_aware_v1"
    assert event.metadata["entry_ts"] == 1000
    assert "feature_snapshot" not in event.metadata
