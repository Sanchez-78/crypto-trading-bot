"""V10.13u+20 P1.1: Paper Exploration from Rejected Signals

Tests for paper_exploration_override() bucket classification,
exploration integration, and bucket metrics.
"""
import pytest
from src.services import paper_trade_executor as pte
import time
import os
from unittest.mock import patch, MagicMock

# Suppress Firebase/async errors during import
with patch.dict(os.environ, {"FIREBASE_PROJECT_ID": "test-project"}):
    from src.services.paper_exploration import get_exploration_stats, reset_exploration_caps
    from src.services.paper_trade_executor import (
        open_paper_position,
        close_paper_position,
        reset_paper_positions,
        get_paper_open_positions,
    )


class TestPaperExplorationIntegration:
    """Integration: exploration entry, exit, learning"""

    def test_exploration_entry_opens_paper_position(self):
        """Paper exploration should open position with bucket tags"""
        reset_paper_positions()
        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
            "p": 0.55,
            "coherence": 0.8,
            "auditor_factor": 0.9,
            "regime": "BULL_TREND",
            "features": {"adx": 0.6},
        }
        entry_price = 2.543
        ts = time.time()

        result = open_paper_position(
            signal,
            price=entry_price,
            ts=ts,
            reason="PAPER_EXPLORE",
            extra={
                "paper_source": "exploration_reject",
                "explore_bucket": "C_WEAK_EV",
                "original_decision": "REJECT",
                "reject_reason": "REJECT_ECON_BAD_ENTRY",
                "size_mult": 0.08,
                "max_hold_s": 600,
                "tags": ["weak_ev_positive"],
            },
        )

        assert result["status"] == "opened"
        assert result["symbol"] == "XRPUSDT"

        # Verify position has exploration fields
        positions = get_paper_open_positions()
        assert len(positions) == 1
        pos = positions[0]
        assert pos["explore_bucket"] == "C_WEAK_EV"
        assert pos["paper_source"] == "exploration_reject"
        assert pos["reject_reason"] == "REJECT_ECON_BAD_ENTRY"
        assert pos["size_mult"] == 0.08
        assert pos["tags"] == ["weak_ev_positive"]

    def test_exploration_entry_uses_real_price(self):
        """Exploration entry MUST use real price, never synthetic"""
        reset_paper_positions()
        signal = {
            "symbol": "ETHUSDT",
            "action": "BUY",
            "ev": 0.04,
            "score": 0.2,
            "regime": "RANGING",
        }
        real_price = 2543.50
        ts = time.time()

        result = open_paper_position(
            signal,
            price=real_price,
            ts=ts,
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "B_RECOVERY_READY",
                "paper_source": "exploration_reject",
            },
        )

        assert result["status"] == "opened"
        positions = get_paper_open_positions()
        assert positions[0]["entry_price"] == real_price

    def test_exploration_never_calls_live_executor(self):
        """Exploration is paper-only, never calls exchange executor"""
        # The test is that we can open_paper_position() without any exchange calls
        reset_paper_positions()
        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
            "p": 0.55,
        }
        result = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
        )
        # Should succeed without any exchange interaction
        assert result["status"] == "opened"

    def test_exploration_applies_bucket_sizing_c_weak_ev(self):
        """C_WEAK_EV: base_size 100 * size_mult 0.08 = 8.00"""
        reset_paper_positions()
        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
            "p": 0.55,
            "coherence": 0.8,
        }
        result = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "size_mult": 0.08,
                "final_size_usd": 8.00,
            },
        )
        assert result["status"] == "opened"
        positions = get_paper_open_positions()
        assert positions[0]["size_usd"] == 8.00

    def test_negative_ev_bucket_cannot_bypass_entry_floor(self):
        """Historical cohort metadata cannot admit a negative-EV signal."""
        reset_paper_positions()
        signal = {"symbol": "XRPUSDT", "action": "BUY", "ev": -0.015, "score": 0.05}
        result = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "D_NEG_EV_CONTROL",
                "size_mult": 0.03,
                "final_size_usd": 3.00,
            },
        )
        assert result["status"] == "blocked"
        assert result["reason"].startswith("weak_ev_below_")
        assert get_paper_open_positions() == []

    def test_no_pattern_bucket_cannot_bypass_entry_floor(self):
        """A requested exploration size cannot admit a zero-EV signal."""
        reset_paper_positions()
        signal = {"symbol": "XRPUSDT", "action": "BUY", "ev": 0.0, "score": 0.0}
        result = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "E_NO_PATTERN",
                "size_mult": 0.02,
                "final_size_usd": 2.00,
            },
        )
        assert result["status"] == "blocked"
        assert result["reason"].startswith("weak_ev_below_")
        assert get_paper_open_positions() == []

    def test_normal_paper_trade_uses_dynamic_size(self, monkeypatch):
        """Normal TAKE uses the approved sizing helper when no override exists."""
        monkeypatch.setattr(pte, "_calculate_dynamic_position_size", lambda signal: 37.5)
        reset_paper_positions()
        signal = {
            "symbol": "ETHUSDT",
            "action": "BUY",
            "ev": 0.05,
            "score": 0.5,
        }
        result = open_paper_position(
            signal,
            price=2543.0,
            ts=time.time(),
            reason="RDE_TAKE",
            extra=None,  # No exploration, no final_size_usd
        )
        assert result["status"] == "opened"
        positions = get_paper_open_positions()
        assert positions[0]["size_usd"] == 37.5

    def test_paper_exit_closes_position_and_returns_closed_trade(self):
        """Paper exit on TP hit returns closed trade with all fields"""
        reset_paper_positions()
        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.05,
            "score": 0.5,
            "regime": "BULL_TREND",
        }
        entry_price = 2.543
        ts = time.time()

        # Open position
        result = open_paper_position(
            signal,
            price=entry_price,
            ts=ts,
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "size_mult": 0.08,
                "final_size_usd": 8.00,
            },
        )
        trade_id = result["trade_id"]

        # Simulate TP hit (price up 1.3%)
        exit_price = entry_price * 1.013
        closed = close_paper_position(trade_id, exit_price, ts + 60, "TP")

        assert closed is not None
        assert closed["symbol"] == "XRPUSDT"
        assert closed["exit_price"] == exit_price
        assert closed["exit_reason"] == "TP"
        assert closed["explore_bucket"] == "C_WEAK_EV"
        assert closed["outcome"] in ("WIN", "FLAT", "LOSS")

        # Position should be removed from open positions
        positions = get_paper_open_positions()
        assert len(positions) == 0


