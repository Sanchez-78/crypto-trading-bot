"""Canonical PAPER closes feed the next admission; no simulated learner rows.

The broker, journal, cache projection, policy reader, router and signal mapper
are real. Risk inputs and notification/legacy close hooks are isolated doubles.
Every state file, including import-time cache initialization, stays in tmp_path.
"""
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


START_MS = 1_800_000_000_000


@pytest.fixture
def lifecycle(monkeypatch, tmp_path, request):
    monkeypatch.chdir(tmp_path)
    settings = {
        "PAPER_ADAPTIVE_EXPLORATION_ENABLED": "true",
        "PAPER_EVIDENCE_STOP_RULE_ENABLED": "false",
        "TRADING_MODE": "paper_train", "PAPER_ONLY_MODE": "true",
        "ENABLE_REAL_ORDERS": "false", "REAL_ORDERS_ALLOWED": "false",
        "LIVE_TRADING_CONFIRMED": "false", "PAPER_DATA_COLLECTION_ONLY": "false",
        "PAPER_SYMBOL_BLACKLIST": "", "PAPER_TP_ZONE_BPS": "50",
        "PAPER_SL_ZONE_BPS": "25", "PAPER_MAX_POSITION_AGE_S": "900",
        "PAPER_FEE_PCT": "0.0008", "PAPER_SLIPPAGE_PCT": "0.0001",
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)

    from src.services import local_persistent_cache as cache
    from src.services import paper_source_learning as policy
    from src.services import signal_router
    from src.services.p0_risk_guard_v1 import RiskGuardResult
    from src.services.strategy_registry import StrategyRegistration, StrategyRegistry

    path = tmp_path / "canonical.sqlite"
    monkeypatch.setattr(cache, "LOCAL_DB_PATH", str(path))
    cache._init_db()
    # Request explicitly after the cwd/config/cache isolation is in place.
    broker = request.getfixturevalue("initialized_paper_executor")
    clock = [START_MS]
    monkeypatch.setattr(broker, "time", SimpleNamespace(time=lambda: clock[0] / 1000))
    for name, value in {
        "_FEE_PCT": 0.0008, "_SLIPPAGE_PCT": 0.0001,
        "_ROUND_TRIP_COST_BPS": 9.0, "_MAX_AGE_S": 900,
        "_POSITION_SIZE_BASE": 25.0, "_MIN_SEGMENT_PF": 0,
        "_TIME_BASED_FILTERING": False, "_learning_instance": None,
    }.items():
        monkeypatch.setattr(broker, name, value)
    monkeypatch.setattr(broker, "_get_v5_bridge", Mock(return_value=None))
    monkeypatch.setattr(broker, "record_paper_entry", Mock())
    monkeypatch.setattr(broker, "_apply_paper_close_effects", Mock())
    monkeypatch.setattr(signal_router, "_source_metrics", {})
    risk = Mock(return_value=RiskGuardResult(allowed=True, reason="fixture risk inputs"))
    registry = StrategyRegistry()
    registry.register(StrategyRegistration(
        strategy_id="trend_cost_aware", current_version="1", enabled=True,
        evidence_only=True, allowed_symbols=frozenset({"ETHUSDT"}),
        allowed_regimes=frozenset({"BULL_TREND"}), allowed_sides=frozenset({"BUY", "SELL"}),
        exit_profile="dynamic_trend_exit_v1", minimum_warmup_seconds=0,
        required_feature_schema_version="v1",
    ))
    policy.validate_config()
    return SimpleNamespace(broker=broker, cache=cache, policy=policy, path=path,
                           clock=clock, risk=risk, registry=registry)


