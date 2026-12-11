"""Offline controls cannot affect admission, execution or portfolio state."""
from collections import Counter
from dataclasses import replace
import json
import math
import sqlite3

import pytest

from scripts.e1_e4_counterfactual import Observation, load_observations, simulate
from src.services.cost_model import CostBreakdown
from src.services.stonkfly.research import (
    RewardDecision, TradeOutcome, SignalSample, reward_for_decision,
    mirror_returns, matched_frequency_labels, shuffled_rewards,
    offline_directional_candidate, chronological_split, summarize_outcomes,
    signal_diagnostics, bucketed_summary, paired_ab_report,
    evaluate_shadow_observation, buy_and_hold_baseline,
    normalize_observation_for_offline,
    evaluate_dynamic_exit_path,
)


def outcome(**kwargs):
    fields = dict(decision_id="decision-1", strategy_id="stonkfly_plastic_v1",
                  symbol="BTCUSDT", side="LONG", entry_timestamp_ms=1000,
                  exit_timestamp_ms=2000, exit_reason="TP", exit_profile="declared_fixed_profile",
                  gross_pnl=2.0, fees=0.1, size_usd=100.0,
                  observation_id="observation-1", input_sha256="abc", cost_signature="cost-1")
    fields.update(kwargs)
    return TradeOutcome(**fields)


def decision(**kwargs):
    fields = dict(decision_id="decision-1", strategy_id="stonkfly_plastic_v1",
                  symbol="BTCUSDT", side="LONG", entry_timestamp_ms=1000)
    fields.update(kwargs)
    return RewardDecision(**fields)


def sample(**kwargs):
    fields = dict(observation_id="observation-1", strategy_id="stonkfly_plastic_v1",
                  symbol="BTCUSDT", observation_timestamp_ms=1000, input_sha256="abc",
                  label="BUY", neural={"difference_hz": 2.0, "gate_spikes": 4.0},
                  cost_signature="cost-1", exit_profile="declared_fixed_profile")
    fields.update(kwargs)
    return SignalSample(**fields)


def test_existing_dynamic_exit_is_reused_without_future_mfe(cost):
    from src.services.dynamic_trend_exit_v1 import ExitEvaluationInput
    inputs = [ExitEvaluationInput("BUY", 100, p, 99, 99, 105, 1000, t, 600, 100, 100000,
                                  "BULL_TREND") for p, t in [(100, 2000), (98, 3000)]]
    result = evaluate_dynamic_exit_path(inputs, decision_id="d", strategy_id="stonkfly_frozen_directional_offline_v1",
                                        symbol="BTCUSDT", cost=cost, size_usd=100)
    assert result.exit_profile == "dynamic_trend_exit_v1"
    assert result.gross_pnl == pytest.approx(-2.0)  # PAPER closes at tick 98, not stop 99
    assert result.exit_timestamp_ms == 3000
    assert result.post_cost_pnl < result.gross_pnl


def test_dynamic_path_without_exit_does_not_invent_outcome(cost):
    from src.services.dynamic_trend_exit_v1 import ExitEvaluationInput
    context = ExitEvaluationInput("BUY", 100, 100, 99, 99, 105, 1000, 2000, 600, 100, 0, "BULL_TREND")
    args = dict(decision_id="d", strategy_id="stonkfly_plastic_directional_offline_v1", symbol="BTCUSDT", cost=cost, size_usd=100)
    assert evaluate_dynamic_exit_path([context], **args) is None
    with pytest.raises(ValueError, match="chronological"):
        evaluate_dynamic_exit_path([context, context], **args)


