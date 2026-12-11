"""Bucket and sub-bucket performance must use every net PnL amount."""
import pytest

from src.core.trade_metrics_contract import PROFIT_FACTOR_CAP
from src.services import bucket_metrics as bm


@pytest.fixture(autouse=True)
def isolated_buckets(monkeypatch):
    monkeypatch.setattr(bm, "_BUCKET_METRICS", {})
    monkeypatch.setattr(bm, "_LAST_METRICS_LOG_TS", 0)


def record(pnl, outcome):
    bm.update_bucket_metrics({
        "explore_bucket": "A_STRICT_TAKE", "explore_sub_bucket": "TREND",
        "net_pnl_pct": pnl, "outcome": outcome, "exit_reason": "TIMEOUT",
    })


def test_bucket_and_sub_bucket_include_flat_gains_and_losses():
    for pnl, outcome in [(0.2, "WIN"), (-0.1, "LOSS"), (0.04, "FLAT"), (-0.02, "FLAT")]:
        record(pnl, outcome)
    for key in ("A_STRICT_TAKE", "A_STRICT_TAKE_TREND"):
        metrics = bm._BUCKET_METRICS[key]
        assert metrics["profit_factor"] == pytest.approx(2.0)
        assert metrics["wr"] == 25.0
        assert metrics["avg_net_pnl_pct"] == pytest.approx(0.03)
        assert metrics["count"] == 4


@pytest.mark.parametrize("pnl,outcome,pf", [
    (0.2, "WIN", PROFIT_FACTOR_CAP), (-0.2, "LOSS", 0.0),
    (0.0, "FLAT", 0.0), (0.03, "FLAT", PROFIT_FACTOR_CAP),
])
def test_bucket_profit_factor_boundaries(pnl, outcome, pf):
    record(pnl, outcome)
    assert bm._BUCKET_METRICS["A_STRICT_TAKE"]["profit_factor"] == pf
    assert bm._BUCKET_METRICS["A_STRICT_TAKE_TREND"]["profit_factor"] == pf


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), -float("inf")])
def test_invalid_pnl_cannot_corrupt_existing_bucket(invalid):
    record(0.2, "WIN")
    before = {key: dict(value) for key, value in bm._BUCKET_METRICS.items()}
    record(invalid, "WIN")
    assert bm._BUCKET_METRICS == before