def _signal(identity, at_ms, side="BUY"):
    from src.services.strategy_contracts import StrategySignal
    stop, target = (99.75, 100.5) if side == "BUY" else (100.25, 99.5)
    return StrategySignal(
        signal_id=identity, strategy_id="trend_cost_aware", strategy_version="1",
        symbol="ETHUSDT", side=side, regime="BULL_TREND", learning_source="trend_cost_aware_v1",
        generated_event_time_ms=at_ms, generated_processing_time_ms=at_ms,
        market_data_event_time_ms=at_ms, feature_snapshot_time_ms=at_ms,
        expected_horizon_seconds=300, reference_price=100.0,
        gross_expected_move_bps=100.0, expected_cost_bps=10.0,
        uncertainty_buffer_bps=2.0, net_expected_edge_bps=88.0, confidence=0.6,
        invalidation_price=stop, initial_stop_price=stop, target_reference_price=target,
        exit_profile="dynamic_trend_exit_v1", feature_schema_version="v1",
        evidence_only=True, shadow_only=False,
    )


def _route(world, signal):
    from src.services.signal_router import evaluate_signal_for_paper_entry
    return evaluate_signal_for_paper_entry(
        signal, registry=world.registry, paper_learning_fn=world.policy.evaluate,
        risk_guard_fn=world.risk, best_bid=99.99, best_ask=100.01,
        requested_notional=25.0, visible_top_notional=1000.0,
        realized_volatility_bps=10.0, realized_volatility_bps_per_second=0.1,
        decision_latency_ms=20.0, now_ms=signal.generated_processing_time_ms,
    )


def _context(world, signal):
    return world.policy.LearningContext(
        signal.learning_source, signal.strategy_version, signal.exit_profile,
        world.policy.profile_signature(), signal.symbol, signal.regime, signal.side,
    )


def _open(world, signal, evaluation=None):
    from src.services.p0_8_plus_live_pipeline import _map_to_legacy_signal
    from src.services.p0_8_plus_shadow_evaluator import CandidateEvaluation
    evaluation = evaluation if evaluation is not None else _route(world, signal)
    assert evaluation.admitted, evaluation
    assert evaluation.p0_strict_ev is False
    assert evaluation.p0_readiness_eligible is False
    candidate = CandidateEvaluation(signal.symbol, signal.strategy_id, signal.side,
        signal.regime, 0.8, signal, evaluation, "live")
    # The mapper receives the side-crossed quote, as in run_live_tick.
    entry_price = 100.01 if signal.side == "BUY" else 99.99
    mapped, extra = _map_to_legacy_signal(candidate, entry_price)
    assert world.policy.metadata_from_tags(extra["tags"]) == evaluation.learning_metadata
    world.clock[0] = signal.generated_processing_time_ms
    opened = world.broker.open_paper_position(
        mapped, entry_price, world.clock[0] / 1000,
        reason="P0_8_PLUS_EVIDENCE_COLLECTION", extra=extra,
    )
    assert opened["status"] == "opened", opened
    saved = json.loads(Path(world.broker._STATE_FILE).read_text(encoding="utf-8"))[opened["trade_id"]]
    assert saved["side"] == signal.side
    assert saved["learning_source"] == signal.learning_source
    assert saved["tp_sl_profile"] == signal.exit_profile
    assert saved["strict_ev"] is False and saved["readiness_eligible"] is False
    assert saved.get("real_readiness_eligible") is not True
    assert world.policy.metadata_from_tags(saved["tags"]) == evaluation.learning_metadata
    return opened, evaluation, mapped, extra


def _close_loss(world, opened, side):
    world.clock[0] += 10_000
    exit_price = opened["entry_price"] * (0.99 if side == "BUY" else 1.01)
    return world.broker.close_paper_position(opened["trade_id"], exit_price,
                                             world.clock[0] / 1000, "SL")


def _restart(world):
    broker = world.broker
    broker._POSITIONS.clear()
    broker._CLOSED_TRADES_THIS_SESSION.clear()
    broker._PAPER_STATE_INITIALIZED = False
    broker._PAPER_STATE_STATUS = "UNINITIALIZED"
    assert broker.initialize_paper_trade_executor()


def _rows(world):
    with sqlite3.connect(world.path) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute("SELECT * FROM closed_trades ORDER BY exit_ts,trade_id")]


