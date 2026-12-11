"""Local quota heartbeat remains fresh without Firestore read traffic."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import threading
import time as real_time
from types import SimpleNamespace

import pytest

from src.services import firebase_client as fc


@pytest.fixture
def heartbeat(tmp_path, monkeypatch):
    clock = SimpleNamespace(wall=1_790_316_115.0, mono=100.0)
    monkeypatch.setattr(fc, "time", SimpleNamespace(
        time=lambda: clock.wall, monotonic=lambda: clock.mono,
        strftime=real_time.strftime, gmtime=real_time.gmtime,
    ))
    path = tmp_path / "quota_attribution_snapshot.json"
    monkeypatch.setattr(fc, "_QUOTA_ATTRIBUTION_FILE", str(path))
    monkeypatch.setattr(fc, "_QUOTA_LOCK", threading.RLock())
    monkeypatch.setattr(fc, "_ATTRIBUTION_WRITE_LOCK", threading.Lock())
    monkeypatch.setattr(fc, "_LAST_ATTRIBUTION_SNAPSHOT_ATTEMPT_MONOTONIC", None)
    monkeypatch.setattr(fc, "_LAST_ATTRIBUTION_LOG_TS", 0.0)
    monkeypatch.setattr(fc, "_QUOTA_READS", 100)
    monkeypatch.setattr(fc, "_QUOTA_WRITES", 0)
    monkeypatch.setattr(fc, "_QUOTA_MAX_READS", 50_000)
    monkeypatch.setattr(fc, "_QUOTA_MAX_WRITES", 20_000)
    monkeypatch.setattr(fc, "_READ_ATTRIBUTION", {"load_history": 100})
    monkeypatch.setattr(fc, "_PREV_WINDOW_READ_ATTRIBUTION", {})
    monkeypatch.setattr(fc, "_reset_quota_if_new_day", lambda: pytest.fail("heartbeat must not reset quota"))
    class NoFirestore:
        def __getattr__(self, name):
            pytest.fail("heartbeat must not access Firestore")
    monkeypatch.setattr(fc, "db", NoFirestore())
    return clock, path


def advance(clock, seconds):
    clock.wall += seconds
    clock.mono += seconds


def test_snapshot_refreshes_after_writes_without_any_new_read(heartbeat):
    clock, path = heartbeat
    assert fc.refresh_quota_snapshot()
    old = path.read_bytes()
    fc._record_write(7)
    advance(clock, 299)
    assert not fc.refresh_quota_snapshot()
    assert path.read_bytes() == old
    advance(clock, 1)
    assert fc.refresh_quota_snapshot()
    snapshot = json.loads(path.read_text())
    assert snapshot["reads"] == 100
    assert snapshot["writes"] == 7
    assert snapshot["generated_at_epoch"] == clock.wall
    assert snapshot["read_attribution"] == {"load_history": 100}


def test_idle_heartbeat_does_not_change_counters_limits_or_attribution(heartbeat):
    clock, path = heartbeat
    for _ in range(4):
        assert fc.refresh_quota_snapshot()
        assert json.loads(path.read_text())["generated_at_epoch"] == clock.wall
        advance(clock, 300)
    assert (fc._QUOTA_READS, fc._QUOTA_WRITES) == (100, 0)
    assert (fc._QUOTA_MAX_READS, fc._QUOTA_MAX_WRITES) == (50_000, 20_000)
    assert fc._READ_ATTRIBUTION == {"load_history": 100}


def test_read_traffic_and_heartbeat_share_the_periodic_write_limit(heartbeat):
    clock, path = heartbeat
    assert fc.refresh_quota_snapshot()
    old = path.read_bytes()
    fc._record_read(1, label="test_read")
    assert path.read_bytes() == old
    advance(clock, 300)
    fc._record_read(1, label="test_read")
    assert json.loads(path.read_text())["reads"] == 102
    assert not fc.refresh_quota_snapshot()


def test_429_snapshot_bypasses_periodic_limit(heartbeat):
    clock, path = heartbeat
    assert fc.refresh_quota_snapshot()
    advance(clock, 1)
    fc._QUOTA_READS = fc._QUOTA_MAX_READS
    assert fc._persist_attribution_snapshot(reason="quota_429:read")
    snapshot = json.loads(path.read_text())
    assert snapshot["reads"] == 50_000
    assert snapshot["reason"] == "quota_429:read"
    assert not fc.refresh_quota_snapshot()


def test_failed_replace_preserves_snapshot_and_throttles_retry(heartbeat, monkeypatch):
    clock, path = heartbeat
    assert fc.refresh_quota_snapshot()
    old = path.read_bytes()
    original_replace = fc.os.replace
    calls = []
    def fail(*args):
        calls.append(args)
        raise OSError("simulated disk failure")
    monkeypatch.setattr(fc.os, "replace", fail)
    advance(clock, 300)
    assert not fc.refresh_quota_snapshot()
    assert path.read_bytes() == old
    assert not list(path.parent.glob(".quota-attribution-*"))
    assert not fc.refresh_quota_snapshot()
    assert len(calls) == 1
    assert (fc._QUOTA_READS, fc._QUOTA_WRITES) == (100, 0)
    monkeypatch.setattr(fc.os, "replace", original_replace)
    advance(clock, 300)
    assert fc.refresh_quota_snapshot()


def test_concurrent_periodic_callers_write_only_once(heartbeat):
    _, path = heartbeat
    start = threading.Barrier(8)
    def tick():
        start.wait(timeout=5)
        return fc.refresh_quota_snapshot()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: tick(), range(8)))
    assert results.count(True) == 1
    assert json.loads(path.read_text())["reads"] == 100


def test_429_cannot_be_overwritten_by_an_older_periodic_capture(heartbeat, monkeypatch):
    _, path = heartbeat
    entered_replace, release_replace = threading.Event(), threading.Event()
    original_replace = fc.os.replace
    temporary_names = []
    def delay_first(source, destination):
        temporary_names.append(source)
        if len(temporary_names) == 1:
            entered_replace.set()
            assert release_replace.wait(timeout=5)
        original_replace(source, destination)
    monkeypatch.setattr(fc.os, "replace", delay_first)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(fc.refresh_quota_snapshot)
        assert entered_replace.wait(timeout=5)
        # Disk I/O does not hold the accounting lock.
        assert fc._QUOTA_LOCK.acquire(timeout=1)
        try:
            fc._QUOTA_READS = fc._QUOTA_MAX_READS
        finally:
            fc._QUOTA_LOCK.release()
        last = pool.submit(fc._persist_attribution_snapshot, "quota_429:read")
        release_replace.set()
        assert first.result(timeout=5) and last.result(timeout=5)
    snapshot = json.loads(path.read_text())
    assert snapshot["reads"] == 50_000
    assert snapshot["reason"] == "quota_429:read"
    assert len(set(temporary_names)) == 2
    assert not list(path.parent.glob(".quota-attribution-*"))


@pytest.mark.skipif(os.name != "posix", reason="POSIX file mode contract")
def test_atomic_snapshot_remains_group_readable(heartbeat):
    _, path = heartbeat
    assert fc.refresh_quota_snapshot()
    assert path.stat().st_mode & 0o777 == 0o640