@pytest.mark.parametrize("side,stop,target,current,reason,gross", [
    ("LONG", 99, 105, 98, "HARD_STOP_VOLATILITY", -2),
    ("SHORT", 101, 95, 102, "HARD_STOP_VOLATILITY", -2),
    ("LONG", 99, 105, 106, "DYNAMIC_TARGET_EXIT", 6),
    ("SHORT", 101, 95, 94, "DYNAMIC_TARGET_EXIT", 6),
])
def test_dynamic_gap_fill_uses_actual_tick_for_both_sides(cost, side, stop, target, current, reason, gross):
    from src.services.dynamic_trend_exit_v1 import ExitEvaluationInput
    # High ATR keeps trailing inactive, isolating the stop/target fill contract.
    context = ExitEvaluationInput(side, 100, current, stop, stop, target, 1000, 2000,
                                  600, 1000, 0, "SIDEWAYS")
    result = evaluate_dynamic_exit_path([context], decision_id="gap-decision",
        strategy_id="stonkfly_plastic_directional_offline_v1", symbol="BTCUSDT",
        cost=cost, size_usd=100, input_sha256="input-before-gap")
    assert result.side == side and result.exit_reason == reason
    assert result.gross_pnl == pytest.approx(gross)
    assert result.post_cost_pnl == pytest.approx(gross - 0.135)
    # The fill fix must not drop or double-count any supplied research cost.
    assert result.fees == pytest.approx(0.08)
    assert result.slippage == pytest.approx(0.01)
    assert result.spread_cost == pytest.approx(0.02)
    assert result.funding == pytest.approx(0.02)
    assert result.latency_cost == pytest.approx(0.005)
    assert result.decision_id == "gap-decision" and result.input_sha256 == "input-before-gap"
    assert result.entry_timestamp_ms == 1000 and result.exit_timestamp_ms == 2000


@pytest.mark.parametrize("side,stop,target,peak,reversal", [
    ("LONG", 99, 110, 103, 101.5),
    ("SHORT", 101, 90, 97, 98.5),
])
def test_profitable_dynamic_trailing_exit_accounts_actual_reversal_tick(cost, side, stop, target, peak, reversal):
    from src.services.dynamic_trend_exit_v1 import ExitEvaluationInput
    contexts = [ExitEvaluationInput(side, 100, price, stop, stop, target, 1000, timestamp,
                                   600, 100, 0, "SIDEWAYS")
                for price, timestamp in ((peak, 2000), (reversal, 3000))]
    result = evaluate_dynamic_exit_path(contexts, decision_id="trail-decision",
        strategy_id="stonkfly_plastic_directional_offline_v1", symbol="BTCUSDT", cost=cost, size_usd=100)
    assert result.exit_reason == "HARD_STOP_STRUCTURAL"
    # Stop ratchets to 102 / 98, then the observed reversal gaps 0.5 past it.
    assert result.gross_pnl == pytest.approx(1.5)
    assert result.post_cost_pnl == pytest.approx(1.365)
    assert result.exit_timestamp_ms == 3000


@pytest.mark.parametrize("field", ["entry_price", "current_price"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), 0, -1, True])
def test_dynamic_fill_revalidates_numeric_prices_before_accounting(cost, field, value):
    from src.services.dynamic_trend_exit_v1 import ExitEvaluationInput
    context = ExitEvaluationInput("LONG", 100, 98, 99, 99, 105, 1000, 2000, 600, 1000, 0, "SIDEWAYS")
    # Treat the context as external/deserialized evidence: evaluation must retain
    # its own strict boundary even if constructor validation was bypassed.
    object.__setattr__(context, field, value)
    with pytest.raises(ValueError):
        evaluate_dynamic_exit_path([context], decision_id="invalid-price",
            strategy_id="stonkfly_plastic_directional_offline_v1", symbol="BTCUSDT", cost=cost, size_usd=100)


@pytest.fixture
def cost():
    return CostBreakdown(entry_fee_bps=4, expected_exit_fee_bps=4,
                         entry_spread_cost_bps=1, expected_exit_spread_cost_bps=1,
                         expected_entry_slippage_bps=0.5, expected_exit_slippage_bps=0.5,
                         expected_funding_bps=2, latency_adverse_move_bps=0.5)