@pytest.mark.parametrize("side", ["BUY", "SELL"])
def test_real_closes_change_next_choice_and_control_still_trades_without_duplicate_samples(lifecycle, side):
    world = lifecycle
    next_ms = START_MS + 100_000
    # Select a deterministic non-control candidate without depending on hash implementation.
    for index in range(100):
        next_signal = _signal(f"next-choice-{index}", next_ms, side)
        before = _route(world, next_signal)
        if (before.learning_metadata["policy_action"] == "WARMUP"
                and before.learning_metadata["policy_draw"] > 0.5):
            break
    else:
        pytest.fail("No non-control fixture decision found")
    assert before.admitted and before.learning_metadata["policy_n"] == 0

    for index in range(5):
        signal = _signal(f"warmup-{index}", START_MS + index * 20_000, side)
        opened, evaluation, _, _ = _open(world, signal)
        assert evaluation.learning_metadata["policy_n"] == index
        assert len(world.policy.read_outcomes(world.path, _context(world, signal),
            as_of_ms=signal.generated_processing_time_ms)) == index
        closed = _close_loss(world, opened, side)
        assert closed["pnl_pct"] == pytest.approx(-1.09)  # -100 bps movement, -9 bps costs
        assert closed["outcome"] == "LOSS"
        row = _rows(world)[-1]
        assert row["side"] == side and row["tp_sl_profile"] == signal.exit_profile
        assert row["learning_source"] == signal.learning_source
        assert row["paper_source"] == "p0_8_plus_evidence_collection"
        assert row["readiness_eligible"] == 0 and row["real_readiness_eligible"] != 1
        assert world.policy.metadata_from_tags(json.loads(row["tags_json"])) == evaluation.learning_metadata
        assert world.broker._paper_close_journal().get(opened["trade_id"])["stage"] == "done"

    risk_calls = world.risk.call_count
    after = _route(world, next_signal)
    assert not after.admitted and after.decision_code == "P0_REJECT_PAPER_LEARNING"
    assert after.learning_metadata["policy_action"] == "HOLD"
    assert after.learning_metadata["policy_n"] == after.learning_metadata["policy_context_n"] == 5
    assert after.learning_metadata["policy_mean_net_bps"] < 0
    assert after.learning_metadata["policy_probability"] < before.learning_metadata["policy_probability"]
    assert after.learning_metadata["policy_draw"] == before.learning_metadata["policy_draw"]
    assert after.learning_metadata["policy_training_hash"] != before.learning_metadata["policy_training_hash"]
    assert world.risk.call_count == risk_calls  # HOLD never reaches risk or executor
    assert not world.broker.get_paper_open_positions()

    # Continued exploration remains subject to the real router, risk and broker.
    for index in range(100):
        control_signal = _signal(f"control-{index}", next_ms + 1000, side)
        control = _route(world, control_signal)
        if control.learning_metadata["policy_action"] == "CONTROL":
            break
    else:
        pytest.fail("No control fixture decision found")
    opened, _, mapped, extra = _open(world, control_signal, control)
    closed = _close_loss(world, opened, side)
    assert closed is not None
    context = _context(world, control_signal)
    outcomes = world.policy.read_outcomes(world.path, context, as_of_ms=world.clock[0])
    assert len(outcomes) == 6
    assert [row.net_bps for row in outcomes] == pytest.approx([-109.0] * 6)
    assert world.broker.close_paper_position(opened["trade_id"], 90, world.clock[0] / 1000, "SL") is None
    _restart(world)
    assert not world.broker.get_paper_open_positions()
    assert world.broker.close_paper_position(opened["trade_id"], 90, world.clock[0] / 1000, "SL") is None
    duplicate = world.broker.open_paper_position(mapped, opened["entry_price"], world.clock[0] / 1000,
                                                "P0_8_PLUS_EVIDENCE_COLLECTION", extra=extra)
    assert duplicate["reason"] == "duplicate_decision"
    assert world.policy.read_outcomes(world.path, context, as_of_ms=world.clock[0]) == outcomes
    assert len(_rows(world)) == 6
    assert world.broker._apply_paper_close_effects.call_count == 6
    assert _route(world, next_signal).learning_metadata == after.learning_metadata  # no future leakage


