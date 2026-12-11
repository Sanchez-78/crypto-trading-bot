"""Every exit reason reaches the dashboard/API exit distribution, with a readable label and the
trade direction (2026-11-24: 232 of 334 epoch exits were missing; a SHORT with exit < entry looked
like a wrong win). Temporary caches only; no runtime file is opened."""
import sqlite3

import pytest

import src.services.dashboard_read_model as rm
from src.services import exit_taxonomy as tx
from src.services.performance_epoch import epoch_metrics

LIVE_REASONS = {   # the epoch 17b9bb8a reason mix, 2026-11-24
    "HARD_STOP_VOLATILITY": 85, "HARD_STOP_STRUCTURAL": 72, "DYNAMIC_TARGET_EXIT": 57,
    "TIMEOUT": 57, "SL": 28, "TREND_INVALIDATED": 18, "TP": 17,
}


def _cache(path, reasons):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE closed_trades (id INTEGER PRIMARY KEY, trade_id TEXT UNIQUE, symbol TEXT, "
                 "entry_ts REAL, exit_ts REAL, entry_price REAL, exit_price REAL, pnl_usd REAL, pnl_pct REAL, "
                 "win INTEGER, exit_reason TEXT, regime TEXT, side TEXT, outcome TEXT)")
    i = 0
    for reason, count in reasons.items():
        for _ in range(count):
            i += 1
            win = reason in ("TP", "DYNAMIC_TARGET_EXIT")
            conn.execute("INSERT INTO closed_trades (trade_id, symbol, entry_ts, exit_ts, entry_price, exit_price, "
                         "pnl_usd, pnl_pct, win, exit_reason, regime, side, outcome) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (f"t{i}", "SOLUSDT", 2_000_000_000 + i, 2_000_000_060 + i, 70.0,
                          69.7 if win else 70.3, 0.02 if win else -0.02, 0.26 if win else -0.44,
                          int(win), reason, "BEAR_TREND", "SELL", "WIN" if win else "LOSS"))
    conn.commit()
    conn.close()


def test_every_live_reason_is_grouped_and_the_groups_add_up():
    distribution, by_reason = tx.empty_distribution(), {}
    for reason, count in LIVE_REASONS.items():
        tx.add_exit(distribution, by_reason, reason, count)
    assert distribution["total"] == sum(LIVE_REASONS.values()) == 334
    assert sum(distribution[g] for g in tx.GROUPS) == 334
    assert distribution["other"] == 0
    assert distribution["tp"] == 17 + 57          # TP + dynamic target
    assert distribution["sl"] == 28 + 85          # SL + original stop
    assert distribution["trailing_stop"] == 72
    assert distribution["signal_exit"] == 18
    assert distribution["timeout"] == 57
    assert by_reason == LIVE_REASONS


def test_legacy_keys_and_unknown_reasons_stay_counted():
    for reason, group in (("tp", "tp"), ("SL", "sl"), ("PAPER_TIMEOUT", "timeout"),
                          ("SCRATCH_EXIT", "scratch"), ("STAGNATION_EXIT", "stagnation"),
                          ("MAX_HOLD_SAFETY_EXIT", "timeout"), ("RISK_LIMIT_EXIT", "risk_exit"),
                          ("SOMETHING_NEW", "other"), (None, "other")):
        assert tx.exit_group(reason) == group, reason
    assert set(tx.LEGACY_GROUPS) <= set(tx.empty_distribution())   # Android keys kept


def test_short_with_exit_below_entry_is_explained():
    row = tx.describe_trade("SELL", 69.98, 69.735, "DYNAMIC_TARGET_EXIT")
    assert row["direction"] == "SHORT" and "poklesu" in row["direction_label"]
    assert row["price_move_pct"] == pytest.approx(-0.3501, abs=1e-4)   # market fell...
    assert row["exit_label"] == "Cíl zisku (dynamický)"                # ...and the short hit its target
    long_row = tx.describe_trade("BUY", 100.0, 101.0, "HARD_STOP_VOLATILITY")
    assert long_row["direction"] == "LONG" and long_row["exit_label"] == "Stop loss (původní stop)"
    assert tx.describe_trade(None, 0, 1, "X")["price_move_pct"] is None
    assert tx.exit_label("BRAND_NEW_CODE") == "BRAND_NEW_CODE"


def test_epoch_metrics_count_every_exit(tmp_path):
    cache = tmp_path / "cache.sqlite"
    _cache(cache, LIVE_REASONS)
    summary = epoch_metrics(str(cache), {"epoch_id": "e", "started_at": 1_999_999_999.0})
    assert summary["n"] == 334
    assert summary["exit_distribution"]["total"] == 334
    assert sum(summary["exit_distribution"][g] for g in tx.GROUPS) == 334
    assert summary["exit_distribution_by_reason"] == dict(sorted(LIVE_REASONS.items()))


@pytest.fixture
def env(tmp_path, monkeypatch):
    cache = tmp_path / "cache.sqlite"
    paths = (str(cache), str(tmp_path / "s.json"), str(tmp_path / "p.json"), str(tmp_path / "q.json"))
    monkeypatch.setattr(rm, "_paths", lambda: paths)
    return cache


