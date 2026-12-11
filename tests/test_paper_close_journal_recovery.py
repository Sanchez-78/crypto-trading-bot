"""Crash boundaries using the real broker, journal and disposable SQLite cache."""
import json
from dataclasses import asdict, dataclass, fields
from decimal import Decimal
import sqlite3
import time
from unittest.mock import Mock

import pytest

from src.services.paper_close_journal import CloseJournalError, PaperCloseJournal


@pytest.fixture
def broker(monkeypatch, tmp_path, initialized_paper_executor):
    from src.services import local_persistent_cache as cache
    pte = initialized_paper_executor
    monkeypatch.setattr(cache, "LOCAL_DB_PATH", str(tmp_path / "cache.sqlite"))
    cache._init_db()
    monkeypatch.setattr(pte, "_apply_paper_close_effects", Mock())
    monkeypatch.setattr(pte, "_is_stale_paper_position", lambda *_: (False, ""))
    pos = {"trade_id": "durable-1", "symbol": "ETHUSDT", "side": "BUY",
           "entry_ts": time.time() - 10, "entry_price": 100, "size_usd": 25,
           "regime": "RANGING", "paper_source": "strict_take",
           "bucket": "A_STRICT_TAKE", "max_hold_s": 300}
    pte._POSITIONS[pos["trade_id"]] = pos
    assert pte._save_paper_state()
    return pte, cache, pos


def restart(pte):
    pte._POSITIONS.clear()
    pte._CLOSED_TRADES_THIS_SESSION.clear()
    pte._PAPER_STATE_INITIALIZED = False
    pte._PAPER_STATE_STATUS = "UNINITIALIZED"
    return pte.initialize_paper_trade_executor()


def close(pte):
    return pte.close_paper_position("durable-1", 101, time.time(), "TP")


def cached(cache):
    with sqlite3.connect(cache.LOCAL_DB_PATH) as connection:
        return connection.execute(
            "SELECT trade_id, entry_ts, exit_price, pnl_usd FROM closed_trades"
        ).fetchall()


def test_close_is_cached_before_return_and_never_reclosed_after_restart(broker):
    pte, cache, pos = broker
    result = close(pte)
    assert cached(cache) == [("durable-1", pos["entry_ts"], 101, result["pnl_usd"])]
    assert pte._paper_close_journal().get("durable-1")["stage"] == "done"
    assert restart(pte)
    assert close(pte) is None
    pte._apply_paper_close_effects.assert_called_once()
    assert len(cached(cache)) == 1


