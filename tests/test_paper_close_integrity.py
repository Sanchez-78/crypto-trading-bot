"""Exercise production close logic with in-memory persistence/learning adapters."""
import ast
import __future__
from concurrent.futures import ThreadPoolExecutor
import math
import os
from pathlib import Path
import threading
from typing import Optional, List
from unittest.mock import Mock

import pytest

from src.core.trade_metrics_contract import classify_outcome


@pytest.fixture
def close_scope(monkeypatch, tmp_path):
    from src.services import canonical_state
    from src.services import local_persistent_cache
    monkeypatch.setattr(canonical_state, "record_trade_outcome", Mock())
    monkeypatch.setattr(local_persistent_cache, "save_closed_trade", Mock(return_value=True))
    source = (Path(__file__).parents[1] / "src/services/paper_trade_executor.py").read_text(encoding="utf-8")
    names = {"close_paper_position", "update_paper_positions", "_effective_paper_hold_s", "_calculate_pnl", "_safe_float", "_is_d_neg_control_trade", "_is_eligible_canonical_paper_learning_trade",
             "_paper_close_journal", "_block_paper_state_on_close_error", "_project_journal_close_to_cache",
             "_finalize_journal_close", "_apply_paper_close_effects", "_commit_paper_close_result",
             "_paper_cost_fractions"}
    nodes = [n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name in names]
    scope = {
        "Optional": Optional, "List": List, "math": math, "os": os, "log": Mock(),
        "_STATE_FILE": str(tmp_path / "positions.json"),
        "_HARD_MAX_AGE_S": 3600, "_LAST_KNOWN_PRICE_MAX_AGE_S": 120, "_DEBUG_TP_SL_EVAL": False,
        "classify_outcome": classify_outcome, "_FEE_PCT": 0.0004, "_SLIPPAGE_PCT": 0,
        "_POSITION_LOCK": threading.RLock(), "_CLOSED_TRADES_LOCK": threading.RLock(),
        "_PAPER_CLOSED_TRADES_LOCK": threading.RLock(), "_CLOSED_TRADES_THIS_SESSION": set(),
        "_PAPER_CLOSED_TRADES_BUFFER": [], "_QUALITY_EXIT_LOGGED": set(), "_MAX_AGE_S": 900,
        "ELIGIBLE_PAPER_SOURCES": {"training_sampler", "paper_evidence_collection", "strict_take"},
        "_POSITIONS": {"trade-1": {"trade_id": "trade-1", "symbol": "ETHUSDT", "side": "BUY",
            "entry_price": 100, "entry_ts": 100, "size_usd": 10, "paper_source": "strict_take",
            "bucket": "A_STRICT_TAKE", "max_hold_s": 300}},
        "_get_v5_bridge": Mock(return_value=None),
        "_is_stale_paper_position": Mock(return_value=(False, "")),
        "_is_training_position": Mock(return_value=False),
    }
    for name in ("_require_paper_state_save", "_save_paper_state", "_log_quality_exit_once",
                 "_safe_learning_update_for_paper_trade", "_record_adaptive_learning_close",
                 "_safe_bucket_metrics_update_for_paper_trade", "_maybe_log_paper_quality_summary"):
        scope[name] = Mock(return_value=True)
    monkeypatch.delenv("PAPER_CANONICAL_PIPELINE", raising=False)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "paper_trade_executor.py", "exec",
                 flags=__future__.annotations.compiler_flag), scope)
    return scope


def test_strict_take_updates_learning_and_persisted_outcome(close_scope):
    from src.services import canonical_state
    closed = close_scope["close_paper_position"]("trade-1", 100.05, 150, "TIMEOUT")
    assert closed["outcome"] == "FLAT"
    assert closed["net_pnl_usd"] > 0
    assert closed["win"] == 0
    canonical_state.record_trade_outcome.assert_called_once_with("FLAT")
    close_scope["_safe_learning_update_for_paper_trade"].assert_called_once()
    close_scope["_record_adaptive_learning_close"].assert_called_once()
    assert not close_scope["_POSITIONS"]


def test_quarantined_close_removes_active_position_without_learning(close_scope):
    close_scope["_is_stale_paper_position"].return_value = (True, "unrealistic_move")
    result = close_scope["close_paper_position"]("trade-1", 150, 150, "TP")
    assert result["quarantined"] is True
    assert not close_scope["_POSITIONS"]
    close_scope["_safe_learning_update_for_paper_trade"].assert_not_called()


@pytest.mark.parametrize("flag", ["shadow_only", "learning_shadow_skip", "learning_shadow_only"])
def test_shadow_close_does_not_update_either_learner(close_scope, flag):
    bridge = Mock()
    close_scope["_get_v5_bridge"].return_value = bridge
    close_scope["_POSITIONS"]["trade-1"][flag] = True
    assert close_scope["close_paper_position"]("trade-1", 101, 150, "TP") is not None
    close_scope["_safe_learning_update_for_paper_trade"].assert_not_called()
    close_scope["_record_adaptive_learning_close"].assert_not_called()
    assert bridge.record_close.call_args.args[0].learning_eligible is False


