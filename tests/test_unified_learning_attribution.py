"""Canonical close attribution and fail-closed qualification on disposable state."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from src.services import paper_adaptive_learning as pal
from src.services import paper_trade_executor as pte


@pytest.fixture
def learner(tmp_path, monkeypatch):
    monkeypatch.setattr(pal, "_firebase_available", False)
    monkeypatch.setattr(pal, "record_paper_exit", None)
    monkeypatch.setattr(pal, "record_learning_update", None)
    monkeypatch.setattr(pal, "time", SimpleNamespace(time=lambda: 2000.0))
    result = pal.PaperAdaptiveLearning(state_file=str(tmp_path / "learning.json"))
    result.qualification_started_at = 1000.0
    monkeypatch.setattr(pal, "get_learner", lambda: result)
    return result


def _close(**changes):
    trade = dict(trade_id="closed-1", symbol="ETHUSDT", side="BUY", regime="SIDEWAYS",
                 entry_ts=1500.0, exit_ts=1900.0, entry_price=100.0, exit_price=101.0,
                 max_seen=102.0, min_seen=99.0, net_pnl_pct=.8, outcome="WIN", exit_reason="TP",
                 strategy_id="qualified_source", strategy_version="1", learning_source="strict_ev",
                 paper_source="normal_rde_take", source="strict_ev", strict_ev=True,
                 readiness_eligible=True, real_readiness_eligible=True, evidence_only=False,
                 training_bucket="A_STRICT_TAKE", bucket="A_STRICT_TAKE",
                 decision_id="decision-1", decision_namespace="qualified_source:1",
                 expected_move_pct=.01, ev_at_entry=.008)
    trade.update(changes)
    return trade


def test_close_adapter_preserves_canonical_provenance_without_mutation(monkeypatch):
    position = _close(readiness_eligible=True, entry_ts=1400.0)
    closed = _close(readiness_eligible=False, strategy_version="2")
    closed["feature_snapshot"] = {"input_sha256": "input", "checkpoint_hash": "checkpoint"}
    before = deepcopy((position, closed))
    calls = []
    monkeypatch.setattr(pal, "get_learner", lambda: SimpleNamespace(record_close=calls.append))
    pte._record_adaptive_learning_close(closed, position, {})
    assert len(calls) == 1
    for key, value in closed.items():
        assert calls[0][key] == value, key
    assert calls[0]["mfe_pct"] == pytest.approx(2)
    assert calls[0]["mae_pct"] == pytest.approx(-1)
    assert (position, closed) == before


def test_close_adapter_retains_position_provenance_for_partial_legacy_close(monkeypatch):
    position = _close()
    closed = {"trade_id": position["trade_id"], "net_pnl_pct": -.2, "outcome": "LOSS"}
    calls = []
    monkeypatch.setattr(pal, "get_learner", lambda: SimpleNamespace(record_close=calls.append))
    pte._record_adaptive_learning_close(closed, position, {})
    assert calls[0]["decision_id"] == "decision-1"
    assert calls[0]["entry_ts"] == 1500
    assert calls[0]["net_pnl_pct"] == -.2


@pytest.mark.parametrize("field", ["readiness_eligible", "real_readiness_eligible"])
@pytest.mark.parametrize("value", [None, False, "true", "false", 1, 0])
def test_missing_or_non_boolean_readiness_never_qualifies_but_still_learns(learner, field, value):
    trade = _close(**{field: value})
    if value is None:
        trade.pop(field)
    learner.record_close(trade)
    assert learner.qualification_n == 0 and not learner.qualification_window
    assert learner.lifetime_n == 1 and len(learner.rolling100) == 1


@pytest.mark.parametrize("value", [None, True, 0, -1, 999, float("nan"), float("inf"), "invalid", 2001])
def test_unproven_or_invalid_entry_time_never_qualifies(learner, value):
    trade = _close(entry_ts=value)
    if value is None:
        trade.pop("entry_ts")
    learner.record_close(trade)
    assert learner.qualification_n == 0
    assert learner.lifetime_n == 1


@pytest.mark.parametrize("changes", [
    {"evidence_only": True}, {"strict_ev": False}, {"learning_shadow_only": True},
    {"shadow_only": True}, {"learning_shadow_skip": True}, {"execution_allowed": False},
    {"learning_source": "stonkfly_frozen"}, {"strategy_id": "STONKFLY_plastic"},
    {"source": "stonkfly_shadow"}, {"paper_source": "stonkfly_research"},
    {"learning_source": "paper_evidence_collection"},
    {"p0_gate_reason": "P0_ADMIT_EVIDENCE_COLLECTION"},
    {"training_bucket": "P0_8_PLUS_EVIDENCE_COLLECTION"},
    {"explore_bucket": "P0_8_PLUS_EVIDENCE_COLLECTION"},
    {"bucket": "P0_8_PLUS_EVIDENCE_COLLECTION"},
])
def test_research_and_evidence_cannot_qualify_even_with_true_readiness(learner, changes):
    learner.record_close(_close(**changes))
    assert learner.qualification_n == 0 and not learner.qualification_window


def test_p0_close_learns_once_without_inflating_qualification(learner):
    position = _close(learning_source="sideways_mean_reversion_v1",
                      training_bucket="P0_8_PLUS_EVIDENCE_COLLECTION", strict_ev=False,
                      readiness_eligible=False, real_readiness_eligible=False)
    pte._record_adaptive_learning_close(dict(position), position, {})
    pte._record_adaptive_learning_close(dict(position), position, {})
    assert learner.lifetime_n == 1 and len(learner.rolling100) == 1
    assert learner.qualification_n == 0
    restored = pal.PaperAdaptiveLearning(state_file=learner._state_file)
    assert restored.lifetime_n == 1 and restored.qualification_n == 0


def test_explicitly_qualified_close_counts_once_at_epoch_boundary(learner):
    trade = _close(entry_ts=learner.qualification_started_at)
    pte._record_adaptive_learning_close(trade, trade, {})
    pte._record_adaptive_learning_close(trade, trade, {})
    assert learner.qualification_n == learner.lifetime_n == 1
    assert learner.qualification_window[0][4] == trade["trade_id"]
    assert learner.operator_unlock is False and learner.real_active is False


def test_existing_qualification_history_is_preserved(learner):
    learner.qualification_n = 2
    learner.qualification_window.append((.2, "WIN", "ETHUSDT:SIDEWAYS:BUY", 1200, "historical"))
    before = list(learner.qualification_window)
    learner.record_close(_close(evidence_only=True))
    assert learner.qualification_n == 2 and list(learner.qualification_window) == before
