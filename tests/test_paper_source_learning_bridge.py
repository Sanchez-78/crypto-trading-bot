"""PAPER policy attribution survives existing close/learning writers as scalars."""
from copy import deepcopy
import json
from unittest.mock import Mock

import pytest

from src.services import paper_source_learning as policy
from src.services.v5_legacy_bridge import V5LegacyBridge
from src.services.v5_legacy_bridge.event_models import LegacyPaperCloseEvent
from src.services.v5_legacy_bridge.learning_bridge import V5LearningBridge, build_close_metadata


def _policy_metadata(**changes):
    metadata = policy.LearningDecision(
        True, "ADAPTIVE", 8, 3, -1.25, 0.3, 0.2, 999000,
        "a" * 64, "b" * 64, "c" * 64,
    ).metadata()
    metadata.update(changes)
    return metadata


def _raw_metadata(**changes):
    metadata = {
        "decision_id": "decision-7", "strategy_id": "volatility_breakout_v1",
        "strategy_version": "1", "learning_source": "volatility_breakout_v1",
        "source": "strategy_pipeline", "regime": "VOLATILE", "entry_ts": 1000.0,
        "entry_price": 100.0, "tp_sl_profile": "dynamic_trend_exit_v1",
        # New-policy tags must override even these permissive caller claims.
        "strict_ev": True, "readiness_eligible": True, "real_readiness_eligible": True,
        "tags": ["ordinary_tag", policy.encode_tag(_policy_metadata())],
    }
    metadata.update(changes)
    return metadata


def _event(metadata):
    return LegacyPaperCloseEvent(
        trade_id="trade-7", symbol="ETHUSDT", side="BUY", exit_ts=1600.0,
        exit_price=99.0, net_pnl=-0.2, net_pnl_pct=-0.3, duration_seconds=600,
        learning_eligible=True, readiness_eligible=True, real_orders_allowed=False,
        metadata=metadata,
    )


def _assert_close_preserved(update):
    assert update["trade_id"] == "trade-7"
    assert update["decision_id"] == "decision-7"
    assert update["source"] == "legacy_v5_bridge"
    assert update["origin_source"] == "strategy_pipeline"
    assert update["net_pnl"] == -0.2 and update["net_pnl_pct"] == -0.3
    assert update["learning_eligible"] is True
    assert update["readiness_eligible"] is False
    assert update["real_readiness_eligible"] is False
    assert "tags" not in update
    assert all(value is None or type(value) in (str, bool, int, float) for value in update.values())


def test_policy_scalars_survive_repeated_projection_and_learning_payload():
    raw = _raw_metadata(features=[1, 2, 3], api_token="do-not-copy", neural_weights=[99])
    before = deepcopy(raw)
    first = build_close_metadata(raw)
    assert build_close_metadata(first) == first
    update = V5LearningBridge().build_learning_update(_event(first))
    _assert_close_preserved(update)
    for key, value in _policy_metadata().items():
        assert update[key] == value
    assert not {"features", "api_token", "neural_weights"} & update.keys()
    assert raw == before


@pytest.mark.parametrize("action", ["CONTROL", "WARMUP", "PROBE", "ADAPTIVE", "HOLD"])
def test_every_policy_action_remains_ineligible_for_readiness(action):
    callback = Mock(return_value=True)
    metadata = _raw_metadata(tags=[policy.encode_tag(_policy_metadata(policy_action=action))])
    bridge = V5LearningBridge(readiness_eligible_callback=callback)
    update = bridge.build_learning_update(_event(metadata))
    _assert_close_preserved(update)
    assert update["policy_action"] == action
    callback.assert_not_called()


def _malformed_tags(case):
    good = policy.encode_tag(_policy_metadata())
    if case == "duplicate":
        return [good, good]
    if case == "json":
        return [policy.TAG_PREFIX + "{"]
    if case == "unknown_version":
        return [good.replace("paper_source_learning_v1", "paper_source_learning_v999")]
    if case == "string_container":
        return good
    if case == "tuple_container":
        return (good,)
    if case == "mapping_container":
        return _policy_metadata()
    if case == "mapping_tag":
        return [_policy_metadata()]
    if case == "oversized":
        return [policy.TAG_PREFIX + "x" * 2049]
    changes = {
        "extra_field": {"api_token": "do-not-copy"},
        "nonfinite": {"policy_mean_net_bps": float("nan")},
        "probability": {"policy_probability": 1.1},
        "boolean_n": {"policy_n": True},
        "wrong_digest": {"policy_context": "untrusted"},
    }[case]
    return [policy.TAG_PREFIX + json.dumps(_policy_metadata(**changes))]