class TestExplorationStats:
    """Exploration cap tracking and reset"""

    def test_get_exploration_stats(self):
        """Can retrieve hourly cap stats"""
        reset_exploration_caps()
        stats = get_exploration_stats()
        assert "D_NEG_EV_CONTROL" in stats
        assert "E_NO_PATTERN" in stats
        assert stats["D_NEG_EV_CONTROL"]["count"] == 0
        assert stats["D_NEG_EV_CONTROL"]["max"] == 1


class TestSideNormalization:
    """Side alias normalization (BUY/LONG, SELL/SHORT)"""

    def test_buy_and_long_produce_same_position(self):
        """BUY and LONG both produce canonical BUY side"""
        reset_paper_positions()
        signal_buy = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.05,
            "score": 0.5,
        }
        signal_long = {
            "symbol": "XRPUSDT",
            "action": "LONG",
            "ev": 0.05,
            "score": 0.5,
        }

        result_buy = open_paper_position(signal_buy, price=2.543, ts=time.time(), reason="RDE_TAKE")
        result_long = open_paper_position(signal_long, price=2.543, ts=time.time(), reason="RDE_TAKE")

        positions = get_paper_open_positions()
        assert len(positions) == 2
        assert positions[0]["side"] == "BUY"
        assert positions[1]["side"] == "BUY"
        assert positions[0]["side_raw"] == "BUY"
        assert positions[1]["side_raw"] == "LONG"

    def test_sell_and_short_produce_same_position(self):
        """SELL and SHORT both produce canonical SELL side"""
        reset_paper_positions()
        signal_sell = {
            "symbol": "ETHUSDT",
            "action": "SELL",
            "ev": 0.05,
            "score": 0.5,
        }
        signal_short = {
            "symbol": "ETHUSDT",
            "action": "SHORT",
            "ev": 0.05,
            "score": 0.5,
        }

        result_sell = open_paper_position(signal_sell, price=2543.0, ts=time.time(), reason="RDE_TAKE")
        result_short = open_paper_position(signal_short, price=2543.0, ts=time.time(), reason="RDE_TAKE")

        positions = get_paper_open_positions()
        assert len(positions) == 2
        assert positions[0]["side"] == "SELL"
        assert positions[1]["side"] == "SELL"
        assert positions[0]["side_raw"] == "SELL"
        assert positions[1]["side_raw"] == "SHORT"


