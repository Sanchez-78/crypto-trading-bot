"""All consumers must measure the same net closed-trade population."""
import pytest

from src.services.canonical_metrics import (
    canonical_expectancy, canonical_profit_factor,
    canonical_profit_factor_with_meta, canonical_win_rate,
)
from src.services.metrics_engine import MetricsEngine


def test_paper_usd_fields_and_flats_agree_across_consumers():
    trades = [
        {"net_pnl_usd": 2.0, "net_pnl_pct": 0.2, "outcome": "WIN", "exit_reason": "TP"},
        {"pnl_usd": -1.0, "net_pnl_pct": -0.1, "outcome": "LOSS", "exit_reason": "SL"},
        {"net_pnl_usd": 0.1, "net_pnl_pct": 0.01, "outcome": "FLAT", "exit_reason": "TIMEOUT"},
    ]
    stats = MetricsEngine().compute_canonical_trade_stats(trades)
    simple = MetricsEngine().compute(trades)["performance"]
    meta = canonical_profit_factor_with_meta(trades)
    assert stats["net_pnl"] == pytest.approx(1.1)
    assert stats["wins"] == 1 and stats["flats"] == 1
    assert stats["winrate"] == canonical_win_rate(trades) == simple["winrate"] == 1 / 3
    assert stats["expectancy"] == pytest.approx(canonical_expectancy(trades))
    assert stats["expectancy"] == pytest.approx(1.1 / 3)
    assert stats["profit_factor"] == canonical_profit_factor(trades) == meta["pf"] == 2.1
    assert stats["per_exit_type"]["TIMEOUT"]["count"] == 1
    assert MetricsEngine().compute_recent_window_stats(trades)["wr"] == 1 / 3


@pytest.mark.parametrize("trades, expected", [([], 0.0), ([{"profit": 0.0}], 0.0), ([{"profit": 2.0}], 999.0)])
def test_empty_and_zero_loss_profit_factor_agree(trades, expected):
    assert canonical_profit_factor(trades) == expected
    assert canonical_profit_factor_with_meta(trades)["pf"] == expected
    assert MetricsEngine().compute_canonical_trade_stats(trades)["profit_factor"] == expected


def test_missing_history_does_not_report_fifty_percent_success():
    assert canonical_win_rate([]) == 0.0


def test_percentage_points_are_converted_to_usd_before_summing():
    trades = [{"net_pnl_pct": 1.0, "size_usd": 200}, {"pnl_usd": -1}]
    assert canonical_expectancy(trades) == 0.5


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_invalid_amount_cannot_be_a_successful_metric(value):
    with pytest.raises(ValueError):
        canonical_profit_factor([{"net_pnl_usd": value}])
