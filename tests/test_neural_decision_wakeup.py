"""Commit notifications use the existing bus without trading or persistence effects."""
from __future__ import annotations

from collections import deque
from dataclasses import replace
from pathlib import Path
import sqlite3
from unittest.mock import Mock

import pytest

from src.core import event_bus
from src.services.shadow_excursion_recorder import ShadowExcursionRecorder
from src.services.strategy_contracts import SignalEvaluation, StrategySignal


EVENT = "research_prediction_committed"
FLAG = "PAPER_STONKFLY_CONTEXT_ENABLED"


def prediction(identity="neural-1"):
    signal = StrategySignal(
        signal_id=identity, strategy_id="stonkfly_frozen_paired_v1", strategy_version="1",
        symbol="BTCUSDT", side="BUY", regime="BULL_TREND",
        learning_source="stonkfly_frozen_paired_v1",
        generated_event_time_ms=1_000_000, generated_processing_time_ms=1_001_000,
        market_data_event_time_ms=1_000_000, feature_snapshot_time_ms=999_000,
        expected_horizon_seconds=600, reference_price=100.0,
        gross_expected_move_bps=0.0, expected_cost_bps=0.0, uncertainty_buffer_bps=0.0,
        net_expected_edge_bps=0.0, confidence=0.0, invalidation_price=0.0,
        initial_stop_price=0.0, target_reference_price=None,
        exit_profile="dynamic_trend_exit_v1", feature_schema_version="stonkfly_neural_v1",
        feature_snapshot={"stale": False, "checkpoint_hash": "a" * 64},
        evidence_only=True, shadow_only=True,
    )
    evaluation = SignalEvaluation(
        signal_id=identity, admitted=False, decision_code="REJECT_SHADOW_ONLY",
        decision_reasons=("research_shadow_only",), gross_expected_move_bps=0.0,
        expected_cost_bps=0.0, uncertainty_buffer_bps=0.0, net_expected_edge_bps=0.0,
        p0_segment_key="", p0_strict_ev=False, p0_readiness_eligible=False,
        risk_allowed=False, risk_reason="not_evaluated", evaluated_at_ms=1_001_000,
    )
    return signal, evaluation


