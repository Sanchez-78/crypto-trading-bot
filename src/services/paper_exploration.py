"""Historical exploration bucket statistics and cost/normalization helpers.

Reject-entry APIs were retired on 2026-09-21. This module cannot open positions.

Buckets: A (strict TAKE), B (recovery-ready), C (weak EV), D (neg EV control),
         E (no pattern control), F (blocked control - disabled by default)

P1.1j: Unit-normalized cost-edge audit and skip metrics.
"""
import os
import logging
import time
from typing import Optional, Tuple

log = logging.getLogger(__name__)

# ── Exploration Budget Tracking ────────────────────────────────────────────
_exploration_hourly_caps = {
    "D_NEG_EV_CONTROL": {"max": 1, "count": 0, "window_start": 0},
    "E_NO_PATTERN": {"max": 1, "count": 0, "window_start": 0},
}

_ONE_HOUR_S = 3600

# P1.1i: C_WEAK_EV bucket tuning (all in DECIMAL fractions for internal consistency)
_COST_ESTIMATE_FEE_DEC = 0.0015      # round-trip fee: 0.15% = 0.0015 decimal
_COST_ESTIMATE_SLIPPAGE_DEC = 0.0003 # slippage: 0.03% = 0.0003 decimal
_COST_TOTAL_DEC = _COST_ESTIMATE_FEE_DEC + _COST_ESTIMATE_SLIPPAGE_DEC  # 0.0018 decimal
_MIN_EDGE_BUFFER_DEC = 0.0005         # 5 bps buffer: 0.05% = 0.0005 decimal
_MIN_REQUIRED_MOVE_DEC = _COST_TOTAL_DEC + _MIN_EDGE_BUFFER_DEC  # 0.0023 decimal

# For logging (convert to percent for readability)
_COST_TOTAL_PCT = _COST_TOTAL_DEC * 100    # 0.18%
_MIN_EDGE_BUFFER_PCT = _MIN_EDGE_BUFFER_DEC * 100  # 0.05%
_MIN_REQUIRED_MOVE_PCT = _MIN_REQUIRED_MOVE_DEC * 100  # 0.23%

# Throttle tracking for bad C_WEAK_EV buckets
_THROTTLED_BUCKETS = set()  # set of "C_WEAK_EV" or "C1_WEAK_EV_MOMENTUM", etc.

# P1.1j: Skip reason counters (in-memory, 10-minute window)
_skip_counters = {
    "cost_edge_too_low": 0,
    "direction_quality_low": 0,
    "c1_momentum_not_aligned": 0,
    "c2_reversal_not_aligned": 0,
    "rsi_overbought_long": 0,
    "rsi_oversold_short": 0,
    "missing_price": 0,
    "invalid_side": 0,
    "throttle_active": 0,
    "no_side": 0,
    "negative_ev": 0,
    "entries": 0,
}
_last_skip_summary_ts = 0
_skip_summary_interval_s = 600  # 10 minutes

# P1.1AO: Throttle for repeated no_bucket_matched skips (10s per (original_decision, reject_reason, symbol) key)
_EXPLORE_SKIP_LAST_LOG: dict = {}
_EXPLORE_SKIP_THROTTLE_S = 10.0


def _normalize_pct_or_decimal(value: float) -> Tuple[float, float]:
    """Normalize percent or decimal to both forms.

    Args:
        value: Either a decimal (0.0015) or percent (0.15)

    Returns:
        (decimal_value, percent_value) tuple

    Rules:
    - If value > 0.05 and <= 100, treat as percent and divide by 100
    - If value <= 0.05, treat as decimal
    - Never raises
    """
    try:
        v = float(value) if value else 0.0
        if v > 0.05 and v <= 100:
            # Treat as percent, convert to decimal
            return (v / 100.0, v)
        else:
            # Treat as decimal
            return (v, v * 100.0)
    except Exception:
        return (0.0, 0.0)


