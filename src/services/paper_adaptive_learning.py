"""P1.1AP-N: Paper Adaptive Learning - Rolling Metrics & Policy Adaptation

Tracks rolling metrics (20/50/100 closes) alongside lifetime metrics.
Adapts policy weights based on rolling segment performance.
Gates REAL_READY transition on strict rolling metrics criteria.

State persisted as JSON; survives restarts.
"""

import json
import os
import logging
import math
import time
from collections import deque
from typing import Optional, Dict, List
from src.core.trade_metrics_contract import classify_trade_outcome, compute_profit_factor
from src.services.strategy_safety import shadow_execution_forbidden

log = logging.getLogger(__name__)

# Firebase persistence for learning state (Phase 1)
try:
    from src.services.firebase_learning_persistence import (
        load_learning, save_learning, learning_heartbeat, validate_learned_tp
    )
    _firebase_available = True
except ImportError:
    _firebase_available = False
    load_learning = None
    save_learning = None
    learning_heartbeat = None
    validate_learned_tp = None

# Phase 4C: Live PAPER metrics
try:
    from src.services.paper_training_metrics import record_paper_exit, record_learning_update
except ImportError:
    record_paper_exit = None
    record_learning_update = None

# Persistent state file
_STATE_FILE = "server_local_backups/paper_adaptive_learning_state.json"

# Rolling window sizes
ROLLING_SIZES = {
    "rolling20": 20,
    "rolling50": 50,
    "rolling100": 100,
}

# Segment key format: symbol:regime:side
# Tracks metrics per segment for adaptive weighting

