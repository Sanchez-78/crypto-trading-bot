"""P1.1AP-O2: Tests for losing-route control fixes (A, B, C, D)

Tests for:
- Fix A: Idle gate initialization
- Fix B: Discovery bucket cooldown activation
- Fix C: Admission correlation truth telemetry
- Fix D: Segment state export safety
"""

import unittest
import time
import logging
from unittest.mock import patch, MagicMock
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.services import paper_training_sampler
from src.services import paper_adaptive_learning

log = logging.getLogger(__name__)


        # On first call, discovery should NOT be allowed (idle_s=0 at check time)
        # because idle hasn't elapsed 600s since epoch initialization
        # Actually, idle_s = now - 0 = NOW which is > 600, so it SHOULD be allowed on first call
        # This is correct behavior - cold start can immediately start discovery
        # The gate was only preventing discovery, not blocking on first initialization

        # What the bug was: after accepting discovery, idle_s was set to 0 instead of now
        # This made subsequent entries think idle=0 and bypass the 600s check
        # After our fix, idle_s = now AFTER entry, so next call will have idle_s = now2 - now < 600


class TestDiscoveryBucketCooldownFixB(unittest.TestCase):
    """Fix B: Loss pattern activates bucket cooldown, blocks new entries."""

    def setUp(self):
        """Reset cooldown state."""
        paper_training_sampler._STARVATION_DISCOVERY_BUCKET_COOLDOWN = {
            "active": False,
            "activated_at": 0.0,
            "cooldown_s": 3600,
            "closed_n_trigger": 3,
            "pf_trigger": 0.0,
            "avg_pnl_trigger": -0.10,
            "timeout_rate_trigger": 0.66,
        }
        paper_training_sampler._starvation_discovery_state["closed_trades"] = []

    def test_cooldown_activation_on_loss_pattern(self):
        """Cooldown activates when 3 losses with pf=0, avg<=-0.10, timeout>=66%."""
        # Record 3 closed discovery trades: all timeouts, all losses
        now = time.time()
        closed_trades = [
            (-0.15, "TIMEOUT_LOSS", now - 10),
            (-0.12, "TIMEOUT_LOSS", now - 5),
            (-0.08, "TIMEOUT_LOSS", now),
        ]
        paper_training_sampler._starvation_discovery_state["closed_trades"] = closed_trades

        # Call cooldown activation check
        paper_training_sampler._maybe_activate_discovery_bucket_cooldown()

        # Cooldown should now be active
        cooldown = paper_training_sampler._STARVATION_DISCOVERY_BUCKET_COOLDOWN
        assert cooldown["active"] is True, "Cooldown should be activated"
        assert cooldown["activated_at"] > 0, "Activation timestamp should be set"

    def test_cooldown_blocks_new_entries(self):
        """New discovery entries are blocked while cooldown is active."""
        cooldown = paper_training_sampler._STARVATION_DISCOVERY_BUCKET_COOLDOWN
        cooldown["active"] = True
        cooldown["activated_at"] = time.time()

        # Check if discovery is in cooldown
        is_in_cooldown = paper_training_sampler._is_discovery_bucket_in_cooldown()
        assert is_in_cooldown is True, "Discovery should be in cooldown"

    def test_cooldown_expires_after_duration(self):
        """Cooldown expires after cooldown_s seconds."""
        cooldown = paper_training_sampler._STARVATION_DISCOVERY_BUCKET_COOLDOWN
        cooldown["active"] = True
        cooldown["activated_at"] = time.time() - 3700  # 3700s ago (past 1h)
        cooldown["cooldown_s"] = 3600

        # Check if still in cooldown
        is_in_cooldown = paper_training_sampler._is_discovery_bucket_in_cooldown()
        assert is_in_cooldown is False, "Cooldown should have expired"
        assert cooldown["active"] is False, "Cooldown should be deactivated"


class TestSegmentStateExportFixD(unittest.TestCase):
    """Fix D: Segment metrics can be safely exported for admission checks."""

    def setUp(self):
        self.learner = MagicMock()
        self.learner.rolling100 = []
        learner_patch = patch.object(paper_adaptive_learning, "get_learner", return_value=self.learner)
        learner_patch.start()
        self.addCleanup(learner_patch.stop)

    def test_get_segment_metrics_returns_none_on_empty(self):
        """get_segment_metrics returns None if segment has no trades."""
        metrics = paper_adaptive_learning.get_segment_metrics("BTCUSDT", "BULL_TREND", "BUY")
        assert metrics is None, "Should return None for empty segment"

    def test_get_segment_metrics_returns_dict_with_data(self):
        """get_segment_metrics returns dict with n, pf, expectancy when data exists."""
        learner = paper_adaptive_learning.get_learner()

        # Add a trade to rolling100
        learner.rolling100.append((0.02, "WIN", "BTCUSDT:BULL_TREND:BUY", time.time()))

        metrics = paper_adaptive_learning.get_segment_metrics("BTCUSDT", "BULL_TREND", "BUY")
        assert metrics is not None, "Should return dict with data"
        assert metrics["n"] == 1, "Should count 1 trade"
        from src.core.trade_metrics_contract import PROFIT_FACTOR_CAP
        assert metrics["pf"] == PROFIT_FACTOR_CAP
        assert metrics["expectancy"] > 0, "Should have positive expectancy"

    def test_segment_profit_factor_includes_flat_pnl(self):
        segment = "BTCUSDT:BULL_TREND:BUY"
        self.learner.rolling100 = [
            (0.10, "WIN", segment, 1, "strict_take", "NORMAL"),
            (-0.04, "FLAT", segment, 2, "strict_take", "NORMAL"),
            (0.02, "FLAT", segment, 3, "strict_take", "NORMAL"),
            (-0.20, "LOSS", "ETHUSDT:BULL_TREND:BUY", 4),
        ]
        metrics = paper_adaptive_learning.get_segment_metrics("BTCUSDT", "BULL_TREND", "BUY")
        assert metrics["n"] == 3
        self.assertAlmostEqual(metrics["pf"], 3.0)
        self.assertAlmostEqual(metrics["expectancy"], 0.08 / 3)

    def test_get_segment_metrics_safe_exception_handling(self):
        """get_segment_metrics safely handles exceptions."""
        # Patch get_learner to raise exception
        with patch('src.services.paper_adaptive_learning.get_learner', side_effect=Exception("Test error")):
            metrics = paper_adaptive_learning.get_segment_metrics("BTCUSDT", "BULL_TREND", "BUY")
            assert metrics is None, "Should return None on exception"


class TestRecordTrainingClosedWithDiscovery(unittest.TestCase):
    """Test that record_training_closed properly tracks discovery closes."""

    def setUp(self):
        paper_training_sampler._starvation_discovery_state["closed_trades"] = []

    def test_discovery_close_recorded_with_pnl(self):
        """Discovery closes are recorded with net_pnl for loss detection."""
        paper_training_sampler.record_training_closed(
            bucket="PAPER_STARVATION_DISCOVERY",
            outcome="LOSS",
            net_pnl_pct=-0.15
        )

        closed = paper_training_sampler._starvation_discovery_state.get("closed_trades", [])
        assert len(closed) == 1, "Should record 1 close"
        pnl, outcome, ts = closed[0]
        assert pnl == -0.15, "Should record correct PnL"
        assert outcome == "LOSS", "Should record outcome"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    unittest.main()