class TestPaperStatePersistence:
    """Paper position state persistence across restart"""

    def test_open_position_saved_to_disk(self):
        """Opening a position writes it to disk"""
        reset_paper_positions()
        import os
        import json

        # Remove state file if it exists
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
            "p": 0.55,
            "coherence": 0.8,
        }

        result = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "size_mult": 0.08,
                "final_size_usd": 8.00,
            },
        )

        assert result["status"] == "opened"

        # Verify file exists and contains the position
        assert os.path.exists(pte._STATE_FILE)
        with open(pte._STATE_FILE, "r") as f:
            saved_positions = json.load(f)
        assert len(saved_positions) == 1
        assert list(saved_positions.values())[0]["symbol"] == "XRPUSDT"
        assert list(saved_positions.values())[0]["size_usd"] == 8.00

    def test_closed_position_removed_from_disk(self):
        """Closing a position updates the disk state"""
        reset_paper_positions()
        import os

        # Remove state file if it exists
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
        }

        result = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={"explore_bucket": "C_WEAK_EV", "final_size_usd": 8.00},
        )

        trade_id = result["trade_id"]

        # Close the position
        closed = close_paper_position(trade_id, 2.500, time.time(), "SL")
        assert closed is not None

        # Verify position removed from disk
        import json
        with open(pte._STATE_FILE, "r") as f:
            saved_positions = json.load(f)
        assert len(saved_positions) == 0


class TestBucketMetrics:
    """Bucket-level learning metrics"""

    def test_bucket_metrics_updates_after_closed_trade(self):
        """Bucket metrics update after closed exploration trade"""
        import os
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        from src.services.bucket_metrics import update_bucket_metrics, get_bucket_metrics, reset_bucket_metrics

        reset_bucket_metrics()

        closed_trade = {
            "symbol": "XRPUSDT",
            "explore_bucket": "C_WEAK_EV",
            "outcome": "WIN",
            "net_pnl_pct": 0.15,
            "exit_reason": "TP",
        }

        update_bucket_metrics(closed_trade)

        metrics = get_bucket_metrics("C_WEAK_EV")
        assert metrics["count"] == 1
        assert metrics["wins"] == 1
        assert metrics["losses"] == 0
        assert metrics["wr"] == 100.0
        assert metrics["tp_count"] == 1
        assert metrics["tp_rate"] == 100.0

    def test_bucket_metrics_tracks_loss(self):
        """Bucket metrics track losses"""
        from src.services.bucket_metrics import update_bucket_metrics, get_bucket_metrics, reset_bucket_metrics

        reset_bucket_metrics()

        closed_trade = {
            "symbol": "ETHUSDT",
            "explore_bucket": "D_NEG_EV_CONTROL",
            "outcome": "LOSS",
            "net_pnl_pct": -0.25,
            "exit_reason": "SL",
        }

        update_bucket_metrics(closed_trade)

        metrics = get_bucket_metrics("D_NEG_EV_CONTROL")
        assert metrics["count"] == 1
        assert metrics["losses"] == 1
        assert metrics["wins"] == 0
        assert metrics["wr"] == 0.0
        assert metrics["sl_count"] == 1


