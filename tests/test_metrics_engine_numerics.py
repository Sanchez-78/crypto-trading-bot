"""Independent financial examples for the learning metrics engine."""
import math

import pytest

from src.core.trade_metrics_contract import PROFIT_FACTOR_CAP
from src.services.metrics_engine import MetricsEngine


def metrics(profits):
    return MetricsEngine().compute([{"net_pnl": p} for p in profits])


def test_flats_do_not_receive_the_average_loss_in_expectancy():
    report = metrics([-10.0, 0.0, 5.0])
    assert report["performance"]["expectancy"] == pytest.approx(-5.0 / 3.0)


@pytest.mark.parametrize("profits,expected", [([-10.0], -10.0), ([-10.0, -5.0], -15.0), ([10.0, -15.0], -15.0)])
def test_drawdown_includes_starting_equity(profits, expected):
    assert metrics(profits)["risk"]["max_drawdown"] == expected


def test_single_trade_has_no_spurious_nan_learning_change():
    report = metrics([1.0])
    assert report["learning"]["improvement"] == 0.0
    assert math.isfinite(report["learning"]["improvement"])


@pytest.mark.parametrize("profits,expected", [([2.0, 3.0], PROFIT_FACTOR_CAP), ([0.0, 0.0], 0.0), ([2.0, -1.0], 2.0)])
def test_profit_factor_matches_shared_magnitude_contract(profits, expected):
    assert metrics(profits)["performance"]["profit_factor"] == expected