class PaperAdaptiveLearning:
    """Rolling metrics + policy adaptation engine."""

    def __init__(self, state_file: Optional[str] = None):
        # P1.1AP-O1A1: Allow test isolation via dependency injection
        self._state_file = state_file or _STATE_FILE

        self.lifetime_n = 0
        self.lifetime_pf = 0.0
        self.profit_factor_basis = "all_net_pnl"
        self.lifetime_expectancy = 0.0
        self.lifetime_net_pnl = 0.0
        # 2026-08-13 forensics (_workspace/23_lifetime_metric_was_rolling100.md):
        # lifetime_pf/lifetime_expectancy were being recomputed on every trade
        # from _lifetime_entries() == list(self.rolling100) -- i.e. "lifetime"
        # was actually just the last 100 trades in disguise, exactly as noisy
        # as any other 100-trade rolling stat, oscillating between clearly
        # positive and clearly negative within single-digit-cycle timeframes
        # despite ~3900+ true lifetime trades. These two accumulators are the
        # true running sums (all trades, no window), used to compute
        # lifetime_pf/lifetime_expectancy going forward instead.
        self._lifetime_gross_wins = 0.0
        self._lifetime_gross_losses = 0.0

        # Rolling windows: list of (net_pnl_pct, outcome, segment_key, ts)
        self.rolling20 = deque(maxlen=20)
        self.rolling50 = deque(maxlen=50)
        self.rolling100 = deque(maxlen=100)

        # P0.2 (audit 2026-07-16): persistent dedupe of already-recorded trade_ids.
        # Defense-in-depth so a close can never be learned twice (e.g. if two call
        # sites both fire for one trade_id). Bounded FIFO; membership set kept in sync.
        self._recorded_trade_ids = deque(maxlen=5000)
        self._recorded_trade_ids_set = set()

        # Segment weights: {segment_key: weight}
        # Weight affects priority in next paper entries
        self.segment_weights = {}

        # V10.29: Regime-volatility TP mapping for learning-based TP selection
        # Structure: {regime: {vol_band: {"tp_pct": float, "wr": float, "n": int}}}
        self.regime_tp_strategy = {
            "BULL_TREND": {"low_vol": {"tp_pct": 0.20, "wr": 0.50, "n": 0},
                           "mid_vol": {"tp_pct": 0.23, "wr": 0.50, "n": 0},
                           "high_vol": {"tp_pct": 0.26, "wr": 0.50, "n": 0}},
            "BEAR_TREND": {"low_vol": {"tp_pct": 0.18, "wr": 0.50, "n": 0},
                           "mid_vol": {"tp_pct": 0.21, "wr": 0.50, "n": 0},
                           "high_vol": {"tp_pct": 0.24, "wr": 0.50, "n": 0}},
            "RANGING": {"low_vol": {"tp_pct": 0.15, "wr": 0.50, "n": 0},
                        "mid_vol": {"tp_pct": 0.18, "wr": 0.50, "n": 0},
                        "high_vol": {"tp_pct": 0.21, "wr": 0.50, "n": 0}},
            "QUIET_RANGE": {"low_vol": {"tp_pct": 0.12, "wr": 0.50, "n": 0},
                            "mid_vol": {"tp_pct": 0.15, "wr": 0.50, "n": 0},
                            "high_vol": {"tp_pct": 0.18, "wr": 0.50, "n": 0}},
        }
        self.regime_tp_learning_enabled = False  # Starts disabled, enabled after 100 closes warmup
        self.regime_tp_learning_blend = 0.0  # Ramp-up: 0.0 (off) → 1.0 (full learning)

        # Readiness tracking
        self.lifecycle = "PAPER_COLLECTING"  # COLLECTING -> ADAPTING -> VALIDATING -> REAL_READY
        self.ready_ts = None
        self.real_active = False

        # P1.1AP-O1A: Qualification provenance for future REAL_READY
        self.qualification_schema_version = 1
        self.qualification_started_at = None  # Set on first O1A init
        self.qualification_n = 0
        self.qualification_window = deque(maxlen=100)
        self.operator_unlock = False

        # P1.1AP-O2: PAPER admission control policy state (cooldowns, etc.)
        self.paper_admission_controls = {
            "schema_version": 1,
            "starvation_discovery_cooldown": {
                "active": False,
                "activated_at": 0.0,
                "cooldown_until": 0.0,
                "reevaluation_budget_remaining": 0,
                "activation_evidence": {
                    "closed_n": 0,
                    "profit_factor": 0.0,
                    "avg_net_pnl_pct": 0.0,
                    "timeout_rate": 0.0
                }
            },
            "c_weak_segment_cooldowns": {},
            # P1.1AP-O2 Path C: One-time legacy discovery migration guard
            # Applied once on first patched startup if pre-patch entries lack route identity
            "legacy_pre_scoped_discovery_guard": {
                "activated_once": False,
                "reason": "operator_verified_pre_scoped_loss_evidence",
                "cooldown_until": 0.0,
                "applies_only_to": "PAPER_STARVATION_DISCOVERY"
            }
        }

        # Load persisted state if exists
        self._load_state()

        # P1.1AP-O1A: Initialize qualification epoch on first load if not persisted
        if self.qualification_started_at is None:
            self.qualification_started_at = time.time()
            log.info(
                "[PAPER_QUALIFICATION_EPOCH_STARTED] "
                "reason=provenance_migration_existing_history_not_counted "
                "existing_rolling100_n=%d qualification_n=0",
                len(self.rolling100)
            )

    def _is_d_neg_entry(self, entry: tuple) -> bool:
        """P1.1AP-N1 Fix 3: Check if rolling entry is D_NEG-contaminated.

        Entry format: (net_pnl_pct, outcome, segment_key, timestamp)
        D_NEG markers: segment_key contains "D_NEG" (shouldn't happen) or entry has diagnostic outcome markers.
        """
        if len(entry) < 3:
            return False
        segment_key = entry[2]
        # Check for D_NEG in segment key (unlikely but defensive)
        if "D_NEG" in str(segment_key):
            return True
        # Entries from D_NEG_EV_CONTROL would have been marked during record_close,
        # but as a fallback, check for suspiciously negative outcomes from cold-start period
        return False

    def _reconcile_state(self) -> None:
        """P1.1AP-N1 Fix 3: Safely reconcile state to remove D_NEG contamination.

        P1.1AP-O2: Also normalize entry format to ensure learning_source and admission_bucket are present.
        Legacy entries may have 4 or 5 elements; current format has 6.
        Called after loading state.
        """
        try:
            d_neg_count_before = 0

            # Filter D_NEG entries from rolling windows and normalize format
            for window_name in ["rolling20", "rolling50", "rolling100"]:
                window = getattr(self, window_name)
                original_len = len(window)
                legacy_4_element_count = sum(1 for e in window if len(e) == 4)
                legacy_5_element_count = sum(1 for e in window if len(e) == 5)

                # Filter out D_NEG entries AND normalize format
                # Ensure all entries have learning_source (position 4) and admission_bucket (position 5)
                normalized = []
                for e in window:
                    if self._is_d_neg_entry(e):
                        d_neg_count_before += 1
                        continue
                    # Normalize: extend with defaults for missing fields
                    if len(e) == 4:
                        # 4-element legacy: (pnl, outcome, segment, ts) → add learning_source="unknown", admission_bucket="unknown"
                        normalized.append((*e, "unknown", "unknown"))
                    elif len(e) == 5:
                        # 5-element: (pnl, outcome, segment, ts, learning_source) → add admission_bucket="unknown"
                        normalized.append((*e, "unknown"))
                    else:
                        # 6-element or other: keep as-is
                        normalized.append(e)

                filtered = deque(normalized, maxlen=window.maxlen)

                # Update if either D_NEG removed or format normalized
                if original_len > len(filtered) or legacy_4_element_count > 0 or legacy_5_element_count > 0:
                    setattr(self, window_name, filtered)
                    log.info(
                        "[PAPER_ADAPTIVE_STATE_RECONCILED] window=%s "
                        "d_neg_removed=%d legacy_4_elem_normalized=%d legacy_5_elem_normalized=%d remaining=%d",
                        window_name,
                        d_neg_count_before,
                        legacy_4_element_count,
                        legacy_5_element_count,
                        len(filtered)
                    )

            # Recompute metrics from remaining entries
            if d_neg_count_before > 0:
                # Recompute lifetime from rolling100 (approximation)
                lifetime_entries = list(self.rolling100)
                self.lifetime_n = max(len(lifetime_entries), self.lifetime_n - d_neg_count_before)

                if lifetime_entries:
                    self.lifetime_expectancy = self._compute_expectancy([e[0] for e in lifetime_entries])
                    self.lifetime_pf = self._compute_pf([(e[0], e[1]) for e in lifetime_entries])

                # Reset lifecycle if it was inflated by D_NEG
                if self.lifecycle == "REAL_READY" and len(self.rolling100) < 100:
                    self.lifecycle = "PAPER_COLLECTING"
                    log.info(
                        "[PAPER_ADAPTIVE_STATE_RECONCILED] lifecycle_reset "
                        "reason=d_neg_contamination rolling100_len=%d",
                        len(self.rolling100)
                    )

                log.warning(
                    "[PAPER_ADAPTIVE_STATE_RECONCILED] d_neg_entries_removed=%d "
                    "lifecycle=%s lifetime_n=%d rolling100_n=%d lifetime_pf=%.3f",
                    d_neg_count_before,
                    self.lifecycle,
                    self.lifetime_n,
                    len(self.rolling100),
                    self.lifetime_pf
                )
        except Exception as e:
            log.warning("[PAPER_ADAPTIVE_STATE_RECONCILE_ERROR] %s", str(e))

    def _load_state(self) -> None:
        """Load persistent state from Firebase (primary) or JSON file (fallback).

        PHASE 1 FIX: Try Firebase first. This survives service restarts and deployments.
        Fall back to local JSON if Firebase unavailable.
        """
        data = None

        # Try Firebase first (PHASE 1: persistent learning state)
        if _firebase_available and load_learning:
            try:
                firebase_state = load_learning()
                if firebase_state:
                    data = firebase_state
                    log.info("[PAPER_LEARNING_STATE_RESTORE] Loaded from Firebase (persistent)")
            except Exception as e:
                log.warning("[PAPER_LEARNING_FIREBASE_LOAD] failed: %s (will try local JSON)", e)

        # Fall back to local JSON file if Firebase not available or no data
        if not data:
            try:
                if os.path.exists(self._state_file):
                    with open(self._state_file, 'r') as f:
                        data = json.load(f)
                    log.info("[PAPER_LEARNING_STATE_RESTORE] Loaded from local JSON (fallback)")
            except Exception as e:
                log.warning("[PAPER_LEARNING_STATE_RESTORE] local JSON also failed: %s", e)

        # Apply loaded data if available
        if data:
            try:
                # PHASE 1 FIX: Support BOTH Firebase format AND old JSON format
                # Firebase format: {"lifetime_metrics": {"trades_closed": N}}
                # Old JSON format: {"lifetime_n": N}
                if "lifetime_metrics" in data:
                    # Firebase/new format
                    lm = data.get("lifetime_metrics", {})
                    self.lifetime_n = lm.get("trades_closed", 0)
                    self.lifetime_pf = lm.get("profit_factor", 0.0)
                    self.lifetime_expectancy = lm.get("expectancy", 0.0)
                    self.lifetime_net_pnl = lm.get("net_pnl", 0.0)
                    gross_wins = lm.get("gross_wins")
                    gross_losses = lm.get("gross_losses")
                else:
                    # Old JSON format (fallback)
                    self.lifetime_n = data.get("lifetime_n", 0)
                    self.lifetime_pf = data.get("lifetime_pf", 0.0)
                    self.lifetime_expectancy = data.get("lifetime_expectancy", 0.0)
                    self.lifetime_net_pnl = data.get("lifetime_net_pnl", 0.0)
                    gross_wins = data.get("lifetime_gross_wins")
                    gross_losses = data.get("lifetime_gross_losses")

                # Older totals excluded nonzero FLAT amounts. A truncated
                # rolling window cannot reconstruct those historical sums.
                self.profit_factor_basis = data.get("profit_factor_basis", "legacy_outcome_totals")

                # 2026-08-13 (_workspace/23_lifetime_metric_was_rolling100.md):
                # true cumulative gross win/loss sums. If this state predates
                # the fix, back-solve a continuity seed from the already-loaded
                # (rolling100-approximated) lifetime_pf/expectancy/n so the
                # first post-deploy reading doesn't jump discontinuously --
                # exact historical gross wins/losses aren't recoverable once
                # trades have aged out of rolling100, this is a one-time
                # best-effort estimate; every trade recorded from here on is
                # a true, exact increment.
                if gross_wins is None or gross_losses is None:
                    n = self.lifetime_n
                    pf = self.lifetime_pf
                    exp = self.lifetime_expectancy
                    net_sum = self.lifetime_net_pnl or (exp * n)
                    if pf and pf != 1.0 and n > 0:
                        losses = net_sum / (pf - 1.0)
                        losses = max(losses, 0.0)
                        wins = pf * losses
                    else:
                        wins = max(net_sum, 0.0)
                        losses = max(-net_sum, 0.0)
                    self._lifetime_gross_wins = wins
                    self._lifetime_gross_losses = losses
                    self.lifetime_net_pnl = net_sum
                    log.warning(
                        "[LIFETIME_METRICS_MIGRATION] pre-fix state loaded (no "
                        "gross_wins/gross_losses persisted) -- seeded from legacy "
                        "rolling100-approximated pf=%.3f expectancy=%.6f n=%d as "
                        "gross_wins=%.4f gross_losses=%.4f net_pnl=%.4f; exact from "
                        "here on",
                        pf, exp, n, wins, losses, net_sum,
                    )
                else:
                    self._lifetime_gross_wins = float(gross_wins)
                    self._lifetime_gross_losses = float(gross_losses)

                # Lifecycle can be in either format
                self.lifecycle = data.get("learning_controls", {}).get("lifecycle") or data.get("lifecycle", "PAPER_COLLECTING")

                # PHASE 1 FIX: Support both formats for rolling windows
                # Firebase format: {"rolling_windows": {"rolling20": [...]}}
                # Old JSON format: {"rolling20": [...]}
                rolling_data = data.get("rolling_windows", {})
                if not rolling_data:  # Fallback to old format
                    rolling_data = {
                        "rolling20": data.get("rolling20", []),
                        "rolling50": data.get("rolling50", []),
                        "rolling100": data.get("rolling100", []),
                    }
                self.rolling20 = deque(rolling_data.get("rolling20", []), maxlen=20)
                self.rolling50 = deque(rolling_data.get("rolling50", []), maxlen=50)
                self.rolling100 = deque(rolling_data.get("rolling100", []), maxlen=100)

                self.segment_weights = data.get("segment_weights", {})

                # V10.29: Restore regime-volatility TP learning state
                regime_tp = data.get("regime_tp_strategy", self.regime_tp_strategy)

                # PHASE 1: Validate learned TP values before using them
                if _firebase_available and validate_learned_tp and len(self.rolling100) >= 20:
                    if validate_learned_tp(regime_tp):
                        self.regime_tp_strategy = regime_tp
                        self.regime_tp_learning_enabled = True
                        log.info("[PAPER_LEARNING_VALIDATE] Learned TP strategy validated and enabled")
                    else:
                        log.warning("[PAPER_LEARNING_VALIDATE] Learned TP strategy failed validation, using baseline")
                else:
                    self.regime_tp_strategy = regime_tp

                self.regime_tp_learning_enabled = data.get("learning_controls", {}).get("learning_enabled", False)
                self.regime_tp_learning_blend = data.get("learning_controls", {}).get("learning_blend", 0.0)

                # P1.1AP-O1A: Restore qualification metadata
                self.qualification_schema_version = data.get("qualification_schema_version", 1)
                self.qualification_started_at = data.get("qualification_started_at")
                self.qualification_n = data.get("qualification_n", 0)
                self.qualification_window = deque(data.get("qualification_window", []), maxlen=100)
                self.operator_unlock = data.get("operator_unlock", False)

                # P0.2: restore persistent trade_id dedupe ledger (bounded).
                _recorded = data.get("recorded_trade_ids", [])
                self._recorded_trade_ids = deque(
                    (str(t) for t in _recorded), maxlen=self._recorded_trade_ids.maxlen
                )
                self._recorded_trade_ids_set = set(self._recorded_trade_ids)

                log.info(
                    "[PAPER_LEARNING_STATE_RESTORE] state_ok=True "
                    "lifetime_n=%d rolling20=%d rolling50=%d rolling100=%d "
                    "lifecycle=%s learning_enabled=%s",
                    self.lifetime_n,
                    len(self.rolling20),
                    len(self.rolling50),
                    len(self.rolling100),
                    self.lifecycle,
                    self.regime_tp_learning_enabled
                )

                # P1.1AP-O2: Restore admission control policy state
                self.paper_admission_controls = data.get("paper_admission_controls", self.paper_admission_controls)

                # P1.1AP-N1 Fix 3: Reconcile state to remove D_NEG contamination
                self._reconcile_state()
            except Exception as e:
                log.error("[PAPER_LEARNING_STATE_RESTORE] failed to apply data: %s", e)

    def _save_state(self) -> None:
        """Persist state to Firebase (primary) and JSON file (backup).

        PHASE 1 FIX: Save to Firebase first for persistence across restarts.
        Also save to local JSON for compatibility and offline fallback.
        """
        data = {
            "profit_factor_basis": self.profit_factor_basis,
            "lifetime_metrics": {
                "trades_closed": self.lifetime_n,
                "profit_factor": self.lifetime_pf,
                "expectancy": self.lifetime_expectancy,
                "net_pnl": self.lifetime_net_pnl,
                # 2026-08-13: true cumulative gross win/loss sums, so
                # lifetime_pf survives restarts as an accurate all-time
                # figure instead of resetting to a rolling100 approximation.
                "gross_wins": self._lifetime_gross_wins,
                "gross_losses": self._lifetime_gross_losses,
            },
            "learning_controls": {
                "lifecycle": self.lifecycle,
                "learning_enabled": self.regime_tp_learning_enabled,
                "learning_blend": self.regime_tp_learning_blend,
            },
            "regime_tp_strategy": self.regime_tp_strategy,
            "rolling_windows": {
                "rolling20": list(self.rolling20),
                "rolling50": list(self.rolling50),
                "rolling100": list(self.rolling100),
            },
            "segment_weights": self.segment_weights,
            "qualification_schema_version": self.qualification_schema_version,
            "qualification_started_at": self.qualification_started_at,
            "qualification_n": self.qualification_n,
            "qualification_window": list(self.qualification_window),
            "operator_unlock": self.operator_unlock,
            "paper_admission_controls": self.paper_admission_controls,
            # P0.2: persistent trade_id dedupe ledger (bounded).
            "recorded_trade_ids": list(self._recorded_trade_ids),
        }

        # PHASE 1: Save to Firebase (primary, persistent)
        if _firebase_available and save_learning:
            try:
                save_learning(data)
            except Exception as e:
                log.warning("[LEARNING_STATE_FIREBASE_SAVE] failed: %s (will try local JSON)", e)

        # Save to local JSON (backup, offline fallback)
        try:
            os.makedirs(os.path.dirname(self._state_file), exist_ok=True)
            # Flatten data for JSON compatibility (Firebase uses nested format)
            json_data = {
                "profit_factor_basis": self.profit_factor_basis,
                "lifetime_n": self.lifetime_n,
                "lifetime_pf": self.lifetime_pf,
                "lifetime_expectancy": self.lifetime_expectancy,
                "lifetime_net_pnl": self.lifetime_net_pnl,
                "lifetime_gross_wins": self._lifetime_gross_wins,
                "lifetime_gross_losses": self._lifetime_gross_losses,
                "lifecycle": self.lifecycle,
                "rolling20": list(self.rolling20),
                "rolling50": list(self.rolling50),
                "rolling100": list(self.rolling100),
                "segment_weights": self.segment_weights,
                "qualification_schema_version": self.qualification_schema_version,
                "qualification_started_at": self.qualification_started_at,
                "qualification_n": self.qualification_n,
                "qualification_window": list(self.qualification_window),
                "operator_unlock": self.operator_unlock,
                "paper_admission_controls": self.paper_admission_controls,
                "regime_tp_strategy": self.regime_tp_strategy,
                "regime_tp_learning_enabled": self.regime_tp_learning_enabled,
                "regime_tp_learning_blend": self.regime_tp_learning_blend,
                # P0.2: persistent trade_id dedupe ledger (bounded).
                "recorded_trade_ids": list(self._recorded_trade_ids),
            }
            with open(self._state_file, 'w') as f:
                json.dump(json_data, f, indent=2)
            log.info(f"[LEARNING_STATE_SAVED] Firebase + local JSON. "
                    f"trades={self.lifetime_n}, PF={self.lifetime_pf:.2f}x, "
                    f"blend={self.regime_tp_learning_blend:.1%}")
        except Exception as e:
            log.warning("[LEARNING_STATE_JSON_SAVE] failed: %s", e)

    def record_close(self, trade: dict) -> None:
        """Record a closed paper trade and update metrics.

        Args:
            trade: {
                'net_pnl_pct': float,
                'outcome': str (WIN/LOSS/FLAT),
                'symbol': str,
                'regime': str,
                'side': str,
                'learning_source': str,
                'training_bucket': str,  # admission route that opened the trade
                'mfe_pct': float,
                'mae_pct': float,
                ...
            }
        """
        # P0.2 regression fix (audit review 2026-07-16): TIMEOUT_NO_PRICE closes are
        # quarantined FLAT non-trades (no real fill price). They are excluded from
        # canonical learning by the eligibility gate and the qualification path;
        # enforce the same exclusion here so NO caller can inflate lifetime_n /
        # rolling windows with them (defense-in-depth for the singleton).
        if trade.get("learning_skipped") or trade.get("exit_reason") == "TIMEOUT_NO_PRICE":
            log.debug(
                "[LEARNING_RECORD_CLOSE_QUARANTINE] trade_id=%s exit_reason=%s — not canonical-learned",
                trade.get("trade_id", ""), trade.get("exit_reason", ""),
            )
            return

        # P0.2 (audit 2026-07-16): persistent dedupe by trade_id. If this exact
        # trade_id was already recorded, skip — recording it again would double-count
        # lifetime_n / rolling windows / PF / WR / expectancy. Empty/missing trade_ids
        # are NOT deduped (nothing to key on) and always record.
        trade_id = str(trade.get("trade_id", "") or "")
        if trade_id and trade_id in self._recorded_trade_ids_set:
            log.info(
                "[LEARNING_RECORD_CLOSE_DEDUPE] trade_id=%s already recorded — skipping",
                trade_id,
            )
            return

        # V10.52: Log entry to verify learning is receiving data
        log.info(f"[LEARNING_RECORD_CLOSE] Recording trade: symbol={trade.get('symbol')} outcome={trade.get('outcome')} regime={trade.get('regime')}")

        try:
            net_pnl_pct = float(trade.get("net_pnl_pct", 0.0))
            if not math.isfinite(net_pnl_pct):
                raise ValueError("Non-finite net PnL")
        except (TypeError, ValueError):
            log.warning("[LEARNING_RECORD_CLOSE_INVALID_PNL] trade_id=%s", trade_id)
            return
        outcome = classify_trade_outcome(trade, net_pnl_pct)
        symbol = str(trade.get("symbol", "UNKNOWN"))
        regime = str(trade.get("regime", "UNKNOWN"))
        side = str(trade.get("side", "UNKNOWN"))
        learning_source = str(trade.get("learning_source", "unknown"))
        admission_bucket = str(trade.get("training_bucket", "unknown"))
        segment_key = f"{symbol}:{regime}:{side}"

        # Record to rolling windows - P1.1AP-O2 Path C: Separate admission_bucket from learning_source
        # Entry format: (net_pnl_pct, outcome, segment_key, timestamp, learning_source, admission_bucket)
        entry = (net_pnl_pct, outcome, segment_key, time.time(), learning_source, admission_bucket)
        self.rolling20.append(entry)
        self.rolling50.append(entry)
        self.rolling100.append(entry)

        # P0.2: mark this trade_id recorded (bounded FIFO + membership set in sync).
        if trade_id:
            if len(self._recorded_trade_ids) == self._recorded_trade_ids.maxlen:
                evicted = self._recorded_trade_ids[0]
                self._recorded_trade_ids_set.discard(evicted)
            self._recorded_trade_ids.append(trade_id)
            self._recorded_trade_ids_set.add(trade_id)

        # Update lifetime metrics -- TRUE cumulative running sums (2026-08-13
        # fix, see _workspace/23_lifetime_metric_was_rolling100.md), not the
        # rolling100-window approximation this used to silently be.
        self.lifetime_n += 1
        self.lifetime_net_pnl += net_pnl_pct
        if net_pnl_pct > 0:
            self._lifetime_gross_wins += net_pnl_pct
        elif net_pnl_pct < 0:
            self._lifetime_gross_losses += abs(net_pnl_pct)
        self.lifetime_expectancy = self.lifetime_net_pnl / self.lifetime_n
        self.lifetime_pf = self._pf_from_gross(self._lifetime_gross_wins, self._lifetime_gross_losses)

        # Update segment metrics and policy
        self._update_segment_policy(segment_key)

        # V10.29: Update regime-volatility TP strategy (learning-based TP selection)
        self._update_regime_tp_strategy(trade)

        # Emit log
        rolling20_pf = self._compute_rolling_pf(self.rolling20)
        rolling50_pf = self._compute_rolling_pf(self.rolling50)
        rolling100_pf = self._compute_rolling_pf(self.rolling100)
        rolling20_exp = self._compute_expectancy([e[0] for e in self.rolling20])
        rolling50_exp = self._compute_expectancy([e[0] for e in self.rolling50])
        rolling100_exp = self._compute_expectancy([e[0] for e in self.rolling100])

        policy_action = self._compute_policy_action(segment_key, len(self.rolling100))

        # Phase 4C: Record PAPER exit metric
        if record_paper_exit:
            try:
                record_paper_exit(symbol, side, outcome)
            except Exception as e:
                log.debug("[PAPER_METRICS_RECORD_FAIL] exit symbol=%s err=%s", symbol, str(e))

        log.info(
            "[PAPER_CANONICAL_LEARNING_UPDATE] "
            "trade_id=%s symbol=%s side=%s regime=%s learning_source=%s "
            "outcome=%s net_pnl_pct=%.4f mfe_pct=%s mae_pct=%s "
            "lifetime_n=%d lifetime_pf=%.3f lifetime_expectancy=%.6f "
            "rolling20_n=%d rolling20_pf=%.3f rolling20_expectancy=%.6f "
            "rolling50_n=%d rolling50_pf=%.3f rolling50_expectancy=%.6f "
            "rolling100_n=%d rolling100_pf=%.3f rolling100_expectancy=%.6f "
            "segment=%s policy_action=%s",
            trade.get("trade_id", ""),
            symbol, side, regime,
            trade.get("learning_source", ""),
            outcome, net_pnl_pct,
            trade.get("mfe_pct", ""),
            trade.get("mae_pct", ""),
            self.lifetime_n, self.lifetime_pf, self.lifetime_expectancy,
            len(self.rolling20), rolling20_pf, rolling20_exp,
            len(self.rolling50), rolling50_pf, rolling50_exp,
            len(self.rolling100), rolling100_pf, rolling100_exp,
            segment_key,
            policy_action,
        )

        # Phase 4C: Record learning update metric
        if record_learning_update:
            try:
                record_learning_update(symbol, trade.get("trade_id", ""))
            except Exception as e:
                log.debug("[PAPER_METRICS_RECORD_FAIL] learning symbol=%s err=%s", symbol, str(e))

        # P1.1AP-O1A: Track qualification evidence for future REAL_READY
        # Only count eligible canonical PAPER closes recorded after qualification epoch started
        self._try_increment_qualification(trade, net_pnl_pct, rolling100_pf, rolling100_exp)

        # Save state
        self._save_state()

    def _try_increment_qualification(
        self,
        trade: dict,
        net_pnl_pct: float,
        rolling100_pf: float,
        rolling100_exp: float,
    ) -> None:
        """P1.1AP-O1A1: Increment qualification evidence for post-epoch eligible closes only.

        Only eligible canonical PAPER closes opened after qualification_started_at
        contribute to future REAL_READY qualification.

        Eligible criteria:
        - Not D_NEG_EV_CONTROL
        - Not quarantined
        - Not shadow-only
        - Not timeout_no_price
        - Valid trade_id, symbol, outcome (WIN/LOSS/FLAT accepted)
        - Explicit readiness flags; neither research nor evidence-only admission
        - Opened after qualification_started_at (provenance check)
        - Not already counted (deduplication)
        """
        # Check eligibility criteria (mirroring paper_trade_executor._is_eligible_canonical_paper_learning_trade)
        trade_id = trade.get("trade_id", "")
        symbol = trade.get("symbol", "UNKNOWN")
        outcome = trade.get("outcome", "FLAT")
        training_bucket = trade.get("training_bucket", "")
        entry_ts = trade.get("entry_ts", trade.get("opened_at"))

        # D_NEG must not contribute
        buckets = (trade.get(key) for key in ("bucket", "training_bucket", "explore_bucket"))
        if "D_NEG_EV_CONTROL" in buckets:
            log.debug(
                "[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=d_neg_ev_control symbol=%s",
                trade_id, symbol
            )
            return

        # Quarantined excluded
        if trade.get("quarantined"):
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=quarantined", trade_id)
            return

        # Timeout_no_price excluded
        if trade.get("exit_reason") == "TIMEOUT_NO_PRICE":
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=timeout_no_price", trade_id)
            return

        # Shadow-only excluded
        if trade.get("learning_shadow_skip") or shadow_execution_forbidden(trade):
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=shadow_only", trade_id)
            return

        if (trade.get("evidence_only")
                or ("strict_ev" in trade and trade["strict_ev"] is not True)
                or trade.get("p0_gate_reason") == "P0_ADMIT_EVIDENCE_COLLECTION"
                or trade.get("learning_source") == "paper_evidence_collection"
                or "P0_8_PLUS_EVIDENCE_COLLECTION" in
                    (trade.get(key) for key in ("bucket", "training_bucket", "explore_bucket"))):
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=evidence_only", trade_id)
            return

        # Valid fields required
        if not trade_id or symbol == "UNKNOWN":
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=invalid_fields", trade_id)
            return

        # Invalid outcome (only WIN/LOSS/FLAT are valid)
        if outcome not in ("WIN", "LOSS", "FLAT"):
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=invalid_outcome outcome=%s", trade_id, outcome)
            return

        # P1.1AP-O1A1: Require post-epoch opened trade provenance
        try:
            if isinstance(entry_ts, bool) or isinstance(self.qualification_started_at, bool):
                raise ValueError("Boolean timestamp")
            entry_ts = float(entry_ts)
            epoch_ts = float(self.qualification_started_at)
            valid_provenance = (math.isfinite(entry_ts) and math.isfinite(epoch_ts)
                                and 0 < epoch_ts <= entry_ts <= time.time())
        except (TypeError, ValueError, OverflowError):
            valid_provenance = False
        if not valid_provenance:
            log.debug(
                "[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=pre_epoch_or_unproven_open "
                "entry_ts=%s qualification_started_at=%s",
                trade_id, entry_ts, self.qualification_started_at
            )
            return

        # P1.1AP-O1A1: Check for deduplication (prevent double-counting on replay/restart)
        if any(e[4] == trade_id for e in self.qualification_window if len(e) > 4):
            log.debug("[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=already_counted", trade_id)
            return

        # Phase 4B-R2: Exclude paper_starvation_learning trades from qualification
        # These are recovery trades; they should learn but not count toward REAL readiness
        learning_source = trade.get("learning_source", "")
        paper_learning_only = trade.get("paper_learning_only", False)
        real_readiness_eligible = trade.get("real_readiness_eligible") is True
        readiness_eligible = trade.get("readiness_eligible") is True

        if learning_source == "paper_starvation_learning" or paper_learning_only or not real_readiness_eligible:
            log.info(
                "[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=paper_starvation_learning "
                "learning_source=%s paper_learning_only=%s real_readiness_eligible=%s",
                trade_id, learning_source, paper_learning_only, real_readiness_eligible
            )
            return

        # Eligibility is explicit for every source, never inferred from a bucket.
        if not readiness_eligible:
            log.info(
                "[PAPER_QUALIFICATION_SKIP] trade_id=%s reason=readiness_ineligible "
                "bucket=%s readiness_eligible=False",
                trade_id, training_bucket
            )
            return

        # P1.1AP-O1A1: All checks passed: increment qualification
        # Store full segment_key for readiness metrics later
        segment_key = f"{symbol}:{trade.get('regime', 'UNKNOWN')}:{trade.get('side', 'UNKNOWN')}"
        self.qualification_n += 1
        entry = (net_pnl_pct, outcome, segment_key, time.time(), trade_id)
        self.qualification_window.append(entry)

        log.info(
            "[PAPER_QUALIFICATION_UPDATE] "
            "trade_id=%s symbol=%s outcome=%s qualification_n=%d rolling100_pf=%.3f "
            "rolling100_expectancy=%.6f operator_unlock=False",
            trade_id,
            symbol,
            outcome,
            self.qualification_n,
            rolling100_pf,
            rolling100_exp,
        )

    def _lifetime_entries(self) -> List:
        """Rolling100 as an approximation -- used ONLY by the rare D_NEG
        reconciliation fallback in _reconcile_state() (2026-08-13: the main
        record_close() path no longer uses this; it tracks true cumulative
        sums in lifetime_net_pnl/_lifetime_gross_wins/_lifetime_gross_losses
        instead, see _workspace/23_lifetime_metric_was_rolling100.md). Left
        as-is here because reconciling D_NEG contamination out of the true
        sums would require knowing exactly which entries were tainted, which
        isn't recoverable once they've aged out of rolling100 -- this
        fallback is unchanged/no worse than before for that rare path."""
        return list(self.rolling100)

    def _compute_expectancy(self, net_pnl_pcts: List[float]) -> float:
        """Mean net PnL pct."""
        if not net_pnl_pcts:
            return 0.0
        return sum(net_pnl_pcts) / len(net_pnl_pcts)

    def _compute_pf(self, trades: List) -> float:
        """Canonical PF includes the PnL of FLAT outcomes."""
        return compute_profit_factor([net for net, outcome in trades])

    def _pf_from_gross(self, gross_wins: float, gross_losses: float) -> float:
        """Profit factor from already-summed gross wins/losses (both >= 0)."""
        return compute_profit_factor([gross_wins, -gross_losses])

    def _compute_rolling_pf(self, window: deque) -> float:
        """PF for a rolling window."""
        return self._compute_pf([(e[0], e[1]) for e in window])

    def _update_segment_policy(self, segment_key: str) -> None:
        """Adapt policy weight for segment based on rolling performance."""
        # Count closes in this segment in rolling100
        segment_closes = sum(1 for e in self.rolling100 if e[2] == segment_key)
        if segment_closes < 20:
            return  # Not enough data yet

        # Compute segment metrics
        segment_entries = [e for e in self.rolling100 if e[2] == segment_key]
        segment_pf = self._compute_pf([(e[0], e[1]) for e in segment_entries])
        segment_exp = self._compute_expectancy([e[0] for e in segment_entries])

        # Adaptive weighting
        if segment_pf < 0.80 and segment_exp < 0:
            # Losing segment: downweight
            new_weight = max(0.25, (self.segment_weights.get(segment_key, 1.0) - 0.1))
            self.segment_weights[segment_key] = new_weight
            action = "downweight_losing_segment"
        elif segment_pf > 1.10 and segment_exp > 0:
            # Winning segment: upweight
            new_weight = min(2.00, (self.segment_weights.get(segment_key, 1.0) + 0.1))
            self.segment_weights[segment_key] = new_weight
            action = "prefer_improving_segment"
        else:
            action = "continue_learning"

        if action != "continue_learning":
            log.info(
                "[PAPER_POLICY_ADAPTATION] "
                "segment=%s n=%d pf=%.3f expectancy=%.6f "
                "old_weight=%.2f new_weight=%.2f action=%s reason=post_cost_rolling_learning",
                segment_key,
                segment_closes,
                segment_pf,
                segment_exp,
                self.segment_weights.get(segment_key, 1.0),
                self.segment_weights.get(segment_key, 1.0),  # Will be updated above
                action
            )

    def _update_regime_tp_strategy(self, trade: Dict) -> None:
        """V10.29: Update regime-volatility TP learning after trade close.

        Tracks WR per (regime, volatility_band) and adapts TP targets based on performance.
        Enables gradual TP learning to replace static hardcoded targets.
        """
        try:
            regime = str(trade.get("regime", "UNKNOWN"))
            if regime not in self.regime_tp_strategy:
                return

            # Estimate volatility band from ATR (if available in trade data)
            atr_pct = float(trade.get("atr_pct", 0.01))
            if atr_pct < 0.005:
                vol_band = "low_vol"
            elif atr_pct < 0.010:
                vol_band = "mid_vol"
            else:
                vol_band = "high_vol"

            # Determine outcome (WIN if exit_reason == "TP", else LOSS/FLAT)
            outcome = str(trade.get("outcome", "FLAT"))
            exit_reason = str(trade.get("exit_reason", "UNKNOWN"))

            # Only update if we have outcome data
            if outcome not in ["WIN", "LOSS", "FLAT"]:
                return

            # Update TP strategy statistics for this regime+vol_band
            strategy = self.regime_tp_strategy[regime][vol_band]
            strategy["n"] += 1

            # Update WR (rolling average): wr_new = (wr_old * n_old + outcome) / n_new
            if strategy["n"] > 0:
                wr_old = strategy["wr"]
                n_old = strategy["n"] - 1
                outcome_val = 1.0 if outcome == "WIN" else 0.0
                strategy["wr"] = (wr_old * n_old + outcome_val) / strategy["n"]

            # Learning adaptation: every 50 closes, check if we should adjust TP
            if strategy["n"] % 50 == 0 and strategy["n"] >= 50:
                current_wr = strategy["wr"]
                current_tp = strategy["tp_pct"]

                # Simple adaptive rule: if WR is too low, widen TP slightly (more time to reach exit)
                # If WR is too high, slightly tighten TP (less time wasted in flat trades)
                if current_wr < 0.45:  # Too many losses
                    new_tp = min(current_tp + 0.01, 0.40)  # Widen, but cap at 0.40%
                    if new_tp != current_tp:
                        strategy["tp_pct"] = new_tp
                        log.info(
                            "[TP_LEARNING_ADAPT] regime=%s vol_band=%s wr=%.3f n=%d "
                            "tp_adjusted %.4f → %.4f reason=low_wr",
                            regime, vol_band, current_wr, strategy["n"],
                            current_tp, new_tp
                        )
                elif current_wr > 0.55:  # Too many wins (TP too wide?)
                    new_tp = max(current_tp - 0.01, 0.10)  # Tighten, but floor at 0.10%
                    if new_tp != current_tp:
                        strategy["tp_pct"] = new_tp
                        log.info(
                            "[TP_LEARNING_ADAPT] regime=%s vol_band=%s wr=%.3f n=%d "
                            "tp_adjusted %.4f → %.4f reason=high_wr",
                            regime, vol_band, current_wr, strategy["n"],
                            current_tp, new_tp
                        )

            # PHASE 1 FIX: Enable learning after 50 total closes (faster activation)
            # Lower threshold allows learning to contribute earlier, builds learned TP values faster
            if self.lifetime_n >= 50 and not self.regime_tp_learning_enabled:
                self.regime_tp_learning_enabled = True
                log.info("[TP_LEARNING_ENABLED] After %d closes, regime-tp learning activated (PHASE 1 warmup=50)", self.lifetime_n)

            # PHASE 1: Ramp up learning blend (adjusted for 50-trade activation)
            if self.regime_tp_learning_enabled:
                if self.lifetime_n < 100:
                    self.regime_tp_learning_blend = 0.1  # 50-100 trades: low influence
                elif self.lifetime_n < 150:
                    self.regime_tp_learning_blend = 0.3  # 100-150 trades: ramping
                elif self.lifetime_n < 200:
                    self.regime_tp_learning_blend = 0.5  # 150-200 trades: moderate
                elif self.lifetime_n < 300:
                    self.regime_tp_learning_blend = 0.8  # 200-300 trades: strong
                else:
                    self.regime_tp_learning_blend = 1.0  # 300+ trades: full learning

        except Exception as e:
            log.warning("[TP_LEARNING_UPDATE_ERROR] %s", str(e))

    def get_regime_tp_target(self, regime: str, atr_pct: float) -> Optional[float]:
        """V10.29: Get learned TP target for regime+volatility band.

        Returns TP percentage (e.g., 0.18 for 0.18%) or None if learning not enabled.
        """
        if not self.regime_tp_learning_enabled or regime not in self.regime_tp_strategy:
            return None

        # Determine volatility band from ATR
        if atr_pct < 0.005:
            vol_band = "low_vol"
        elif atr_pct < 0.010:
            vol_band = "mid_vol"
        else:
            vol_band = "high_vol"

        strategy = self.regime_tp_strategy[regime][vol_band]
        tp_pct = strategy.get("tp_pct")

        # Apply learning blend ramp-up
        if self.regime_tp_learning_blend < 1.0:
            # Blend with baseline (0.20 for most regimes)
            baseline_tp = 0.20
            tp_pct = (1.0 - self.regime_tp_learning_blend) * baseline_tp + self.regime_tp_learning_blend * tp_pct

        return tp_pct

    def _compute_policy_action(self, segment_key: str, total_closes: int) -> str:
        """Determine current policy action based on data.

        Phase 3A: Losing segment policy update.
        rolling20_n>=10 + rolling20_pf<=0.01 + rolling20_expectancy<=-0.10 => reduce_quota, cooldown 1800s
        rolling50_n>=30 + rolling50_pf<=0.10 + rolling50_expectancy<=-0.10 => cooldown, cooldown 3600s
        """
        if total_closes < 20:
            return "collect_bootstrap"

        # Phase 3A: Check for losing segments with rolling20/rolling50
        segment_closes_20 = [e for e in self.rolling20 if e[2] == segment_key]
        segment_closes_50 = [e for e in self.rolling50 if e[2] == segment_key]

        if len(segment_closes_20) >= 10:
            rolling20_pf = self._compute_rolling_pf(segment_closes_20)
            rolling20_exp = self._compute_expectancy([e[0] for e in segment_closes_20])

            if rolling20_pf <= 0.01 and rolling20_exp <= -0.10:
                old_action = "continue_learning"
                new_action = "reduce_quota"
                cooldown_s = 1800
                log.info(
                    "[PAPER_SEGMENT_POLICY_UPDATE] "
                    "segment=%s rolling20_n=%d rolling20_pf=%.4f rolling20_expectancy=%.6f "
                    "old_action=%s new_action=%s cooldown_s=%d reason=persistent_negative_edge",
                    segment_key, len(segment_closes_20), rolling20_pf, rolling20_exp,
                    old_action, new_action, cooldown_s
                )
                # Activate cooldown
                if not hasattr(self, '_segment_cooldowns'):
                    self._segment_cooldowns = {}
                self._segment_cooldowns[segment_key] = {
                    "active": True,
                    "activated_at": time.time(),
                    "cooldown_s": cooldown_s,
                    "cooldown_until": time.time() + cooldown_s
                }
                return new_action

        if len(segment_closes_50) >= 30:
            rolling50_pf = self._compute_rolling_pf(segment_closes_50)
            rolling50_exp = self._compute_expectancy([e[0] for e in segment_closes_50])

            if rolling50_pf <= 0.10 and rolling50_exp <= -0.10:
                old_action = "continue_learning"
                new_action = "cooldown"
                cooldown_s = 3600
                log.info(
                    "[PAPER_SEGMENT_POLICY_UPDATE] "
                    "segment=%s rolling50_n=%d rolling50_pf=%.4f rolling50_expectancy=%.6f "
                    "old_action=%s new_action=%s cooldown_s=%d reason=persistent_negative_edge",
                    segment_key, len(segment_closes_50), rolling50_pf, rolling50_exp,
                    old_action, new_action, cooldown_s
                )
                # Activate cooldown
                if not hasattr(self, '_segment_cooldowns'):
                    self._segment_cooldowns = {}
                self._segment_cooldowns[segment_key] = {
                    "active": True,
                    "activated_at": time.time(),
                    "cooldown_s": cooldown_s,
                    "cooldown_until": time.time() + cooldown_s
                }
                return new_action

        segment_closes = sum(1 for e in self.rolling100 if e[2] == segment_key)
        if segment_closes >= 20:
            weight = self.segment_weights.get(segment_key, 1.0)
            if weight < 0.50:
                return "downweight_losing_segment"
            elif weight > 1.50:
                return "prefer_improving_segment"

        return "continue_learning"

    def check_real_readiness(self) -> Dict:
        """Check if REAL_READY conditions are met.

        Returns:
            {
                'eligible': bool,
                'paper_closed': int,
                'qualification_n': int,
                'qualification_pf': float,
                'qualification_expectancy': float,
                'rolling100_pf': float,
                'rolling100_expectancy': float,
                'rolling100_net_pnl': float,
                'rolling20_pf': float,
                'rolling20_expectancy': float,
                'drawdown': float,
                'symbols': list,
                'max_segment_profit_share': float,
                'reason': str,
            }
        """
        paper_closed = len(self.rolling100)
        rolling100_pf = self._compute_rolling_pf(self.rolling100)
        rolling100_exp = self._compute_expectancy([e[0] for e in self.rolling100])
        rolling100_net = sum(e[0] for e in self.rolling100) / 100.0 if self.rolling100 else 0.0

        # P1.1AP-O1A1: Phase 3 - Compute recent behavior from qualification window only
        # Recent-20: last 20 entries from qualification_window (not rolling20 which is legacy all-time)
        qual_recent_20 = list(self.qualification_window)[-20:] if self.qualification_window else []
        rolling20_pf = self._compute_rolling_pf(qual_recent_20)
        rolling20_exp = self._compute_expectancy([e[0] for e in qual_recent_20]) if qual_recent_20 else 0.0

        # Extract symbols from qualification_window only (post-epoch eligible trades)
        symbols = list(set(e[2].split(":")[0] for e in self.qualification_window))

        # Segment concentration from qualification_window only
        max_segment_share = 0.0
        if self.qualification_window:
            for seg in set(e[2] for e in self.qualification_window):
                seg_profit = sum(e[0] for e in self.qualification_window if e[2] == seg and e[1] == "WIN")
                total_profit = sum(e[0] for e in self.qualification_window if e[1] == "WIN")
                if total_profit > 0:
                    max_segment_share = max(max_segment_share, seg_profit / total_profit)

        # P1.1AP-O1A: Qualification-based readiness using post-integration eligible closes only
        qualification_pf = self._compute_rolling_pf(self.qualification_window)
        qualification_exp = self._compute_expectancy([e[0] for e in self.qualification_window])

        reasons = []

        # Gate 1: qualification_n must be >= 100 (post-integration eligible closes)
        if self.qualification_n < 100:
            reasons.append(f"insufficient_post_integration_samples qualification_n={self.qualification_n}<100")

        # Gate 2: operator_unlock must be True
        if not self.operator_unlock:
            reasons.append(f"operator_unlock_required=True")

        # Gate 3: Qualification window metrics must pass gates
        if self.qualification_n >= 100:
            if qualification_pf < 1.20:
                reasons.append(f"qualification_pf={qualification_pf:.3f}<1.20")
            if qualification_exp <= 0:
                reasons.append(f"qualification_expectancy={qualification_exp:.6f}<=0")
            # Net PnL gate on qualification window
            qualification_net = sum(e[0] for e in self.qualification_window) / 100.0 if self.qualification_window else 0.0
            if qualification_net <= 0:
                reasons.append(f"qualification_net_pnl={qualification_net:.6f}<=0")

        # Gate 4: Rolling20 must remain healthy (recent behavior)
        # P1.1AP-O1A1: Only check rolling20 gates if we have 20+ post-epoch closes (meaningful recent window)
        if len(qual_recent_20) >= 20:
            if rolling20_pf <= 1.00:
                reasons.append(f"rolling20_pf={rolling20_pf:.3f}<=1.00")
            if rolling20_exp <= 0:
                reasons.append(f"rolling20_expectancy={rolling20_exp:.6f}<=0")

        # Gate 5: Diversification (symbols, segment concentration)
        if len(symbols) < 3:
            reasons.append(f"symbols={len(symbols)}<3")
        if max_segment_share > 0.60:
            reasons.append(f"max_segment_share={max_segment_share:.2f}>0.60")

        # Eligible only if all gates pass AND qualification >= 100 AND operator unlocked
        eligible = len(reasons) == 0 and self.qualification_n >= 100 and self.operator_unlock

        log.info(
            "[REAL_READINESS_CHECK] "
            "eligible=%s qualification_n=%d qualification_pf=%.3f "
            "qualification_expectancy=%.6f rolling20_pf=%.3f "
            "rolling20_expectancy=%.6f symbols=%d max_segment_profit_share=%.2f "
            "operator_unlock=%s %s",
            eligible, self.qualification_n, qualification_pf, qualification_exp,
            rolling20_pf, rolling20_exp, len(symbols), max_segment_share,
            self.operator_unlock,
            " ".join(reasons) if reasons else "reason=all_gates_pass"
        )

        # P1.1AP-O1A: REAL_READY remains locked until:
        # 1. qualification_n >= 100 (post-integration eligible closes)
        # 2. All PF/expectancy/net/rolling20/symbols/concentration gates pass
        # 3. operator_unlock is explicitly set to True
        # No automatic transition.

        return {
            "eligible": eligible,
            "paper_closed": paper_closed,
            "qualification_n": self.qualification_n,
            "qualification_pf": qualification_pf,
            "qualification_expectancy": qualification_exp,
            "rolling100_pf": rolling100_pf,
            "rolling100_expectancy": rolling100_exp,
            "rolling100_net_pnl": rolling100_net,
            "rolling20_pf": rolling20_pf,
            "rolling20_expectancy": rolling20_exp,
            "drawdown": 0.0,  # TODO: compute from trade data
            "symbols": symbols,
            "max_segment_profit_share": max_segment_share,
            "reason": " ".join(reasons) if reasons else "all_gates_pass",
        }

    def get_paper_policy_snapshot(
        self,
        symbol: Optional[str] = None,
        regime: Optional[str] = None,
        side: Optional[str] = None,
    ) -> Dict:
        """P1.1AP-O1: Expose safe read-only adaptive policy snapshot for PAPER decisions.

        Returns current rolling/segment metrics and qualification status.
        Safe defaults if state is absent/corrupt.

        Args:
            symbol: Optional symbol filter
            regime: Optional regime filter
            side: Optional side filter

        Returns:
            {
                'lifecycle': str,
                'lifetime_n': int,
                'lifetime_pf': float,
                'lifetime_expectancy': float,
                'rolling20_n': int,
                'rolling20_pf': float,
                'rolling20_expectancy': float,
                'rolling50_n': int,
                'rolling50_pf': float,
                'rolling50_expectancy': float,
                'rolling100_n': int,
                'rolling100_pf': float,
                'rolling100_expectancy': float,
                'segment_key': str or None (if filters provided),
                'segment_n': int,
                'segment_pf': float,
                'segment_expectancy': float,
                'segment_weight': float,
                'unresolved_anomalies': int,
                'qualification_n': int,
                'qualification_status': str,
            }
        """
        try:
            # Build segment key if filters provided
            segment_key = None
            if symbol and regime and side:
                segment_key = f"{symbol}:{regime}:{side}"

            # Compute rolling metrics
            rolling20_pf = self._compute_rolling_pf(self.rolling20)
            rolling50_pf = self._compute_rolling_pf(self.rolling50)
            rolling100_pf = self._compute_rolling_pf(self.rolling100)

            rolling20_exp = self._compute_expectancy([e[0] for e in self.rolling20])
            rolling50_exp = self._compute_expectancy([e[0] for e in self.rolling50])
            rolling100_exp = self._compute_expectancy([e[0] for e in self.rolling100])

            # Compute segment metrics if segment_key provided
            segment_n = 0
            segment_pf = 0.0
            segment_exp = 0.0
            segment_weight = 1.0

            if segment_key:
                segment_entries = [e for e in self.rolling100 if e[2] == segment_key]
                segment_n = len(segment_entries)
                if segment_entries:
                    segment_pf = self._compute_pf([(e[0], e[1]) for e in segment_entries])
                    segment_exp = self._compute_expectancy([e[0] for e in segment_entries])
                segment_weight = self.segment_weights.get(segment_key, 1.0)

            # Determine qualification status
            qualification_status = "unqualified"
            if len(self.rolling100) >= 100:
                qualification_status = "post_integration_qualifiable"
            elif len(self.rolling100) >= 20:
                qualification_status = "collecting_bootstrap"
            elif len(self.rolling100) > 0:
                qualification_status = "cold_start"

            return {
                "lifecycle": self.lifecycle,
                "lifetime_n": self.lifetime_n,
                "lifetime_pf": self.lifetime_pf,
                "profit_factor_basis": self.profit_factor_basis,
                "lifetime_expectancy": self.lifetime_expectancy,
                "rolling20_n": len(self.rolling20),
                "rolling20_pf": rolling20_pf,
                "rolling20_expectancy": rolling20_exp,
                "rolling50_n": len(self.rolling50),
                "rolling50_pf": rolling50_pf,
                "rolling50_expectancy": rolling50_exp,
                "rolling100_n": len(self.rolling100),
                "rolling100_pf": rolling100_pf,
                "rolling100_expectancy": rolling100_exp,
                "segment_key": segment_key,
                "segment_n": segment_n,
                "segment_pf": segment_pf,
                "segment_expectancy": segment_exp,
                "segment_weight": segment_weight,
                "unresolved_anomalies": 0,  # TODO: track from learning updates
                "qualification_n": self.qualification_n,
                "qualification_status": qualification_status,
            }
        except Exception as e:
            log.warning("[PAPER_POLICY_SNAPSHOT_ERROR] %s", str(e))
            # Return safe defaults
            return {
                "lifecycle": "PAPER_COLLECTING",
                "lifetime_n": 0,
                "lifetime_pf": 0.0,
                "profit_factor_basis": "unavailable",
                "lifetime_expectancy": 0.0,
                "rolling20_n": 0,
                "rolling20_pf": 0.0,
                "rolling20_expectancy": 0.0,
                "rolling50_n": 0,
                "rolling50_pf": 0.0,
                "rolling50_expectancy": 0.0,
                "rolling100_n": 0,
                "rolling100_pf": 0.0,
                "rolling100_expectancy": 0.0,
                "segment_key": None,
                "segment_n": 0,
                "segment_pf": 0.0,
                "segment_expectancy": 0.0,
                "segment_weight": 1.0,
                "unresolved_anomalies": 0,
                "qualification_n": 0,
                "qualification_status": "unqualified",
            }

    def get_admission_controls_state(self) -> dict:
        """P1.1AP-O2: Get current admission control policy state (cooldowns)."""
        return self.paper_admission_controls

    def update_admission_controls_state(self, controls: dict) -> None:
        """P1.1AP-O2: Update admission control policy state and persist."""
        try:
            self.paper_admission_controls = controls
            self._save_state()
        except Exception as e:
            log.warning("[PAPER_ADMISSION_CONTROLS_SAVE] failed: %s", e)

    def save_state_sync(self) -> None:
        """P1.1AP-O2: Synchronously save state to disk (for cooldown updates)."""
        self._save_state()


