"""Production state I/O regression tests; all files are disposable."""
import json
from dataclasses import fields
from decimal import Decimal
import time
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.usefixtures("initialized_paper_executor")


def test_atomic_replace_failure_preserves_previous_state_and_blocks_entries(monkeypatch, tmp_path, initialized_paper_executor):
    pte = initialized_paper_executor
    state_file = tmp_path / "paper_positions.json"
    state_file.write_text('{"previous": {"entry_price": 100}}', encoding="utf-8")
    before = state_file.read_bytes()
    monkeypatch.setattr(pte.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("synthetic disk error")))
    assert pte._save_paper_state() is False
    assert state_file.read_bytes() == before
    assert pte._PAPER_STATE_STATUS == "FAILED"
    assert not list(tmp_path.glob(".paper-state-*.tmp"))
    result = pte.open_paper_position({"symbol": "ETHUSDT", "action": "BUY"}, 100, 1)
    assert result["reason"] == "paper_state_not_ready"


def test_failed_initial_load_is_retryable_after_file_is_repaired(tmp_path, initialized_paper_executor):
    pte = initialized_paper_executor
    state_file = tmp_path / "paper_positions.json"
    state_file.write_text("{bad", encoding="utf-8")
    pte._PAPER_STATE_STATUS = "UNINITIALIZED"
    pte._PAPER_STATE_INITIALIZED = False
    assert pte.initialize_paper_trade_executor() is False
    assert pte._PAPER_STATE_INITIALIZED is False
    assert pte._PAPER_STATE_STATUS == "FAILED"
    state_file.write_text("{}", encoding="utf-8")
    assert pte.initialize_paper_trade_executor() is True
    assert pte._PAPER_STATE_STATUS == "READY"


@pytest.mark.parametrize("invalid", ["null", "false", "0", '"not a position map"'])
def test_wrong_state_root_is_not_treated_as_empty(tmp_path, initialized_paper_executor, invalid):
    pte = initialized_paper_executor
    (tmp_path / "paper_positions.json").write_text(invalid, encoding="utf-8")
    with pytest.raises(ValueError):
        pte._load_paper_state()


def test_state_write_acknowledges_complete_snapshot(tmp_path, initialized_paper_executor):
    pte = initialized_paper_executor
    pte._POSITIONS["one"] = {"entry_price": 100, "symbol": "ETHUSDT"}
    assert pte._save_paper_state() is True
    assert json.loads((tmp_path / "paper_positions.json").read_text(encoding="utf-8")) == pte._POSITIONS


def test_failed_entry_save_does_not_emit_open_event_or_keep_phantom_position(monkeypatch, initialized_paper_executor):
    pte = initialized_paper_executor
    bridge = Mock()
    metric = Mock()
    monkeypatch.setattr(pte, "_get_v5_bridge", bridge)
    monkeypatch.setattr(pte, "record_paper_entry", metric)
    monkeypatch.setattr(pte.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("synthetic disk error")))
    monkeypatch.setattr(pte, "_should_skip_segment_p0_strict_ev", lambda *_, **__: (False, {
        "strict_ev_allowed": True, "reason": "test_strict_ev", "readiness_eligible": True,
    }))
    result = pte.open_paper_position(
        {"symbol": "ETHUSDT", "action": "BUY", "ev": 0.05, "score": 0.25, "regime": "BULL_TREND"},
        2000, time.time(), "RDE_TAKE", extra={"paper_source": "strict_take", "training_bucket": "A_STRICT_TAKE"},
    )
    assert result == {"status": "blocked", "reason": "paper_state_save_failed"}
    assert not pte._POSITIONS
    assert pte._PAPER_STATE_STATUS == "FAILED"
    bridge.assert_not_called()
    metric.assert_not_called()


def test_snapshot_excludes_only_runtime_feature_cache_without_mutating_live_state(tmp_path, initialized_paper_executor):
    from src.services.strategy_trend_cost_aware_v1 import TrendFeatures
    pte = initialized_paper_executor
    features = TrendFeatures(**{field.name: 1.0 for field in fields(TrendFeatures)})
    position = {"trade_id": "one", "symbol": "ADAUSDT", "entry_price": 100,
                "entry_ts": time.time(), "size_usd": 25, "max_hold_s": 300,
                "sl": 101, "tp": 95, "side": "SELL", "dynamic_exit_initial_stop": 101,
                "paper_fee_round_trip_fraction": 0.0004, "custom_evidence": {"note": "keep"},
                "_dyn_exit_trend_features": features, "_dyn_exit_features_ts": time.time(), "_dyn_exit_atr_bps": 20}
    pte._POSITIONS["one"] = position
    assert pte._save_paper_state()
    saved = json.loads((tmp_path / "paper_positions.json").read_text())["one"]
    cache_keys = {"_dyn_exit_trend_features", "_dyn_exit_features_ts", "_dyn_exit_atr_bps"}
    assert saved == {key: value for key, value in position.items() if key not in cache_keys}
    assert position["_dyn_exit_trend_features"] is features
    assert cache_keys <= position.keys()
    pte._POSITIONS.clear()
    pte._PAPER_STATE_STATUS, pte._PAPER_STATE_INITIALIZED = "UNINITIALIZED", False
    assert pte.initialize_paper_trade_executor()
    loaded = pte._POSITIONS["one"]
    assert not cache_keys & loaded.keys()
    assert loaded["dynamic_exit_initial_stop"] == 101
    assert loaded["custom_evidence"] == {"note": "keep"}


@pytest.mark.parametrize("invalid", [Decimal("1.25"), float("nan"), float("inf"), object()])
def test_runtime_cache_exclusion_does_not_hide_invalid_other_metadata(tmp_path, initialized_paper_executor, invalid):
    pte = initialized_paper_executor
    pte._POSITIONS["one"] = {"symbol": "ETHUSDT", "entry_price": 100}
    assert pte._save_paper_state()
    previous = (tmp_path / "paper_positions.json").read_bytes()
    pte._POSITIONS["one"].update(_dyn_exit_trend_features=object(), custom_evidence=invalid)
    assert pte._save_paper_state() is False
    assert (tmp_path / "paper_positions.json").read_bytes() == previous
    assert pte._PAPER_STATE_STATUS == "FAILED"
    assert "custom_evidence" in pte._POSITIONS["one"]