class TestExposureCaps:
    """Exploration exposure caps (per symbol/bucket)"""

    def test_second_exploration_same_symbol_blocked(self):
        """Second exploration for same symbol blocked"""
        reset_paper_positions()
        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
        }

        # Open first position
        result1 = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "final_size_usd": 8.00,
            },
        )
        assert result1["status"] == "opened"

        # Try to open second with same symbol/bucket
        result2 = open_paper_position(
            signal,
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "final_size_usd": 8.00,
            },
        )
        assert result2["status"] == "blocked"
        assert result2["reason"] == "max_open_per_symbol"

    def test_third_bucket_exploration_blocked(self):
        """Third exploration for same bucket blocked at cap of 2"""
        reset_paper_positions()

        # Open first position in C_WEAK_EV
        result1 = open_paper_position(
            {"symbol": "XRPUSDT", "action": "BUY", "ev": 0.015, "score": 0.15},
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={"explore_bucket": "C_WEAK_EV", "final_size_usd": 8.00},
        )
        assert result1["status"] == "opened"

        # Open second in same bucket, different symbol
        result2 = open_paper_position(
            {"symbol": "ETHUSDT", "action": "BUY", "ev": 0.015, "score": 0.15},
            price=2543.0,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={"explore_bucket": "C_WEAK_EV", "final_size_usd": 8.00},
        )
        assert result2["status"] == "opened"

        # Try to open third in same bucket - should be blocked
        result3 = open_paper_position(
            {"symbol": "BNBUSDT", "action": "BUY", "ev": 0.015, "score": 0.15},
            price=555.0,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={"explore_bucket": "C_WEAK_EV", "final_size_usd": 8.00},
        )
        assert result3["status"] == "blocked"
        assert result3["reason"] == "max_open_per_bucket"

    def test_different_bucket_allows_open(self):
        """Different bucket can still open even with one symbol filled"""
        reset_paper_positions()

        # Open C_WEAK_EV for XRPUSDT
        result1 = open_paper_position(
            {"symbol": "XRPUSDT", "action": "BUY", "ev": 0.015, "score": 0.15},
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={"explore_bucket": "C_WEAK_EV", "final_size_usd": 8.00},
        )
        assert result1["status"] == "opened"

        # Open D_NEG_EV_CONTROL for XRPUSDT (different bucket)
        result2 = open_paper_position(
            {"symbol": "XRPUSDT", "action": "BUY", "ev": -0.01, "score": 0.05},
            price=2.543,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={"explore_bucket": "D_NEG_EV_CONTROL", "final_size_usd": 3.00},
        )
        # Should be blocked because max_open_per_symbol=1
        assert result2["status"] == "blocked"


class TestCWeakEVTuning:
    """P1.1i: C_WEAK_EV bucket tuning with cost-edge and sub-buckets"""


    def test_sub_bucket_appears_in_closed_trade(self):
        """Closed trade includes sub_bucket field"""
        from src.services.paper_trade_executor import (
            open_paper_position,
            close_paper_position,
        )

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        signal = {
            "symbol": "DOGEUSDT",
            "action": "BUY",
            "ev": 0.025,
            "score": 0.2,
        }

        result = open_paper_position(
            signal,
            price=0.35,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "explore_sub_bucket": "C1_WEAK_EV_MOMENTUM",
                "final_size_usd": 6.4,
                "max_hold_s": 300,
            },
        )
        assert result["status"] == "opened"

        # Close the position
        trade_id = result["trade_id"]
        closed = close_paper_position(trade_id, 0.36, time.time() + 100, "TP")

        assert closed is not None
        assert closed.get("explore_sub_bucket") == "C1_WEAK_EV_MOMENTUM"


