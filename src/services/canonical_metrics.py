"""
PRIORITY 1: Canonical Metrics Unification — Single Source of Truth for Performance Metrics

Provides unified, consistent functions for:
  - Profit Factor (PF) — gross_wins / gross_losses
  - Win Rate (WR) — wins / all closed trades, including flats
  - Expectancy — mean pnl per trade
  - Exit breakdown — scratch %, TP %, timeout % of trade volume
  - Overall health — composite score across metrics

All components (dashboard, audit, economic gate, alerts) use these same functions.
This eliminates inconsistencies (e.g., dashboard 0.65 vs economic 4.93).

Usage:
  from src.services.canonical_metrics import (
      canonical_profit_factor, canonical_win_rate,
      canonical_expectancy, canonical_exit_breakdown,
      canonical_overall_health
  )
"""

import logging
from typing import Optional, Dict
from dataclasses import dataclass
from src.core.trade_metrics_contract import (
    extract_trade_profit as _extract_trade_profit,
    classify_trade_outcome as _classify_outcome,
    compute_profit_factor, compute_win_rate,
)

log = logging.getLogger(__name__)

EPS = 1e-12








@dataclass
class MetricsSnapshot:
    """Immutable snapshot of canonical metrics at a point in time."""
    profit_factor: float
    win_rate: float
    total_trades: int
    won_trades: int
    lost_trades: int
    flat_trades: int
    total_net_pnl: float
    expectancy: float
    scratch_exit_ratio: float
    tp_exit_ratio: float
    timeout_exit_ratio: float
    avg_hold_seconds: float


def canonical_profit_factor(closed_trades: list[dict] = None) -> float:
    """Net-PnL profit factor; zero without data, finite cap without losses."""
    return compute_profit_factor([_extract_trade_profit(t) for t in (closed_trades or [])])


def canonical_profit_factor_with_meta(closed_trades: list[dict] = None) -> dict:
    """
    V10.13u+5: Canonical PF with full diagnostics metadata.

    Uses exact dashboard trade profit extraction and outcome classification.
    Returns exactly which source was used, how many trades, and the calculation details.
    Includes parser diagnostics if parsing fails on large trade sets.

    Args:
        closed_trades: List of trade dicts. If None, returns empty source indicator.

    Returns:
        dict with: pf, source, closed_trades (count), wins, losses, gross_win, gross_loss, net_pnl
    """
    if closed_trades is None or not closed_trades:
        return {
            "pf": 0.0,
            "source": "none_provided",
            "closed_trades": 0,
            "wins": 0,
            "losses": 0,
            "gross_win": 0.0,
            "gross_loss": 0.0,
            "net_pnl": 0.0,
        }

    # V10.13u+5: Use exact dashboard extraction and classification logic
    profits = [_extract_trade_profit(t) for t in closed_trades]
    outcomes = [_classify_outcome(t, p) for t, p in zip(closed_trades, profits)]

    wins = outcomes.count("WIN")
    losses = outcomes.count("LOSS")
    flats = outcomes.count("FLAT")

    gross_pnl = sum(p for p in profits if p > 0)
    loss_sum = abs(sum(p for p in profits if p < 0))
    net_pnl = sum(profits)

    pf = compute_profit_factor(profits)

    # V10.13u+5: Add parser diagnostics if parsing fails on large sets
    if len(closed_trades) >= 100 and wins == 0 and losses == 0:
        sample_keys = list(closed_trades[0].keys()) if closed_trades else []
        sample_pnl = [_extract_trade_profit(closed_trades[i]) for i in range(min(3, len(closed_trades)))]
        log.warning(
            "[ECON_CANONICAL_PARSE_FAIL] closed_trades=%s wins=0 losses=0 "
            "sample_keys=%s sample_profits=%s",
            len(closed_trades), sample_keys, sample_pnl
        )

    return {
        "pf": pf,
        "source": "canonical_closed_trades",
        "closed_trades": len(closed_trades),
        "wins": wins,
        "losses": losses,
        "gross_win": gross_pnl,
        "gross_loss": loss_sum,
        "net_pnl": net_pnl,
    }


def canonical_win_rate(closed_trades: list[dict] = None) -> float:
    """WIN / all closed trades, including FLAT; zero when no data exists."""
    if closed_trades is not None:
        return compute_win_rate([
            _classify_outcome(t, _extract_trade_profit(t)) for t in closed_trades
        ])
    try:
        from src.services.canonical_state import get_canonical_state
        state = get_canonical_state()
        won = state.get("trades_won", 0)
        total = won + state.get("trades_lost", 0) + state.get("trades_flat", 0)
        return won / total if total else 0.0
    except Exception:
        return 0.0