def test_mirror_inverts_every_log_return_and_is_involution():
    original = [100.0, 110.0, 20.0, 350.0]
    mirrored = mirror_returns(original)
    assert all(price > 0 for price in mirrored)
    assert mirror_returns(mirrored) == pytest.approx(original)
    for a, b, ma, mb in zip(original, original[1:], mirrored, mirrored[1:]):
        assert math.log(mb / ma) == pytest.approx(-math.log(b / a))
    assert original == [100.0, 110.0, 20.0, 350.0]


@pytest.mark.parametrize("prices", [[1, 0], [1, -1], [1, float("nan")], [1, float("inf")], [1e300, 1e-300]])
def test_mirror_never_returns_invalid_prices(prices):
    with pytest.raises(ValueError):
        mirror_returns(prices)


def test_random_and_reward_controls_preserve_frequency_and_are_reproducible():
    labels = ["BUY"] * 9 + ["SELL"] * 4 + ["HOLD"] * 7
    shuffled = matched_frequency_labels(labels, seed=124)
    assert Counter(shuffled) == Counter(labels)
    assert shuffled == matched_frequency_labels(labels, seed=124)
    assert shuffled != tuple(labels)
    rewards = [1.0, -2.0, None, 0.0, 6.0]
    assert Counter(shuffled_rewards(rewards, seed=8)) == Counter(rewards)
    assert shuffled_rewards(rewards, seed=8) == shuffled_rewards(rewards, seed=8)
    assert labels[0] == "BUY" and rewards == [1.0, -2.0, None, 0.0, 6.0]


def test_random_controls_reject_invalid_labels_or_values():
    with pytest.raises(ValueError):
        matched_frequency_labels(["SHORT"], seed=1)
    with pytest.raises(ValueError):
        shuffled_rewards([float("nan")], seed=1)


def test_sell_never_silently_maps_to_short():
    for label in ("BUY", "SELL", "HOLD"):
        assert offline_directional_candidate(label, "stonkfly_plastic_v1") is None
    candidate = offline_directional_candidate("SELL", "stonkfly_plastic_v1", enabled=True)
    assert candidate.side == "SHORT"
    assert candidate.strategy_id == "stonkfly_plastic_directional_offline_v1"
    assert candidate.learning_source == candidate.strategy_id
    assert candidate.shadow_only and not candidate.readiness_eligible and not candidate.execution_allowed
    assert offline_directional_candidate("HOLD", "stonkfly_plastic_v1", enabled=True) is None


def test_neutral_path_reinterpretation_requires_explicit_offline_mode_and_source(cost):
    observed = Observation("obs", "BTCUSDT", "OBSERVE", "BEAR", 1000,
                           {("adv", 30): 5000, ("fav", 20): 9000}, -10, "ok", horizon_ms=10000)
    args = dict(source="stonkfly_plastic_v1")
    assert normalize_observation_for_offline(observed, "SELL", "stonkfly_plastic_v1", **args) is None
    candidate, short_path = normalize_observation_for_offline(observed, "SELL", "stonkfly_plastic_v1", enabled=True, **args)
    assert short_path.first_cross == {("fav", 30): 5000, ("adv", 20): 9000}
    assert short_path.final_close_bps == 10 and short_path.side == "SHORT"
    assert short_path.horizon_ms == observed.horizon_ms == 10000
    assert observed.final_close_bps == -10 and observed.side == "OBSERVE"
    trade = evaluate_shadow_observation(short_path, decision_id="d", strategy_id=candidate.strategy_id,
                                        tp_bps=30, sl_bps=20, horizon_ms=10000,
                                        exit_profile="declared_fixed_profile", cost=cost, size_usd=100)
    assert trade.exit_reason == "TP" and trade.gross_pnl == pytest.approx(0.3)
    with pytest.raises(ValueError):
        normalize_observation_for_offline(observed, "SELL", "stonkfly_plastic_v1", source="dev_fade_shadow", enabled=True)
    assert normalize_observation_for_offline(observed, "HOLD", "stonkfly_plastic_v1", enabled=True, **args) is None


