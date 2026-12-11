"""Phase 4B: Starvation Admission Bypass Tests

Tests for PAPER-only training flow during starvation when cost-edge rejects all candidates.
Verifies that the bot can recover from entry starvation by accepting bounded PAPER learning trades
while keeping REAL orders disabled and maintaining learning eligibility constraints.

CRITICAL BEHAVIORS:
1. Starvation bypass accepts PAPER trades when idle_s >= 600 and cost_edge_ok=False
2. REAL orders remain disabled (ENABLE_REAL_ORDERS=false)
3. Accepted trades marked with cost_edge_bypassed=True, readiness_eligible=False
4. Global cap: max 2 starvation positions, per-symbol cap: max 1
5. Cooldown: 10 min per symbol/side/bucket
6. Works for both PAPER_STARVATION_DISCOVERY and C_WEAK_EV_TRAIN buckets
7. Normal cost-edge behavior unchanged when not in starvation
"""

import pytest
import time
import os
from unittest.mock import patch, MagicMock, PropertyMock
from src.services import paper_training_sampler as pts


class TestStarvationAdmissionBypass:
    """Test suite for Phase 4B starvation bypass feature."""

    def setup_method(self):
        """Reset global state before each test."""
        pts._starvation_discovery_state["last_eligible_entry_ts"] = time.time()
        pts._starvation_discovery_state["idle_s"] = 0.0
        pts._recent_dup_candidate.clear()
        pts._entry_times_minute.clear()
        pts._entry_times_hour.clear()

    def test_starvation_idle_gate(self):
        """Verify idle_s >= 600 threshold is required for starvation bypass."""
        now = time.time()

        # idle_s < 600: should NOT be starvation
        pts._starvation_discovery_state["last_eligible_entry_ts"] = now
        pts._starvation_discovery_state["idle_s"] = 100.0
        assert not pts._is_starvation_discovery_idle(), "Should require idle_s >= 600"

        # idle_s >= 600: should be starvation
        pts._starvation_discovery_state["last_eligible_entry_ts"] = now - 610
        pts._starvation_discovery_state["idle_s"] = 610.0
        assert pts._is_starvation_discovery_idle(), "Should detect starvation at idle_s=610"



        # Should log that it's blocked by global cap
















if __name__ == "__main__":
    pytest.main([__file__, "-v"])
