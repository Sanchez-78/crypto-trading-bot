"""Malformed history must not pass financial admission comparisons."""
from dataclasses import replace
import pytest

from src.core.trade_metrics_contract import PROFIT_FACTOR_CAP
from src.services.p0_segment_ev_gate import P0SegmentEVGate, SegmentKey


KEY = SegmentKey("ETHUSDT", "BUY", "BULL_TREND", "strict_take", "v1")


def row(pnl, **extra):
    return {**vars(KEY), "pnl_usd": pnl, "exit_reason": "TP", **extra}


def decide(rows):
    return P0SegmentEVGate.decide_segment_gate(**vars(KEY), closed_trades=rows)


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), -float("inf"), "not-a-number"])
@pytest.mark.parametrize("valid_rows", [0, 30])
def test_bad_dollar_value_blocks_even_with_other_profitable_evidence(bad, valid_rows):
    decision = decide([row(1) for _ in range(valid_rows)] + [row(bad)])
    assert decision.strict_ev_allowed is False
    assert decision.readiness_eligible is False
    assert decision.reason == "invalid_history"
    assert decision.stats is None


def test_missing_usd_field_cannot_be_silently_treated_as_zero():
    broken = row(0)
    del broken["pnl_usd"]
    assert decide([broken]).reason == "invalid_history"


@pytest.mark.parametrize("field", ["net_pnl_pct", "pnl_pct"])
def test_nonfinite_percentage_blocks_despite_persisted_outcome(field):
    decision = decide([row(1, outcome="WIN", **{field: float("nan")}) for _ in range(30)])
    assert decision.reason == "invalid_history"


def test_flat_dollars_enter_pf_but_not_win_count():
    rows = [row(2, outcome="WIN"), row(-1, outcome="LOSS"),
            row(0.4, outcome="FLAT"), row(-0.1, outcome="FLAT")]
    stats = P0SegmentEVGate.compute_segment_stats(rows, KEY)
    assert (stats.n, stats.wins, stats.losses, stats.flats) == (4, 1, 1, 2)
    assert stats.win_rate() == 25
    assert stats.profit_factor == pytest.approx(2.4 / 1.1)
    assert stats.avg_pnl_usd == pytest.approx(1.3 / 4)


def test_persisted_all_flat_cohort_has_zero_wr_and_shared_pf():
    stats = P0SegmentEVGate.compute_segment_stats([row(0.01, outcome="FLAT") for _ in range(30)], KEY)
    assert stats.win_rate() == 0
    assert stats.flats == 30
    assert stats.profit_factor == PROFIT_FACTOR_CAP


@pytest.mark.parametrize("field", ["net_pnl_usd", "avg_pnl_usd", "profit_factor", "timeout_rate"])
def test_direct_stats_api_rejects_nonfinite_aggregates(field):
    good = P0SegmentEVGate.compute_segment_stats([row(1) for _ in range(30)], KEY)
    decision = P0SegmentEVGate.evaluate_segment_for_strict_ev(replace(good, **{field: float("nan")}))
    assert decision.reason == "invalid_history"
    assert decision.strict_ev_allowed is False


def test_overflow_does_not_turn_into_a_profitable_sample():
    decision = decide([row(1e308) for _ in range(30)])
    assert decision.reason == "invalid_history"


def test_unrelated_invalid_rows_do_not_poison_exact_segment():
    decision = decide([row(1) for _ in range(30)] + [row(None, source="unrelated")])
    assert decision.strict_ev_allowed is True


def test_zero_flat_and_timeout_remain_observations_without_fake_losses():
    stats = P0SegmentEVGate.compute_segment_stats([row(0, exit_reason="timeout")], KEY)
    assert (stats.wins, stats.losses, stats.flats, stats.n) == (0, 0, 1, 1)
    assert stats.profit_factor == 0
    assert stats.timeout_rate == 1
