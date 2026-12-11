"""PAPER sampling limits use temporary durable evidence, never workspace state."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import sqlite3
import sys
from types import ModuleType

import pytest

from src.services import paper_learning_budget as budget
from src.services.paper_close_journal import PaperCloseJournal


NOW_MS = 1_800_000_000_000
HOUR_MS = 3_600_000
DAY_MS = 86_400_000
SOURCES = (
    "trend_cost_aware_paper_probe_v2",
    "volatility_breakout_paper_probe_v2",
    "sideways_mean_reversion_paper_probe_v2",
)


def entry(index, *, age_ms=60_000, symbol=None):
    return budget.Entry(f"trade-{index}", symbol or f"SYMBOL{index}USDT", NOW_MS - age_ms)


def position(index, *, age_ms=60_000, symbol=None, source=None):
    row = entry(index, age_ms=age_ms, symbol=symbol)
    return {
        "trade_id": row.trade_id,
        "symbol": row.symbol,
        "entry_ts": row.entry_ms / 1000,
        "learning_source": source or SOURCES[index % len(SOURCES)],
        "readiness_eligible": False,
        "learning_eligible": False,
    }


@pytest.fixture
def journal(tmp_path):
    result = PaperCloseJournal(tmp_path / "paper_positions.closes.sqlite")
    assert result.get("schema-only") is None
    return result


def prepare(journal, row, *, stage="prepared", cache_done=False, skipped=False):
    closed = {
        "trade_id": row["trade_id"],
        "learning_eligible": False,
        "learning_skipped": skipped,
        "quarantined": skipped,
        "reason": "expired_without_price" if skipped else "SL",
    }
    journal.prepare(closed, row, {"outcome": "LOSS", "net_pnl_usd": -0.01})
    if cache_done or stage != "prepared":
        journal.cache_written(row["trade_id"])
    if stage != "prepared":
        journal.start_effects(row["trade_id"])
    if stage == "done":
        journal.finish_effects(row["trade_id"])
    elif stage == "uncertain":
        journal.mark_uncertain(row["trade_id"], "fixture interruption")


def reason(journal, positions=(), *, symbol="TARGETUSDT", now_ms=NOW_MS):
    rows = budget.read_entries(journal.path, positions, now_ms=now_ms)
    return budget.pacing_reason(rows, symbol=symbol, now_ms=now_ms)


def fingerprint(path):
    stat = path.stat()
    return hashlib.sha256(path.read_bytes()).hexdigest(), stat.st_size, stat.st_mtime_ns


def test_limits_are_six_per_rolling_hour_and_forty_eight_per_rolling_day():
    assert budget.HOURLY_ENTRIES == 6
    assert budget.DAILY_ENTRIES == 48
    assert budget.SYMBOL_COOLDOWN_MS == 1_800_000
    assert budget.DAY_MS == DAY_MS
    five = [entry(i) for i in range(5)]
    assert budget.pacing_reason(five, symbol="NEW", now_ms=NOW_MS) == "allow"
    assert budget.pacing_reason(five + [entry(5)], symbol="NEW", now_ms=NOW_MS) == "rolling_hour_limit"
    older = [entry(i, age_ms=2 * HOUR_MS + i * 1000) for i in range(47)]
    assert budget.pacing_reason(older, symbol="NEW", now_ms=NOW_MS) == "allow"
    assert budget.pacing_reason(older + [entry(47, age_ms=2 * HOUR_MS)], symbol="NEW", now_ms=NOW_MS) == "rolling_day_limit"


@pytest.mark.parametrize("boundary_age,expected", [(HOUR_MS - 1, "rolling_hour_limit"), (HOUR_MS, "allow"), (HOUR_MS + 1, "allow")])
def test_hour_window_boundary_is_rolling_not_calendar(boundary_age, expected):
    rows = [entry(i) for i in range(5)] + [entry(5, age_ms=boundary_age)]
    assert budget.pacing_reason(rows, symbol="NEW", now_ms=NOW_MS) == expected


@pytest.mark.parametrize("boundary_age,expected", [(DAY_MS - 1, "rolling_day_limit"), (DAY_MS, "allow"), (DAY_MS + 1, "allow")])
def test_day_window_boundary_is_rolling_not_calendar(boundary_age, expected):
    rows = [entry(i, age_ms=2 * HOUR_MS) for i in range(47)] + [entry(47, age_ms=boundary_age)]
    assert budget.pacing_reason(rows, symbol="NEW", now_ms=NOW_MS) == expected


@pytest.mark.parametrize("age_ms,expected", [(1_799_999, "symbol_cooldown"), (1_800_000, "allow"), (1_800_001, "allow")])
def test_symbol_cooldown_boundary_and_other_symbols(age_ms, expected):
    rows = [entry(0, age_ms=age_ms, symbol="ETHUSDT")]
    assert budget.pacing_reason(rows, symbol="ETHUSDT", now_ms=NOW_MS) == expected
    assert budget.pacing_reason(rows, symbol="ADAUSDT", now_ms=NOW_MS) == "allow"


def test_limits_do_not_reset_at_midnight():
    midnight = (NOW_MS // DAY_MS + 1) * DAY_MS
    rows = [budget.Entry(f"previous-day-{i}", f"S{i}", midnight - 1000) for i in range(6)]
    assert budget.pacing_reason(rows, symbol="NEW", now_ms=midnight + 1000) == "rolling_hour_limit"


def test_repeated_entry_identity_is_counted_once_without_mutating_input():
    rows = [entry(i) for i in range(5)]
    duplicates = rows + list(reversed(rows)) + rows
    original = list(duplicates)
    assert budget.pacing_reason(duplicates, symbol="NEW", now_ms=NOW_MS) == "allow"
    assert duplicates == original
    assert budget.pacing_reason(duplicates + [entry(5)], symbol="NEW", now_ms=NOW_MS) == "rolling_hour_limit"


@pytest.mark.parametrize("conflict", [budget.Entry("trade-0", "OTHER", NOW_MS - 60_000), budget.Entry("trade-0", "SYMBOL0USDT", NOW_MS - 59_000)])
def test_conflicting_duplicate_identity_is_rejected(conflict):
    with pytest.raises(ValueError, match="conflicting_probe_entry"):
        budget.pacing_reason([entry(0), conflict], symbol="NEW", now_ms=NOW_MS)


@pytest.mark.parametrize("now_ms", [None, True, 0, -1, float(NOW_MS), float("nan"), float("inf")])
def test_invalid_clock_never_allows(now_ms):
    with pytest.raises(ValueError, match="invalid_probe_clock"):
        budget.pacing_reason([], symbol="NEW", now_ms=now_ms)


@pytest.mark.parametrize("row", [None, {}, budget.Entry("", "ETHUSDT", NOW_MS), budget.Entry("t", "", NOW_MS), budget.Entry("t", "ETHUSDT", True), budget.Entry("t", "ETHUSDT", 0), budget.Entry("t", "ETHUSDT", NOW_MS + 1)])
def test_invalid_or_future_entry_never_allows(row):
    with pytest.raises(ValueError, match="invalid_probe_entry"):
        budget.pacing_reason([row], symbol="NEW", now_ms=NOW_MS)


def test_all_probe_sources_share_the_same_hourly_budget(journal):
    for i in range(6):
        prepare(journal, position(i))
    rows = budget.read_entries(journal.path, [], now_ms=NOW_MS)
    assert len(rows) == 6
    assert reason(journal) == "rolling_hour_limit"


@pytest.mark.parametrize("stage,cache_done,skipped", [("prepared", False, False), ("prepared", True, True), ("effects_started", True, False), ("uncertain", True, True), ("done", True, False), ("done", True, True)])
def test_pending_uncertain_quarantined_and_learning_skipped_closes_all_count(journal, stage, cache_done, skipped):
    row = position(0, symbol="ETHUSDT")
    prepare(journal, row, stage=stage, cache_done=cache_done, skipped=skipped)
    assert reason(journal, symbol="ETHUSDT") == "symbol_cooldown"
    assert len(budget.read_entries(journal.path, [], now_ms=NOW_MS)) == 1


def test_open_and_closed_snapshot_duplicate_does_not_spend_two_slots(journal):
    rows = [position(i) for i in range(5)]
    for row in rows:
        prepare(journal, row)
    original = deepcopy(rows)
    assert reason(journal, rows) == "allow"
    assert rows == original
    assert reason(journal, rows + [position(5)]) == "rolling_hour_limit"


def test_conflicting_open_and_close_evidence_fails_closed(journal):
    row = position(0)
    prepare(journal, row)
    conflict = dict(row, entry_ts=row["entry_ts"] + 1)
    with pytest.raises(ValueError, match="conflicting_probe_entry"):
        reason(journal, [conflict])


def test_restart_reads_same_immutable_journal_without_rewriting_or_resetting(journal):
    for i in range(6):
        prepare(journal, position(i), stage="uncertain" if i == 0 else "done")
    before = fingerprint(journal.path)
    names = sorted(path.name for path in journal.path.parent.iterdir())
    assert reason(journal) == "rolling_hour_limit"
    reopened = PaperCloseJournal(journal.path)
    assert reason(reopened) == "rolling_hour_limit"
    assert fingerprint(journal.path) == before
    assert sorted(path.name for path in journal.path.parent.iterdir()) == names


def test_historical_expiry_uses_entry_time_not_recent_close_time(journal):
    for i in range(60):
        prepare(journal, position(i, age_ms=DAY_MS + 1000), stage="done")
    assert budget.read_entries(journal.path, [], now_ms=NOW_MS) == []
    assert reason(journal) == "allow"


def test_non_probe_sources_do_not_spend_budget_or_require_probe_timestamp(journal):
    for i, source in enumerate(("strict_ev", "p0_8_plus_evidence_collection", "stonkfly_plastic_paired_v1", "trend_cost_aware_v1")):
        row = position(i, source=source)
        row.pop("entry_ts")
        prepare(journal, row)
    assert budget.read_entries(journal.path, [row], now_ms=NOW_MS) == []
    assert reason(journal) == "allow"


@pytest.mark.parametrize("stamp", [None, False, True, 0, -1, "1800000000", [], {}, float("nan"), float("inf")])
def test_corrupt_open_entry_timestamp_is_rejected(journal, stamp):
    row = dict(position(0), entry_ts=stamp)
    with pytest.raises(ValueError):
        reason(journal, [row])


@pytest.mark.parametrize("stamp", ["missing", None, False, True, 0, -1, "1800000000", [], {}])
def test_corrupt_journal_timestamp_is_not_hidden_by_sql_window_filter(journal, stamp):
    row = position(0)
    if stamp == "missing":
        row.pop("entry_ts")
    else:
        row["entry_ts"] = stamp
    prepare(journal, row)
    before = fingerprint(journal.path)
    with pytest.raises(ValueError):
        reason(journal)
    assert fingerprint(journal.path) == before


def test_future_journal_entry_rejects_clock_rollback(journal):
    prepare(journal, position(0, age_ms=-1000))
    with pytest.raises(ValueError, match="invalid_probe_entry"):
        reason(journal)


@pytest.mark.parametrize("failure", ["missing", "not_sqlite", "missing_table"])
def test_missing_or_invalid_database_fails_closed_and_does_not_create_or_repair(tmp_path, failure):
    path = tmp_path / "entries.sqlite"
    if failure == "not_sqlite":
        path.write_bytes(b"fixture-not-a-database")
    elif failure == "missing_table":
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE unrelated(value TEXT)")
    before = path.read_bytes() if path.exists() else None
    with pytest.raises(sqlite3.Error):
        budget.read_entries(path, [], now_ms=NOW_MS)
    assert (path.read_bytes() if path.exists() else None) == before


def test_bounded_history_rejects_more_than_one_thousand_selected_closes(journal):
    row = position(0)
    with sqlite3.connect(journal.path) as db:
        db.executemany(
            "INSERT INTO paper_close_journal (trade_id,closed_trade,position,pnl,stage,created_at,updated_at) VALUES (?, ?, ?, ?, 'prepared', ?, ?)",
            [(f"fixture-{i}", "{}", json.dumps(dict(row, trade_id=f"fixture-{i}")), "{}", NOW_MS / 1000, NOW_MS / 1000) for i in range(1001)],
        )
    with pytest.raises(ValueError, match="unbounded_probe_history"):
        reason(journal)


def test_oversized_journal_position_is_rejected(journal):
    row = dict(position(0), fixture_padding="x" * 131_073)
    prepare(journal, row)
    with pytest.raises(ValueError, match="oversized_probe_position"):
        reason(journal)


@pytest.mark.parametrize("timing", ["before_snapshot", "between_snapshot_and_journal", "after_journal_read"])
def test_current_reason_open_to_journal_race_counts_entry_once(journal, monkeypatch, timing):
    from src import services

    row = position(0, symbol="ETHUSDT")
    live = {row["trade_id"]: row}
    events = []

    def close():
        prepare(journal, row)
        live.clear()

    if timing == "before_snapshot":
        close()

    broker = ModuleType("src.services.paper_trade_executor")

    def positions_snapshot():
        events.append("snapshot")
        return dict(live)

    def get_journal():
        events.append("journal")
        if timing == "between_snapshot_and_journal":
            close()
        return journal

    broker.get_open_positions = positions_snapshot
    broker._paper_close_journal = get_journal
    monkeypatch.setitem(sys.modules, broker.__name__, broker)
    monkeypatch.setattr(services, "paper_trade_executor", broker, raising=False)
    original_read = budget.read_entries

    def read_then_close(*args, **kwargs):
        rows = original_read(*args, **kwargs)
        close()
        return rows

    if timing == "after_journal_read":
        monkeypatch.setattr(budget, "read_entries", read_then_close)
    assert budget.current_reason("ETHUSDT", now_ms=NOW_MS) == "symbol_cooldown"
    assert events == ["snapshot", "journal"]
    assert len(original_read(journal.path, [], now_ms=NOW_MS)) == 1


def test_current_reason_propagates_missing_journal_instead_of_allowing(monkeypatch, tmp_path):
    from src import services

    broker = ModuleType("src.services.paper_trade_executor")
    broker.get_open_positions = lambda: {}
    broker._paper_close_journal = lambda: PaperCloseJournal(tmp_path / "missing.sqlite")
    monkeypatch.setitem(sys.modules, broker.__name__, broker)
    monkeypatch.setattr(services, "paper_trade_executor", broker, raising=False)
    with pytest.raises(sqlite3.Error):
        budget.current_reason("ETHUSDT", now_ms=NOW_MS)
    assert list(tmp_path.iterdir()) == []