def test_d_neg_control_is_ineligible_for_legacy_bridge_learning(close_scope):
    bridge = Mock()
    close_scope["_get_v5_bridge"].return_value = bridge
    close_scope["_POSITIONS"]["trade-1"]["bucket"] = "D_NEG_EV_CONTROL"
    assert close_scope["close_paper_position"]("trade-1", 101, 150, "TP") is not None
    assert bridge.record_close.call_args.args[0].learning_eligible is False
    close_scope["_safe_learning_update_for_paper_trade"].assert_not_called()
    close_scope["_record_adaptive_learning_close"].assert_not_called()


@pytest.mark.parametrize("exit_price", [99, 100.05, 101])
def test_legacy_bridge_readiness_keeps_entry_eligibility_for_all_outcomes(close_scope, exit_price):
    bridge = Mock()
    close_scope["_get_v5_bridge"].return_value = bridge
    close_scope["_POSITIONS"]["trade-1"]["readiness_eligible"] = True
    assert close_scope["close_paper_position"]("trade-1", exit_price, 150, "TIMEOUT") is not None
    event = bridge.record_close.call_args.args[0]
    assert event.learning_eligible is True
    assert event.readiness_eligible is True


def test_legacy_bridge_cannot_promote_evidence_close_to_readiness(close_scope):
    bridge = Mock()
    close_scope["_get_v5_bridge"].return_value = bridge
    close_scope["_POSITIONS"]["trade-1"]["readiness_eligible"] = False
    close_scope["close_paper_position"]("trade-1", 101, 150, "TP")
    assert bridge.record_close.call_args.args[0].readiness_eligible is False


@pytest.mark.parametrize("price", [float("nan"), float("inf"), 0, -1, None])
def test_invalid_exit_does_not_claim_position(close_scope, price):
    assert close_scope["close_paper_position"]("trade-1", price, 150, "TP") is None
    assert "trade-1" in close_scope["_POSITIONS"]
    assert not close_scope["_CLOSED_TRADES_THIS_SESSION"]


def test_invalid_position_can_be_repaired_and_retried(close_scope):
    close_scope["_POSITIONS"]["trade-1"]["entry_price"] = float("nan")
    assert close_scope["close_paper_position"]("trade-1", 101, 150, "TP") is None
    assert not close_scope["_CLOSED_TRADES_THIS_SESSION"]
    close_scope["_POSITIONS"]["trade-1"]["entry_price"] = 100
    assert close_scope["close_paper_position"]("trade-1", 101, 150, "TP") is not None


def test_concurrent_closes_produce_one_result_and_one_learning_update(close_scope):
    calculate = close_scope["_calculate_pnl"]
    barrier = threading.Barrier(2)
    def synchronized_calculation(**kwargs):
        result = calculate(**kwargs)
        barrier.wait(timeout=3)
        return result
    close_scope["_calculate_pnl"] = synchronized_calculation
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: close_scope["close_paper_position"]("trade-1", 101, 150, "TP"), range(2)))
    assert sum(result is not None for result in results) == 1
    close_scope["_safe_learning_update_for_paper_trade"].assert_called_once()
    assert len(close_scope["_PAPER_CLOSED_TRADES_BUFFER"]) == 1


@pytest.mark.parametrize("field, value", [("entry_price", 0), ("exit_price", float("inf")), ("size_usd", -1), ("fee_pct", float("nan")), ("slippage_pct", -0.01), ("side", "HOLD")])
def test_invalid_pnl_inputs_are_rejected(close_scope, field, value):
    args = dict(side="BUY", entry_price=100, exit_price=101, size_usd=10, fee_pct=0.0004, slippage_pct=0)
    args[field] = value
    with pytest.raises(ValueError):
        close_scope["_calculate_pnl"](**args)


def test_cached_quote_is_not_made_fresh_by_repeated_ticks(close_scope):
    pos = close_scope["_POSITIONS"]["trade-1"]
    pos.update(last_price=100, last_price_ts=100, tp=101, sl=99)
    assert close_scope["update_paper_positions"]({}, 150) == []
    assert pos["last_price_ts"] == 100
    assert close_scope["update_paper_positions"]({}, 250) == []
    assert pos["last_price_ts"] == 100


def test_nan_tick_does_not_poison_position(close_scope):
    pos = close_scope["_POSITIONS"]["trade-1"]
    pos.update(last_price=100, last_price_ts=100, tp=101, sl=99)
    assert close_scope["update_paper_positions"]({"ETHUSDT": float("nan")}, 150) == []
    assert pos["last_price"] == 100
    assert pos["last_price_ts"] == 100


def test_invalid_tick_timestamp_does_not_mutate_position(close_scope):
    pos = close_scope["_POSITIONS"]["trade-1"]
    before = dict(pos)
    assert close_scope["update_paper_positions"]({"ETHUSDT": 101}, float("nan")) == []
    assert pos == before


def test_tick_timeout_respects_same_explicit_hold_limit_as_scanner(close_scope):
    pos = close_scope["_POSITIONS"]["trade-1"]
    pos.update(explore_bucket="C_WEAK_EV", max_hold_s=600, timeout_s=900, tp=110, sl=90)
    assert close_scope["update_paper_positions"]({"ETHUSDT": 100}, 699) == []
    closed = close_scope["update_paper_positions"]({"ETHUSDT": 100}, 701)
    assert len(closed) == 1
    assert closed[0]["exit_reason"] == "TIMEOUT"