def test_api_payload_carries_all_exits_labels_and_direction(env):
    _cache(env, LIVE_REASONS)
    d = rm.get_metrics()
    assert d["exit_distribution"]["total"] == 334
    assert sum(d["exit_distribution"][g] for g in tx.GROUPS) == 334
    assert d["exit_distribution_by_reason"]["HARD_STOP_VOLATILITY"] == 85
    assert d["exit_group_labels"]["trailing_stop"] == "Posunutý stop"
    trade = d["closed_trades_list"][0]
    for key in ("direction", "direction_label", "exit_group", "exit_label", "price_move_pct"):
        assert key in trade
    assert trade["direction"] == "SHORT"
    recent = rm.get_recent_trades(5)
    assert recent and all("exit_label" in t and "direction" in t for t in recent)


def test_unknown_side_is_never_presented_as_long():
    # review 2026-11-25 #1
    for side in (None, "", "???", "hold"):
        assert tx.direction(side) == {"direction": "UNKNOWN", "direction_label": "Směr nezjištěn"}
    assert tx.direction("buy")["direction"] == "LONG" and tx.direction("Short")["direction"] == "SHORT"


def test_legacy_row_without_side_keeps_contract_side_but_unknown_direction(tmp_path, monkeypatch):
    cache = tmp_path / "cache.sqlite"
    conn = sqlite3.connect(str(cache))
    conn.execute("CREATE TABLE closed_trades (id INTEGER PRIMARY KEY, trade_id TEXT UNIQUE, symbol TEXT, "
                 "entry_ts REAL, exit_ts REAL, entry_price REAL, exit_price REAL, pnl_usd REAL, pnl_pct REAL, "
                 "win INTEGER, exit_reason TEXT, regime TEXT)")
    conn.execute("INSERT INTO closed_trades (trade_id, symbol, entry_ts, exit_ts, entry_price, exit_price, "
                 "pnl_usd, pnl_pct, win, exit_reason, regime) VALUES ('old','BTCUSDT',1,61,100,99,0.01,1.0,1,'TP','X')")
    conn.commit()
    conn.close()
    paths = (str(cache), str(tmp_path / "s.json"), str(tmp_path / "p.json"), str(tmp_path / "q.json"))
    monkeypatch.setattr(rm, "_paths", lambda: paths)
    (trade,) = rm.get_metrics()["closed_trades_list"]
    assert trade["side"] == "BUY"              # documented Android contract default, unchanged
    assert trade["direction"] == "UNKNOWN"     # but the explanation is not guessed


@pytest.mark.parametrize("entry,exit_", [
    (1.0, float("inf")), (float("inf"), 1.0), (float("nan"), 1.0), (1.0, float("nan")),
    (0.0, 1.0), (1.0, 0.0), (-1.0, 1.0), (1.0, -2.0), (1e-300, 1e300), (None, 1.0), ("x", 1.0),
])
def test_invalid_prices_give_null_move_and_valid_json(entry, exit_):
    # review 2026-11-25 #4: never Infinity/NaN in the API JSON
    import json
    row = tx.describe_trade("SELL", entry, exit_, "TP")
    assert row["price_move_pct"] is None
    json.dumps(row, allow_nan=False)


def test_failed_epoch_aggregate_keeps_the_exit_shape(env, monkeypatch):
    # review 2026-11-25 #2: the degraded epoch path must keep the declared keys
    import src.services.performance_epoch as pe
    _cache(env, {"TP": 1})
    monkeypatch.setattr(pe, "load_epoch", lambda _path: {"epoch_id": "e", "started_at": 1.0})

    def boom(*_args, **_kwargs):
        raise ValueError("Invalid period PnL")
    monkeypatch.setattr(pe, "epoch_metrics", boom)
    d = rm.get_metrics()
    assert d["degraded"] is True and "performance_epoch_unavailable" in d["errors"]
    assert d["exit_distribution"] == tx.empty_distribution()
    assert d["exit_distribution_by_reason"] == {}


def test_rolling_fallback_rows_carry_the_new_fields():
    # review 2026-11-25 #3 (both the read model and the web module fallback)
    import src.services.dashboard_web as web
    rolling = [[0.5, "WIN", "BTCUSDT:BULL_TREND:SELL", 1_700_000_000], [-0.2, "LOSS", "ETHUSDT:X", 1_700_000_100]]
    for build in (rm._closed_trades_from_rolling, web._closed_trades_from_rolling):
        rows = {r["symbol"]: r for r in build(rolling, 30)}
        for row in rows.values():
            for key in ("direction", "direction_label", "exit_group", "exit_label", "price_move_pct"):
                assert key in row, (build.__module__, key)
            assert row["price_move_pct"] is None
        assert rows["BTCUSDT"]["direction"] == "SHORT"
        assert rows["ETHUSDT"]["direction"] == "UNKNOWN" and rows["ETHUSDT"]["side"] == "BUY"


def test_trades_table_escapes_database_strings_before_innerhtml():
    # review 2026-11-25 security note: exit codes/labels are DB strings
    import re
    import src.services.dashboard_web as web
    html = web.HTML_TEMPLATE
    body = html[html.index("function updateTradesTable"):html.index("function updateOpenPositionsTable")]
    assert "function escapeHtml" in html
    for field in ("t.symbol", "t.exit_reason", "exitText", "dirTitle"):
        for match in re.finditer(r"\$\{([^}]*)\}", body):
            if field in match.group(1) and "||" not in match.group(1).split(field)[0][-3:]:
                assert match.group(1).lstrip().startswith("escapeHtml("), match.group(0)


def test_degraded_envelope_keeps_the_same_exit_keys():
    d = rm._degraded_envelope(["x"], "2026-11-24T00:00:00.000Z")
    assert d["exit_distribution"] == tx.empty_distribution()
    assert d["exit_distribution_by_reason"] == {} and d["exit_group_labels"] == tx.group_labels()