@pytest.mark.parametrize("case", [
    "duplicate", "json", "unknown_version", "string_container", "tuple_container",
    "mapping_container", "mapping_tag", "oversized", "extra_field", "nonfinite",
    "probability", "boolean_n", "wrong_digest",
])
def test_invalid_new_tags_do_not_discard_close_or_grant_readiness(case):
    metadata = _raw_metadata(tags=_malformed_tags(case))
    update = V5LearningBridge().build_learning_update(_event(metadata))
    _assert_close_preserved(update)
    assert not any(key.startswith("policy_") for key in update)


@pytest.mark.parametrize("changes", [
    {"policy_version": policy.VERSION},
    _policy_metadata(policy_draw=float("inf")),
    _policy_metadata(policy_version="unknown_version"),
])
def test_invalid_flattened_projection_stays_ineligible(changes):
    metadata = _raw_metadata(tags=[], **changes)
    update = V5LearningBridge().build_learning_update(_event(metadata))
    _assert_close_preserved(update)
    assert not any(key.startswith("policy_") for key in update)


def test_conflicting_tag_and_flattened_provenance_cannot_select_one_silently():
    metadata = _raw_metadata(**_policy_metadata(policy_probability=0.4))
    update = V5LearningBridge().build_learning_update(_event(metadata))
    _assert_close_preserved(update)
    assert "policy_probability" not in update


def test_identical_tag_and_flattened_provenance_remain_valid():
    metadata = _raw_metadata(**_policy_metadata())
    assert build_close_metadata(metadata)["policy_probability"] == 0.3


def test_canonical_tags_override_position_tags_without_mutating_inputs():
    position = _raw_metadata()
    closed = {"tags": [policy.encode_tag(_policy_metadata(policy_mean_net_bps=2.5))]}
    before = deepcopy((closed, position))
    metadata = build_close_metadata(closed, position)
    assert metadata["policy_mean_net_bps"] == 2.5
    assert metadata["readiness_eligible"] is False
    assert (closed, position) == before


def test_lost_canonical_tag_cannot_promote_original_policy_position_to_readiness():
    metadata = build_close_metadata({"tags": None}, _raw_metadata())
    assert metadata["readiness_eligible"] is False
    assert metadata["real_readiness_eligible"] is False
    assert "policy_version" not in metadata


@pytest.mark.parametrize("tags", [None, [], ["ordinary_tag"], "ordinary_tag"])
def test_legacy_tags_preserve_predeclared_readiness_contract(tags):
    metadata = _raw_metadata(tags=tags)
    update = V5LearningBridge().build_learning_update(_event(metadata))
    assert update["readiness_eligible"] is True
    assert update["real_readiness_eligible"] is True
    assert not any(key.startswith("policy_") for key in update)
    assert update["net_pnl"] == -0.2


def test_policy_parser_failure_cannot_discard_the_close(monkeypatch):
    def fail(tags):
        raise ValueError("deliberate_parser_failure")

    monkeypatch.setattr(policy, "metadata_from_tags", fail)
    update = V5LearningBridge().build_learning_update(_event(_raw_metadata()))
    _assert_close_preserved(update)
    assert "policy_version" not in update


@pytest.mark.parametrize("kind", ["raw", "projected", "malformed"])
def test_existing_bridge_keeps_same_two_write_requests_and_trade_identity(kind):
    metadata = _raw_metadata()
    if kind == "projected":
        metadata = build_close_metadata(metadata)
    elif kind == "malformed":
        metadata["tags"] = [policy.TAG_PREFIX + "{"]
    event = _event(metadata)
    before = deepcopy(event)
    bridge = V5LegacyBridge.__new__(V5LegacyBridge)
    bridge.firebase_writer = Mock()
    bridge.firebase_writer.write_close.return_value = True
    bridge.learning_bridge = V5LearningBridge(readiness_eligible_callback=lambda event: True)
    assert bridge.record_close(event) is True
    assert bridge.firebase_writer.write_close.call_count == 1
    assert bridge.firebase_writer.write_learning_update.call_count == 1
    assert len(bridge.firebase_writer.method_calls) == 2
    sent_close = bridge.firebase_writer.write_close.call_args.args[0]
    key, update = bridge.firebase_writer.write_learning_update.call_args.args
    assert key == sent_close.trade_id == update["trade_id"] == "trade-7"
    _assert_close_preserved(update)
    assert sent_close.readiness_eligible is False
    assert sent_close.metadata["readiness_eligible"] is False
    if kind != "malformed":
        assert update["policy_training_hash"] == sent_close.metadata["policy_training_hash"] == "c" * 64
    assert event == before