@pytest.mark.parametrize("failure", ["before_cache_commit", "after_cache_commit"])
def test_recovery_preserves_original_outcome_and_policy_attribution_once(lifecycle, monkeypatch, failure):
    from src.services.paper_close_journal import PaperCloseJournal
    world = lifecycle
    signal = _signal("recover-close", START_MS, "SELL")
    opened, evaluation, _, _ = _open(world, signal)
    original_save = world.cache.save_closed_trade
    original_ack = PaperCloseJournal.cache_written
    if failure == "before_cache_commit":
        monkeypatch.setattr(world.cache, "save_closed_trade", Mock(return_value=False))
        error = OSError
    else:
        monkeypatch.setattr(PaperCloseJournal, "cache_written", Mock(side_effect=SystemExit("fixture crash")))
        error = SystemExit
    with pytest.raises(error):
        _close_loss(world, opened, signal.side)
    entry = world.broker._paper_close_journal().get(opened["trade_id"])
    assert entry["stage"] == "prepared"
    assert world.policy.metadata_from_tags(entry["closed_trade"]["tags"]) == evaluation.learning_metadata
    observed = world.policy.read_outcomes(world.path, _context(world, signal), as_of_ms=world.clock[0])
    assert len(observed) == (0 if failure == "before_cache_commit" else 1)
    world.broker._apply_paper_close_effects.assert_not_called()
    monkeypatch.setattr(world.cache, "save_closed_trade", original_save)
    monkeypatch.setattr(PaperCloseJournal, "cache_written", original_ack)
    _restart(world)
    outcomes = world.policy.read_outcomes(world.path, _context(world, signal), as_of_ms=world.clock[0])
    assert len(outcomes) == 1 and outcomes[0].net_bps == pytest.approx(-109.0)
    assert outcomes[0].entry_ms == START_MS and outcomes[0].exit_ms == START_MS + 10_000
    assert _rows(world)[0]["exit_price"] == entry["closed_trade"]["exit_price"]
    assert world.broker.close_paper_position(opened["trade_id"], 1, world.clock[0] / 1000, "TP") is None
    _restart(world)
    assert world.policy.read_outcomes(world.path, _context(world, signal), as_of_ms=world.clock[0]) == outcomes
    assert len(_rows(world)) == 1
    world.broker._apply_paper_close_effects.assert_called_once()
    next_decision = _route(world, _signal("after-recovery", world.clock[0] + 1000, "SELL"))
    assert next_decision.learning_metadata["policy_n"] == next_decision.learning_metadata["policy_context_n"] == 1


def test_actual_sqlite_outcome_keeps_source_profile_and_side_context_separate(lifecycle):
    world = lifecycle
    signal = _signal("attribution", START_MS)
    opened, _, _, _ = _open(world, signal)
    _close_loss(world, opened, "BUY")
    context = _context(world, signal)
    own = world.policy.read_outcomes(world.path, context, as_of_ms=world.clock[0])
    assert len(own) == 1 and own[0].context_key == context.key
    for changed in (
        replace(context, learning_source="volatility_breakout_v1"),
        replace(context, strategy_version="2"),
        replace(context, exit_profile="other_exit_v1"),
        replace(context, profile_signature="different-cost-profile"),
    ):
        assert world.policy.read_outcomes(world.path, changed, as_of_ms=world.clock[0]) == []
    opposite = replace(context, side="SELL")
    # Other sides may contribute to the declared source/profile prior, never own-context n.
    rows = world.policy.read_outcomes(world.path, opposite, as_of_ms=world.clock[0])
    decision = world.policy.decide(opposite, rows, decision_id="opposite", as_of_ms=world.clock[0])
    assert decision.n == 1 and decision.context_n == 0
    assert decision.context_key != own[0].context_key
    with sqlite3.connect(world.path) as connection:
        connection.execute("UPDATE closed_trades SET side='SELL' WHERE trade_id=?", (opened["trade_id"],))
    rejected = _route(world, _signal("tampered-history", world.clock[0] + 1000))
    assert not rejected.admitted and rejected.decision_code == "P0_REJECT_PAPER_LEARNING"
    assert not rejected.p0_readiness_eligible and not rejected.p0_strict_ev
    assert len(_rows(world)) == 1