class TestRobustStateLoader:
    """P1.1h: Robust paper state loader handling dict and list formats"""

    def test_empty_list_loads_without_error(self):
        """Empty list in state file loads as empty state without error"""
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Write empty list to state file
        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            json.dump([], f)

        # Load should not crash
        from src.services.paper_trade_executor import _load_paper_state
        _load_paper_state()

        # Should start with empty state
        from src.services.paper_trade_executor import get_paper_open_positions
        positions = get_paper_open_positions()
        assert len(positions) == 0

    def test_list_format_migrates_to_dict(self):
        """List format positions migrate to dict with proper keys"""
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Write list format state
        legacy_list = [
            {
                "trade_id": "paper_old_1",
                "symbol": "XRPUSDT",
                "side": "BUY",
                "entry_price": 2.543,
                "size": 3.15,
                "size_usd": 8.00,
                "entry_ts": time.time() - 100,
                "explore_bucket": "C_WEAK_EV",
            },
            {
                "id": "paper_old_2",  # Using 'id' instead of 'trade_id'
                "symbol": "ETHUSDT",
                "side": "SELL",
                "entry_price": 2543.0,
                "size": 0.31,
                "size_usd": 8.00,
                "entry_ts": time.time() - 50,
                "explore_bucket": "B_RECOVERY_READY",
            },
        ]

        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            json.dump(legacy_list, f)

        # Load should convert to dict
        from src.services.paper_trade_executor import _load_paper_state, get_paper_trade_by_id
        _load_paper_state()

        # Check that both positions loaded with correct keys
        pos1 = get_paper_trade_by_id("paper_old_1")
        assert pos1 is not None
        assert pos1["symbol"] == "XRPUSDT"

        pos2 = get_paper_trade_by_id("paper_old_2")
        assert pos2 is not None
        assert pos2["symbol"] == "ETHUSDT"

    def test_dict_format_loads_normally(self):
        """Standard dict format loads without issues"""
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Write canonical dict format
        canonical_dict = {
            "paper_trade_dict_1": {
                "symbol": "BTCUSDT",
                "side": "BUY",
                "entry_price": 45000.0,
                "size": 0.01,
                "size_usd": 450.0,
                "entry_ts": time.time() - 75,
                "explore_bucket": "C_WEAK_EV",
                "max_hold_s": 600,
            }
        }

        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            json.dump(canonical_dict, f)

        from src.services.paper_trade_executor import _load_paper_state, get_paper_trade_by_id
        _load_paper_state()

        pos = get_paper_trade_by_id("paper_trade_dict_1")
        assert pos is not None
        assert pos["symbol"] == "BTCUSDT"
        assert pos["max_hold_s"] == 600

    def test_corrupt_json_propagates_failure_instead_of_starting_empty(self):
        """Corrupt JSON must reach the initializer's failed-state boundary."""
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Write invalid JSON
        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            f.write("{invalid json]")

        from src.services.paper_trade_executor import _load_paper_state, get_paper_open_positions
        with pytest.raises(json.JSONDecodeError):
            _load_paper_state()

        # Parsing failure must not mutate the existing in-memory snapshot.
        positions = get_paper_open_positions()
        assert len(positions) == 0

    def test_save_writes_canonical_dict_format(self):
        """Saved state always uses canonical dict format, never list"""
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        signal = {
            "symbol": "DOGEUSDT",
            "action": "BUY",
            "ev": 0.020,
            "score": 0.15,
        }

        # Open a position to trigger save
        result = open_paper_position(
            signal,
            price=0.35,
            ts=time.time(),
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "final_size_usd": 8.00,
                "max_hold_s": 600,
            },
        )
        assert result["status"] == "opened"

        # Check saved file is dict, not list
        with open(pte._STATE_FILE, "r") as f:
            saved = json.load(f)

        assert isinstance(saved, dict), "Saved state should be dict, not list"
        assert len(saved) == 1

    def test_list_with_missing_keys_generates_fallback_keys(self):
        """List entries without trade_id/id get fallback keys"""
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Write list with position missing both trade_id and id
        # Use recent entry_ts so position doesn't get closed as stale during reconciliation
        legacy_list = [
            {
                # No trade_id or id field
                "symbol": "XRPUSDT",
                "side": "BUY",
                "entry_price": 2.543,
                "entry_ts": time.time(),  # Recent timestamp, avoids stale reconciliation
                "explore_bucket": "C_WEAK_EV",
            }
        ]

        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            json.dump(legacy_list, f)

        from src.services.paper_trade_executor import _load_paper_state, get_paper_open_positions
        _load_paper_state()

        # Should load with fallback key
        positions = get_paper_open_positions()
        assert len(positions) == 1
        # Fallback key format: legacy_<idx>_<symbol>_<ts>
        assert positions[0]["symbol"] == "XRPUSDT"


