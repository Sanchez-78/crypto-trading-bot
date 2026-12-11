"""One quota-gated replay path shared by polling, manual flush and shutdown."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.services.v5_legacy_bridge import config
from src.services.v5_legacy_bridge.firebase_writer import V5LegacyFirebaseWriter
from src.services.v5_legacy_bridge.outbox import DurableOutbox
from src.services.v5_legacy_bridge.outbox_flush_worker import OutboxFlushWorker


@pytest.fixture
def replay(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(config, "V5_OUTBOX_DB_PATH", str(tmp_path / "outbox.sqlite"))
    outbox = DurableOutbox()
    client = Mock()
    quota = Mock()
    quota.check_can_write.return_value = SimpleNamespace(allowed=True)
    writer = V5LegacyFirebaseWriter(client, quota, outbox)
    worker = OutboxFlushWorker(outbox, writer)
    yield SimpleNamespace(outbox=outbox, client=client, quota=quota, writer=writer, worker=worker)
    worker.stop()


def rows(outbox):
    with sqlite3.connect(outbox.db_path) as con:
        return con.execute("SELECT * FROM outbox ORDER BY id").fetchall()


def flush(replay, caller, limit=20):
    if caller == "worker":
        return replay.worker._flush_batch(batch_size=limit)
    return replay.writer.flush_outbox(limit=limit)["sent"]


@pytest.mark.parametrize("caller", ["worker", "writer"])
def test_denied_quota_does_not_write_or_consume_retry(replay, caller):
    assert replay.outbox.enqueue("paper_close", "closed-1", {"net_pnl": -1})
    before = rows(replay.outbox)
    replay.quota.check_can_write.return_value = SimpleNamespace(allowed=False)

    assert flush(replay, caller) == 0

    assert rows(replay.outbox) == before
    replay.client.set.assert_not_called()
    replay.client.update.assert_not_called()
    replay.quota.record_write.assert_not_called()


@pytest.mark.parametrize("caller", ["worker", "writer"])
def test_missing_client_keeps_original_durable_row(replay, caller):
    assert replay.outbox.enqueue("paper_open", "open-1", {"trade_id": "open-1"})
    before = rows(replay.outbox)
    replay.writer.firebase_client = None

    assert flush(replay, caller) == 0

    assert rows(replay.outbox) == before
    replay.client.set.assert_not_called()
    replay.quota.check_can_write.assert_not_called()
    replay.quota.record_write.assert_not_called()


@pytest.mark.parametrize("caller", ["worker", "writer"])
@pytest.mark.parametrize("event_type,key,payload,path,kwargs", [
    ("paper_open", "open-id", {"trade_id": "untrusted-payload-id"}, "v5_trades/open-id", {}),
    ("paper_close", "close-id", {"net_pnl": -1}, "v5_trades/close-id", {}),
    ("learning_update", "learning-id", {"segment_pf": 1.2}, "v5_trades/learning-id", {"merge": True}),
    ("dashboard_publish", "dashboard_current", {"state": "current"}, "v5_dashboard/current", {}),
    ("readiness_publish", "readiness_current", {"segment": "other"}, "v5_readiness/current", {}),
    ("quota_publish", "quota-day", {"date": "2026-09-30"}, "v5_quota/2026-09-30", {}),
])
def test_worker_and_manual_flush_preserve_canonical_paths(replay, caller, event_type, key, payload, path, kwargs):
    assert replay.outbox.enqueue(event_type, key, payload)

    assert flush(replay, caller) == 1

    replay.client.set.assert_called_once_with(path, payload, **kwargs)
    replay.client.update.assert_not_called()
    replay.quota.check_can_write.assert_called_once_with(1)
    replay.quota.record_write.assert_called_once_with(1, reason="outbox_replay")
    assert rows(replay.outbox) == []


def test_quota_is_checked_again_before_each_row(replay):
    for key in ("first", "second"):
        assert replay.outbox.enqueue("paper_open", key, {})
    remaining = [1]
    replay.quota.check_can_write.side_effect = lambda n: SimpleNamespace(allowed=remaining[0] >= n)
    replay.quota.record_write.side_effect = lambda n, **kwargs: remaining.__setitem__(0, remaining[0] - n)

    assert replay.worker._flush_batch() == 1

    assert replay.client.set.call_count == 1
    pending = replay.outbox.get_pending()
    assert len(pending) == 1 and pending[0].idempotency_key == "second"
    assert pending[0].retry_count == 0 and pending[0].error is None


def test_concurrent_worker_and_manual_flush_send_each_row_once(replay, monkeypatch):
    assert replay.outbox.enqueue("paper_open", "once", {})
    entered_write = threading.Event()
    release_write = threading.Event()
    second_selection = threading.Event()
    selections = []
    original_get_pending = replay.outbox.get_pending

    def get_pending(*args, **kwargs):
        selections.append(1)
        if len(selections) == 2:
            second_selection.set()
        return original_get_pending(*args, **kwargs)

    def write(*args, **kwargs):
        entered_write.set()
        assert release_write.wait(3)

    monkeypatch.setattr(replay.outbox, "get_pending", get_pending)
    replay.client.set.side_effect = write
    with ThreadPoolExecutor(max_workers=2) as pool:
        background = pool.submit(replay.worker._flush_batch)
        try:
            assert entered_write.wait(2)
            manual = pool.submit(replay.writer.flush_outbox)
            assert not second_selection.wait(0.2), "second caller selected an unacknowledged batch"
        finally:
            release_write.set()
        assert background.result(timeout=2) == 1
        assert manual.result(timeout=2)["sent"] == 0

    replay.client.set.assert_called_once_with("v5_trades/once", {})
    assert rows(replay.outbox) == []


def test_shutdown_does_not_start_another_flush(replay):
    assert replay.outbox.enqueue("paper_close", "in-flight", {})
    entered_write = threading.Event()
    release_write = threading.Event()

    def write(*args, **kwargs):
        entered_write.set()
        assert release_write.wait(3)

    replay.client.set.side_effect = write
    replay.worker.start()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            assert entered_write.wait(2)
            stopping = pool.submit(replay.worker.stop)
            assert replay.worker._stop_event.wait(2)
        finally:
            release_write.set()
        stopping.result(timeout=2)

    assert not replay.worker.running
    assert not replay.worker._thread.is_alive()
    replay.client.set.assert_called_once_with("v5_trades/in-flight", {})
    assert rows(replay.outbox) == []


def test_exhausted_rows_remain_unchanged(replay):
    for count in (config.OUTBOX_MAX_RETRIES, config.OUTBOX_MAX_RETRIES + 1):
        key = f"exhausted-{count}"
        assert replay.outbox.enqueue("paper_close", key, {"net_pnl": -count})
        with sqlite3.connect(replay.outbox.db_path) as con:
            con.execute("UPDATE outbox SET retry_count=?,next_retry_at=?,error=? WHERE idempotency_key=?",
                        (count, "2000-01-01T00:00:00", "original failure", key))
    before = rows(replay.outbox)

    assert replay.worker._flush_batch() == 0
    assert replay.writer.flush_outbox()["sent"] == 0

    assert rows(replay.outbox) == before
    replay.client.set.assert_not_called()
    replay.quota.record_write.assert_not_called()


def test_actual_write_failure_consumes_only_one_retry(replay):
    assert replay.outbox.enqueue("paper_close", "retry", {})
    replay.client.set.side_effect = ConnectionError("fixture connection error")

    assert replay.worker._flush_batch() == 0
    assert replay.writer.flush_outbox()["sent"] == 0

    kept = rows(replay.outbox)
    assert len(kept) == 1 and kept[0][4] == 1
    assert kept[0][5] is not None and kept[0][6] == "fixture connection error"
    replay.client.set.assert_called_once()
    replay.quota.record_write.assert_not_called()