# Module-level singleton
_learner = None

def get_learner() -> PaperAdaptiveLearning:
    """Get or create the singleton learner instance."""
    global _learner
    if _learner is None:
        _learner = PaperAdaptiveLearning()
    return _learner


def get_segment_metrics(symbol: str, regime: str, side: str) -> Optional[Dict]:
    """P1.1AP-O2 Fix D: Export segment metrics for admission safety checks.

    Returns segment n, pf, and expectancy for loss-triggered segment cooldown decisions.
    Safe to call from admission path with exception handling.

    Args:
        symbol, regime, side: Segment key components

    Returns:
        {
            'n': int (number of closes in rolling100),
            'pf': float (profit factor),
            'expectancy': float,
        }
        or None if not available
    """
    try:
        learner = get_learner()
        if not learner:
            return None

        segment_key = f"{symbol}:{regime}:{side}"

        # Compute metrics from rolling100 entries matching this segment
        matching = [e for e in learner.rolling100 if len(e) > 2 and e[2] == segment_key]
        if not matching:
            return None

        # P0.3 (audit 2026-07-16): rolling entries are now 6-tuples
        # (net_pnl_pct, outcome, segment_key, ts, learning_source, admission_bucket)
        # — see record_close(). The previous fixed 4-tuple unpack
        # (`for _, outcome, _, _ in matching`) raised ValueError on every 6-tuple,
        # which was swallowed below and returned None, so segment cooldowns never
        # activated. Use index-based, length-tolerant parsing instead. Index 0 is
        # net_pnl_pct, index 1 is outcome; both exist in the 4- and 6-tuple formats.
        n = len(matching)
        # FLAT is an outcome threshold, not zero PnL. Its gains and costs
        # must contribute to PF and expectancy just like every other close.
        pnl_values = [float(e[0]) for e in matching]
        pf = compute_profit_factor(pnl_values)
        expectancy = sum(pnl_values) / n

        return {
            "n": n,
            "pf": pf,
            "expectancy": expectancy,
        }

    except Exception as e:
        log.debug("[PAPER_SEGMENT_METRICS_ERROR] symbol=%s regime=%s side=%s error=%s",
                  symbol, regime, side, str(e))
        return None


# V10.29: Global learning instance for shared access (TP learning, segment weights, etc.)
_global_learning_instance = None


def get_learning_instance() -> Optional[PaperAdaptiveLearning]:
    """Get or create global learning instance."""
    global _global_learning_instance
    if _global_learning_instance is None:
        _global_learning_instance = PaperAdaptiveLearning()
    return _global_learning_instance


def set_learning_instance(instance: PaperAdaptiveLearning) -> None:
    """Set global learning instance (for testing/dependency injection)."""
    global _global_learning_instance
    _global_learning_instance = instance