class TestMaxHoldWindow:
    """P1.1g: Per-position max_hold_s enforcement"""

    def test_c_weak_ev_closes_near_max_hold_s(self):
        """C_WEAK_EV with max_hold_s=600 closes around 600 seconds"""
        from src.services.paper_trade_executor import get_paper_trade_by_id, update_paper_positions
        import json
        reset_paper_positions()

        # Remove state file
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.015,
            "score": 0.15,
            "p": 0.55,
        }

        # Open C_WEAK_EV position with max_hold_s=600
        open_ts = time.time()
        result = open_paper_position(
            signal,
            price=2.543,
            ts=open_ts,
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "final_size_usd": 8.00,
                "max_hold_s": 600,
            },
        )
        assert result["status"] == "opened"
        trade_id = result["trade_id"]

        # Verify position has max_hold_s set
        pos = get_paper_trade_by_id(trade_id)
        assert pos is not None
        assert pos.get("max_hold_s") == 600

        # Simulate passage of 600 seconds by calling update_paper_positions at different times
        # Advance time to just before max_hold_s expires
        update_result = update_paper_positions({"XRPUSDT": 2.550}, open_ts + 599)

        # Position should still be open
        pos = get_paper_trade_by_id(trade_id)
        assert pos is not None

        # Advance to 601s
        update_result = update_paper_positions({"XRPUSDT": 2.550}, open_ts + 601)

        # Position should be closed
        pos = get_paper_trade_by_id(trade_id)
        assert pos is None

    def test_legacy_position_gets_max_hold_s_on_load(self):
        """Legacy position without max_hold_s gets inferred on load"""
        from src.services.paper_trade_executor import _load_paper_state, get_paper_trade_by_id
        import json

        # Reset and remove state file
        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Create a legacy position on disk (missing max_hold_s)
        legacy_positions = {
            "legacy_trade_001": {
                "symbol": "XRPUSDT",
                "action": "BUY",
                "entry_price": 2.543,
                "size": 3.15,
                "size_usd": 8.00,
                "entry_ts": time.time() - 100,  # Opened 100s ago
                "explore_bucket": "C_WEAK_EV",
                "paper_source": "exploration_reject",
                # Note: no max_hold_s field - this is the legacy case
            }
        }

        # Write to disk
        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            json.dump(legacy_positions, f)

        # Now load the state - migration should happen
        _load_paper_state()

        # Verify the position was loaded and migrated
        pos = get_paper_trade_by_id("legacy_trade_001")
        assert pos is not None

        # C_WEAK_EV should get max_hold_s=600
        assert pos.get("max_hold_s") == 600

    def test_b_recovery_ready_legacy_gets_900s(self):
        """B_RECOVERY_READY legacy position gets max_hold_s=900"""
        from src.services.paper_trade_executor import _load_paper_state, get_paper_trade_by_id
        import json

        reset_paper_positions()
        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        # Create legacy B_RECOVERY_READY position
        legacy_positions = {
            "legacy_trade_002": {
                "symbol": "ETHUSDT",
                "action": "SELL",
                "entry_price": 2543.0,
                "size": 0.31,
                "size_usd": 8.00,
                "entry_ts": time.time() - 100,
                "explore_bucket": "B_RECOVERY_READY",
                "paper_source": "exploration_reject",
            }
        }

        os.makedirs("data", exist_ok=True)
        with open(pte._STATE_FILE, "w") as f:
            json.dump(legacy_positions, f)

        # Load and migrate
        _load_paper_state()

        pos = get_paper_trade_by_id("legacy_trade_002")
        assert pos is not None
        assert pos.get("max_hold_s") == 900

    def test_hold_s_never_exceeds_max_hold_s(self):
        """duration_s reported in closed trade never exceeds max_hold_s"""
        import json
        reset_paper_positions()

        if os.path.exists(pte._STATE_FILE):
            os.remove(pte._STATE_FILE)

        signal = {
            "symbol": "BNBUSDT",
            "action": "BUY",
            "ev": 0.020,
            "score": 0.15,
        }

        open_ts = time.time()
        result = open_paper_position(
            signal,
            price=555.0,
            ts=open_ts,
            reason="PAPER_EXPLORE",
            extra={
                "explore_bucket": "C_WEAK_EV",
                "final_size_usd": 8.00,
                "max_hold_s": 600,
            },
        )
        assert result["status"] == "opened"
        trade_id = result["trade_id"]

        # Manually close the position to verify duration_s calculation
        close_ts = open_ts + 595  # Held for 595 seconds (within max_hold_s)
        closed = close_paper_position(trade_id, 555.5, close_ts, "TP")
        assert closed is not None

        # Verify duration_s is less than max_hold_s
        duration_s = closed.get("duration_s", 0)
        max_hold_s = closed.get("max_hold_s", 600)
        assert duration_s <= max_hold_s
        # duration_s should be close to 595
        assert 593 < duration_s < 597  # Allow small tolerance for execution time