def canonical_expectancy(closed_trades: list[dict] = None) -> float:
    """
    Canonical expectancy: mean pnl per trade.

    Args:
        closed_trades: List of trade dicts with 'net_pnl'. If None, uses METRICS.

    Returns:
        float: Mean PnL per trade. 0.0 if no data.
    """
    if closed_trades is None:
        try:
            from src.services.learning_event import METRICS
            total_pnl = METRICS.get("net_pnl_total", 0.0)
            num_trades = METRICS.get("trades", 0)
        except Exception:
            return 0.0
    else:
        total_pnl = sum(_extract_trade_profit(t) for t in closed_trades)
        num_trades = len(closed_trades)

    if num_trades == 0:
        return 0.0
    return total_pnl / num_trades


def canonical_exit_breakdown() -> Dict[str, float]:
    """
    Canonical exit type breakdown as % of total trade volume.

    Returns dict with:
      - scratch_ratio: (SCRATCH_EXIT + MICRO_EXIT) / total
      - tp_ratio: (TP + PARTIAL_TP_*) / total
      - timeout_ratio: (TIMEOUT_*) / total
      - sl_ratio: SL hits / total
      - trail_ratio: TRAIL hits / total
      - other_ratio: remaining / total

    Returns:
        Dict[str, float]: Exit type ratios (sum to 1.0)
    """
    try:
        from src.services.exit_attribution import get_exit_stats
        stats = get_exit_stats()
    except Exception:
        return {
            "scratch_ratio": 0.0,
            "tp_ratio": 0.0,
            "timeout_ratio": 0.0,
            "sl_ratio": 0.0,
            "trail_ratio": 0.0,
            "other_ratio": 1.0,
        }

    if not stats:
        return {
            "scratch_ratio": 0.0,
            "tp_ratio": 0.0,
            "timeout_ratio": 0.0,
            "sl_ratio": 0.0,
            "trail_ratio": 0.0,
            "other_ratio": 1.0,
        }

    total = sum(s["count"] for s in stats.values())
    if total == 0:
        return {
            "scratch_ratio": 0.0,
            "tp_ratio": 0.0,
            "timeout_ratio": 0.0,
            "sl_ratio": 0.0,
            "trail_ratio": 0.0,
            "other_ratio": 1.0,
        }

    scratch_count = sum(
        s["count"] for et, s in stats.items()
        if "SCRATCH" in et or "MICRO" in et
    )
    tp_count = sum(
        s["count"] for et, s in stats.items()
        if "TP" in et or ("PARTIAL" in et and "TP" in et)
    )
    timeout_count = sum(
        s["count"] for et, s in stats.items()
        if "TIMEOUT" in et
    )
    sl_count = stats.get("SL", {}).get("count", 0)
    trail_count = stats.get("TRAIL", {}).get("count", 0)
    other_count = total - scratch_count - tp_count - timeout_count - sl_count - trail_count

    return {
        "scratch_ratio": scratch_count / total if total > 0 else 0.0,
        "tp_ratio": tp_count / total if total > 0 else 0.0,
        "timeout_ratio": timeout_count / total if total > 0 else 0.0,
        "sl_ratio": sl_count / total if total > 0 else 0.0,
        "trail_ratio": trail_count / total if total > 0 else 0.0,
        "other_ratio": other_count / total if total > 0 else 0.0,
    }


def canonical_overall_health() -> Dict:
    """
    Composite health score across all canonical metrics.

    Returns dict with:
      - pf: profit factor (target > 1.5)
      - wr: win rate (target > 0.55)
      - expectancy: mean pnl (target > 0)
      - scratch_ratio: should be < 0.30 (81% is bad)
      - health_score: 0.0-1.0 composite
      - status: "EXCELLENT" | "GOOD" | "CAUTION" | "CRITICAL"

    Returns:
        Dict with health components and overall status
    """
    pf = canonical_profit_factor()
    wr = canonical_win_rate()
    exp = canonical_expectancy()
    exits = canonical_exit_breakdown()

    scratch_ratio = exits.get("scratch_ratio", 0.0)

    health_components = {
        "pf": pf,
        "wr": wr,
        "expectancy": exp,
        "scratch_ratio": scratch_ratio,
    }

    pf_score = min(1.0, max(0.0, (pf - 1.0) / 2.0))
    wr_score = max(0.0, (wr - 0.50) / 0.15)
    scratch_score = max(0.0, 1.0 - (scratch_ratio / 0.50))

    health_score = (pf_score * 0.4 + wr_score * 0.35 + scratch_score * 0.25)

    if health_score >= 0.75:
        status = "EXCELLENT"
    elif health_score >= 0.55:
        status = "GOOD"
    elif health_score >= 0.35:
        status = "CAUTION"
    else:
        status = "CRITICAL"

    return {
        "components": health_components,
        "health_score": health_score,
        "status": status,
        "diagnostics": {
            "pf_target_met": pf >= 1.5,
            "wr_target_met": wr >= 0.55,
            "exp_positive": exp > 0,
            "scratch_acceptable": scratch_ratio < 0.30,
        }
    }


