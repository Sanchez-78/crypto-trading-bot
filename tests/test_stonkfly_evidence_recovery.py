"""Bounded research persistence recovery, using temporary real SQLite databases."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from types import SimpleNamespace

import pytest

from src.services.shadow_excursion_recorder import ShadowExcursionRecorder
from src.services.stonkfly.config import StonkflyConfig
from src.services.stonkfly.runtime import StonkflyRuntime


def recorder(tmp_path, **kwargs):
    return ShadowExcursionRecorder(db_path=str(tmp_path / "evidence.sqlite"), horizon_s=1,
                                   source="stonkfly_frozen_v1", **kwargs)


def begin_path(rec, *, features=None):
    rec.record_signal("decision-1", "BTCUSDT", "OBSERVE", "SIDEWAYS", 1000, 100, features=features)
    rec.on_tick("BTCUSDT", 100, 1000)
    rec.on_tick("BTCUSDT", 101, 1900)


def error(code, name):
    exc = sqlite3.OperationalError("private path / secret diagnostic must not leak")
    exc.sqlite_errorcode = code
    exc.sqlite_errorname = name
    return exc


def test_existing_recorders_keep_original_timeout_and_no_python_retry(tmp_path):
    rec = recorder(tmp_path)
    assert rec._db().execute("PRAGMA busy_timeout").fetchone()[0] == 10000
    assert rec._db().execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert rec._write_retry_budget_seconds == 0
    assert rec.write_retries_total == 0
    rec.close()


@pytest.mark.parametrize("budget", [-1, 1.01, float("nan"), float("inf"), True])
def test_retry_budget_is_bounded(tmp_path, budget):
    with pytest.raises(ValueError):
        recorder(tmp_path, write_retry_budget_seconds=budget)


def test_actual_sqlite_busy_recovers_same_observation_without_reingesting_ticks(tmp_path, monkeypatch):
    rec = recorder(tmp_path, write_retry_budget_seconds=1)
    db = rec._db()
    assert db.execute("PRAGMA busy_timeout").fetchone()[0] == 50
    original_mode = db.execute("PRAGMA journal_mode").fetchone()[0]
    begin_path(rec)
    locked, released = threading.Event(), threading.Event()
    failures = []
    def hold_write_lock():
        try:
            with sqlite3.connect(rec.db_path) as locker:
                locker.execute("BEGIN EXCLUSIVE")
                locked.set()
                released.wait(2)
                locker.rollback()
        except BaseException as exc:
            failures.append(exc)
            locked.set()
    worker = threading.Thread(target=hold_write_lock)
    real_sleep = time.sleep
    def retry_pause(seconds):
        # Release only after SQLite has actually returned BUSY and rollback has
        # completed; scheduling variability cannot turn this into a no-retry test.
        assert rec.write_retries_total > 0
        released.set()
        real_sleep(seconds)
    monkeypatch.setattr("src.services.shadow_excursion_recorder.time.sleep", retry_pause)
    worker.start()
    try:
        assert locked.wait(2)
        rec.on_tick("BTCUSDT", 999, 2000)
    finally:
        released.set()
        worker.join(2)
    assert not failures and not worker.is_alive()
    assert rec.write_retries_total > 0
    assert rec.active_count == 0
    rows = db.execute("SELECT observation_id,sample_count,data_quality FROM shadow_excursion_observations").fetchall()
    assert rows == [("decision-1", 2, "ok")]
    assert db.execute("SELECT sample_count FROM shadow_path_1s").fetchall() == [(2,)]
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == original_mode
    rec.on_tick("BTCUSDT", 999, 2001)
    assert db.execute("SELECT COUNT(*) FROM shadow_excursion_observations").fetchone()[0] == 1
    rec.close()


def test_busy_deadline_is_short_and_keeps_uncommitted_observer(tmp_path):
    rec = recorder(tmp_path, write_retry_budget_seconds=0.16)
    rec._db()
    begin_path(rec)
    with sqlite3.connect(rec.db_path) as locker:
        locker.execute("BEGIN EXCLUSIVE")
        started = time.monotonic()
        with pytest.raises(sqlite3.OperationalError) as failed:
            rec.on_tick("BTCUSDT", 101, 2000)
        elapsed = time.monotonic() - started
        assert failed.value.sqlite_errorcode & 255 == sqlite3.SQLITE_BUSY
        assert elapsed < 0.8
        assert rec.active_count == 1
        locker.rollback()
    assert rec.sweep_expired(2001) == 1
    assert rec._db().execute("SELECT COUNT(*) FROM shadow_excursion_observations").fetchone()[0] == 1
    rec.close()


@pytest.mark.parametrize("code,name", [(sqlite3.SQLITE_LOCKED, "SQLITE_LOCKED"),
                                      (sqlite3.SQLITE_BUSY | (2 << 8), "SQLITE_BUSY_SNAPSHOT")])
def test_retry_rolls_back_partial_transaction_before_same_id_write(tmp_path, code, name):
    rec = recorder(tmp_path, write_retry_budget_seconds=0.5)
    db = rec._db()
    db.execute("CREATE TABLE audit_retry (id TEXT PRIMARY KEY)")
    attempts = []
    def write(conn):
        # Would violate the primary key on retry if the first insert survived.
        conn.execute("INSERT INTO audit_retry VALUES ('same-id')")
        attempts.append(1)
        if len(attempts) == 1:
            raise error(code, name)
        return "committed"
    with rec._lock:
        assert rec._write_transaction(write) == "committed"
    assert len(attempts) == 2
    assert db.execute("SELECT * FROM audit_retry").fetchall() == [("same-id",)]
    assert not db.in_transaction
    rec.close()


@pytest.mark.parametrize("exc", [error(sqlite3.SQLITE_IOERR, "SQLITE_IOERR"),
                                error(sqlite3.SQLITE_CORRUPT, "SQLITE_CORRUPT"),
                                sqlite3.OperationalError("database is locked")])
def test_nontransient_or_unclassified_error_is_not_retried(tmp_path, exc):
    rec = recorder(tmp_path, write_retry_budget_seconds=1)
    attempts = []
    def fail(conn):
        attempts.append(1)
        raise exc
    with rec._lock, pytest.raises(sqlite3.OperationalError):
        rec._write_transaction(fail)
    assert len(attempts) == 1 and rec.write_retries_total == 0
    rec.close()


@pytest.mark.parametrize("sqlite_wal", [False, True])
def test_actual_sqlite_full_is_not_retried_or_partially_persisted(tmp_path, sqlite_wal):
    rec = recorder(tmp_path, write_retry_budget_seconds=1, sqlite_wal=sqlite_wal)
    db = rec._db()
    pages = db.execute("PRAGMA page_count").fetchone()[0]
    db.execute("PRAGMA max_page_count=" + str(pages))
    begin_path(rec, features={"fixture_blob": "x" * 100_000})
    with pytest.raises(sqlite3.OperationalError) as failed:
        rec.on_tick("BTCUSDT", 101, 2000)
    assert failed.value.sqlite_errorcode == sqlite3.SQLITE_FULL
    assert rec.write_retries_total == 0 and rec.active_count == 1
    assert not db.in_transaction
    for table in ("shadow_excursion_observations", "shadow_path_1s", "shadow_first_crossing"):
        assert db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] == 0
    rec.close()


def test_loss_detected_during_transaction_marks_path_before_commit(tmp_path):
    probes = []
    def dropped():
        probes.append(1)
        return len(probes) >= 2
    rec = recorder(tmp_path, write_retry_budget_seconds=1, data_loss_check=dropped)
    begin_path(rec)
    rec.on_tick("BTCUSDT", 101, 2000)
    quality, metadata = rec._db().execute("SELECT data_quality,features_json FROM shadow_excursion_observations").fetchone()
    assert quality == "dropped"
    assert json.loads(metadata)["market_data_dropped"] is True
    rec.close()


def test_runtime_evidence_failure_preserves_diagnostic_and_never_flush_retries_full(caplog):
    calls = []
    def fail(*args):
        calls.append("tick")
        raise error(sqlite3.SQLITE_FULL, "SQLITE_FULL")
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._metrics["stonkfly_enabled"] = True
    runtime._recorder = SimpleNamespace(on_tick=fail,
        mark_data_loss=lambda: calls.append("loss"), close=lambda: calls.append("close"),
        flush_all=lambda *args: pytest.fail("FULL retried by shutdown flush"), write_retries_total=0)
    runtime._ticks.put(("BTCUSDT", 100, 1000, None, None))
    runtime._record_ticks()
    metrics = runtime.metrics()
    assert calls == ["tick", "loss", "close"]
    assert runtime._stop.is_set() and not metrics["stonkfly_enabled"]
    assert metrics["stonkfly_status"] == "evidence_error:OperationalError"
    assert metrics["stonkfly_last_error_sqlite_code"] == sqlite3.SQLITE_FULL
    assert metrics["stonkfly_last_error_sqlite_name"] == "SQLITE_FULL"
    assert metrics["stonkfly_last_error_phase"] == "path_tick"
    assert metrics["stonkfly_last_error_epoch"] > 0
    assert metrics["stonkfly_evidence_errors_total"] == 1
    assert "private path" not in caplog.text and "secret" not in json.dumps(metrics)
    assert "sqlite_code=13" in caplog.text


@pytest.mark.parametrize("code,name", [(True, "SQLITE_FULL\nsecret"), (float("nan"), [1]),
                                      (-1, "private path"), (2**100, "SQLITE_" + "X"*100)])
def test_error_metadata_is_bounded_json_scalars_without_arbitrary_messages(code, name):
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._record_evidence_error(error(code, name), "untrusted phase")
    metrics = runtime.metrics()
    assert metrics["stonkfly_last_error_sqlite_code"] is None
    assert metrics["stonkfly_last_error_sqlite_name"] is None
    assert metrics["stonkfly_last_error_phase"] == "unknown"
    assert len(json.dumps(metrics, allow_nan=False)) < 4096


@pytest.mark.parametrize("during_receive", [False, True])
def test_prediction_failure_prevents_evidence_flush_retry(during_receive):
    calls = []
    runtime = StonkflyRuntime(StonkflyConfig())
    runtime._recorder = SimpleNamespace(
        mark_data_loss=lambda: calls.append("loss"), close=lambda: calls.append("close"),
        flush_all=lambda *args: pytest.fail("prediction FULL was retried by path flush"),
        on_tick=lambda *args: pytest.fail("tick processed after prediction failure"), write_retries_total=0)
    def fail_prediction():
        runtime._record_evidence_error(error(sqlite3.SQLITE_FULL, "SQLITE_FULL"), "prediction_write")
        return ("BTCUSDT", 100, 1000, None, None)
    if during_receive:
        runtime._ticks = SimpleNamespace(get=lambda **kwargs: fail_prediction())
    else:
        fail_prediction()
    runtime._record_ticks()
    assert calls == ["loss", "close"]
    assert runtime.metrics()["stonkfly_last_error_phase"] == "prediction_write"


def test_failed_schema_initialization_does_not_cache_partial_connection(tmp_path, monkeypatch):
    rec = recorder(tmp_path, write_retry_budget_seconds=0.2)
    calls = []
    class Connection:
        def executescript(self, sql):
            raise error(sqlite3.SQLITE_FULL, "SQLITE_FULL")
        def close(self):
            calls.append("close")
    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kwargs: Connection())
    with pytest.raises(sqlite3.OperationalError):
        rec._db()
    assert rec._conn is None and calls == ["close"]


@pytest.mark.parametrize("value", [None, 0, 1, "true"])
def test_wal_opt_in_requires_boolean(tmp_path, value):
    with pytest.raises(ValueError, match="invalid_shadow_sqlite_wal"):
        recorder(tmp_path, sqlite_wal=value)


def test_unavailable_wal_fails_closed_without_partial_cached_connection():
    # SQLite memory DBs genuinely cannot enter WAL; no fake connection or code.
    rec = ShadowExcursionRecorder(db_path=":memory:", sqlite_wal=True,
                                  write_retry_budget_seconds=0.2)
    with pytest.raises(sqlite3.OperationalError, match="shadow_wal_unavailable"):
        rec._db()
    assert rec._conn is None and rec.write_retries_total == 0


@pytest.mark.parametrize("sqlite_wal", [False, True])
def test_long_read_snapshot_blocks_delete_but_not_wal_atomic_path_commit(tmp_path, sqlite_wal):
    rec = ShadowExcursionRecorder(db_path=str(tmp_path / "evidence.sqlite"), horizon_s=600,
                                  source="stonkfly_frozen_v1",
                                  write_retry_budget_seconds=0.16, sqlite_wal=sqlite_wal)
    db = rec._db()
    assert db.execute("PRAGMA journal_mode").fetchone()[0] == ("wal" if sqlite_wal else "delete")
    assert db.execute("PRAGMA synchronous").fetchone()[0] == 2  # FULL
    with db:
        db.execute("CREATE TABLE historical_evidence (payload BLOB NOT NULL)")
        db.execute("INSERT INTO historical_evidence VALUES (?)", (b"preserve-all-history",))
    rec.record_signal("decision-1", "BTCUSDT", "OBSERVE", "SIDEWAYS", 1000, 100)
    for second in range(600):
        rec.on_tick("BTCUSDT", 101, 1000 + second * 1000)
    tables = ("shadow_excursion_observations", "shadow_path_1s", "shadow_first_crossing")
    def counts(connection):
        return tuple(connection.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] for table in tables)
    # A separate real read-only connection holds a SHARED/snapshot transaction
    # until after the writer attempt; no release in a retry hook can hide failure.
    reader = sqlite3.connect((tmp_path / "evidence.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        reader.execute("BEGIN")
        assert reader.execute("SELECT payload FROM historical_evidence").fetchone() == (b"preserve-all-history",)
        started = time.monotonic()
        if sqlite_wal:
            rec.on_tick("BTCUSDT", 999, 601000)
            assert rec.active_count == 0 and rec.write_retries_total == 0
            assert counts(db) == (1, 600, len(rec.ladder))
        else:
            with pytest.raises(sqlite3.OperationalError) as failed:
                rec.on_tick("BTCUSDT", 999, 601000)
            assert failed.value.sqlite_errorcode & 255 == sqlite3.SQLITE_BUSY
            assert rec.active_count == 1 and rec.write_retries_total > 0
            assert counts(db) == (0, 0, 0)  # failed commit rolled back all 3 tables
        assert time.monotonic() - started < 1.5
        assert not db.in_transaction
        assert counts(reader) == (0, 0, 0)  # old read snapshot never sees a partial path
        reader.rollback()
        if not sqlite_wal:
            assert rec.sweep_expired(601001) == 1
        assert counts(reader) == (1, 600, len(rec.ladder))
        assert db.execute("SELECT payload FROM historical_evidence").fetchone() == (b"preserve-all-history",)
    finally:
        reader.close()
        rec.close()
    # Restart/default clients retain both persisted history and the database mode.
    reopened = recorder(tmp_path)
    try:
        assert counts(reopened._db()) == (1, 600, len(reopened.ladder))
        assert reopened._db().execute("PRAGMA journal_mode").fetchone()[0] == ("wal" if sqlite_wal else "delete")
        assert reopened._db().execute("SELECT payload FROM historical_evidence").fetchone() == (b"preserve-all-history",)
    finally:
        reopened.close()


def test_wal_migration_preserves_existing_delete_history(tmp_path):
    original = recorder(tmp_path)
    begin_path(original)
    original.on_tick("BTCUSDT", 999, 2000)
    tables = ("shadow_excursion_observations", "shadow_path_1s", "shadow_first_crossing")
    before = {name: original._db().execute("SELECT * FROM " + name).fetchall() for name in tables}
    original.close()
    migrated = recorder(tmp_path, sqlite_wal=True)
    try:
        assert migrated._db().execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert {name: migrated._db().execute("SELECT * FROM " + name).fetchall() for name in tables} == before
    finally:
        migrated.close()


def test_busy_wal_migration_preserves_history_and_can_be_reopened_after_reader_closes(tmp_path):
    original = recorder(tmp_path)
    begin_path(original)
    original.on_tick("BTCUSDT", 999, 2000)
    expected = original._db().execute("SELECT * FROM shadow_excursion_observations").fetchall()
    original.close()
    reader = sqlite3.connect((tmp_path / "evidence.sqlite").as_uri() + "?mode=ro", uri=True)
    migrated = recorder(tmp_path, sqlite_wal=True, write_retry_budget_seconds=0.2)
    try:
        reader.execute("BEGIN")
        assert reader.execute("SELECT * FROM shadow_excursion_observations").fetchall() == expected
        with pytest.raises(sqlite3.OperationalError) as failed:
            migrated._db()
        assert failed.value.sqlite_errorcode & 255 == sqlite3.SQLITE_BUSY
        assert migrated._conn is None
        assert reader.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert reader.execute("SELECT * FROM shadow_excursion_observations").fetchall() == expected
        reader.rollback()
        assert migrated._db().execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert migrated._db().execute("SELECT * FROM shadow_excursion_observations").fetchall() == expected
    finally:
        reader.close()
        migrated.close()


@pytest.mark.parametrize("sqlite_wal", [False, True])
def test_coupled_path_tables_rollback_when_final_table_write_fails(tmp_path, sqlite_wal):
    rec = recorder(tmp_path, write_retry_budget_seconds=0.2, sqlite_wal=sqlite_wal)
    db = rec._db()
    db.execute("CREATE TRIGGER fixture_reject_crossing BEFORE INSERT ON shadow_first_crossing "
               "BEGIN SELECT RAISE(ABORT, 'fixture_crossing_failure'); END")
    begin_path(rec)
    with pytest.raises(sqlite3.IntegrityError, match="fixture_crossing_failure"):
        rec.on_tick("BTCUSDT", 999, 2000)
    assert not db.in_transaction and rec.active_count == 1 and rec.write_retries_total == 0
    for table in ("shadow_excursion_observations", "shadow_path_1s", "shadow_first_crossing"):
        assert db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] == 0
    db.execute("DROP TRIGGER fixture_reject_crossing")
    assert rec.sweep_expired(2001) == 1
    assert db.execute("SELECT sample_count FROM shadow_excursion_observations").fetchall() == [(2,)]
    assert db.execute("SELECT sample_count FROM shadow_path_1s").fetchall() == [(2,)]
    assert db.execute("SELECT COUNT(*) FROM shadow_first_crossing").fetchone()[0] == len(rec.ladder)
    rec.close()
