"""Durable paper-close results and explicit recovery of interrupted delivery.

The journal is the authority for whether a position has closed. Cache projection
is safe to retry by trade_id. Legacy learning hooks are not transactional: an
interrupted hook batch must be reviewed, never blindly replayed as a new close.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import fields, is_dataclass
import json
from pathlib import Path
import sqlite3
import time


class CloseJournalError(RuntimeError):
    pass


class CloseDeliveryUncertain(CloseJournalError):
    pass


def _json_metadata(value):
    """Preserve runtime dataclass fields without relaxing JSON numeric safety.

    Dynamic exits retain TrendFeatures in the position. Snapshot that evidence as
    a plain object; never stringify unknown objects or coerce Decimal to float.
    Nested values still pass through the standard encoder and allow_nan=False.
    """
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


class PaperCloseJournal:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def _connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS paper_close_journal (
                    trade_id TEXT PRIMARY KEY,
                    closed_trade TEXT NOT NULL,
                    position TEXT NOT NULL,
                    pnl TEXT NOT NULL,
                    stage TEXT NOT NULL CHECK(stage IN
                        ('prepared', 'effects_started', 'done', 'uncertain')),
                    cache_done INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        entry = dict(row)
        for key in ("closed_trade", "position", "pnl"):
            entry[key] = json.loads(entry[key])
        return entry

    def get(self, trade_id):
        with self._connection() as connection:
            return self._decode(connection.execute(
                "SELECT * FROM paper_close_journal WHERE trade_id=?", (trade_id,)
            ).fetchone())

    def closed_ids(self, trade_ids):
        """Check just the active IDs, without loading the lifetime journal."""
        with self._connection() as connection:
            return {trade_id for trade_id in trade_ids if connection.execute(
                "SELECT 1 FROM paper_close_journal WHERE trade_id=?", (trade_id,)
            ).fetchone() is not None}

    def pending(self):
        with self._connection() as connection:
            return [self._decode(row) for row in connection.execute(
                "SELECT * FROM paper_close_journal WHERE stage != 'done' OR cache_done=0 "
                "ORDER BY created_at, trade_id"
            ).fetchall()]

    def prepare(self, closed_trade, position, pnl):
        trade_id = str(closed_trade.get("trade_id") or "")
        if not trade_id:
            raise ValueError("A close journal requires a stable trade_id")
        values = tuple(json.dumps(value, sort_keys=True, allow_nan=False, default=_json_metadata)
                       for value in (closed_trade, position, pnl))
        now = time.time()
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT * FROM paper_close_journal WHERE trade_id=?", (trade_id,)
            ).fetchone()
            if existing is not None:
                if existing["closed_trade"] != values[0]:
                    raise CloseJournalError("A different close already exists for " + trade_id)
                return self._decode(existing)
            connection.execute(
                "INSERT INTO paper_close_journal "
                "(trade_id,closed_trade,position,pnl,stage,created_at,updated_at) "
                "VALUES (?,?,?,?, 'prepared',?,?)", (trade_id, *values, now, now)
            )
        return self.get(trade_id)

    def cache_written(self, trade_id):
        with self._connection() as connection:
            result = connection.execute(
                "UPDATE paper_close_journal SET cache_done=1,updated_at=? WHERE trade_id=?",
                (time.time(), trade_id),
            )
            if result.rowcount != 1:
                raise CloseJournalError("Missing close journal entry: " + trade_id)

    def start_effects(self, trade_id):
        """A committed claim precedes every non-idempotent legacy side effect."""
        with self._connection() as connection:
            result = connection.execute(
                "UPDATE paper_close_journal SET stage='effects_started',updated_at=? "
                "WHERE trade_id=? AND stage='prepared' AND cache_done=1",
                (time.time(), trade_id),
            )
            if result.rowcount != 1:
                raise CloseDeliveryUncertain("Close effects are not safe to replay: " + trade_id)

    def finish_effects(self, trade_id):
        with self._connection() as connection:
            result = connection.execute(
                "UPDATE paper_close_journal SET stage='done',error=NULL,updated_at=? "
                "WHERE trade_id=? AND stage='effects_started'",
                (time.time(), trade_id),
            )
            if result.rowcount != 1:
                raise CloseDeliveryUncertain("Close effects were not claimed: " + trade_id)

    def mark_uncertain(self, trade_id, error):
        with self._connection() as connection:
            connection.execute(
                "UPDATE paper_close_journal SET stage='uncertain',error=?,updated_at=? "
                "WHERE trade_id=? AND stage='effects_started'",
                (str(error)[:500], time.time(), trade_id),
            )