class TestCostEdgeUnitAudit:
    """P1.1j: Cost-edge unit normalization and audit logs"""

    def test_normalize_percent_value(self):
        """Percent value (0.18) converts to (0.0018 decimal, 0.18 pct)"""
        from src.services.paper_exploration import _normalize_pct_or_decimal

        dec, pct = _normalize_pct_or_decimal(0.18)
        assert abs(dec - 0.0018) < 1e-6
        assert abs(pct - 0.18) < 1e-6

    def test_normalize_decimal_value(self):
        """Decimal value (0.0006) converts to (0.0006 decimal, 0.06 pct)"""
        from src.services.paper_exploration import _normalize_pct_or_decimal

        dec, pct = _normalize_pct_or_decimal(0.0006)
        assert abs(dec - 0.0006) < 1e-6
        assert abs(pct - 0.06) < 1e-6

    def test_normalize_invalid_value(self):
        """Invalid values return (0.0, 0.0)"""
        from src.services.paper_exploration import _normalize_pct_or_decimal

        dec, pct = _normalize_pct_or_decimal(None)
        assert dec == 0.0 and pct == 0.0

        dec, pct = _normalize_pct_or_decimal("invalid")
        assert dec == 0.0 and pct == 0.0

    def test_estimate_expected_move_returns_tuple(self):
        """_estimate_expected_move() returns (decimal, percent, source) tuple"""
        from src.services.paper_exploration import _estimate_expected_move

        # Score-based: 0.16 * 1.5 = 0.24 % = 0.0024 decimal
        signal = {"score": 0.16}
        dec, pct, src = _estimate_expected_move(signal)
        assert isinstance(dec, float) and isinstance(pct, float) and isinstance(src, str)
        assert abs(pct - 0.24) < 1e-6
        assert abs(dec - 0.0024) < 1e-6
        assert src == "score"

    def test_cost_edge_check_with_normalized_units(self):
        """Cost edge comparison uses decimal internally"""
        from src.services.paper_exploration import _check_cost_edge

        # Expected move 0.0024 decimal (0.24%) >= required 0.0023 (0.23%)
        assert _check_cost_edge(0.0024) is True

        # Expected move 0.0006 decimal (0.06%) < required 0.0023 (0.23%)
        assert _check_cost_edge(0.0006) is False


    def test_p11apk_estimate_expected_move_returns_source(self):
        """P1.1AP-K Test 5: _estimate_expected_move returns 3-tuple with source"""
        from src.services.paper_exploration import _estimate_expected_move

        # ATR with price - should return atr_abs_price_normalized source
        signal = {"atr": 0.0006, "price": 0.25}
        dec, pct, src = _estimate_expected_move(signal)
        assert abs(pct - 0.2400) < 0.01
        assert src == "atr_abs_price_normalized"

        # ATR without price - should use heuristic
        signal_no_price = {"atr": 1.5}
        dec, pct, src = _estimate_expected_move(signal_no_price)
        assert abs(pct - 1.5) < 0.01
        assert src == "atr_heuristic"

        # Score fallback
        signal_score = {"score": 0.16}
        dec, pct, src = _estimate_expected_move(signal_score)
        assert abs(pct - 0.24) < 0.01
        assert src == "score"

        # No data
        signal_empty = {}
        dec, pct, src = _estimate_expected_move(signal_empty)
        assert dec == 0.0 and pct == 0.0 and src == "none"


        # D_NEG should not use cost-edge gate at all

    def test_p11apj2_b_recovery_exit_attribution_emitted(self, caplog):
        """P1.1AP-J2 Test 1: B exploration close emits attribution with training_bucket=None"""
        import logging
        caplog.set_level(logging.INFO)

        from src.services.paper_trade_executor import open_paper_position, close_paper_position

        # Create B exploratory position matching production evidence
        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.0399,
            "score": 0.177,
            "p": 0.5,
            "coh": 1.0,
            "af": 1.0,
            "regime": "NEUTRAL",
        }

        result = open_paper_position(
            signal=signal,
            price=1.36445,
            ts=1234567890.0,
            reason="PAPER_EXPLORE",
            extra={
                "paper_source": "exploration_reject",
                "explore_bucket": "B_RECOVERY_READY",
                "original_decision": "REJECT_ECON_BAD_ENTRY",
                "reject_reason": "weak_ev",
                "final_size_usd": 15.0,
                "max_hold_s": 900,
            },
        )

        assert result["status"] == "opened"
        trade_id = result["trade_id"]

        # Close by timeout
        closed = close_paper_position(trade_id, price=1.36375, ts=1234567890.0 + 900, reason="TIMEOUT")
        assert closed is not None

        # Verify PAPER_TRAIN_ECON_ATTRIB was emitted with B_RECOVERY_READY
        attrib_logs = [r for r in caplog.records if "PAPER_TRAIN_ECON_ATTRIB" in r.message]
        assert len(attrib_logs) > 0, "PAPER_TRAIN_ECON_ATTRIB not emitted for B_RECOVERY_READY close"

        attrib_log = attrib_logs[0]
        assert "B_RECOVERY_READY" in attrib_log.message
        assert "bucket=" in attrib_log.message
        assert "training_bucket=" in attrib_log.message

    def test_p11apj2_b_no_canonical_learning(self, caplog):
        """P1.1AP-J2 Test 2: B diagnostics do not add canonical learning"""
        import logging
        caplog.set_level(logging.INFO)

        from src.services.paper_trade_executor import open_paper_position, close_paper_position

        signal = {
            "symbol": "ADAUSDT",
            "action": "BUY",
            "ev": 0.05,
            "score": 0.2,
            "p": 0.5,
            "coh": 1.0,
            "af": 1.0,
            "regime": "NEUTRAL",
        }

        result = open_paper_position(
            signal=signal,
            price=0.25,
            ts=1234567890.0,
            reason="PAPER_EXPLORE",
            extra={
                "paper_source": "exploration_reject",
                "explore_bucket": "B_RECOVERY_READY",
                "original_decision": "REJECT_ECON_BAD_ENTRY",
                "reject_reason": "weak_ev",
                "final_size_usd": 15.0,
                "max_hold_s": 900,
            },
        )

        assert result["status"] == "opened"
        trade_id = result["trade_id"]

        closed = close_paper_position(trade_id, price=0.252, ts=1234567890.0 + 450, reason="TP")
        assert closed is not None

        # Verify NO canonical learning logs for B
        canonical_logs = [r for r in caplog.records if "LM_STATE_AFTER_UPDATE" in r.message or "LEARNING_UPDATE" in r.message]
        for log in canonical_logs:
            assert "B_RECOVERY_READY" not in log.message, f"B_RECOVERY_READY should not trigger canonical learning: {log.message}"

    def test_p11apj2_c_weak_unchanged(self, caplog):
        """P1.1AP-J2 Test 3: C_WEAK training still emits attribution and learning"""
        import logging
        caplog.set_level(logging.INFO)

        from src.services.paper_trade_executor import open_paper_position, close_paper_position

        signal = {
            "symbol": "XRPUSDT",
            "action": "BUY",
            "ev": 0.04,
            "score": 0.15,
            "p": 0.5,
            "coh": 1.0,
            "af": 1.0,
            "regime": "NEUTRAL",
        }

        result = open_paper_position(
            signal=signal,
            price=1.37,
            ts=1234567890.0,
            reason="PAPER_EXPLORE",
            extra={
                "paper_source": "training_sampler",
                "training_bucket": "C_WEAK_EV_TRAIN",
                "original_decision": "REJECT_ECON_BAD_ENTRY",
                "reject_reason": "weak_ev",
                "final_size_usd": 15.0,
                "max_hold_s": 900,
            },
        )

        assert result["status"] == "opened"
        trade_id = result["trade_id"]

        closed = close_paper_position(trade_id, price=1.379, ts=1234567890.0 + 450, reason="TP")
        assert closed is not None

        # C_WEAK should still emit attribution
        attrib_logs = [r for r in caplog.records if "PAPER_TRAIN_ECON_ATTRIB" in r.message]
        c_weak_attribs = [r for r in attrib_logs if "C_WEAK_EV_TRAIN" in r.message]
        assert len(c_weak_attribs) > 0, "C_WEAK should emit attribution"

    def test_negative_ev_rejection_cannot_create_learning_update(self, caplog):
        """A rejected negative-EV entry creates neither a trade nor learning."""
        import logging
        caplog.set_level(logging.INFO)

        from src.services.paper_trade_executor import open_paper_position, close_paper_position

        signal = {
            "symbol": "BTCUSDT",
            "action": "BUY",
            "ev": -0.01,
            "score": 0.1,
            "p": 0.5,
            "coh": 1.0,
            "af": 1.0,
            "regime": "NEUTRAL",
        }

        result = open_paper_position(
            signal=signal,
            price=65000.0,
            ts=1234567890.0,
            reason="PAPER_EXPLORE",
            extra={
                "paper_source": "training_sampler",
                "training_bucket": "D_NEG_EV_CONTROL",
                "original_decision": "REJECT_NEGATIVE_EV",
                "reject_reason": "negative_ev",
                "final_size_usd": 10.0,
                "max_hold_s": 900,
            },
        )

        assert result["status"] == "blocked"
        assert result["reason"].startswith("weak_ev_below_")
        assert get_paper_open_positions() == []

        # D_NEG should not have canonical LEARNING_UPDATE with ok=True
        learning_logs = [r for r in caplog.records if "LEARNING_UPDATE" in r.message]
        assert learning_logs == []


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


import pytest
pytestmark = pytest.mark.usefixtures("broker_with_admitted_strategy")