def test_disabled_and_frozen_rewards_are_always_none():
    assert reward_for_decision("disabled", decision(), [outcome()]) is None
    assert reward_for_decision("attributable_trade_outcome", decision(strategy_id="stonkfly_frozen_v1"), [outcome()]) is None


def test_attributable_reward_is_actual_net_not_gross_or_other_trade():
    closed = outcome(gross_pnl=2, fees=1, funding=0.5, slippage=0.2, spread_cost=0.2, latency_cost=0.3)
    result = reward_for_decision("attributable_trade_outcome", decision(), [closed])
    assert result.value == pytest.approx(-0.2)
    assert result.reinforcement == "aversive"
    assert result.decision_id == closed.decision_id
    assert result.reward_type == "attributable_trade_outcome"


@pytest.mark.parametrize("change", [
    {"strategy_id": "stonkfly_frozen_v1"}, {"symbol": "ETHUSDT"},
    {"side": "SHORT"}, {"entry_timestamp_ms": 1001}, {"decision_id": "elsewhere"},
])
def test_reward_attribution_requires_exact_identity(change):
    assert reward_for_decision("attributable_trade_outcome", decision(), [outcome(**change)]) is None


def test_duplicate_close_rewards_fail_closed_including_identical_duplicates():
    trade = outcome()
    assert reward_for_decision("attributable_trade_outcome", decision(), [trade, trade]) is None
    assert reward_for_decision("attributable_trade_outcome", decision(), []) is None


def test_portfolio_reward_is_explicit_reference_and_isolated_by_symbol():
    args = dict(anchor_equity=100, current_equity=101,
                reference_strategy_id="stonkfly_plastic_v1", reference_symbol="BTCUSDT")
    reward = reward_for_decision("portfolio_delta_reference", decision(), **args)
    assert reward.value == 1 and reward.reinforcement == "reward"
    assert reward.reward_type == "portfolio_delta_reference"
    assert reward_for_decision("portfolio_delta_reference", decision(), **{**args, "reference_symbol": "ETHUSDT"}) is None
    assert reward_for_decision("portfolio_delta_reference", decision(), **{**args, "current_equity": float("nan")}) is None
    with pytest.raises(ValueError):
        reward_for_decision("dopamine_bypass", decision())


@pytest.mark.parametrize("change", [
    {"gross_pnl": float("inf")}, {"gross_pnl": float("nan")}, {"fees": -1},
    {"size_usd": 0}, {"size_usd": -1}, {"exit_timestamp_ms": 999},
    {"entry_timestamp_ms": True}, {"exit_reason": ""}, {"exit_profile": ""},
])
def test_invalid_outcomes_are_rejected(change):
    with pytest.raises(ValueError):
        outcome(**change)


def test_chronological_split_purges_future_outcomes_and_embargo():
    rows = [outcome(decision_id=str(i), entry_timestamp_ms=entry, exit_timestamp_ms=end)
            for i, (entry, end) in enumerate([(100, 190), (199, 201), (200, 210), (220, 250),
                                             (299, 300), (310, 330), (330, 400)])]
    split = chronological_split(list(reversed(rows)), train_until_ms=200,
                                validation_until_ms=300, test_until_ms=400, embargo_ms=10)
    assert [o.decision_id for o in split.train] == ["0"]
    assert [o.decision_id for o in split.validation] == ["3"]
    assert [o.decision_id for o in split.test] == ["5"]
    assert {o.decision_id for o in split.purged} == {"1", "2", "4", "6"}
    assert max(o.exit_timestamp_ms for o in split.train) < min(o.entry_timestamp_ms for o in split.validation)
    assert max(o.exit_timestamp_ms for o in split.validation) < min(o.entry_timestamp_ms for o in split.test)