def test_journal_write_failure_preserves_open_and_emits_no_effects(broker, monkeypatch):
    pte, cache, _ = broker
    prepare = PaperCloseJournal.prepare
    monkeypatch.setattr(PaperCloseJournal, "prepare", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        close(pte)
    assert "durable-1" in pte._POSITIONS
    assert cached(cache) == []
    pte._apply_paper_close_effects.assert_not_called()
    assert pte._PAPER_STATE_STATUS == "FAILED"
    assert "durable-1" not in pte._CLOSED_TRADES_THIS_SESSION
    monkeypatch.setattr(PaperCloseJournal, "prepare", prepare)
    assert restart(pte)
    assert close(pte) is not None


def test_cache_write_failure_keeps_result_recoverable_with_original_price(broker, monkeypatch):
    pte, cache, pos = broker
    save = cache.save_closed_trade
    monkeypatch.setattr(cache, "save_closed_trade", Mock(return_value=False))
    with pytest.raises(OSError, match="not acknowledged"):
        close(pte)
    entry = pte._paper_close_journal().get("durable-1")
    assert entry["closed_trade"]["exit_price"] == 101
    assert entry["stage"] == "prepared"
    pte._apply_paper_close_effects.assert_not_called()
    assert pte._PAPER_STATE_STATUS == "FAILED"
    monkeypatch.setattr(cache, "save_closed_trade", save)
    assert restart(pte)
    assert not pte._POSITIONS
    assert cached(cache)[0][:3] == ("durable-1", pos["entry_ts"], 101)
    pte._apply_paper_close_effects.assert_called_once()


def test_snapshot_replace_failure_cannot_lose_committed_close_or_run_hooks(broker, monkeypatch):
    pte, cache, _ = broker
    replace = pte.os.replace
    monkeypatch.setattr(pte.os, "replace", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError, match="could not be persisted"):
        close(pte)
    assert "durable-1" in json.loads(open(pte._STATE_FILE).read())
    assert len(cached(cache)) == 1
    assert pte._paper_close_journal().get("durable-1")["stage"] == "prepared"
    pte._apply_paper_close_effects.assert_not_called()
    monkeypatch.setattr(pte.os, "replace", replace)
    assert restart(pte)
    assert not pte._POSITIONS
    assert json.loads(open(pte._STATE_FILE).read()) == {}
    pte._apply_paper_close_effects.assert_called_once()


def test_interrupted_hooks_preserve_pnl_and_block_replay_and_entries(broker):
    pte, cache, _ = broker
    pte._apply_paper_close_effects.side_effect = SystemExit("simulated hard exit")
    with pytest.raises(SystemExit):
        close(pte)
    assert pte._paper_close_journal().get("durable-1")["stage"] == "effects_started"
    pte._apply_paper_close_effects.side_effect = None
    assert restart(pte) is False
    assert pte._PAPER_STATE_STATUS == "FAILED"
    assert not pte._POSITIONS
    assert len(cached(cache)) == 1
    pte._apply_paper_close_effects.assert_called_once()
    result = pte.open_paper_position({"symbol": "ETHUSDT", "action": "BUY"}, 100, time.time())
    assert result["reason"] == "paper_state_not_ready"


def test_failed_completion_marker_does_not_repeat_successful_hooks(broker, monkeypatch):
    pte, cache, _ = broker
    monkeypatch.setattr(PaperCloseJournal, "finish_effects", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError):
        close(pte)
    assert pte._paper_close_journal().get("durable-1")["stage"] == "uncertain"
    assert restart(pte) is False
    pte._apply_paper_close_effects.assert_called_once()
    assert len(cached(cache)) == 1


def test_done_tombstone_removes_stale_snapshot_without_any_repeated_effects(broker):
    pte, cache, pos = broker
    close(pte)
    # Simulate a stale position backup being restored after a completed close.
    with open(pte._STATE_FILE, "w") as handle:
        json.dump({"durable-1": pos}, handle)
    assert restart(pte)
    assert not pte._POSITIONS
    assert close(pte) is None
    pte._apply_paper_close_effects.assert_called_once()
    assert len(cached(cache)) == 1


def test_quarantine_has_durable_tombstone_but_no_pnl_or_learning(broker, monkeypatch):
    pte, cache, pos = broker
    monkeypatch.setattr(pte, "_is_stale_paper_position", lambda *_: (True, "stale"))
    assert close(pte)["quarantined"]
    assert cached(cache) == []
    assert pte._paper_close_journal().get("durable-1")["stage"] == "done"
    with open(pte._STATE_FILE, "w") as handle:
        json.dump({"durable-1": pos}, handle)
    assert restart(pte)
    assert not pte._POSITIONS
    pte._apply_paper_close_effects.assert_not_called()


def test_journal_rejects_conflicting_exit_without_overwriting_original(broker):
    pte, _, _ = broker
    result = close(pte)
    journal = pte._paper_close_journal()
    entry = journal.get("durable-1")
    with pytest.raises(CloseJournalError, match="different close"):
        journal.prepare({**result, "exit_price": 200}, entry["position"], entry["pnl"])
    assert journal.get("durable-1")["closed_trade"]["exit_price"] == 101


def test_cache_projection_retries_after_crash_before_ack_without_duplicate_pnl(broker, monkeypatch):
    pte, cache, _ = broker
    ack = PaperCloseJournal.cache_written
    monkeypatch.setattr(PaperCloseJournal, "cache_written", Mock(side_effect=SystemExit("crash")))
    with pytest.raises(SystemExit):
        close(pte)
    assert len(cached(cache)) == 1
    monkeypatch.setattr(PaperCloseJournal, "cache_written", ack)
    assert restart(pte)
    assert len(cached(cache)) == 1
    pte._apply_paper_close_effects.assert_called_once()


def test_cache_acknowledges_failure_and_releases_connection(broker):
    _, cache, _ = broker
    with sqlite3.connect(cache.LOCAL_DB_PATH) as connection:
        connection.execute("DROP TABLE closed_trades")
    assert cache.save_closed_trade({"trade_id": "failure"}) is False
    cache._init_db()
    assert cache.save_closed_trade({"trade_id": "success"}) is True


def test_no_price_timeout_is_journaled_without_financial_projection(broker):
    pte, cache, pos = broker
    result = pte.check_and_close_timeout_positions(pos["entry_ts"] + 301)
    assert len(result) == 1
    assert result[0]["exit_reason"] == "TIMEOUT_NO_PRICE"
    assert result[0]["learning_skipped"] is True
    assert pte._paper_close_journal().get("durable-1")["stage"] == "done"
    assert cached(cache) == []
    assert restart(pte)
    assert not pte._POSITIONS
    pte._apply_paper_close_effects.assert_not_called()


def test_no_price_timeout_write_failure_keeps_original_position(broker, monkeypatch):
    pte, cache, pos = broker
    monkeypatch.setattr(PaperCloseJournal, "prepare", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        pte.check_and_close_timeout_positions(pos["entry_ts"] + 301)
    assert pte._POSITIONS["durable-1"] == pos
    assert "durable-1" in json.loads(open(pte._STATE_FILE).read())
    assert cached(cache) == []
    assert pte._PAPER_STATE_STATUS == "FAILED"
    pte._apply_paper_close_effects.assert_not_called()


@pytest.mark.parametrize("side, exit_price", [("BUY", 101), ("SELL", 99)])
def test_pinned_costs_survive_restart_and_config_change(broker, monkeypatch, side, exit_price):
    pte, cache, pos = broker
    pos.update(side=side, paper_cost_contract_version=1,
               paper_fee_round_trip_fraction=0.0004, paper_slippage_round_trip_fraction=0.0001)
    assert pte._save_paper_state()
    monkeypatch.setattr(pte, "_FEE_PCT", 0.009)
    monkeypatch.setattr(pte, "_SLIPPAGE_PCT", 0.004)
    assert restart(pte)
    result = pte.close_paper_position("durable-1", exit_price, time.time(), "TP")
    assert result["fee_pct"] == pytest.approx(0.04)
    assert result["slippage_pct"] == pytest.approx(0.01)
    assert result["net_pnl_pct"] == pytest.approx(0.95)
    assert cached(cache)[0][3] == pytest.approx(25 * 0.0095)


def test_legacy_position_without_cost_snapshot_uses_explicit_current_config(broker, monkeypatch):
    pte, _, _ = broker
    monkeypatch.setattr(pte, "_FEE_PCT", 0.0008)
    monkeypatch.setattr(pte, "_SLIPPAGE_PCT", 0.0002)
    result = close(pte)
    assert result["fee_pct"] == pytest.approx(0.08)
    assert result["slippage_pct"] == pytest.approx(0.02)
    assert result["net_pnl_pct"] == pytest.approx(0.90)


@pytest.mark.parametrize("key, value", [
    ("paper_fee_round_trip_fraction", None),
    ("paper_fee_round_trip_fraction", float("nan")),
    ("paper_fee_round_trip_fraction", -0.001),
    ("paper_slippage_round_trip_fraction", float("inf")),
    ("paper_slippage_round_trip_fraction", "0.0001"),
    ("paper_cost_contract_version", 2),
])
def test_invalid_pinned_costs_cannot_close_or_emit_side_effects(broker, key, value):
    pte, cache, pos = broker
    pos.update(paper_cost_contract_version=1, paper_fee_round_trip_fraction=0.0004,
               paper_slippage_round_trip_fraction=0.0001)
    pos[key] = value
    assert close(pte) is None
    assert "durable-1" in pte._POSITIONS
    assert "durable-1" not in pte._CLOSED_TRADES_THIS_SESSION
    assert pte._paper_close_journal().get("durable-1") is None
    assert cached(cache) == []
    pte._apply_paper_close_effects.assert_not_called()


def test_incomplete_snapshot_does_not_mix_old_and_new_costs(broker):
    pte, _, pos = broker
    pos["paper_fee_round_trip_fraction"] = 0.0004
    assert close(pte) is None
    assert "durable-1" in pte._POSITIONS


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_open_persists_cost_snapshot_from_broker_config(monkeypatch, tmp_path, broker_with_admitted_strategy, side):
    pte = broker_with_admitted_strategy
    monkeypatch.setattr(pte, "_FEE_PCT", 0.0008)
    monkeypatch.setattr(pte, "_SLIPPAGE_PCT", 0.0002)
    monkeypatch.setattr(pte, "_get_v5_bridge", lambda: None)
    result = pte.open_paper_position(
        {"symbol": "ETHUSDT", "action": side, "ev": 0.05, "score": 0.25, "regime": "BULL_TREND"},
        2000, time.time(), "RDE_TAKE", extra={"paper_source": "strict_take", "training_bucket": "A_STRICT_TAKE"},
    )
    assert result["status"] == "opened", result
    saved = json.loads(open(pte._STATE_FILE).read())[result["trade_id"]]
    assert saved["paper_cost_contract_version"] == 1
    assert saved["paper_fee_round_trip_fraction"] == 0.0008
    assert saved["paper_slippage_round_trip_fraction"] == 0.0002


def test_invalid_cost_config_blocks_entry_before_position_or_events(monkeypatch, initialized_paper_executor):
    pte = initialized_paper_executor
    monkeypatch.setattr(pte, "_FEE_PCT", float("nan"))
    event = Mock()
    monkeypatch.setattr(pte, "_get_v5_bridge", event)
    result = pte.open_paper_position({"symbol": "ETHUSDT", "action": "BUY"}, 100, time.time())
    assert result == {"status": "blocked", "reason": "invalid_paper_cost_config"}
    assert not pte._POSITIONS
    event.assert_not_called()


@pytest.mark.parametrize("quote_age", [None, 121, -10])
def test_startup_does_not_fabricate_close_from_entry_or_stale_cached_price(broker, quote_age):
    pte, cache, pos = broker
    now = time.time()
    pos["entry_ts"] = now - 400
    if quote_age is not None:
        pos.update(last_price=120, last_price_ts=now - quote_age)
    assert pte._save_paper_state()
    assert restart(pte)
    assert "durable-1" in pte._POSITIONS
    assert cached(cache) == []
    assert pte._paper_close_journal().get("durable-1") is None
    pte._apply_paper_close_effects.assert_not_called()
    result = pte._reconcile_stale_paper_positions(now=now)
    assert result == {"closed": 0, "pending": 1, "alive": 1}


def test_startup_reconciles_at_fresh_cached_market_price(broker):
    pte, cache, pos = broker
    now = time.time()
    pos.update(entry_ts=now - 400, last_price=101, last_price_ts=now - 5)
    assert pte._save_paper_state()
    assert restart(pte)
    assert not pte._POSITIONS
    assert cached(cache)[0][2] == 101
    assert pte._paper_close_journal().get("durable-1")["closed_trade"]["exit_price"] == 101
    pte._apply_paper_close_effects.assert_called_once()


def test_reconcile_does_not_report_rejected_close_as_success(broker, monkeypatch):
    pte, cache, pos = broker
    monkeypatch.setattr(pte, "close_paper_position", Mock(return_value=None))
    result = pte._reconcile_stale_paper_positions(
        now=pos["entry_ts"] + 301, price_by_symbol={"ETHUSDT": 101})
    assert result == {"closed": 0, "pending": 1, "alive": 1}
    assert cached(cache) == []


@dataclass(frozen=True)
class _DiagnosticMetadata:
    value: object


def test_journal_preserves_nested_dataclass_evidence_and_idempotent_retry(tmp_path):
    from src.services.strategy_trend_cost_aware_v1 import TrendFeatures
    features = TrendFeatures(**{field.name: 1.25 for field in fields(TrendFeatures)})
    details = _DiagnosticMetadata({"history": [features], "money": 12.5})
    closed = {"trade_id": "metadata", "net_pnl_usd": -0.125, "details": details}
    position = {"entry_ts": 123, "_dyn_exit_trend_features": features, "details": details}
    pnl = {"net_pnl_pct": -0.5, "details": details}
    journal = PaperCloseJournal(tmp_path / "closes.sqlite")
    original = journal.prepare(closed, position, pnl)
    assert original["position"]["_dyn_exit_trend_features"] == asdict(features)
    for key in ("closed_trade", "position", "pnl"):
        assert original[key]["details"] == asdict(details)
    assert original["closed_trade"]["net_pnl_usd"] == -0.125
    assert position["_dyn_exit_trend_features"] is features  # no runtime mutation
    assert journal.prepare(closed, position, pnl) == original
    assert journal.prepare(original["closed_trade"], original["position"], original["pnl"]) == original
    with pytest.raises(CloseJournalError):
        journal.prepare({**closed, "net_pnl_usd": 100}, position, pnl)
    assert journal.get("metadata") == original


@pytest.mark.parametrize("invalid", [Decimal("1.25"), Decimal("NaN"), Decimal("Infinity"),
                                      float("nan"), float("inf"), float("-inf"), object(), _DiagnosticMetadata])
@pytest.mark.parametrize("section", ["close", "position", "pnl"])
def test_dataclass_support_does_not_relax_strict_journal_value_validation(tmp_path, invalid, section):
    values = {"close": {"trade_id": "invalid"}, "position": {}, "pnl": {}}
    values[section]["metadata"] = _DiagnosticMetadata({"nested": [invalid]})
    journal = PaperCloseJournal(tmp_path / "closes.sqlite")
    with pytest.raises((TypeError, ValueError)):
        journal.prepare(values["close"], values["position"], values["pnl"])
    assert not journal.path.exists()  # validation precedes any durable claim


@pytest.mark.parametrize("failure", [None, "cache", "snapshot"])
def test_real_dynamic_short_exit_with_cached_trend_features_survives_close_and_restart(broker, monkeypatch, failure):
    from src.services import candle_cache_v1
    from src.services.strategy_trend_cost_aware_v1 import MIN_CANDLES, TrendFeatures
    pte, cache, pos = broker
    now = time.time()
    pos.update(symbol="ADAUSDT", side="SELL", sl=101, tp=95, timeout_s=300,
               strategy_id="trend_cost_aware", explore_bucket="P0_8_PLUS_EVIDENCE_COLLECTION")
    candles = [{"open_time": int(now * 1000) - (MIN_CANDLES - i) * 60000,
                "close": 105 - i * 0.05, "open": 105.01 - i * 0.05,
                "high": 105.1 - i * 0.05, "low": 104.9 - i * 0.05, "volume": 10}
               for i in range(MIN_CANDLES)]
    candle_cache = Mock()
    candle_cache.get_candles.return_value = candles
    monkeypatch.setattr(candle_cache_v1, "get_default_cache", lambda: candle_cache)
    assert pte.update_paper_positions({"ADAUSDT": 100}, now) == []
    features = pos["_dyn_exit_trend_features"]
    assert isinstance(features, TrendFeatures)  # produced by the real dynamic exit path
    other = {**pos, "trade_id": "still-open", "symbol": "XRPUSDT"}
    other.pop("last_price", None)
    other.pop("last_price_ts", None)
    pte._POSITIONS["still-open"] = other
    assert pte._save_paper_state()
    save = cache.save_closed_trade
    replace = pte.os.replace
    if failure:
        if failure == "cache":
            monkeypatch.setattr(cache, "save_closed_trade", Mock(return_value=False))
        else:
            monkeypatch.setattr(pte.os, "replace", Mock(side_effect=OSError("fixture snapshot failure")))
        with pytest.raises(OSError, match="not acknowledged|could not be persisted"):
            pte.update_paper_positions({"ADAUSDT": 101.5}, now + 1)
        entry = pte._paper_close_journal().get("durable-1")
        assert entry["stage"] == "prepared"
        assert len(cached(cache)) == (0 if failure == "cache" else 1)
        pte._apply_paper_close_effects.assert_not_called()
        monkeypatch.setattr(cache, "save_closed_trade", save)
        monkeypatch.setattr(pte.os, "replace", replace)
    else:
        closed = pte.update_paper_positions({"ADAUSDT": 101.5}, now + 1)
        assert len(closed) == 1 and closed[0]["exit_reason"].startswith("HARD_STOP")
    entry = pte._paper_close_journal().get("durable-1")
    assert entry["position"]["_dyn_exit_trend_features"] == asdict(features)
    assert entry["closed_trade"]["_dyn_exit_trend_features"] == asdict(features)
    assert entry["closed_trade"]["exit_price"] == 101.5
    assert entry["closed_trade"]["entry_ts"] == pos["entry_ts"]
    assert restart(pte)
    assert set(pte._POSITIONS) == {"still-open"}
    assert not any(key.startswith("_dyn_exit_") for key in pte._POSITIONS["still-open"])
    assert len(cached(cache)) == 1 and cached(cache)[0][2] == 101.5
    assert pte.close_paper_position("durable-1", 110, now + 2, "TIMEOUT") is None
    assert pte._paper_close_journal().get("durable-1")["stage"] == "done"
    pte._apply_paper_close_effects.assert_called_once()
