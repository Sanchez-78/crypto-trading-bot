"""Actual broker entry retries, including durable restart and close boundaries."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
from unittest.mock import Mock

import pytest

from src.services.paper_close_journal import PaperCloseJournal


@pytest.fixture
def broker(monkeypatch, tmp_path, broker_with_admitted_strategy):
    from src.services import local_persistent_cache as cache
    pte = broker_with_admitted_strategy
    monkeypatch.setattr(cache, "LOCAL_DB_PATH", str(tmp_path / "cache.sqlite"))
    cache._init_db()
    # Prove decision deduplication independently of exposure caps and cooldowns.
    monkeypatch.setattr(pte, "_check_exploration_exposure_caps", lambda *_: None)
    monkeypatch.setattr(pte, "_get_v5_bridge", Mock(return_value=None))
    monkeypatch.setattr(pte, "record_paper_entry", Mock())
    monkeypatch.setattr(pte, "_apply_paper_close_effects", Mock())
    monkeypatch.setattr(pte, "_is_stale_paper_position", lambda *_: (False, ""))
    return pte


def book(pte, decision_id="bar-123", namespace="strategy-v1", **overrides):
    signal = {"symbol": "ETHUSDT", "action": "BUY", "regime": "BULL_TREND",
              "ev": 0.1, "score": 0.25, "decision_id": decision_id,
              "decision_namespace": namespace, **overrides}
    return pte.open_paper_position(signal, 100, time.time(), "RDE_TAKE", extra={
        "paper_source": "strict_take", "training_bucket": "A_STRICT_TAKE",
    })


def restart(pte):
    pte._POSITIONS.clear()
    pte._CLOSED_TRADES_THIS_SESSION.clear()
    pte._PAPER_STATE_INITIALIZED = False
    pte._PAPER_STATE_STATUS = "UNINITIALIZED"
    return pte.initialize_paper_trade_executor()


def test_sequential_repeat_uses_one_trade_id_without_repeated_open_effects(broker):
    first = book(broker)
    second = book(broker)
    assert first["status"] == "opened"
    assert second["reason"] == "duplicate_decision"
    assert second["trade_id"] == first["trade_id"]
    assert len(broker.get_paper_open_positions()) == 1
    saved = json.loads(open(broker._STATE_FILE).read())[first["trade_id"]]
    assert saved["decision_id"] == "bar-123"
    assert saved["decision_namespace"] == "strategy-v1"
    broker.record_paper_entry.assert_called_once()
    broker._get_v5_bridge.assert_called_once()


def test_two_concurrent_callbacks_cannot_both_claim_same_decision(broker, monkeypatch):
    size = broker._calculate_dynamic_position_size
    barrier = threading.Barrier(2)
    def synchronized_size(signal):
        barrier.wait(timeout=5)
        return size(signal)
    monkeypatch.setattr(broker, "_calculate_dynamic_position_size", synchronized_size)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: book(broker), range(2)))
    assert sorted(result["status"] for result in results) == ["blocked", "opened"]
    assert len({result["trade_id"] for result in results}) == 1
    assert len(broker.get_paper_open_positions()) == 1
    broker.record_paper_entry.assert_called_once()


def test_restart_does_not_forget_open_decision(broker):
    first = book(broker)
    assert restart(broker)
    duplicate = book(broker)
    assert duplicate["reason"] == "duplicate_decision"
    assert duplicate["trade_id"] == first["trade_id"]
    broker.record_paper_entry.assert_called_once()


def test_close_then_restart_cannot_reopen_same_decision(broker):
    first = book(broker)
    closed = broker.close_paper_position(first["trade_id"], 101, time.time(), "TP")
    assert closed["decision_id"] == "bar-123"
    assert broker.close_paper_position(first["trade_id"], 101, time.time(), "TP") is None
    assert restart(broker)
    assert not broker.get_paper_open_positions()
    assert book(broker)["reason"] == "duplicate_decision"
    broker.record_paper_entry.assert_called_once()
    broker._apply_paper_close_effects.assert_called_once()


def test_prepared_close_before_cache_ack_also_prevents_reopening(broker, monkeypatch):
    first = book(broker)
    acknowledgement = PaperCloseJournal.cache_written
    monkeypatch.setattr(PaperCloseJournal, "cache_written", Mock(side_effect=SystemExit("crash after cache commit")))
    with pytest.raises(SystemExit):
        broker.close_paper_position(first["trade_id"], 101, time.time(), "TP")
    assert broker._paper_close_journal().get(first["trade_id"])["stage"] == "prepared"
    monkeypatch.setattr(PaperCloseJournal, "cache_written", acknowledgement)
    assert restart(broker)
    assert book(broker)["reason"] == "duplicate_decision"
    broker._apply_paper_close_effects.assert_called_once()
    broker.record_paper_entry.assert_called_once()


def test_failed_position_write_does_not_consume_decision(broker, monkeypatch):
    replace = broker.os.replace
    monkeypatch.setattr(broker.os, "replace", Mock(side_effect=OSError("disk full")))
    assert book(broker)["reason"] == "paper_state_save_failed"
    assert not broker.get_paper_open_positions()
    broker.record_paper_entry.assert_not_called()
    monkeypatch.setattr(broker.os, "replace", replace)
    assert restart(broker)
    assert book(broker)["status"] == "opened"
    assert book(broker)["reason"] == "duplicate_decision"
    broker.record_paper_entry.assert_called_once()


def test_crash_after_position_commit_before_return_does_not_create_second_trade(broker, monkeypatch):
    save = broker._require_paper_state_save
    def crash_after_save():
        save()
        raise SystemExit("crash before open notification")
    monkeypatch.setattr(broker, "_require_paper_state_save", crash_after_save)
    with pytest.raises(SystemExit):
        book(broker)
    monkeypatch.setattr(broker, "_require_paper_state_save", save)
    assert restart(broker)
    assert len(broker.get_paper_open_positions()) == 1
    assert book(broker)["reason"] == "duplicate_decision"
    broker.record_paper_entry.assert_not_called()


def test_unavailable_close_history_fails_closed_before_position_creation(broker, monkeypatch):
    monkeypatch.setattr(PaperCloseJournal, "closed_ids", Mock(side_effect=OSError("journal unavailable")))
    assert book(broker)["reason"] == "paper_decision_state_unavailable"
    assert not broker.get_paper_open_positions()
    assert broker._PAPER_STATE_STATUS == "FAILED"
    broker.record_paper_entry.assert_not_called()


def test_new_decisions_and_distinct_namespaces_are_independent(broker):
    assert book(broker, "bar-123", "strategy-v1")["status"] == "opened"
    assert book(broker, "bar-124", "strategy-v1")["status"] == "opened"
    assert book(broker, "bar-123", "other-v1")["status"] == "opened"
    assert len(broker.get_paper_open_positions()) == 3


@pytest.mark.parametrize("bad", [None, "", "   ", 123, "x" * 513])
def test_supplied_invalid_decision_id_cannot_fall_back_to_random_uuid(broker, bad):
    assert book(broker, decision_id=bad)["reason"] == "invalid_decision_identity"
    assert not broker.get_paper_open_positions()


def test_existing_signal_trade_id_alias_is_stable(broker):
    def alias_book():
        return broker.open_paper_position(
            {"symbol": "ETHUSDT", "action": "BUY", "regime": "BULL_TREND", "ev": .1, "trade_id": "old-signal"},
            100, time.time(), extra={"strategy_id": "trend", "strategy_version": "1"})
    first = alias_book()
    second = alias_book()
    assert first["status"] == "opened"
    assert second["reason"] == "duplicate_decision"
    assert first["trade_id"] == second["trade_id"]


def test_shadow_guard_precedes_identity_or_journal_operations(broker, monkeypatch):
    lookup = Mock(side_effect=AssertionError("shadow must not reach journal"))
    monkeypatch.setattr(PaperCloseJournal, "closed_ids", lookup)
    result = book(broker, source="stonkfly_frozen_v1", decision_id=None)
    assert result["reason"] == "research_shadow_only"
    lookup.assert_not_called()
    broker.record_paper_entry.assert_not_called()