def test_equal_timestamp_samples_never_cross_split():
    rows = [outcome(decision_id=str(i), entry_timestamp_ms=200, exit_timestamp_ms=250) for i in range(5)]
    split = chronological_split(rows, train_until_ms=200, validation_until_ms=300, test_until_ms=400)
    assert len(split.validation) == 5 and not split.train and not split.test
    with pytest.raises(ValueError):
        chronological_split(rows, train_until_ms=300, validation_until_ms=200, test_until_ms=400)


def test_stats_use_existing_deadband_flat_denominator_and_net_pf():
    rows = [outcome(decision_id=str(i), gross_pnl=gross, fees=0, exit_reason=reason,
                    exit_timestamp_ms=2000 + i * 1000, side=side, regime=regime)
            for i, (gross, reason, side, regime) in enumerate([
                (1.0, "TP", "LONG", "BULL"), (-0.5, "SL", "SHORT", "BEAR"),
                (0.02, "TIMEOUT_FLAT", "LONG", "BULL")])]
    report = summarize_outcomes(rows)
    assert report["wins"] == 1 and report["losses"] == 1 and report["flats"] == 1
    assert report["wr"] == pytest.approx(1 / 3)
    assert report["pf"] == pytest.approx(2.04)
    assert report["net_pnl"] == pytest.approx(0.52)
    assert report["median_pnl"] == 0.02
    assert report["max_closed_pnl_drawdown_usd"] == 0.5
    assert report["timeout_fraction"] == pytest.approx(1 / 3)
    assert report["avg_holding_seconds"] == 2
    assert report["side_breakdown"]["SHORT"]["n"] == 1
    assert report["regime_breakdown"]["BULL"]["n"] == 2
    assert not report["readiness_eligible"]
    json.dumps(report, allow_nan=False)


def test_stats_do_not_merge_variants_or_double_count_close():
    trade = outcome()
    with pytest.raises(ValueError, match="mixed_strategy"):
        summarize_outcomes([trade, replace(trade, strategy_id="stonkfly_frozen_v1")])
    with pytest.raises(ValueError, match="duplicate"):
        summarize_outcomes([trade, trade])
    assert summarize_outcomes([])["pf"] == 0
    only_win = summarize_outcomes([trade])
    assert only_win["pf"] == 999 and only_win["profit_factor_capped"]


def test_costs_reconcile_and_funding_credit_remains_credit():
    trade = outcome(gross_pnl=2, fees=0.3, funding=-0.1, slippage=0.2, spread_cost=0.1, latency_cost=0.05)
    report = summarize_outcomes([trade])
    assert report["net_pnl"] == pytest.approx(1.45)
    assert report["gross_pnl"] - sum(report[k] for k in ("fees", "funding", "slippage", "spread_cost", "latency_cost")) == pytest.approx(report["net_pnl"])


def test_counterfactual_reuses_existing_model_with_explicit_costs(cost):
    observed = Observation("obs", "BTCUSDT", "LONG", "BULL", 1000,
                           {("fav", 30): 5000, ("adv", 20): 9000}, 10, "ok", horizon_ms=10000)
    trade = evaluate_shadow_observation(observed, decision_id="d", strategy_id="stonkfly_frozen_directional_offline_v1",
                                        tp_bps=30, sl_bps=20, horizon_ms=10000,
                                        exit_profile="declared_fixed_profile", cost=cost, size_usd=100)
    assert trade.post_cost_pnl == pytest.approx(simulate(observed, 30, 20, cost.all_in_cost_bps) / 100)
    assert trade.exit_timestamp_ms == 5000 and trade.exit_reason == "TP"
    assert trade.fees == pytest.approx(0.08) and trade.funding == pytest.approx(0.02)
    assert trade.spread_cost == pytest.approx(0.02)