def _estimate_expected_move(signal: dict) -> Tuple[float, float, str]:
    """Estimate expected move from signal metrics.

    Returns:
        (move_decimal, move_pct, source) — e.g., (0.0024, 0.24, "atr_abs_price_normalized")
    """
    # Try ATR if available
    atr = signal.get("atr")
    if atr:
        atr_f = float(atr)
        # P1.1AP-K: Normalize absolute-price ATR using price if available
        price = signal.get("price") or signal.get("entry_price") or 0.0
        price_f = float(price) if price else 0.0

        if price_f > 0 and atr_f > 0 and atr_f < price_f * 0.1:
            # ATR is likely absolute price move (< 10% of price)
            move_dec = atr_f / price_f
            move_pct = move_dec * 100.0
            return (move_dec, move_pct, "atr_abs_price_normalized")
        else:
            # Fall back to heuristic normalization
            dec, pct = _normalize_pct_or_decimal(atr_f)
            return (dec, pct, "atr_heuristic")

    # Fallback: volatility
    volatility = signal.get("volatility", 0.0)
    if volatility > 0:
        dec, pct = _normalize_pct_or_decimal(volatility)
        return (dec, pct, "volatility")

    # Last resort: score as proxy (score * 1.5 ~= expected move %)
    # Score is 0-1, so score * 1.5 is 0-150%, which should be treated as percent
    score = float(signal.get("score", 0.0))
    if score > 0:
        move_pct = score * 1.5
        # Score-based move is already in percent, convert to decimal
        move_dec = move_pct / 100.0
        return (move_dec, move_pct, "score")

    return (0.0, 0.0, "none")


def _check_cost_edge(expected_move_dec: float) -> bool:
    """Check if expected move can beat total cost.

    Args:
        expected_move_dec: Expected price movement in decimal (0.0006 = 0.06%)

    Returns:
        True if edge exists, False otherwise
    """
    return expected_move_dec >= _MIN_REQUIRED_MOVE_DEC


def _increment_skip_counter(reason: str) -> None:
    """Increment a skip reason counter."""
    if reason in _skip_counters:
        _skip_counters[reason] += 1


def _maybe_log_skip_summary() -> None:
    """Emit skip summary every 10 minutes."""
    global _last_skip_summary_ts
    now = time.time()

    if now - _last_skip_summary_ts < _skip_summary_interval_s:
        return

    entries = _skip_counters.get("entries", 0)
    if entries == 0 and sum(v for k, v in _skip_counters.items() if k != "entries") == 0:
        return  # No activity, don't log

    log.info(
        "[PAPER_EXPLORE_SKIP_SUMMARY] window_s=%d cost_edge_too_low=%d "
        "direction_quality_low=%d throttle_active=%d entries=%d negative_ev=%d "
        "no_side=%d",
        _skip_summary_interval_s,
        _skip_counters.get("cost_edge_too_low", 0),
        _skip_counters.get("direction_quality_low", 0),
        _skip_counters.get("throttle_active", 0),
        entries,
        _skip_counters.get("negative_ev", 0),
        _skip_counters.get("no_side", 0),
    )

    _last_skip_summary_ts = now


def _score_direction_quality(signal: dict, ctx: Optional[dict] = None) -> float:
    """Score direction quality based on momentum/reversal signals.

    Returns:
        Score 0.0-1.0; used for C1/C2 sub-bucket selection
    """
    ctx = ctx or {}
    regime = signal.get("regime", "RANGING")
    action = signal.get("action", "BUY")
    ev = float(signal.get("ev", 0.0))

    score = 0.0

    # Momentum alignment
    ema_diff = signal.get("ema_diff", 0.0)
    macd = signal.get("macd", 0.0)
    mom5 = signal.get("mom5", 0.0)
    mom10 = signal.get("mom10", 0.0)

    if action == "BUY":
        # For BUY: positive ema_diff, positive macd, positive momentum is good
        if ema_diff > 0:
            score += 0.2
        if macd > 0:
            score += 0.15
        if mom5 > 0:
            score += 0.1
        if mom10 > 0:
            score += 0.1
        # Penalize if overbought
        rsi = signal.get("rsi", 50)
        if rsi > 70:
            score -= 0.15
    else:  # SELL
        # For SELL: negative ema_diff, negative macd, negative momentum is good
        if ema_diff < 0:
            score += 0.2
        if macd < 0:
            score += 0.15
        if mom5 < 0:
            score += 0.1
        if mom10 < 0:
            score += 0.1
        # Penalize if oversold
        rsi = signal.get("rsi", 50)
        if rsi < 30:
            score -= 0.15

    # Clamp to [0, 1]
    return max(0.0, min(1.0, score))


