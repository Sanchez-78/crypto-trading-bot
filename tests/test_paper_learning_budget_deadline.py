"""Deadline of the probe budget read (2026-12-08 OperationalError('interrupted') fix)."""
from __future__ import annotations

import json
import sqlite3

import pytest

from src.services import paper_learning_budget as budget
from src.services.paper_close_journal import PaperCloseJournal

NOW_MS = 1_800_000_000_000
DAY_MS = 86_400_000


@pytest.fixture
def journal(tmp_path):
    result = PaperCloseJournal(tmp_path / "paper_positions.closes.sqlite")
    assert result.get("schema-only") is None          # creates the schema
    return result


def position(index, *, age_ms):
    return {"trade_id": f"trade-{index}", "symbol": "BTCUSDT", "entry_ts": (NOW_MS - age_ms) / 1000,
            "learning_source": "trend_cost_aware_paper_probe_v2",
            "readiness_eligible": False, "learning_eligible": False}


class _Clock:
    """Each deadline check advances the clock, like a callback that waits for the GIL."""

    def __init__(self, step_s):
        self.now, self.step_s, self.calls = 0.0, step_s, 0

    def monotonic(self):
        self.calls += 1
        self.now += self.step_s
        return self.now


def _old_history(journal, count=10_000):
    # Steps are counted per SQLite instruction, not per JSON byte: production has ~9000
    # rows and ~220k steps per query, so the row count matters, not the row size.
    row = position(0, age_ms=2 * DAY_MS)
    padding = "x" * 100
    with sqlite3.connect(journal.path) as db:
        db.executemany(
            "INSERT INTO paper_close_journal (trade_id,closed_trade,position,pnl,stage,created_at,updated_at) VALUES (?, ?, ?, ?, 'done', ?, ?)",
            [(f"old-{i}", "{}", json.dumps(dict(row, trade_id=f"old-{i}", padding=padding)), "{}", NOW_MS / 1000, NOW_MS / 1000) for i in range(count)],
        )


def test_deadline_check_waiting_for_the_gil_does_not_interrupt_a_normal_query(journal, monkeypatch):
    # 2026-12-08: with a check every 1000 steps and ~5 ms GIL wait per check the 1 s
    # deadline interrupted a 0.1 s query (OperationalError('interrupted') on open).
    _old_history(journal)
    clock = _Clock(0.005)
    monkeypatch.setattr(budget, "time", clock)
    assert budget.read_entries(journal.path, [], now_ms=NOW_MS) == []
    assert clock.calls < 50


def test_query_running_past_the_deadline_is_still_interrupted(journal, monkeypatch):
    _old_history(journal)
    monkeypatch.setattr(budget, "time", _Clock(0.6))
    with pytest.raises(sqlite3.OperationalError, match="interrupted"):
        budget.read_entries(journal.path, [], now_ms=NOW_MS)