@pytest.mark.parametrize("crossings,reason,end", [({("adv", 20): 5000}, "SL", 5000), ({}, "TIMEOUT", 11000)])
def test_counterfactual_stop_and_timeout_use_recorded_path(cost, crossings, reason, end):
    observed = Observation("obs", "BTCUSDT", "SHORT", "BEAR", 1000, crossings, -8, "ok", horizon_ms=10000)
    trade = evaluate_shadow_observation(observed, decision_id="d", strategy_id="stonkfly_plastic_directional_offline_v1",
                                        tp_bps=30, sl_bps=20, horizon_ms=10000,
                                        exit_profile="declared_fixed_profile", cost=cost, size_usd=100)
    assert trade.exit_reason == reason and trade.exit_timestamp_ms == end
    assert trade.post_cost_pnl == pytest.approx(simulate(observed, 30, 20, cost.all_in_cost_bps) / 100)


@pytest.mark.parametrize("side,quality,crossings,strategy", [
    ("SELL", "ok", {}, "stonkfly_plastic_directional_offline_v1"),
    ("LONG", "partial_shutdown", {}, "stonkfly_plastic_directional_offline_v1"),
    ("LONG", "ok", {("fav", 30): 5000, ("adv", 20): 5000}, "stonkfly_plastic_directional_offline_v1"),
    ("LONG", "ok", {("fav", 30): 11000}, "stonkfly_plastic_directional_offline_v1"),
    ("LONG", "ok", {}, "stonkfly_plastic_v1"),
])
def test_counterfactual_rejects_semantic_ambiguity_or_incomplete_evidence(cost, side, quality, crossings, strategy):
    observed = Observation("obs", "BTCUSDT", side, "BULL", 1000, crossings, 0, quality, horizon_ms=10000)
    with pytest.raises(ValueError):
        evaluate_shadow_observation(observed, decision_id="d", strategy_id=strategy,
                                    tp_bps=30, sl_bps=20, horizon_ms=10000,
                                    exit_profile="declared_fixed_profile", cost=cost, size_usd=100)


@pytest.mark.parametrize("recorded_horizon", [None, 1000, 20000, True, 10000.0, "10000", 0, -1])
@pytest.mark.parametrize("crossings", [{}, {("fav", 30): 5000}])
def test_counterfactual_rejects_unknown_changed_or_invalid_recorded_horizon(cost, recorded_horizon, crossings):
    observed = Observation("obs", "BTCUSDT", "LONG", "BULL", 1000, crossings, 40, "ok",
                           horizon_ms=recorded_horizon)
    with pytest.raises(ValueError, match="recorded_observation_horizon"):
        evaluate_shadow_observation(observed, decision_id="d", strategy_id="stonkfly_frozen_directional_offline_v1",
                                    tp_bps=30, sl_bps=20, horizon_ms=10000,
                                    exit_profile="declared_fixed_profile", cost=cost, size_usd=100)


@pytest.mark.parametrize("with_horizon", [True, False])
def test_loader_preserves_horizon_and_source_isolation_without_guessing_legacy_metadata(tmp_path, cost, with_horizon):
    db = tmp_path / "paths.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE shadow_excursion_observations (observation_id TEXT, symbol TEXT, "
                     "side TEXT, regime TEXT, signal_ts_ms INTEGER, data_quality TEXT, completed INTEGER, source TEXT)"
                     )
        if with_horizon:
            conn.execute("ALTER TABLE shadow_excursion_observations ADD COLUMN horizon_ms INTEGER")
        conn.execute("CREATE TABLE shadow_first_crossing (observation_id TEXT, direction TEXT, level_bps INTEGER, first_cross_ms INTEGER)")
        conn.execute("CREATE TABLE shadow_path_1s (observation_id TEXT, second_offset INTEGER, close_bps REAL)")
        for source in ("dev_fade_shadow", "stonkfly_frozen_v1", "stonkfly_plastic_v1"):
            conn.execute("INSERT INTO shadow_excursion_observations "
                         "(observation_id,symbol,side,regime,signal_ts_ms,data_quality,completed,source) "
                         "VALUES (?, 'BTCUSDT', 'OBSERVE', 'SIDEWAYS', 1000, 'ok', 1, ?)", (source, source))
            conn.execute("INSERT INTO shadow_path_1s VALUES (?, 9, 8)", (source,))
        if with_horizon:
            conn.execute("UPDATE shadow_excursion_observations SET horizon_ms=10000")
    assert [o.oid for o in load_observations(str(db))] == ["dev_fade_shadow"]
    observations = load_observations(str(db), source="stonkfly_frozen_v1")
    assert [o.oid for o in observations] == ["stonkfly_frozen_v1"]
    assert observations[0].horizon_ms == (10000 if with_horizon else None)
    candidate, observed = normalize_observation_for_offline(observations[0], "BUY", "stonkfly_frozen_v1",
                                                           source="stonkfly_frozen_v1", enabled=True)
    args = dict(decision_id="d", strategy_id=candidate.strategy_id, tp_bps=30, sl_bps=20,
                horizon_ms=10000, exit_profile="declared_fixed_profile", cost=cost, size_usd=100)
    if with_horizon:
        result = evaluate_shadow_observation(observed, **args)
        assert result.exit_timestamp_ms == 11000 and result.gross_pnl == pytest.approx(0.08)
    else:
        with pytest.raises(ValueError, match="recorded_observation_horizon"):
            evaluate_shadow_observation(observed, **args)


