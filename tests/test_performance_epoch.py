import json
import sqlite3
from pathlib import Path

import pytest

from src.services import dashboard_read_model as rm
from src.services import performance_epoch as pe
from tests.test_dashboard_read_model import _make_cache, _row


@pytest.fixture
def period(tmp_path, monkeypatch):
    cache = tmp_path / "cache.sqlite"
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"lifetime_n": 999, "rolling100": [[1.0, "WIN", "BTC:UP:BUY", 2000]]}))
    pos = tmp_path / "positions.json"
    pos.write_text("{}")
    monkeypatch.setattr(rm, "_paths", lambda: (str(cache), str(state), str(pos), str(tmp_path / "quota.json")))
    _make_cache(cache, [])
    return cache


def insert(cache, tid, entry, exit_ts, usd, pct, outcome):
    with sqlite3.connect(cache) as conn:
        conn.execute("INSERT INTO closed_trades (trade_id,symbol,side,entry_ts,exit_ts,entry_price,exit_price,pnl_usd,pnl_pct,outcome,win,exit_reason,regime) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (tid, "BTCUSDT", "BUY", entry, exit_ts, 100, 101, usd, pct, outcome, int(outcome == "WIN"), "TIMEOUT", "TREND"))


def test_reset_preserves_history_and_excludes_existing_positions(period):
    insert(period, "old", 800, 900, -10, -0.5, "LOSS")
    insert(period, "open_before_reset", 950, 1050, 5, 0.5, "WIN")
    pe.start_epoch(str(period), release_id="tested-release", started_at=1000)
    payload = rm.get_metrics()
    assert payload["net_pnl"] == 0
    assert payload["closed_trades"] == 0
    assert payload["closed_trades_list"] == []
    assert payload["performance_epoch"]["observed_goal_met"] is False
    assert payload["historical"]["net_pnl_usd"] == -5
    assert rm.get_recent_trades() == []
    with sqlite3.connect(period) as conn:
        assert conn.execute("SELECT COUNT(*) FROM closed_trades").fetchone()[0] == 2


def test_all_headlines_use_whole_period_and_include_flat_pnl(period):
    pe.start_epoch(str(period), release_id="tested-release", started_at=1000)
    insert(period, "a", 1000, 1010, 2, 0.2, "WIN")
    insert(period, "b", 1001, 1020, -1, -0.1, "LOSS")
    insert(period, "c", 1002, 1030, 0.02, 0.01, "FLAT")
    metrics = rm.get_metrics()
    enhanced = rm.get_enhanced_metrics()
    assert metrics["net_pnl"] == pytest.approx(1.02)
    assert metrics["net_pnl_window"] == metrics["headline"]["net_pnl_usd"] == 1.02
    assert metrics["win_rate_pct"] == pytest.approx(100 / 3, abs=1e-4)
    assert metrics["profit_factor"] == pytest.approx(2.02)
    assert enhanced["enhanced"]["profit_factor"] == metrics["profit_factor"]
    assert metrics["closed_trades"] == metrics["headline"]["n"] == 3
    assert metrics["headline"]["flats"] == 1
    assert metrics["headline"]["profit_factor_default_basis"] == "usd"
    assert len(rm.get_recent_trades()) == 3
    assert metrics["lifetime_closed_trades"] == 999


def test_epoch_reload_and_reset_archive_previous_descriptor(period):
    first = pe.start_epoch(str(period), release_id="one", started_at=1000)
    assert pe.load_epoch(str(period)) == first
    second = pe.start_epoch(str(period), release_id="two", started_at=2000)
    archived = list((period.parent / "performance_epochs").glob("*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text()) == first
    assert second["epoch_id"] != first["epoch_id"]


def test_epoch_replace_failure_preserves_previous_period(period, monkeypatch):
    first = pe.start_epoch(str(period), release_id="one", started_at=1000)
    monkeypatch.setattr(pe.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        pe.start_epoch(str(period), release_id="two", started_at=2000)
    assert pe.load_epoch(str(period)) == first
    assert not list(period.parent.glob(".performance_epoch-*"))


def test_corrupt_epoch_does_not_fall_back_to_historical_profit(period):
    insert(period, "old", 800, 900, 10, 0.5, "WIN")
    pe.epoch_path(str(period)).write_text("broken")
    payload = rm.get_metrics()
    assert payload["degraded"]
    assert payload["net_pnl"] == 0
    assert not payload["performance_epoch"]["available"]
    assert "performance_epoch_unavailable" in payload["errors"]
    assert rm.get_recent_trades() == []


def test_more_than_100_trades_do_not_truncate_period_profit(period):
    pe.start_epoch(str(period), release_id="one", started_at=1000)
    for i in range(105):
        insert(period, str(i), 1000 + i, 1010 + i, 1, 0.5, "WIN")
    payload = rm.get_metrics()
    assert payload["net_pnl"] == 105
    assert payload["closed_trades"] == 105
    assert payload["win_rate_window"] == 105
    assert payload["recent"]["recent_window_n"] == 100


def test_invalid_close_timestamp_cannot_silently_remove_a_loss(period):
    pe.start_epoch(str(period), release_id="one", started_at=1000)
    insert(period, "winner", 1001, 1010, 1, 0.2, "WIN")
    insert(period, "invalid_loss", 1002, 999, -5, -1, "LOSS")
    payload = rm.get_metrics()
    assert payload["degraded"]
    assert not payload["performance_epoch"]["available"]
    assert not payload["performance_epoch"]["observed_goal_met"]
    assert payload["closed_trades_list"] == []
    assert rm.get_recent_trades() == []


def test_broken_historical_metadata_cannot_hide_valid_period(period):
    pe.start_epoch(str(period), release_id="one", started_at=1000)
    insert(period, "new", 1001, 1010, -1, -0.2, "LOSS")
    Path(rm._paths()[1]).write_text('{"lifetime_n": "invalid"}')
    payload = rm.get_metrics()
    assert payload["degraded"]
    assert payload["performance_epoch"]["available"]
    assert payload["win_rate_scope"] == "performance_epoch"
    assert payload["net_pnl"] == -1
    assert payload["closed_trades"] == 1


def test_legacy_outcome_column_uses_same_period_and_trade_list_contract(period):
    with sqlite3.connect(period) as conn:
        conn.execute("ALTER TABLE closed_trades DROP COLUMN outcome")
        conn.execute("INSERT INTO closed_trades (trade_id, entry_ts,exit_ts,pnl_usd,pnl_pct) VALUES ('legacy',1001,1010,-1,-0.2)")
    pe.start_epoch(str(period), release_id="one", started_at=1000)
    payload = rm.get_metrics()
    assert payload["performance_epoch"]["available"]
    assert payload["closed_trades"] == 1
    assert payload["headline"]["losses"] == 1
    assert payload["closed_trades_list"][0]["outcome"] == "LOSS"


def test_invalid_financial_value_is_not_json_infinity_or_false_profit(period):
    pe.start_epoch(str(period), release_id="one", started_at=1000)
    insert(period, "invalid", 1001, 1010, float("inf"), 0.2, "WIN")
    payload = rm.get_metrics()
    json.dumps(payload, allow_nan=False)
    assert payload["degraded"]
    assert not payload["performance_epoch"]["observed_goal_met"]