def readonly_rows(recorder):
    connection = sqlite3.connect(Path(recorder.db_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return connection.execute(
            "SELECT decision_id,readiness_eligible FROM shadow_strategy_predictions ORDER BY decision_id"
        ).fetchall()
    finally:
        connection.close()


@pytest.fixture
def recorder(tmp_path, monkeypatch):
    monkeypatch.setenv(FLAG, "true")
    monkeypatch.setattr(event_bus, "_subscribers", {})
    monkeypatch.setattr(event_bus, "_subscription_keys", set())
    monkeypatch.setattr(event_bus, "_processed_events", deque(maxlen=2000))
    instance = ShadowExcursionRecorder(db_path=str(tmp_path / "research.sqlite"))
    yield instance
    instance.close()


def test_committed_prediction_is_visible_to_subscriber_outside_recorder_lock(recorder):
    signal, evaluation = prediction()
    received = []

    def on_commit(value):
        acquired = recorder._lock.acquire(blocking=False)
        if acquired:
            recorder._lock.release()
        received.append((value, acquired, recorder._conn.in_transaction, readonly_rows(recorder)))

    event_bus.subscribe(EVENT, on_commit)
    assert recorder.record_prediction(signal, evaluation) is True
    assert len(received) == 1
    actual, unlocked, in_transaction, rows = received[0]
    assert actual is signal
    assert unlocked and not in_transaction
    assert rows == [(signal.signal_id, 0)]


def test_duplicate_and_reopened_recorder_do_not_notify_again(recorder, monkeypatch):
    signal, evaluation = prediction()
    publish = Mock()
    monkeypatch.setattr(event_bus, "publish", publish)
    assert recorder.record_prediction(signal, evaluation)
    assert recorder.record_prediction(signal, evaluation) is False
    recorder.close()
    assert recorder.record_prediction(signal, evaluation) is False
    publish.assert_called_once_with(EVENT, signal)
    assert readonly_rows(recorder) == [(signal.signal_id, 0)]


def test_failed_actual_sqlite_commit_rolls_back_and_never_notifies(recorder, monkeypatch):
    # A reader holds a SHARED lock. The writer can INSERT but its COMMIT fails.
    monkeypatch.setenv(FLAG, "false")
    assert recorder.record_prediction(*prediction("previous"))
    monkeypatch.setenv(FLAG, "true")
    publish = Mock()
    monkeypatch.setattr(event_bus, "publish", publish)
    database = recorder._db()
    database.execute("PRAGMA busy_timeout=0")
    statements = []
    database.set_trace_callback(statements.append)
    reader = sqlite3.connect(Path(recorder.db_path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM shadow_strategy_predictions").fetchall()
        with pytest.raises(sqlite3.OperationalError) as failed:
            recorder.record_prediction(*prediction())
        assert failed.value.sqlite_errorcode & 255 == sqlite3.SQLITE_BUSY
        assert any(sql.startswith("INSERT INTO shadow_strategy_predictions") for sql in statements)
        assert "COMMIT" in statements and "ROLLBACK" in statements
        assert not database.in_transaction
    finally:
        reader.rollback()
        reader.close()
        database.set_trace_callback(None)
    publish.assert_not_called()
    assert readonly_rows(recorder) == [("previous", 0)]


@pytest.mark.parametrize("flag", [None, "false", "0", "off", "", "invalid"])
def test_flag_off_records_without_notification(recorder, monkeypatch, flag):
    if flag is None:
        monkeypatch.delenv(FLAG)
    else:
        monkeypatch.setenv(FLAG, flag)
    publish = Mock()
    monkeypatch.setattr(event_bus, "publish", publish)
    assert recorder.record_prediction(*prediction())
    publish.assert_not_called()
    assert readonly_rows(recorder) == [("neural-1", 0)]


@pytest.mark.parametrize("flag", ["true", "1", "YES", " on "])
def test_explicit_flag_values_enable_one_notification(recorder, monkeypatch, flag):
    monkeypatch.setenv(FLAG, flag)
    publish = Mock()
    monkeypatch.setattr(event_bus, "publish", publish)
    signal, evaluation = prediction()
    assert recorder.record_prediction(signal, evaluation)
    publish.assert_called_once_with(EVENT, signal)


def test_external_notification_failure_keeps_committed_evidence_and_logs_only_type(recorder, monkeypatch, caplog):
    signal, evaluation = prediction()
    publish = Mock(side_effect=RuntimeError("private payload must not be logged"))
    monkeypatch.setattr(event_bus, "publish", publish)
    assert recorder.record_prediction(signal, evaluation)
    assert readonly_rows(recorder) == [(signal.signal_id, 0)]
    assert "RESEARCH_PREDICTION_NOTIFICATION_ERROR" in caplog.text
    assert "RuntimeError" in caplog.text
    assert "private payload" not in caplog.text
    assert recorder.record_prediction(signal, evaluation) is False
    publish.assert_called_once_with(EVENT, signal)


def test_subscriber_exception_does_not_invalidate_durable_prediction(recorder):
    received = []

    def broken_subscriber(signal):
        received.append(signal)
        raise RuntimeError("subscriber_failed")

    event_bus.subscribe(EVENT, broken_subscriber)
    signal, evaluation = prediction()
    assert recorder.record_prediction(signal, evaluation)
    assert received == [signal]
    assert readonly_rows(recorder) == [(signal.signal_id, 0)]
    assert recorder.record_prediction(signal, evaluation) is False
    assert received == [signal]


def test_conflicting_prediction_does_not_emit_second_notification(recorder, monkeypatch):
    signal, evaluation = prediction()
    publish = Mock()
    monkeypatch.setattr(event_bus, "publish", publish)
    assert recorder.record_prediction(signal, evaluation)
    with pytest.raises(ValueError, match="conflicting_research_decision"):
        recorder.record_prediction(replace(signal, side="SELL"), evaluation)
    publish.assert_called_once_with(EVENT, signal)
    assert readonly_rows(recorder) == [(signal.signal_id, 0)]