def test_buy_hold_uses_canonical_close_math_with_same_costs(cost):
    trade = buy_and_hold_baseline(symbol="BTCUSDT", entry_timestamp_ms=1000,
                                 exit_timestamp_ms=5000, entry_price=100, exit_price=101,
                                 size_usd=100, cost=cost)
    assert trade.gross_pnl == 1
    assert trade.post_cost_pnl == pytest.approx(1 - cost.all_in_cost_bps / 100)


def test_signal_transitions_hold_rate_and_turning_bias():
    labels = ["BUY", "BUY", "HOLD", "SELL", "BUY"]
    samples = [sample(observation_id=str(i), observation_timestamp_ms=1000 + i, label=label,
                      neural={"difference_hz": float(i)}) for i, label in enumerate(labels)]
    report = signal_diagnostics(list(reversed(samples)))
    assert report["transition_counts"]["BUY"]["BUY"] == 1
    assert report["transition_counts"]["BUY"]["HOLD"] == 1
    assert report["signal_persistence"] == 0.25
    assert report["direction_flip_rate"] == 0.5
    assert report["hold_rate"] == 0.2 and report["mean_difference_hz"] == 2
    assert report["frequencies"]["BUY"] == 0.6


def test_buckets_keep_missing_neural_values_and_latency_explicit():
    strategy = "stonkfly_plastic_directional_offline_v1"
    samples = [sample(strategy_id=strategy, outcome=outcome(strategy_id=strategy), compute_seconds=2),
               sample(strategy_id=strategy, observation_id="2", observation_timestamp_ms=3000, label="HOLD", neural={})]
    neural = bucketed_summary(samples, feature="difference_hz", cuts=[-2, 2])
    assert neural["buckets"]["2"]["n"] == 1
    assert neural["buckets"]["missing"]["observations"] == 1
    assert neural["buckets"]["missing"]["n"] == 0
    latency = bucketed_summary(samples, feature="compute_seconds", cuts=[1, 3])
    assert latency["buckets"]["1"]["n"] == 1
    with pytest.raises(ValueError):
        bucketed_summary(samples, feature="compute_seconds", cuts=[3, 1])


def test_ab_same_inputs_costs_and_profiles_are_required_and_evidence_stays_separate():
    frozen_strategy, plastic_strategy = "stonkfly_frozen_directional_offline_v1", "stonkfly_plastic_directional_offline_v1"
    frozen = [sample(strategy_id=frozen_strategy, outcome=outcome(strategy_id=frozen_strategy))]
    plastic = [sample(strategy_id=plastic_strategy, outcome=outcome(strategy_id=plastic_strategy, gross_pnl=-1))]
    report = paired_ab_report(frozen, plastic)
    assert report["frozen"]["outcomes"]["wins"] == 1
    assert report["plastic"]["outcomes"]["losses"] == 1
    assert report["always_hold"]["outcomes"]["n"] == 0
    assert not report["readiness_eligible"]
    for field, value in [("input_sha256", "future"), ("observation_timestamp_ms", 1100),
                         ("cost_signature", "cheaper"), ("exit_profile", "different"), ("symbol", "ETHUSDT")]:
        with pytest.raises(ValueError):
            paired_ab_report(frozen, [replace(plastic[0], outcome=None, **{field: value})])