def get_metrics_snapshot() -> MetricsSnapshot:
    """
    Capture a point-in-time snapshot of all canonical metrics.

    Useful for:
      - Pre-live audit comparisons
      - Dashboard periodic updates
      - Performance tracking over time

    Returns:
        MetricsSnapshot: Immutable snapshot with all key metrics
    """
    try:
        from src.services.canonical_state import get_canonical_state
        state = get_canonical_state()
        total_trades = state.get("trades_total", 0)
        won_trades = state.get("trades_won", 0)
        lost_trades = state.get("trades_lost", 0)
    except Exception:
        total_trades = 0
        won_trades = 0
        lost_trades = 0

    flat_trades = 0
    try:
        from src.services.learning_event import METRICS
        flat_trades = METRICS.get("trades_flat", 0)
        total_net_pnl = METRICS.get("net_pnl_total", 0.0)
    except Exception:
        total_net_pnl = 0.0

    pf = canonical_profit_factor()
    wr = canonical_win_rate()
    exp = canonical_expectancy()

    exits = canonical_exit_breakdown()
    avg_hold = 0.0
    try:
        from src.services.exit_attribution import get_exit_stats
        stats = get_exit_stats()
        if stats:
            total_hold_seconds = sum(s.get("total_hold_seconds", 0) for s in stats.values())
            total_count = sum(s.get("count", 0) for s in stats.values())
            if total_count > 0:
                avg_hold = total_hold_seconds / total_count
    except Exception:
        pass

    return MetricsSnapshot(
        profit_factor=pf,
        win_rate=wr,
        total_trades=total_trades,
        won_trades=won_trades,
        lost_trades=lost_trades,
        flat_trades=flat_trades,
        total_net_pnl=total_net_pnl,
        expectancy=exp,
        scratch_exit_ratio=exits.get("scratch_ratio", 0.0),
        tp_exit_ratio=exits.get("tp_ratio", 0.0),
        timeout_exit_ratio=exits.get("timeout_ratio", 0.0),
        avg_hold_seconds=avg_hold,
    )


def canonical_rr(tp_distance: float, sl_distance: float) -> float:
    """
    PATCH 4: Canonical Risk-Reward ratio computation.

    Single source of truth for RR across RDE, execution, and dashboard.
    Used consistently in decision logs, execution validation, and UI display.

    Args:
        tp_distance: Distance to take-profit (absolute value)
        sl_distance: Distance to stop-loss (absolute value)

    Returns:
        float: Risk-reward ratio (TP / SL), or 0.0 if SL invalid
    """
    tp = abs(float(tp_distance) if isinstance(tp_distance, (int, float)) else 0.0)
    sl = abs(float(sl_distance) if isinstance(sl_distance, (int, float)) else 0.0)

    if sl <= 1e-12:
        return 0.0
    if tp <= 1e-12:
        return 0.0

    return tp / sl


def classify_health_status(pf: float, net_pnl: float, expectancy: float) -> dict:
    """
    V10.13y: Classify bot health based on PF-first principle.

    Uses Profit Factor as primary metric (not WR) for health determination.

    Args:
        pf: Profit Factor (gross_wins / gross_losses)
        net_pnl: Net profit/loss in account currency
        expectancy: Mean expected value per trade

    Returns:
        dict with {status, confidence, action}:
        - POSITIVE_EDGE: PF >= 1.05, net_pnl > 0, expectancy > 0
        - BREAK_EVEN_EDGE: 1.0 <= PF < 1.05, expectancy >= 0
        - NEGATIVE_EDGE: 0.5 < PF < 1.0 (losing but measurable)
        - CRITICAL_LOSS: PF <= 0.5 (severe losses)
    """
    eps = 1e-12

    if pf >= 1.05 and net_pnl > eps and expectancy > eps:
        return {
            "status": "POSITIVE_EDGE",
            "confidence": 0.9,
            "action": "monitor",
            "pf": pf,
            "net_pnl": net_pnl,
            "expectancy": expectancy,
        }
    elif pf >= 1.0 and expectancy >= -eps:
        return {
            "status": "BREAK_EVEN_EDGE",
            "confidence": 0.7,
            "action": "monitor",
            "pf": pf,
            "net_pnl": net_pnl,
            "expectancy": expectancy,
        }
    elif pf > 0.5:
        return {
            "status": "NEGATIVE_EDGE",
            "confidence": 0.8,
            "action": "investigate",
            "pf": pf,
            "net_pnl": net_pnl,
            "expectancy": expectancy,
        }
    else:
        return {
            "status": "CRITICAL_LOSS",
            "confidence": 1.0,
            "action": "review",
            "pf": pf,
            "net_pnl": net_pnl,
            "expectancy": expectancy,
        }