def _classify_c_weak_ev_sub_bucket(
    signal: dict,
    ctx: Optional[dict] = None,
    direction_quality: float = 0.0,
) -> str:
    """Classify C_WEAK_EV into sub-buckets based on direction quality.

    Args:
        signal: Signal dict
        ctx: Context dict
        direction_quality: Pre-calculated direction quality score (0-1)

    Returns:
        "C1_WEAK_EV_MOMENTUM", "C2_WEAK_EV_REVERSAL", or "C0_WEAK_EV_REJECTED"
    """
    ctx = ctx or {}
    action = signal.get("action", "BUY")
    rsi = signal.get("rsi", 50)
    mom_score = direction_quality

    # C1: momentum aligned (score >= 0.4, not extreme RSI)
    if mom_score >= 0.4:
        # Reject if overbought LONG or oversold SHORT
        if action == "BUY" and rsi > 75:
            return "C0_WEAK_EV_REJECTED"
        if action == "SELL" and rsi < 25:
            return "C0_WEAK_EV_REJECTED"
        return "C1_WEAK_EV_MOMENTUM"

    # C2: reversal signal (RSI extreme)
    if (action == "BUY" and rsi < 30) or (action == "SELL" and rsi > 70):
        return "C2_WEAK_EV_REVERSAL"

    # Default: rejected if no clear direction
    return "C0_WEAK_EV_REJECTED"


def _check_hourly_cap(bucket: str) -> bool:
    """Check if bucket has reached its hourly cap. Reset cap every hour."""
    now = time.time()
    cap_info = _exploration_hourly_caps.get(bucket)

    if not cap_info:
        return True  # No cap for this bucket

    # Reset if window expired
    if now - cap_info["window_start"] >= _ONE_HOUR_S:
        cap_info["count"] = 0
        cap_info["window_start"] = now

    # Check if at cap
    if cap_info["count"] >= cap_info["max"]:
        return False  # At cap

    # Increment and allow
    cap_info["count"] += 1
    return True


def _apply_bucket_throttle(bucket: str, sub_bucket: str = "") -> bool:
    """Check if bucket is throttled due to bad performance.

    Args:
        bucket: Bucket name (e.g., "C_WEAK_EV")
        sub_bucket: Sub-bucket name if applicable

    Returns:
        True if bucket is throttled, False otherwise
    """
    throttle_key = sub_bucket if sub_bucket else bucket
    return throttle_key in _THROTTLED_BUCKETS


def _mark_bucket_throttled(bucket: str, sub_bucket: str = "", reason: str = ""):
    """Mark a bucket as throttled (e.g., due to bad PF).

    Args:
        bucket: Bucket name
        sub_bucket: Sub-bucket name if applicable
        reason: Reason for throttle (e.g., "bad_pf_timeout")
    """
    throttle_key = sub_bucket if sub_bucket else bucket
    _THROTTLED_BUCKETS.add(throttle_key)
    log.warning(
        "[PAPER_BUCKET_THROTTLE] bucket=%s sub_bucket=%s reason=%s",
        bucket,
        sub_bucket or "N/A",
        reason,
    )




def get_exploration_stats() -> dict:
    """Return current exploration hourly cap stats."""
    return {
        "D_NEG_EV_CONTROL": dict(_exploration_hourly_caps["D_NEG_EV_CONTROL"]),
        "E_NO_PATTERN": dict(_exploration_hourly_caps["E_NO_PATTERN"]),
    }


def reset_exploration_caps() -> None:
    """Reset hourly caps (for testing and day boundaries)."""
    now = time.time()
    for bucket in _exploration_hourly_caps.keys():
        _exploration_hourly_caps[bucket]["count"] = 0
        _exploration_hourly_caps[bucket]["window_start"] = now