def test_ab_hold_has_no_trade_but_remains_in_matched_observation_sequence():
    strategy = "stonkfly_plastic_directional_offline_v1"
    frozen = [sample(strategy_id="stonkfly_frozen_directional_offline_v1", label="HOLD")]
    plastic = [sample(strategy_id=strategy, outcome=outcome(strategy_id=strategy))]
    report = paired_ab_report(frozen, plastic)
    assert report["observations"] == 1 and report["frozen"]["outcomes"]["n"] == 0
    assert report["plastic"]["outcomes"]["n"] == 1
    with pytest.raises(ValueError):
        sample(strategy_id=strategy, label="HOLD", outcome=outcome(strategy_id=strategy))


@pytest.mark.parametrize("label,side", [("BUY", "SHORT"), ("BUY", "SELL"), ("SELL", "LONG"), ("SELL", "BUY")])
def test_directional_sample_cannot_attribute_opposite_side_outcome(label, side):
    strategy = "stonkfly_plastic_directional_offline_v1"
    with pytest.raises(ValueError, match="sample_outcome_direction_mismatch"):
        sample(strategy_id=strategy, label=label, outcome=outcome(strategy_id=strategy, side=side))


@pytest.mark.parametrize("label,side", [("BUY", "LONG"), ("BUY", "BUY"), ("SELL", "SHORT"), ("SELL", "SELL")])
def test_directional_sample_accepts_matching_side_aliases(label, side):
    strategy = "stonkfly_plastic_directional_offline_v1"
    observed = sample(strategy_id=strategy, label=label, outcome=outcome(strategy_id=strategy, side=side))
    assert observed.outcome.side == side


@pytest.mark.parametrize("strategy", ["stonkfly_frozen_v1", "stonkfly_plastic_v1"])
def test_observation_only_variants_never_acquire_directional_outcomes(strategy):
    with pytest.raises(ValueError, match="directional_sample_outcome_required"):
        sample(strategy_id=strategy, outcome=outcome(strategy_id=strategy))


def test_observation_only_ab_reports_signal_diagnostics_without_trade_results():
    report = paired_ab_report([sample(strategy_id="stonkfly_frozen_v1")], [sample(label="SELL")])
    assert report["frozen"]["signals"]["frequencies"]["BUY"] == 1
    assert report["plastic"]["signals"]["frequencies"]["SELL"] == 1
    assert report["frozen"]["outcomes"]["n"] == report["plastic"]["outcomes"]["n"] == 0


def test_sample_outcome_identity_mismatch_and_raw_nonfinite_neural_are_rejected():
    with pytest.raises(ValueError):
        sample(outcome=outcome(symbol="ETHUSDT"))
    with pytest.raises(ValueError):
        sample(neural={"difference_hz": float("inf")})
    with pytest.raises(ValueError):
        signal_diagnostics([sample(), sample()])


def test_neural_measurements_cannot_mutate_after_validation():
    neural = {"difference_hz": 2.0}
    observed = sample(neural=neural)
    neural["difference_hz"] = float("nan")
    assert observed.neural["difference_hz"] == 2.0
    with pytest.raises(TypeError):
        observed.neural["difference_hz"] = 4.0


def test_research_module_has_no_execution_storage_or_feed_calls():
    import ast
    from pathlib import Path
    import src.services.stonkfly.research as research
    tree = ast.parse(Path(research.__file__).read_text(encoding="utf-8"))
    forbidden = {"open_position", "place_order", "record_trade", "connect", "publish", "subscribe", "requests", "firebase"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
            assert name not in forbidden
