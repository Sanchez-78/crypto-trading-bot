import os, threading, time, logging

# ────────────────────────────────────────────────────────────────────────────
# V10.12i: Safe idle computation helper
# ────────────────────────────────────────────────────────────────────────────
def log_bootstrap_status():
    """
    V10.13b: Log comprehensive hydration status after all bootstrap steps complete.
    Helps diagnose if learning state is properly loaded from Firebase/Redis.
    """
    print("\n[V10.13b] ── Bootstrap Hydration Status ────────────────────────────")

    # Learning Monitor status
    try:
        from src.services.learning_monitor import _hydration_source as lm_source, lm_count
        lm_status = f"source={lm_source} pairs={len(lm_count)}"
        print(f"  Learning Monitor: {lm_status}")
    except Exception as e:
        print(f"  Learning Monitor: error → {e}")

    # Metrics status
    try:
        from src.services.learning_event import _hydration_source as metrics_source, METRICS
        metrics_status = f"source={metrics_source} trades={METRICS.get('trades', 0)}"
        print(f"  Metrics:          {metrics_status}")
    except Exception as e:
        print(f"  Metrics:          error → {e}")

    # RDE state status
    try:
        from src.services.realtime_decision_engine import _last_restore_source, _last_restore_ts
        rde_status = f"source={_last_restore_source} ts={_last_restore_ts}"
        print(f"  RDE State:        {rde_status}")
    except Exception as e:
        print(f"  RDE State:        (not tracked)")

    print("─" * 70 + "\n")


def safe_idle_seconds(last_trade_ts, now=None):
    """
    Compute idle seconds safely, preventing unix-time-sized values.

    V10.12i: Validates timestamps and clamps unrealistic values to 0.0
    to prevent false STALL/self-heal triggers from invalid timestamps.

    Args:
        last_trade_ts: float or int timestamp of last trade, or None
        now: current time (defaults to time.time())

    Returns:
        float: idle seconds (0.0 if invalid, otherwise max(0, now - last_trade_ts))
    """
    if now is None:
        now = time.time()

    # Invalid timestamp → 0 idle
    if not last_trade_ts:
        return 0.0

    try:
        ts = float(last_trade_ts)
    except (ValueError, TypeError):
        return 0.0

    # Zero or negative timestamp → 0 idle
    if ts <= 0:
        return 0.0

    # Future timestamp → 0 idle
    if ts > now:
        return 0.0

    idle = max(0.0, now - ts)

    # BUG FIX: Only clamp unix-timestamp-sized corrupted values (>10 years)
    # Do NOT clamp legitimate long idles (24+ hour market close, weekend)
    if idle > 315360000:  # ~10 years in seconds
        return 0.0

    return idle


from src.services.market_stream import start
from src.services.firebase_client import init_firebase, daily_budget_report, load_history, save_metrics_full, HISTORY_LIMIT
from src.services.learning_event import get_metrics, bootstrap_from_history
from src.services.paper_trade_executor import get_open_positions
from src.services.signal_generator import warmup
from src.services.dashboard_live import dashboard_loop
from src.services.metrics_engine import MetricsEngine
from src.services.canonical_state import initialize_canonical_state, print_canonical_state
from src.services.paper_learning_logger_simple import log_simple_paper_learning_status
from bot2.auditor import run_audit

# ────────────────────────────────────────────────────────────────────────────
# PATCH: Self-Healing System (Autonomous Failure Detection & Recovery)
# ────────────────────────────────────────────────────────────────────────────
try:
    from src.core.anomaly import AnomalyDetector
    from src.core.self_heal import (
        handle_anomaly,
        apply_safe_mode,
        apply_position_floor,
        apply_position_cap,
        failsafe_halt,
    )
    from src.core.state_history import StateHistory
except ImportError as e:
    import logging
    logging.warning(f"Self-healing imports failed: {e} - continuing without self-healing")
    AnomalyDetector = None
    StateHistory = None

# 2026-08-17 cleanup (_workspace/29_deep_learning_process_audit.md,
# _workspace/31_...): removed the V4 genetic-algorithm (GeneticPool/
# StrategySelector/StrategyExecutor) and V5.1 RL-agent (RLAgent,
# rl_agent_instance) imports/instantiation that used to run here --
# confirmed dead code (constructed once at startup, never consulted or
# trained afterward). src/core/genetic_pool.py, strategy_selector.py,
# strategy_executor.py, and src/services/rl_agent.py are untouched (not
# deleted) in case a future session wires them in for real; only the
# unused import/instantiation in this live entry point was removed.

import src.services.signal_generator
import src.services.signal_engine
import src.services.trade_executor
import src.services.audit_worker

# V10.13s.1: Canonical state oracle for unified trade count / maturity
try:
    from src.services.canonical_state import (
        invalidate_cache,
        print_canonical_state,
    )
except ImportError:
    def invalidate_cache(): pass
    def print_canonical_state(): pass

# ────────────────────────────────────────────────────────────────────────────
# PATCH: Event Bus Integration (Zero Bug V2 Migration Phase 1)
# ────────────────────────────────────────────────────────────────────────────
try:
    from src.core.event_bus_v2 import get_event_bus
except ImportError:
    import logging
    logging.warning("Event bus import failed - using no-op implementation")
    def get_event_bus():
        class NoOpBus:
            def subscribe(self, *args, **kwargs): pass
            def emit(self, *args, **kwargs): pass
        return NoOpBus()

def _init_event_handlers():
    """Set up event handlers for LOG_OUTPUT events (replaces print)."""
    bus = get_event_bus()
    
    # Handler for LOG_OUTPUT events → print to console
    def log_handler(payload):
        if payload and isinstance(payload, dict):
            msg = payload.get("message", str(payload))
            timestamp = payload.get("timestamp", "")
            if timestamp:
                print(f"[{timestamp}] {msg}")
            else:
                print(msg)
        elif payload:
            print(payload)
    
    bus.subscribe("LOG_OUTPUT", log_handler, priority=100)

_last_audit      = 0
_last_metrics    = 0
_last_dashboard_snapshot = 0  # Publish dashboard_snapshot
_last_signal_summary = 0      # Publish signal_summary
_last_pre_audit  = 0
_last_health_check = 0  # Timestamp of last Firebase health check (refresh every 60s)

# ════════════════════════════════════════════════════════════════════════════════
# V10.13a: Per-symbol block reason tracking for observability
# ════════════════════════════════════════════════════════════════════════════════
_symbol_block_reasons = {}  # sym → (reason_code, reason_str, timestamp)
_cycle_stats = {
    "symbols_evaluated": 0,
    "candidates_generated": 0,
    "candidates_passed": 0,
    "candidates_executed": 0,
    "block_reasons": {},  # reason → count
}

# ════════════════════════════════════════════════════════════════════════════
# INTERVAL CONSTANTS — Control audit and metrics frequency
# ════════════════════════════════════════════════════════════════════════════
AUDIT_INTERVAL      = 120      # Run audit every 2 minutes
METRICS_INTERVAL    = 300      # Save metrics every 5 minutes (reduced from 30s to prevent quota exhaustion)
# EMERGENCY (2026-04-25): Disable pre_live_audit by default to prevent quota exhaustion
# ~1,440 reads/day from audit loop at 60s interval; increased to 3600s + gated by env flag
ENABLE_LIVE_AUDIT   = os.getenv("ENABLE_LIVE_AUDIT", "false").lower() == "true"
PRE_AUDIT_INTERVAL  = 3600     # Run pre_live_audit every hour (was 60s)
DASHBOARD_SNAPSHOT_INTERVAL = 30  # Publish dashboard_snapshot/latest every 30s (mobile dashboard)
SIGNAL_SUMMARY_INTERVAL = 60      # Publish signal_summary/latest every 60s (signal log)


def v5_periodic_interval_s(raw=None) -> int:
    """2026-12-22 (Codex + Gemini, _workspace/2026-12-22_v5_cadence): cadence of the three
    periodic V5 documents (v5_dashboard, v5_readiness, v5_quota), which no Android screen reads.
    PAPER_V5_PERIODIC_INTERVAL_S snaps to the 30 s branch grid: <45 -> 30, >=45 -> 60;
    missing/invalid keeps the old 30 s."""
    raw = os.getenv("PAPER_V5_PERIODIC_INTERVAL_S", "30") if raw is None else raw
    try:
        value = int(str(raw).strip())
    except ValueError:
        logging.warning("[V5_BRIDGE_INTERVAL_INVALID] Using 30 s")
        return DASHBOARD_SNAPSHOT_INTERVAL
    return 60 if value >= 45 else DASHBOARD_SNAPSHOT_INTERVAL


def v5_periodic_due(passes_since_publish, interval_s: int) -> bool:
    """Counts passes of the 30 s branch instead of comparing clocks, so snapshot-duration
    jitter cannot stretch 60 s to 90 s (Codex r1, Gemini r2). None = not yet published;
    the counter is reset only when publish_metrics() returns True (every document written
    or queued), so a failure or a False return retries on the next pass."""
    if passes_since_publish is None:
        return True
    return passes_since_publish + 1 >= interval_s // DASHBOARD_SNAPSHOT_INTERVAL

# ────────────────────────────────────────────────────────────────────────────
# PATCH 3.1: Renderer Lock — Atomic rendering with deduplication
# ────────────────────────────────────────────────────────────────────────────
_render_lock = threading.Lock()
_last_snapshot_hash = [None]  # Use list for mutability

def atomic_render(snapshot_data, component_name=""):
    """PATCH 3.1 + ZERO BUG V2: Thread-safe render with deduplication.
    
    Prevents duplicate dashboard output by comparing hash of current snapshot
    to last rendered snapshot. Only renders if content changed.
    
    Uses event_bus.emit() instead of direct print() calls (Zero Bug Migration).
    
    Args:
        snapshot_data: dict or str to render (metrics, dashboard, learning monitor)
        component_name: Optional label for the component being rendered
    """
    with _render_lock:
        # BUG FIX: Exclude 'cycle_time' from hash to prevent false diffs
        # cycle_time always changes but doesn't affect content meaningfully
        hashable = {k: v for k, v in (snapshot_data.items() if isinstance(snapshot_data, dict) else {})} if isinstance(snapshot_data, dict) else snapshot_data
        if isinstance(hashable, dict):
            hashable = {k: v for k, v in hashable.items() if k != "cycle_time"}
        current_hash = hash(str(hashable))

        # Skip if identical to last render
        if current_hash == _last_snapshot_hash[0]:
            return

        _last_snapshot_hash[0] = current_hash
        
        # Render via event_bus (PATCH: Zero Bug V2 Migration)
        if snapshot_data:
            bus = get_event_bus()
            
            if component_name:
                msg = f"\n  ── {component_name} ────────────────────────────────────────"
                bus.emit("LOG_OUTPUT", {"message": msg}, time.time())
            
            if isinstance(snapshot_data, dict):
                import json
                msg = json.dumps(snapshot_data, indent=2, default=str)
            else:
                msg = str(snapshot_data)
            
            bus.emit("LOG_OUTPUT", {"message": msg}, time.time())

# ────────────────────────────────────────────────────────────────────────────
# PATCH 5 & 6: Watchdog + Last Trade Tracking
# ────────────────────────────────────────────────────────────────────────────
last_trade_ts = [time.time()]  # V10.12i: Initialize to current time, not 0.0


def watchdog(now, agent=None):
    """PATCH 5 & ZERO BUG V2: Watchdog — boost exploration if no trades in 600 seconds.

    Monitors trade frequency and increases exploration rate if system is idle.
    This maintains signal flow during market downturns or poor conditions.

    V10.12i: Use safe idle computation to prevent unix-time-sized STALL values.

    Uses event_bus.emit() instead of direct print() calls (Zero Bug Migration).

    STEP 2: SAFE_MODE suppression — watchdog escalations blocked during Firebase degraded mode.
    """
    bus = get_event_bus()

    # STEP 2: Watchdog/self-heal suppression — skip escalations during SAFE_MODE
    from src.services.runtime_flags import is_db_degraded_safe_mode, get_db_degraded_reason, log_suppressed_forced_explore
    if is_db_degraded_safe_mode():
        reason = get_db_degraded_reason() or "unknown"
        log_suppressed_forced_explore()
        # Note: Watchdog may observe stall, but must not escalate entries during SAFE_MODE
        return

    # V10.12i: Use safe idle computation instead of raw timestamp arithmetic
    idle_sec = safe_idle_seconds(last_trade_ts[0], now)

    if idle_sec > 600:
        msg = "[WATCHDOG] No trades for 600s → boosting exploration"
        bus.emit("LOG_OUTPUT", {"message": msg}, now)

        if agent and hasattr(agent, 'exploration_rate'):
            agent.exploration_rate = min(1.0, agent.exploration_rate + 0.2)
        else:
            # Direct exploration rate boost in decision engine
            try:
                import src.services.realtime_decision_engine as rde
                if hasattr(rde, '_exploration_boost'):
                    rde._exploration_boost = min(1.0, rde._exploration_boost + 0.2)
            except Exception:
                pass

    # ────────────────────────────────────────────────────────────────────────
    # PATCH 3.4 + ZERO BUG V2: Watchdog micro-trades — Allow small trades when idle
    # ────────────────────────────────────────────────────────────────────────
    if idle_sec > 900:  # 15 minutes idle
        msg = "[WATCHDOG] Critical idle (15min) → enabling micro-trades"
        bus.emit("LOG_OUTPUT", {"message": msg}, now)

        try:
            import src.services.trade_executor as te
            # Flag to allow smaller, exploratory positions
            if not hasattr(te, '_allow_micro_trade'):
                te._allow_micro_trade = False
            te._allow_micro_trade = True
        except Exception:
            pass


# 2026-08-17 cleanup (_workspace/29_deep_learning_process_audit.md,
# _workspace/31_...): removed the V4 genetic-algorithm and V5.1 RL-agent
# module-level state (_genetic_pool, _strategy_selector, _current_strategy,
# _strategy_trade_count, _evolution_interval, _rl_agent, _state_builder,
# _reward_engine, _prev_state, _prev_action, _episode_reward,
# _rl_training_interval) -- confirmed dead, see the audit doc.


# ── FX rate cache (USD/CZK) ───────────────────────────────────────────────────
_fx_usd_czk:      float = 0.0
_fx_last_fetch:   float = 0.0
_FX_REFRESH_SECS: int   = 3600   # refresh once per hour

def _refresh_fx_rate() -> None:
    """Fetch USD/CZK from Frankfurter API; silently keeps old value on error."""
    global _fx_usd_czk, _fx_last_fetch
    try:
        import urllib.request, json as _json
        with urllib.request.urlopen(
            "https://api.frankfurter.app/latest?from=USD&to=CZK", timeout=5
        ) as r:
            rate = _json.loads(r.read()).get("rates", {}).get("CZK", 0.0)
            if rate > 0:
                _fx_usd_czk    = float(rate)
                _fx_last_fetch = time.time()
    except Exception:
        pass  # keep stale value — better than 0


# 2026-08-17 cleanup (_workspace/29_deep_learning_process_audit.md,
# _workspace/31_...): removed update_strategy_fitness() (V4 genetic
# algorithm), train_rl_agent()/rl_force_exploration()/
# rl_force_exploitation() (V5.1 RL agent) -- all confirmed dead code, never
# called anywhere in the live path (each appeared exactly once in this
# file: its own `def` line). See the audit doc for the full evidence
# trail.



_start_time = time.time()
from src.services.portfolio_discovery import get_active_symbols
W           = 60


# ── ANSI palette ──────────────────────────────────────────────────────────────

class C:
    GRN = "\033[92m"
    RED = "\033[91m"
    YLW = "\033[93m"
    CYN = "\033[96m"
    BLU = "\033[94m"
    MGT = "\033[95m"
    WHT = "\033[97m"
    GRY = "\033[90m"
    BLD = "\033[1m"
    DIM = "\033[2m"
    RST = "\033[0m"


def g(text, color):
    return f"{color}{text}{C.RST}"


# ── Bars ──────────────────────────────────────────────────────────────────────
#
#  Thin-line style (inspired by modern UI):
#    filled  ━  U+2501  thick horizontal
#    empty   ─  U+2500  thin horizontal
#    bubble  ●  shown at the fill point with % label
#
BAR_W = 22   # all bars same width


def cbar(val, total=1.0, w=BAR_W, lo=0.45, hi=0.60):
    """
    Thin progress bar with floating % bubble at the tip.

        ━━━━━━━━━━━━●─────────  45%
    """
    r   = min(max(val / total if total else 0, 0.0), 1.0)
    f   = max(int(w * r) - 1, 0)
    col = C.GRN if r >= hi else (C.YLW if r >= lo else C.RED)
    pct = f"{r*100:.0f}%"
    filled = col + "\u2501" * f
    tip    = col + "\u25cf"          # ●
    empty  = C.GRY + "\u2500" * (w - f - 1)
    label  = " " + g(pct, col + C.BLD)
    return filled + tip + empty + label + C.RST


def blue_bar(val, total, w=BAR_W):
    """
    Blue stepped bar for calibration — caps at 100%.

        ━━━━━━━━━━━━●─────────  46%
    """
    r   = min(max(val / total if total else 0, 0.0), 1.0)
    f   = max(int(w * r) - 1, 0)
    col = C.CYN if r >= 1.0 else C.BLU
    pct = "100%" if r >= 1.0 else f"{r*100:.0f}%"
    filled = col + "\u2501" * f
    tip    = col + "\u25cf"
    empty  = C.GRY + "\u2500" * (w - f - 1)
    label  = " " + g(pct, col + C.BLD)
    return filled + tip + empty + label + C.RST


def pnl_bar(profit, scale=0.001, w=BAR_W):
    """
    Directional P&L bar — green ▶ right / red ◀ left.

        ▶━━━━━━━━━━━━●─────────  +0.00012
    """
    r    = min(abs(profit) / scale, 1.0)
    f    = max(int(w * r) - 1, 0)
    col  = C.GRN if profit >= 0 else C.RED
    sign = "\u25b6" if profit >= 0 else "\u25c4"
    filled = col + sign + "\u2501" * f
    tip    = col + "\u25cf"
    empty  = C.GRY + "\u2500" * (w - f - 1)
    return filled + tip + empty + C.RST


def steps_bar(current, total, labels=None, w=None):
    """
    Step progress:  Step 1 ━━━● Step 2 ───  Step 3 ───
    current: 1-based index of active step
    """
    out = []
    for i in range(1, total + 1):
        label = (labels[i - 1] if labels and i <= len(labels)
                 else f"Krok {i}")
        if i < current:
            out.append(g(f"{label}", C.GRN) + g(" \u2501\u2501\u2501 ", C.GRN))
        elif i == current:
            out.append(g(f"\u25cf {label}", C.BLU + C.BLD) + g(" \u2500\u2500\u2500 ", C.GRY))
        else:
            out.append(g(f"{label}", C.GRY) + (g(" \u2500\u2500\u2500 ", C.GRY) if i < total else ""))
    return "".join(out)


# ── Helpers ───────────────────────────────────────────────────────────────────

def sep(char="\u2500"):
    return g(char * (W - 4), C.GRY)


def section(icon, title):
    return f"\n  {icon}  {g(title, C.BLD + C.WHT)}\n  {sep()}"


def price_arrow(curr, prev):
    if curr > prev * 1.0001: return g("\u25b2", C.GRN)
    if curr < prev * 0.9999: return g("\u25bc", C.RED)
    return g("\u2500", C.GRY)


def uptime():
    s = int(time.time() - _start_time)
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}h {m}m {s}s"


def since_fmt(secs):
    if secs is None or secs <= 0: return "-"
    if secs < 60:   return f"{int(secs)}s"
    if secs < 3600: return f"{int(secs/60)}m {int(secs%60)}s"
    return f"{int(secs/3600)}h {int((secs%3600)/60)}m"


def regime_label(regimes):
    total = sum(regimes.values())
    if not total: return g("cekam na data", C.GRY)
    dominant = max(regimes, key=regimes.get)
    pct = regimes[dominant] / total * 100
    info = {
        "BULL_TREND":  (C.GRN, "BULL TREND  silny vzestup"),
        "BEAR_TREND":  (C.RED, "BEAR TREND  silny pokles"),
        "RANGING":     (C.YLW, "RANGING     bocni pohyb"),
        "QUIET_RANGE": (C.GRY, "QUIET       bez pohybu"),
        "HIGH_VOL":    (C.MGT, "VOLATILNI   velke vykyvy"),
        "TREND":       (C.GRN, "TREND"),
        "CHOP":        (C.YLW, "CHOP  bocni"),
    }
    col, label = info.get(dominant, (C.WHT, dominant))
    return g(f"{label}  ({pct:.0f}%)", col)


# ── Status ────────────────────────────────────────────────────────────────────

def print_status():
    import logging as _log
    _dashboard_log = logging.getLogger("dashboard") if "logging" in dir() else _log.getLogger("dashboard")

    m   = get_metrics()
    lp  = m.get("last_prices", {})
    ls  = m.get("last_signals", {})
    ops = get_open_positions()

    # ── V10.13x.1: Canonical trade stats — single source of truth ────────────
    engine        = MetricsEngine()
    recent_trades = load_history(limit=HISTORY_LIMIT)  # cache-aligned; limit=500 caused quota storm
    canonical     = engine.compute_canonical_trade_stats(recent_trades)
    recent_stats  = engine.compute_recent_window_stats(recent_trades)

    t             = canonical["trades_total"]
    wins          = canonical["wins"]
    losses        = canonical["losses"]
    flats         = canonical["flats"]
    wr            = canonical["winrate"]
    profit        = canonical["net_pnl"]
    profit_factor = canonical["profit_factor"]
    expectancy    = canonical["expectancy"]
    best          = canonical["best_trade"]
    worst         = canonical["worst_trade"]
    _decisive     = wins + losses

    # Operational fields still from learning_event (not closed-trade derived)
    drawdown   = m["drawdown"]
    win_streak = m["win_streak"]
    los_streak = m["loss_streak"]
    conf       = m["confidence_avg"]
    gen        = m["signals_generated"]
    exe        = m["signals_executed"]
    blk        = m["blocked"]
    flt        = m["signals_filtered"]
    since      = m.get("since_last")
    pf         = profit_factor if t > 0 else 1.0
    exp        = expectancy    if t > 0 else 0.0

    # ── V10.13x.1 Source + Reconciliation logs ─────────────────────────────
    _rs_src = "canonical_recent_window" if recent_stats["known"] else "unavailable"
    _log.getLogger("dashboard").info(
        "[V10.13x.1 SRC] header=canonical_closed_trades symbols=canonical_closed_trades "
        "regimes=canonical_closed_trades exits=canonical_closed_trades "
        "recent=%s calibration=%s", _rs_src, _rs_src)

    _sym_cnt  = sum(s["count"]   for s in canonical["per_symbol"].values())
    _reg_cnt  = sum(r["count"]   for r in canonical["per_regime"].values())
    _exit_cnt = sum(s["count"]   for s in canonical["per_exit_type"].values())
    _sym_pnl  = sum(s["net_pnl"] for s in canonical["per_symbol"].values())
    _counts_ok = (t == 0) or (wins + losses + flats == t)
    _sym_ok    = (t == 0) or (_sym_cnt  == t)
    _reg_ok    = (t == 0) or (_reg_cnt  == t)
    _exit_ok   = (t == 0) or (_exit_cnt == t)
    _pnl_ok    = (t == 0) or (abs(_sym_pnl - profit) < 1e-9)
    _recent_ok = recent_stats["known"] or (t == 0)
    _recon_ok  = all([_counts_ok, _sym_ok, _reg_ok, _exit_ok, _pnl_ok, _recent_ok])
    _log.getLogger("dashboard").info(
        "[V10.13x.1 RECON] counts_ok=%s symbol_ok=%s regime_ok=%s exit_ok=%s "
        "recent_ok=%s status=%s",
        _counts_ok, _sym_ok, _reg_ok, _exit_ok, _recent_ok,
        "OK" if _recon_ok else "MISMATCH")
    if not _recon_ok:
        _log.getLogger("dashboard").warning(
            "[V10.13x.1 RECON] total=%d sym_sum=%d reg_sum=%d exit_sum=%d "
            "pnl_total=%.8f pnl_symbol=%.8f",
            t, _sym_cnt, _reg_cnt, _exit_cnt, profit, _sym_pnl)

    # ── Header ────────────────────────────────────────────────────────────────
    # PATCH 1: Dashboard header SAFE_MODE override
    from src.services.runtime_flags import is_db_degraded_safe_mode, get_db_degraded_reason

    if is_db_degraded_safe_mode():
        reason = get_db_degraded_reason() or "unknown"
        status_tag = g(f" SAFE_MODE_FIREBASE_DEGRADED ", C.RED + C.BLD)
    else:
        status_tag = (g(" AKTIVNI ", C.BLD + C.GRN) if m["ready"]
                      else g(" TRENINK ", C.YLW))
    print(f"\n{g('=' * W, C.CYN)}")
    print(g(f"  CRYPTOMASTER  |  {uptime()}  |{status_tag}", C.BLD + C.CYN))
    print(g("=" * W, C.CYN))

    # ── Live prices ───────────────────────────────────────────────────────────
    print(section("", "ZIVE CENY  (Binance · kazde 1 s)"))
    for sym in get_active_symbols():
        short = sym.replace("USDT", "")
        if sym not in lp:
            print(f"    {g(short, C.WHT):<4}  {g('cekam...', C.GRY)}")
            continue
        curr, prev = lp[sym]
        arr  = price_arrow(curr, prev)
        pct  = (curr - prev) / prev * 100 if prev else 0
        pcol = C.GRN if pct > 0 else (C.RED if pct < 0 else C.GRY)
        open_tag = g("  [OPEN]", C.YLW + C.BLD) if sym in ops else ""
        print(f"    {g(short, C.WHT + C.BLD):<4}  "
              f"{g(f'${curr:>14,.4f}', C.WHT)}   "
              f"{arr}  {g(f'{pct:+.3f}%', pcol)}"
              f"{open_tag}")

    # ── Trade count by symbol ─────────────────────────────────────────────────
    per_sym_c = canonical.get("per_symbol", {})
    if t > 0:
        print(section("", "POCET OBCHODU"))
        print(f"    {g('Mena', C.GRY):<5}  {g('Pocet', C.GRY):>6}")
        print(f"    {g('-' * 25, C.GRY)}")
        for sym in sorted(per_sym_c.keys()):
            short = sym.replace("USDT", "")
            cs = per_sym_c[sym]
            cnt = cs.get("count", 0)
            if cnt > 0:
                print(f"    {g(short, C.WHT + C.BLD):<5}  {g(str(cnt), C.WHT):>6}")
        print(f"    {g('-' * 25, C.GRY)}")
        print(f"    {g('CELKEM', C.WHT + C.BLD):<5}  {g(str(t), C.WHT + C.BLD):>6}")

    # ── Open positions ────────────────────────────────────────────────────────
    if ops:
        print(section("", "OTEVRENE POZICE"))
        for sym, pos in ops.items():
            short   = sym.replace("USDT", "")
            curr    = lp.get(sym, (pos["entry"], pos["entry"]))[0]
            entry   = pos["entry"]
            action  = pos["action"]
            tp_pct  = pos["tp_move"] * 100
            sl_pct  = pos["sl_move"] * 100
            size    = pos["size"]
            move    = (curr - entry) / entry
            if action == "SELL":
                move *= -1
            pnl  = move * size
            pcol = C.GRN if pnl >= 0 else C.RED
            act  = g(action, C.GRN if action == "BUY" else C.RED)
            # Format TP/SL or Trailing Stop label
            if pos.get("is_trailing"):
                trail_sl_pct = (pos["trail_price"] * 1.5 * pos["signal"].get("atr", entry * 0.003)) / entry * 100 if entry else 0
                sl_str = g(f'🚀 TRAILING', C.CYN + C.BLD)
            else:
                sl_str = g(f'TP:{tp_pct:.2f}%  SL:{sl_pct:.2f}%', C.GRY)

            print(f"    {g(short, C.WHT + C.BLD):<4}  {act}  "
                  f"{g(f'${entry:,.4f}', C.GRY)}"
                  f"{g('->', C.GRY)}"
                  f"{g(f'${curr:,.4f}', C.WHT)}  "
                  f"{g(f'{pnl:+.6f}', pcol)}  "
                  f"{sl_str}")

    # ── Trading performance ───────────────────────────────────────────────────
    print(section("", "VYSLEDKY OBCHODOVANI"))
    if t == 0:
        print(f"    {g('Zadne uzavrene obchody – robot se zahriva...', C.GRY)}")
    else:
        w_pct   = wr * 100
        wr_col  = C.GRN if wr >= 0.55 else (C.YLW if wr >= 0.45 else C.RED)
        pr_col  = C.GRN if profit >= 0 else C.RED
        dd_col  = C.GRN if drawdown < 0.001 else (C.YLW if drawdown < 0.005 else C.RED)
        pf_col  = C.GRN if pf >= 1.5 else (C.YLW if pf >= 1.0 else C.RED)
        exp_col = C.GRN if exp > 0 else C.RED

        print(f"    {g('Obchody', C.GRY)}    {g(str(t), C.WHT + C.BLD)}  "
              f"({g(f'OK {wins}', C.GRN)}  {g(f'X {losses}', C.RED)}  "
              f"{g(f'~ {flats}', C.GRY)})")

        if not canonical["reconciliation"]["verified"]:
            alerts_str = "; ".join(canonical["reconciliation"]["alerts"])
            print(f"    {g(f'RECON MISMATCH: {alerts_str}', C.RED + C.BLD)}")

        if _decisive < 10:
            _wr_note = g(f"(malo dat: {_decisive}/10 rozhodujicich)", C.GRY)
            print(f"    {g('WR_canonical', C.GRY)}     {g('N/A', C.GRY + C.BLD)}  {_wr_note}")
        else:
            print(f"    {g('WR_canonical', C.GRY)}     "
                  f"{g(f'{w_pct:.1f}%', wr_col + C.BLD)}  "
                  f"{cbar(wr, 1.0, lo=0.45, hi=0.55)}  "
                  f"{g('cil 55%', C.GRY)}  "
                  f"{g('(vsechny uzavrene, bez remiz)', C.GRY)}")

        print(f"    {g('Zisk (uzavrene)', C.GRY)}  "
              f"{g(f'{profit:+.8f}', pr_col + C.BLD)}  "
              f"{pnl_bar(profit)}")

        print(f"    {g('Drawdown', C.GRY)}    "
              f"{g(f'{drawdown:.8f}', dd_col)}  "
              f"{g('(pokles od vrcholu)', C.GRY)}")

        if win_streak >= 2:
            print(f"    {g('Serie', C.GRY)}       "
                  f"{g(f'FIRE {win_streak}x vyhra v rade!', C.GRN + C.BLD)}")
        elif los_streak >= 2:
            print(f"    {g('Serie', C.GRY)}       "
                  f"{g(f'STOP {los_streak}x prohra v rade', C.RED)}")

        print(f"    {g('-' * 40, C.GRY)}")
        print(f"    {g('Profit Factor', C.GRY)}  "
              f"{g(f'{pf:.2f}x', pf_col + C.BLD)}  "
              f"{g('(zisk / ztrata, cil > 1.5)', C.GRY)}")
        print(f"    {g('Expectancy', C.GRY)}     "
              f"{g(f'{exp:+.8f}', exp_col)}  "
              f"{g('(prumerny vynos / obchod)', C.GRY)}")
        if best:
            print(f"    {g('Nejlepsi', C.GRY)}      "
                  f"{g(f'+{best:.8f}', C.GRN)}   "
                  f"{g('Nejhorsi', C.GRY)}  "
                  f"{g(f'{worst:.8f}', C.RED)}")
        if since is not None:
            print(f"    {g('Posledni obchod', C.GRY)}  "
                  f"{g(since_fmt(since), C.WHT)} {g('zpet', C.GRY)}")

    # ── Exit Attribution (Economic, canonical source) ─────────────────────────
    per_exit = canonical.get("per_exit_type", {})
    if per_exit and t > 0:
        print(section("", "VYSLEDKY PODLE TYPU UZAVRENI"))
        _exit_total_pnl = sum(s["net_pnl"] for s in per_exit.values())
        _abs_pnl        = abs(_exit_total_pnl) or 1.0
        _exit_rows = sorted(per_exit.items(), key=lambda x: x[1]["net_pnl"], reverse=True)
        for et, s in _exit_rows:
            ec    = s["count"];  ew = s["wins"];  el = s["losses"]
            epnl  = s["net_pnl"];  eavg = s["avg_pnl"]
            epct  = s["pct_of_total"]
            eppnl = abs(epnl) / _abs_pnl * 100
            ewr   = ew / (ew + el) if (ew + el) > 0 else None
            ewr_s = (g(f"WR {ewr*100:.0f}%", C.GRN if (ewr or 0) >= 0.55 else
                       (C.YLW if (ewr or 0) >= 0.45 else C.RED)) if ewr is not None
                     else g("WR N/A", C.GRY))
            pcol  = C.GRN if epnl >= 0 else C.RED
            print(f"    {g(et[:20], C.WHT + C.BLD):<22}  "
                  f"{g(str(ec), C.WHT):>3}  {ewr_s}  "
                  f"net {g(f'{epnl:+.8f}', pcol)}  "
                  f"avg {g(f'{eavg:+.8f}', pcol)}  "
                  f"{epct:.0f}% obch  {eppnl:.0f}% pnl")

    # ── Per-symbol breakdown (canonical) ──────────────────────────────────────
    per_sym_c = canonical.get("per_symbol", {})
    if per_sym_c and t > 0:
        print(section("", "VYSLEDKY PO MENACH"))
        print(f"    {g('Mena', C.GRY):<5}  "
              f"{g('Obch', C.GRY):>4}  "
              f"{g('WR', C.GRY):>5}  "
              f"{g('Bar', C.GRY):<20}  "
              f"{g('Zisk', C.GRY):>12}")
        print(f"    {g('-' * 50, C.GRY)}")
        for sym in get_active_symbols():
            short = sym.replace("USDT", "")
            cs = per_sym_c.get(sym)
            if not cs:
                print(f"    {g(short, C.GRY):<5}  {g('-', C.GRY)}")
                continue
            str_    = cs["count"]
            swins   = cs["wins"]
            slosses = cs["losses"]
            sproft  = cs["net_pnl"]
            s_dec   = swins + slosses
            swr     = swins / s_dec if s_dec > 0 else None
            if swr is None:
                swr_s = g("N/A", C.GRY + C.BLD);  icon = g("-", C.GRY)
            else:
                wcol  = C.GRN if swr >= 0.55 else (C.YLW if swr >= 0.45 else C.RED)
                swr_s = g(f"{swr*100:.0f}%", wcol + C.BLD)
                icon  = g("OK", C.GRN) if swr >= 0.55 else (g("?", C.YLW) if swr >= 0.45 else g("X", C.RED))
            pcol = C.GRN if sproft >= 0 else C.RED
            print(f"    {g(short, C.WHT + C.BLD):<5}  "
                  f"{g(str(str_), C.WHT):>4}  "
                  f"{swr_s:>5}  "
                  f"{cbar(swr or 0.0, 1.0, lo=0.45, hi=0.55)}  "
                  f"{g(f'{sproft:+.8f}', pcol):>12}  {icon}")

    # ── Learning ──────────────────────────────────────────────────────────────
    from src.services.learning_event import get_ev_stats, get_close_stats
    ev_st  = get_ev_stats()
    cl_st  = get_close_stats()

    print(section("", "UCENI – STAV A USPESNOST"))

    # Calibration progress (canonical decisive count)
    if _decisive >= 50:
        cal_label = g("KALIBROVAN  ✓", C.GRN + C.BLD)
        cal_note  = g(f"({_decisive} rozhodujicich obchodu)", C.GRY)
    else:
        cal_label = g(f"{_decisive} / 50 rozhodujicich", C.BLU + C.BLD)
        cal_note  = g(f"({50 - _decisive} zbyva)", C.GRY)
    print(f"    {g('Kalibrace', C.GRY)}      "
          f"{cal_label}  "
          f"{blue_bar(_decisive, 50)}  "
          f"{cal_note}")

    # Learning trend + recent-window (canonical only; N/A when unavailable)
    if recent_stats["known"]:
        _rc_w  = recent_stats["window"]
        _rwr_w = recent_stats["wr"]
        _delta = _rwr_w - wr if wr > 0 else 0.0
        if _rc_w >= 10:
            if _delta > 0.05:    _trend_s = "ZLEPŠUJE SE"
            elif _delta < -0.05: _trend_s = "ZHORŠUJE SE"
            else:                _trend_s = "STABILNÍ"
            _tcol = C.GRN if "ZLEP" in _trend_s else (C.RED if "ZHOR" in _trend_s else C.YLW)
        else:
            _trend_s = "SBÍRÁ DATA...";  _tcol = C.GRY
        _dcol = C.GRN if _delta >= 0 else C.RED
        print(f"    {g('Trend uceni', C.GRY)}    {g(_trend_s, _tcol + C.BLD)}")
        print(f"    {g(f'Poslednich {_rc_w}', C.GRY)}    "
              f"{g(f'{_rwr_w*100:.1f}%', C.WHT)}  vs  prumer {g(f'{wr*100:.1f}%', C.WHT)}  "
              f"{g(f'({_delta:+.1%})', _dcol)}")
    else:
        print(f"    {g('Trend uceni', C.GRY)}    "
              f"{g('N/A', C.GRY + C.BLD)}  "
              f"{g('(zadne rozhodujici obchody)', C.GRY)}")
        print(f"    {g('Poslednich', C.GRY)}       "
              f"{g('N/A  (nedostatek recent dat)', C.GRY)}")

    # EV performance (session ring-buffer)
    if ev_st["count"] > 0:
        ev_avg     = ev_st["avg"];  ev_min = ev_st["min"]
        ev_max     = ev_st["max"];  ev_cnt = ev_st["count"]
        ev_avg_col = C.GRN if ev_avg >= 0.1 else (C.YLW if ev_avg >= 0.05 else C.RED)
        print(f"    {g('EV vykon', C.GRY)}       "
              f"prumer {g(f'{ev_avg:.3f}', ev_avg_col + C.BLD)}  "
              f"min {g(f'{ev_min:.3f}', C.GRY)}  "
              f"max {g(f'{ev_max:.3f}', C.GRY)}  "
              f"{g(f'({ev_cnt} obch)', C.GRY)}")
    else:
        print(f"    {g('EV vykon', C.GRY)}       {g('N/A', C.GRY)}")

    # Close-reason summary (session ring-buffer)
    total_cl = sum(v["n"] for v in cl_st.values())
    if total_cl > 0:
        def _pct(*keys):
            return sum(cl_st.get(k, {}).get("pct", 0.0) for k in keys)
        tp_pct = _pct("TP", "MICRO_TP", "PARTIAL_TP_25", "PARTIAL_TP_50",
                      "PARTIAL_TP_75", "HARVEST_PROFIT", "TIMEOUT_PROFIT")
        sl_pct = _pct("SL")
        tr_pct = _pct("trail", "TRAIL_SL", "TRAIL_PROFIT")
        sc_pct = _pct("SCRATCH_EXIT", "STAGNATION_EXIT", "BREAKEVEN_STOP",
                      "early_exit", "wall_exit")
        to_pct = _pct("timeout", "TIMEOUT_FLAT", "TIMEOUT_LOSS")
        print(f"    {g('Uzavreni', C.GRY)}       "
              f"TP {g(f'{tp_pct:.0f}%', C.GRN if tp_pct >= 40 else C.YLW)}  "
              f"SL {g(f'{sl_pct:.0f}%', C.RED if sl_pct >= 40 else C.YLW)}  "
              f"trail {g(f'{tr_pct:.0f}%', C.GRN if tr_pct >= 10 else C.GRY)}  "
              f"scratch {g(f'{sc_pct:.0f}%', C.RED if sc_pct >= 40 else C.YLW)}  "
              f"timeout {g(f'{to_pct:.0f}%', C.RED if to_pct >= 30 else C.YLW)}")
    else:
        print(f"    {g('Uzavreni', C.GRY)}       {g('N/A', C.GRY)}")

    # Win-prob calibration quality (gated on known recent-window + sufficient decisive count)
    if recent_stats["known"] and _decisive >= 5:
        cal_drift = abs(conf - wr)
        cal_col   = C.GRN if cal_drift < 0.08 else (C.YLW if cal_drift < 0.15 else C.RED)
        cal_note2 = "dobre" if cal_drift < 0.08 else ("ok" if cal_drift < 0.15 else "odkalibrovan")
        print(f"    {g('Kalibrace p', C.GRY)}    "
              f"p={g(f'{conf*100:.1f}%', C.WHT)}  WR={g(f'{wr*100:.1f}%', C.WHT)}  "
              f"odchylka {g(f'{cal_drift*100:.1f}pp', cal_col + C.BLD)}  "
              f"{g(cal_note2, cal_col)}")
    elif not recent_stats["known"]:
        print(f"    {g('Kalibrace p', C.GRY)}    "
              f"{g('N/A  (chybi recent rozhodujici obchody)', C.GRY)}")

    # Regime-specific WR table (canonical source)
    per_reg_c = canonical.get("per_regime", {})
    if per_reg_c and t > 0:
        print(f"    {g('WR dle rezimu', C.GRY)}")
        regime_order = ["BULL_TREND", "BEAR_TREND", "RANGING", "QUIET_RANGE", "HIGH_VOL"]
        _rlabels = {"BULL_TREND": "BULL ", "BEAR_TREND": "BEAR ",
                    "RANGING": "RANGE", "QUIET_RANGE": "QUIET", "HIGH_VOL": "HVOL "}
        for reg in regime_order:
            if reg not in per_reg_c:
                continue
            rc_r  = per_reg_c[reg]
            rnt   = rc_r["count"]
            r_dec = rc_r["wins"] + rc_r["losses"]
            rwr2  = rc_r["wins"] / r_dec if r_dec > 0 else None
            label = _rlabels.get(reg, reg[:5])
            if rwr2 is None:
                print(f"      {g(label, C.WHT + C.BLD)}  {g('N/A', C.GRY)}  "
                      f"{g(f'({rnt} obch)', C.GRY)}")
            else:
                rcol = C.GRN if rwr2 >= 0.55 else (C.YLW if rwr2 >= 0.45 else C.RED)
                print(f"      {g(label, C.WHT + C.BLD)}  "
                      f"{cbar(rwr2, 1.0, lo=0.45, hi=0.55)}  "
                      f"{g(f'{rwr2*100:.0f}%', rcol + C.BLD)}  "
                      f"{g(f'({rnt} obch)', C.GRY)}")

    # ── Auditor status ────────────────────────────────────────────────────────
    from bot2.auditor import is_in_cooldown, get_position_size_mult
    from src.services.learning_event import trades_in_window, trades_per_hour
    in_cd    = is_in_cooldown()
    sz_mult  = get_position_size_mult()
    t15      = trades_in_window(900)
    t1h      = trades_per_hour()

    # V10.13b: Use actual RDE thresholds instead of auditor placeholders
    try:
        from src.services.realtime_decision_engine import _last_ev_threshold, _last_score_threshold
        ev_thr = _last_ev_threshold
        score_thr = _last_score_threshold
    except Exception:
        ev_thr = 0.0
        score_thr = 0.0

    ev_col   = C.GRN if ev_thr <= 0.05 else C.YLW
    score_col = C.GRN if score_thr <= 0.5 else C.YLW
    sz_col   = C.GRN if sz_mult >= 1.0 else (C.YLW if sz_mult >= 0.5 else C.RED)
    cd_tag   = g("  COOLDOWN", C.RED + C.BLD) if in_cd else g("  aktivni", C.GRN)
    print(section("", "AUDITOR  (ochrana strategie)"))
    print(f"    {g('EV prah', C.GRY)}              "
          f"{g(f'{ev_thr:.3f}', ev_col + C.BLD)}  "
          f"{g(f'score prah {score_thr:.3f}', score_col)}  "
          f"{g(f't15={t15}  t60={t1h}', C.GRY)}"
          f"{cd_tag}")
    print(f"    {g('Velikost pozice', C.GRY)}      "
          f"{g(f'{sz_mult:.2f}x', sz_col + C.BLD)}  "
          f"{g('EV-only · loss streak → scale · DD halt 40%', C.GRY)}")

    # ── Strategy / Signals ────────────────────────────────────────────────────
    print(section("", "STRATEGIE  (ADX + EMA + MACD + BB + RSI)"))

    # V10.13d: Get current-cycle stats
    try:
        from src.services.signal_generator import get_cycle_stats as get_sg_stats
        sg_stats = get_sg_stats()
        cycle_candidates = sg_stats.get("candidates_generated", 0)
    except (ImportError, Exception):
        cycle_candidates = 0

    passed = max(0, gen - flt - blk)
    eff = passed / gen * 100 if gen else 0
    eff_col = C.GRN if eff > 2 else C.YLW

    print(f"    {g('Rezim trhu', C.GRY)}   {regime_label(m['regimes'])}")
    # V10.13d: Show current-cycle candidates separately from historical
    print(f"    {g('Signaly (THIS CYCLE)', C.GRY)}  "
          f"{g(str(cycle_candidates), C.WHT)} kandidati  "
          f"(cele: {g(str(gen), C.GRY)} zachyceno  "
          f"{g(str(exe), C.GRN)} provedeno)")
    print(f"    {g('Filtrace', C.GRY)}      "
          f"{g(f'{eff:.1f}%', eff_col)}  "
          f"{g('projde filtrem', C.GRY)}  "
          f"{g('TP: 1.2xATR  /  SL: 0.8xATR  (RR 1.5:1)  EV-only', C.GRY)}")

    # ── Last signals ──────────────────────────────────────────────────────────
    if ls:
        print(section("", "POSLEDNI ROZHODNUTI"))
        for sym in get_active_symbols():
            short = sym.replace("USDT", "")
            if sym not in ls:
                # V10.13a: Show actual block reason instead of generic "zadny signal"
                block_info = _symbol_block_reasons.get(sym, (None, None, None))
                if block_info[1]:
                    reason_str = block_info[1]
                else:
                    reason_str = "zadny signal"
                print(f"    {g(short, C.WHT + C.BLD):<4}  {g(reason_str, C.GRY)}")
                continue
            sig    = ls[sym]
            action = sig["action"]
            sprice = sig["price"]
            sconf  = sig["confidence"] * 100
            sev    = sig.get("ev", 0)
            sreg   = sig.get("regime", "")
            res    = sig.get("result")
            is_buy = action == "BUY"
            # STEP 1: Mark last decisions as ADVISORY/CACHED when SAFE_MODE is active
            from src.services.runtime_flags import is_db_degraded_safe_mode
            if is_db_degraded_safe_mode():
                act = g("ADVISORY KUPUJ", C.GRY) if is_buy else g("ADVISORY PRODEJ", C.GRY)
            else:
                act = g("KUPUJ ", C.GRN + C.BLD) if is_buy else g("PRODEJ", C.RED + C.BLD)
            rtag   = (g("  VYHRA",  C.GRN + C.BLD) if res == "WIN"
                      else g("  PROHRA", C.RED + C.BLD) if res == "LOSS" else "")
            ev_tag = g(f"  ev:{sev:.3f}", C.CYN) if sev else ""
            reg_short = {"BULL_TREND": "BULL", "BEAR_TREND": "BEAR",
                         "RANGING": "RANGE", "QUIET_RANGE": "QUIET"}.get(sreg, sreg[:5])
            print(f"    {g(short, C.WHT + C.BLD):<4}  {act}  "
                  f"{g(f'${sprice:,.4f}', C.WHT)}  "
                  f"{g(f'p:{sconf:.0f}%', C.GRY)}"
                  f"{ev_tag}  {g(reg_short, C.GRY)}"
                  f"{rtag}")

    # ── Footer ────────────────────────────────────────────────────────────────
    # STEP 1: Dashboard SAFE_MODE override — check before normal state display
    from src.services.runtime_flags import is_db_degraded_safe_mode, get_db_degraded_reason

    if is_db_degraded_safe_mode():
        # SAFE_MODE is active — override dashboard to show degradation state
        reason = get_db_degraded_reason() or "unknown"
        print(f"\n  {sep()}")
        print(f"  {g('STAV: SAFE_MODE_FIREBASE_DEGRADED', C.RED + C.BLD)}")
        print(f"  {g('ENTRIES: BLOCKED', C.RED + C.BLD)}")
        print(f"  {g(f'REASON: {reason}', C.YLW)}")
        print(f"  {g('NOTE: existing positions managed normally', C.GRY)}")
        print(f"  {sep()}")
        print(g("=" * W, C.CYN) + "\n")
    else:
        # 3-step progress: Sbírám data → Trénink → Aktivní
        if m["ready"]:
            step = 3
        elif t >= 50:
            step = 2
        else:
            step = 1
        print(f"\n  {sep()}")
        print(f"  {steps_bar(step, 3, ['Sbiram data', 'Trenink', 'Aktivni'])}")
        print(f"  {sep()}")
        if m["ready"]:
            print(f"  {g('STAV:', C.BLD)}  "
                  f"{g('AKTIVNI – robot je kalibrovany a obchoduje!', C.GRN + C.BLD)}")
        else:
            needs = []
            if t < 50:      needs.append(g(f"obchody {t}/50", C.YLW))
            if wr <= 0.55:  needs.append(g(f"winrate {wr*100:.0f}%->55%", C.YLW))
            if profit <= 0: needs.append(g("zisk > 0", C.YLW))
            joined = ",  ".join(needs)
            print(f"  {g('STAV:', C.BLD)}  {g('TRENINK', C.YLW + C.BLD)}  "
                  f"{g('(', C.GRY)}{joined}{g(')', C.GRY)}")
        print(g("=" * W, C.CYN) + "\n")


# ── Pre-live audit (periodic health check, replay from Firestore) ─────────────

def _run_pre_live_audit() -> None:
    """
    Run pre_live_audit in replay mode every PRE_AUDIT_INTERVAL seconds.

    Replays the last 20 closed trades through the full sizing chain, checks
    invariants, and publishes a summary to Firebase (audit/latest).
    Non-blocking: any exception is caught and logged; bot loop continues.
    """
    try:
        from src.services.pre_live_audit import run_audit as _pa_run
        print("\n[bot2] ── pre_live_audit ─────────────────────────────────────")
        results, ci_pass = _pa_run(
            n_trades = 20,
            verbose  = False,   # quiet — summary only in bot2 log
            seed     = 42,
            replay   = True,    # use real closed trades from Firestore
        )
        # ── Publish audit summary to Firebase for observability ───────────────
        try:
            from src.services.firebase_client import get_db
            _db = get_db()
            if _db is not None:
                _passed  = [r for r in results if r.passed]
                _sizes   = [r.s_final     for r in _passed]
                _rbs     = [r.risk_budget for r in _passed]
                _blocked = len(results) - len(_passed)
                _mono_v  = sum(len(r.monotone_violations) for r in results)
                _summary = {
                    "ci_pass":             ci_pass,
                    "timestamp":           time.time(),
                    "mode":                "replay",
                    "total_trades":        len(results),
                    "blocked_trades":      _blocked,
                    "blocked_ratio":       round(_blocked / max(len(results), 1), 4),
                    "monotone_violations": _mono_v,
                    "avg_size":            round(sum(_sizes) / max(len(_sizes), 1), 6),
                    "avg_risk_budget":     round(sum(_rbs)   / max(len(_rbs),   1), 4),
                }
                _db.document("audit/latest").set(_summary)
        except Exception as _fb_exc:
            print(f"[bot2] audit Firebase publish skipped: {_fb_exc}")

        status = "PASS" if ci_pass else "FAIL"
        print(f"[bot2] pre_live_audit complete  ci={status}")
        print("[bot2] ─────────────────────────────────────────────────────────")
    except Exception as exc:
        print(f"[bot2] pre_live_audit skipped: {exc.__class__.__name__}: {exc}")


# ── Entry point ───────────────────────────────────────────────────────────────

# Self-healing system globals
_anomaly_detector = None
_state_history = None

# ════════════════════════════════════════════════════════════════════════════════
# V10.13a: Cycle tracking and block reason reporting
# ════════════════════════════════════════════════════════════════════════════════

def track_symbol_block_reason(sym: str, reason_code: str, reason_str: str) -> None:
    """Track the last block reason for a symbol.

    V10.13a: Used to display per-symbol decision status in live output.
    """
    global _symbol_block_reasons
    _symbol_block_reasons[sym] = (reason_code, reason_str, time.time())


def track_cycle_stats(candidates: int, passed: int, executed: int, block_reasons_dict: dict) -> None:
    """Update cycle statistics for end-of-cycle reporting.

    V10.13a: Accumulates per-cycle metrics for diagnosis.
    """
    global _cycle_stats
    _cycle_stats["candidates_generated"] = candidates
    _cycle_stats["candidates_passed"] = passed
    _cycle_stats["candidates_executed"] = executed
    _cycle_stats["block_reasons"] = block_reasons_dict.copy() if block_reasons_dict else {}


def print_cycle_summary(now: float) -> None:
    """Print authoritative cycle-level summary.

    V10.13q: Enhanced with entry kill attribution telemetry.
    Shows:
    - Market data freshness (ticks, symbols updated)
    - Pre-filter candidate tracking (prefilter drops with reasons)
    - Candidate generation and pass rates
    - Hard vs soft blocks (SKIP_SCORE_HARD/SOFT, FAST_FAIL_HARD/SOFT, OFI_TOXIC_HARD/SOFT)
    - V10.13q: Final kill attribution (which layer actually rejected each candidate)
    - Active EV and score thresholds
    - Unblock mode and idle state
    """
    global _cycle_stats, _symbol_block_reasons

    try:
        from src.services.realtime_decision_engine import get_ev_threshold, get_score_threshold, get_kill_audit_summary
        from src.services.adaptive_recovery import is_unblock_mode
        from src.services.learning_event import METRICS
        from src.services.signal_generator import get_cycle_stats as get_sg_stats

        ev_thr = get_ev_threshold()
        score_thr = get_score_threshold()
        unblock = is_unblock_mode()
        idle_sec = safe_idle_seconds(METRICS.get("last_trade_time"), now)  # BUG FIX: last_trade_time (not last_trade_ts)

        # V10.13d: Get upstream signal generation stats
        sg_stats = get_sg_stats()
        ticks_received = sg_stats.get("ticks", 0)
        symbols_updated = sg_stats.get("symbols_updated", 0)
        prefilter_drops = sg_stats.get("prefilter_drops", {})

        # V10.13c: Count block reasons, separating hard and soft
        block_counts = _cycle_stats.get("block_reasons", {})
        top_block = max(block_counts.items(), key=lambda x: x[1])[0] if block_counts else "NONE"

        # V10.13c: Extract hard vs soft block counts for all blockers
        score_hard = block_counts.get("SKIP_SCORE_HARD", 0)
        score_soft = block_counts.get("SKIP_SCORE_SOFT", 0)
        fast_fail_hard = block_counts.get("FAST_FAIL_HARD", 0)
        fast_fail_soft = block_counts.get("FAST_FAIL_SOFT", 0)
        ofi_hard = block_counts.get("OFI_TOXIC_HARD", 0)
        ofi_soft = block_counts.get("OFI_TOXIC_SOFT", 0)

        # Format breakdown string
        hard_soft_str = ""
        if any([score_hard, score_soft, fast_fail_hard, fast_fail_soft, ofi_hard, ofi_soft]):
            hard_soft_str = (
                f"  | score_hard={score_hard} score_soft={score_soft} "
                f"ff_hard={fast_fail_hard} ff_soft={fast_fail_soft} "
                f"ofi_hard={ofi_hard} ofi_soft={ofi_soft}"
            )

        # V10.13d: Format upstream diagnostics
        upstream_str = f"  | ticks={ticks_received} syms={symbols_updated}"
        if prefilter_drops:
            drop_summary = ", ".join(f"{sym}:{reason}" for sym, reason in sorted(prefilter_drops.items())[:5])
            upstream_str += f" drops=[{drop_summary}]"

        # V10.13q: Add kill attribution summary
        kill_audit = get_kill_audit_summary()
        kill_str = ""
        if kill_audit["cycle_kills"]:
            top_kills = sorted(kill_audit["cycle_kills"].items(), key=lambda x: -x[1])[:3]
            kill_str = "  | kills=[" + ", ".join(f"{r}={c}" for r, c in top_kills) + "]"

        if kill_audit["cycle_rescues"]:
            rescue_str = "  | rescues=[" + ", ".join(f"{r}={c}" for r, c in kill_audit["cycle_rescues"].items()) + "]"
        else:
            rescue_str = ""

        # V10.13r: Add bootstrap telemetry if cold-start mode is active
        bootstrap_str = ""
        try:
            from src.services.realtime_decision_engine import is_cold_start, get_bootstrap_summary
            if is_cold_start():
                bs_summary = get_bootstrap_summary()
                if bs_summary.get("relaxed_ofi") or bs_summary.get("softened_fast_fail") or bs_summary.get("freq_relief") or bs_summary.get("threshold_relief"):
                    uptime_min = (_curr_time - bs_summary.get("start_ts", _curr_time)) / 60.0
                    global_n = 0
                    try:
                        from src.services.learning_event import METRICS as _M_bs
                        global_n = _M_bs.get("trades", 0)
                    except Exception:
                        pass
                    bootstrap_str = (
                        f"  | [V10.13r_BOOTSTRAP] active=True global_n={global_n} uptime_min={uptime_min:.1f} "
                        f"relaxed_ofi={bs_summary.get('relaxed_ofi', 0)} "
                        f"softened_ff={bs_summary.get('softened_fast_fail', 0)} "
                        f"freq_relief={bs_summary.get('freq_relief', 0)} "
                        f"threshold_relief={bs_summary.get('threshold_relief', 0)}"
                    )
        except Exception:
            pass

        # V10.13s: Add reset integrity telemetry if mismatch was detected/corrected
        reset_integrity_str = ""
        try:
            from src.services.realtime_decision_engine import _reset_integrity_state
            if _reset_integrity_state.get("validation_run") and _reset_integrity_state.get("mismatch_detected"):
                reset_integrity_str = (
                    f"  | [V10.13s_RESET_INTEGRITY] mismatch_detected=True "
                    f"effective_n={_reset_integrity_state.get('effective_completed_trades', 0)} "
                    f"stale_cleared={'True' if _reset_integrity_state.get('stale_metrics_cleared') else 'False'}"
                )
        except Exception:
            pass

        print(
            f"[V10.13q CYCLE] "
            f"gen={_cycle_stats['candidates_generated']} "
            f"pass={_cycle_stats['candidates_passed']} "
            f"exe={_cycle_stats['candidates_executed']} "
            f"top={top_block} "
            f"ev_thr={ev_thr:.4f} score_thr={score_thr:.4f} "
            f"unblock={'Y' if unblock else 'N'} idle={idle_sec:.0f}s{upstream_str}{hard_soft_str}{kill_str}{rescue_str}{bootstrap_str}{reset_integrity_str}"
        )
    except Exception as e:
        import logging as _log
        _log.getLogger(__name__).debug(f"Cycle summary error: {e}")


def main():
    # V10.13s: Explicit startup tracing with canonical version
    import sys
    import logging
    from src.core.version import get_version_string
    from src.services.learning_instrumentation import format_lm_counters
    from src.services.version_info import get_runtime_marker, format_runtime_marker, try_write_runtime_status_to_firestore

    # V10.13u+20: Configure logging to output INFO level to stderr for P0.3 validation
    logging.basicConfig(
        level=logging.INFO,
        format='%(message)s',
        stream=sys.stderr,
        force=True
    )

    # Fail-closed trading-env guard (audit PR2 / P2). Centralized at the one
    # chokepoint every launcher funnels through (start.py, start_fresh.py,
    # main.py, direct `python bot2/main.py`) — refuse to start into an ambiguous
    # double-flip config BEFORE any trading thread is spawned. start.py also
    # calls this earlier; the check is idempotent and side-effect-free.
    from src.services.trading_env_guard import validate_trading_env, InvalidTradingEnvError
    try:
        validate_trading_env()
    except InvalidTradingEnvError as _env_err:
        print(f"[FATAL] {_env_err}", file=sys.stderr, flush=True)
        sys.exit(3)

    # Fail-closed guard (audit F5): PAPER_CANONICAL_PIPELINE=authoritative is not
    # wired yet — refuse to start rather than silently no-op into a config that
    # looks like the Phase-B cutover is live.
    from src.services.paper_close_pipeline import assert_supported_mode, UnsupportedPipelineModeError
    try:
        assert_supported_mode()
    except UnsupportedPipelineModeError as _pipe_err:
        print(f"[FATAL] {_pipe_err}", file=sys.stderr, flush=True)
        sys.exit(3)

    # Record the running process's code SHA (audit F2/F3) so the autodeploy can
    # detect repo-vs-process drift and restart only when the process is genuinely
    # stale. Best-effort, never fatal.
    try:
        from src.services.deploy_marker import write_running_sha_marker
        write_running_sha_marker()
    except Exception:
        pass

    version_str = get_version_string()
    print("\n" + "="*80, file=sys.stderr, flush=True)
    print(f"🚀 MAIN() STARTING — {version_str}", file=sys.stderr, flush=True)
    print("="*80, file=sys.stderr, flush=True)

    # V10.13u: Log runtime version marker for deployment verification
    runtime_marker = get_runtime_marker()
    print(f"\n{format_runtime_marker(runtime_marker)}\n", file=sys.stderr, flush=True)

    # V10.13u+18e: Wire ECON BAD diagnostics startup marker
    try:
        from src.services.realtime_decision_engine import emit_econ_bad_diag_hook_marker
        emit_econ_bad_diag_hook_marker()
    except Exception as e:
        try:
            import logging as _econ_bad_log
            _econ_bad_log.getLogger(__name__).warning(
                "[ECON_BAD_DIAG_HOOK_ERROR] source=main phase=startup error=%r", e
            )
        except Exception:
            pass

    # V10.13s Phase 2: Print learning pipeline instrumentation counters
    try:
        counters_str = format_lm_counters()
        print(f"{counters_str}", file=sys.stderr, flush=True)
    except Exception as _lm_counter_err:
        print(f"[WARNING] Failed to print LM counters: {_lm_counter_err}", file=sys.stderr, flush=True)

    # Initialize event bus handlers (Zero Bug V2 Migration Phase 1)
    print("  [1/7] Initializing event bus handlers...", file=sys.stderr, flush=True)
    _init_event_handlers()

    # STATE-01 (CLAUDE_COMPREHENSIVE_REMEDIATION_PROMPT_2026-08-18.md):
    # paper_trade_executor.py used to subscribe to signal_created and
    # load/reconcile paper-position state unconditionally at IMPORT time
    # (confirmed root cause of disclosed local-state contamination from
    # prior diagnostic import probes). This explicit call is now the only
    # place that side effect happens -- placed here, immediately after
    # the event bus itself is initialized (subscribe_once needs it to
    # exist) and before market_stream/signal generation can start.
    print("  [1/7] Initializing paper trade executor (state load + event subscription)...", file=sys.stderr, flush=True)
    from src.services.paper_trade_executor import initialize_paper_trade_executor
    if not initialize_paper_trade_executor():
        raise RuntimeError("Paper executor initialization failed; refusing to start trading")

    # Initialize self-healing system (Autonomous Failure Detection)
    # V10.12i: Declare global last_trade_ts to avoid UnboundLocalError
    print("  [2/7] Initializing self-healing system...", file=sys.stderr, flush=True)
    global _anomaly_detector, _state_history, last_trade_ts
    try:
        if AnomalyDetector:
            _anomaly_detector = AnomalyDetector()
            _state_history = StateHistory(max_size=100)
        else:
            _anomaly_detector = None
            _state_history = None
    except Exception as e:
        import logging
        logging.warning(f"Self-healing init failed: {e}")
        _anomaly_detector = None
        _state_history = None

    # 2026-08-17 cleanup (_workspace/29_deep_learning_process_audit.md,
    # _workspace/31_...): removed the V4 genetic-algorithm strategy system
    # and V5.1 RL agent initialization that used to run here. Both were
    # fully dead code from a behavioral standpoint -- confirmed via a
    # comprehensive call-graph audit that update_strategy_fitness() and
    # train_rl_agent()/rl_force_exploration()/rl_force_exploitation() (the
    # only functions that ever consulted or trained these objects) were
    # never called anywhere in the live path; this init block constructed
    # them, selected one initial "current strategy" once, logged it, and
    # then nothing ever touched them again for the rest of the process
    # lifetime. See the audit doc for the full evidence trail.

    # Initialize async learning flush worker (V10.13n - Latency Fix)
    # Background thread queues and flushes learning updates asynchronously
    # Prevents 100+ ms latency spikes from on_price() critical path
    print("  [3.5/7] Starting async learning flush worker...", file=sys.stderr, flush=True)
    try:
        from src.services.state_manager import start_learning_flush_worker
        start_learning_flush_worker()
        print("  [3.5/7] Learning flush worker started ✓", file=sys.stderr, flush=True)
    except Exception as e:
        import logging
        logging.warning(f"Learning flush worker init failed: {e}")
        print(f"  [3.5/7] Learning flush worker failed: {e}", file=sys.stderr, flush=True)

    print("  [4/7] Initializing Firebase (MANDATORY)...", file=sys.stderr, flush=True)
    try:
        init_firebase()  # V10.27: Firebase is MANDATORY knowledge source
        print("  [4/7] Firebase initialized ✓", file=sys.stderr, flush=True)
    except ConnectionError as e:
        print(f"\n✗ STARTUP FAILED: {e}", file=sys.stderr, flush=True)
        print(f"\nFirebase is MANDATORY for knowledge source on startup.", file=sys.stderr, flush=True)
        print(f"Check FIREBASE_KEY_BASE64 environment variable and Firebase connectivity.", file=sys.stderr, flush=True)
        sys.exit(1)

    # HOTFIX (2026-04-25): Refresh quota window before first reads
    # Prevents stale quota counters from blocking hydration after reset
    print("  [4.1/7] Refreshing Firebase quota window...", file=sys.stderr, flush=True)
    from src.services.firebase_client import refresh_quota_window_on_startup, get_firebase_health
    refresh_quota_window_on_startup()
    print("  [4.1/7] Quota window refreshed ✓", file=sys.stderr, flush=True)

    # EMERGENCY (2026-04-25): Check Firebase health and activate safe mode if degraded
    # Prevents treating unavailable data as empty DB, which would trigger unsafe cold-start
    print("  [4.2/7] Checking Firebase health status...", file=sys.stderr, flush=True)
    from src.services.runtime_flags import set_db_degraded_safe_mode
    health = get_firebase_health()
    is_degraded = health["read_degraded"] or health["write_degraded"]
    set_db_degraded_safe_mode(is_degraded, reason=health.get("reason"))
    if is_degraded:
        reason = health.get("reason", "unknown")
        print(f"  [4.2/7] ⚠️  FIREBASE DEGRADED ({reason}) — safe mode active", file=sys.stderr, flush=True)
    else:
        print("  [4.2/7] Firebase health OK ✓", file=sys.stderr, flush=True)

    # V10.46: Initialize Paper Adaptive Learning system for autonomous self-tuning
    print("  [4.3/7] Initializing learning system for autonomous optimization...", file=sys.stderr, flush=True)
    global _learning_instance
    try:
        # P0.2 (audit 2026-07-16): use the SINGLE process-wide learner singleton.
        # Previously this constructed a distinct PaperAdaptiveLearning(), which the
        # executor recorded into IN ADDITION to get_learner()'s singleton -> every
        # close was learned twice. Bind to get_learner() so there is one learner.
        from src.services.paper_adaptive_learning import get_learner
        from src.services.paper_trade_executor import set_learning_instance
        _learning_instance = get_learner()
        set_learning_instance(_learning_instance)  # V10.49: CRITICAL - wire learning into exit handler
        print("  [4.3/7] Learning system initialized ✓", file=sys.stderr, flush=True)
    except Exception as e:
        import logging
        logging.warning(f"[LEARNING_INIT_FAILED] {e}")
        print(f"  [4.3/7] ⚠️  Learning system init failed: {e}", file=sys.stderr, flush=True)
        _learning_instance = None

    # V10.13u: Optional runtime status Firestore write (observability)
    if try_write_runtime_status_to_firestore(runtime_marker):
        print("  [4.5/7] Runtime status written to Firestore ✓", file=sys.stderr, flush=True)
    else:
        print("  [4.5/7] Runtime status Firestore write skipped (quota or unavailable)", file=sys.stderr, flush=True)

    print("  [5/7] Running daily budget report...", file=sys.stderr, flush=True)
    daily_budget_report()
    print("  [5/7] Daily budget report done ✓", file=sys.stderr, flush=True)

    # V10.13b: Explicit hydration BEFORE bootstrap (after Firebase ready, before trades replayed)
    print("  [6/7] Hydrating learning state from Redis...", file=sys.stderr, flush=True)
    print("\n[V10.13b] ── Hydrating learning state from Redis ────────────────────")
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        from src.services.learning_event import explicit_hydrate_from_redis as _hyd_metrics
        metrics_hydration = loop.run_until_complete(_hyd_metrics())
        print(f"  Metrics:  {metrics_hydration.get('source')} → {metrics_hydration.get('trades', 0)} trades")
    except Exception as e:
        print(f"  Metrics:  hydration error → {e}")
        metrics_hydration = {"source": "error"}

    try:
        from src.services.learning_monitor import explicit_hydrate_from_redis as _hyd_lm
        lm_hydration = loop.run_until_complete(_hyd_lm())
        print(f"  Learning Monitor: {lm_hydration.get('source')} → {lm_hydration.get('pairs', 0)} pairs")
    except Exception as e:
        print(f"  Learning Monitor: hydration error → {e}")
        lm_hydration = {"source": "error"}

    print("  [6/7] Hydration complete ✓", file=sys.stderr, flush=True)
    print()

    # V10.22: Load history from startup cache (99% faster, 0 Firebase reads on cache hit)
    print("  [7/7a] Loading trade history (cache-first)...", file=sys.stderr, flush=True)
    from src.services.firebase_startup_cache import (
        load_history_with_cache, save_history_cache
    )

    _history = load_history_with_cache()  # Try cache first (0 Firebase reads)
    cache_source = "cache"

    if _history is None:
        # Cache miss → load from Firebase (first time only)
        print("  [7/7a-FIREBASE] Cache miss, loading from Firebase...", file=sys.stderr, flush=True)
        _history = load_history()
        cache_source = "firebase"

        if _history:
            # Save to cache for next startup (99.8% read savings)
            save_history_cache(_history, source="firebase")

    print(f"  [7/7a] Loaded {len(_history) if _history else 0} trades from {cache_source} ✓", file=sys.stderr, flush=True)

    # DB-vanish detection: Firebase connected but zero trades returned.
    # Could be a genuine first run or a collection wipe.  Either way, the
    # bot enters bootstrap mode (trades=0 < 150 threshold) automatically.
    # Log clearly so the Railway log makes the cause obvious.
    # EMERGENCY (2026-04-25): Skip DB_WIPE detection if Firebase degraded — don't treat quota unavailable as collection wipe
    from src.services.runtime_flags import is_db_degraded_safe_mode
    if not is_db_degraded_safe_mode() and _history is not None and len(_history) == 0:
        bus = get_event_bus()
        msg = "⚠️  [DB_WIPE] Firebase returned 0 trades — starting in full bootstrap mode. Session gate bypassed, debounce bypassed, force-trade guard active."
        bus.emit("LOG_OUTPUT", {"message": msg}, time.time())

    # EMERGENCY (2026-04-25): Skip canonical/bootstrap if Firebase degraded
    # Don't overwrite learning state with empty/unavailable data; preserve existing positions
    if not is_db_degraded_safe_mode():
        print("  [7/7b-CANONICAL] Initializing canonical state from authoritative source...", file=sys.stderr, flush=True)
        initialize_canonical_state(_history)
        print("  [7/7b-CANONICAL] Canonical state initialized ✓", file=sys.stderr, flush=True)

        print("  [7/7c] Bootstrapping from history...", file=sys.stderr, flush=True)
        bootstrap_from_history(_history)
        print("  [7/7c] Bootstrap complete ✓", file=sys.stderr, flush=True)
    else:
        print("  [7/7b-CANONICAL] Skipping canonical init — Firebase degraded", file=sys.stderr, flush=True)
        print("  [7/7c] Skipping bootstrap — Firebase degraded", file=sys.stderr, flush=True)

    print("  [7/7d] Printing canonical state audit...", file=sys.stderr, flush=True)
    try:
        print_canonical_state()
    except Exception as e:
        logging.warning(f"Failed to print canonical state: {e}")
    print("  [7/7d] Canonical state audit printed ✓", file=sys.stderr, flush=True)

    # HOTFIX (2026-04-26): Hydrate LearningMonitor from canonical closed trade history
    # Ensures LM state is in sync with dashboard metrics after startup
    print("  [7/7d.5] Hydrating LearningMonitor from canonical trades...", file=sys.stderr, flush=True)
    try:
        from src.services.learning_monitor import hydrate_from_canonical_trades, check_state_mismatch
        if _history:
            hydration_result = hydrate_from_canonical_trades(_history)
            loaded = hydration_result.get("loaded_trades", 0)
            pairs = hydration_result.get("hydrated_pairs", 0)
            print(f"  [7/7d.5] LM hydrated: {loaded} trades across {pairs} pairs ✓", file=sys.stderr, flush=True)
            check_state_mismatch(len(_history) if _history else 0)
        else:
            print(f"  [7/7d.5] No trade history available for LM hydration", file=sys.stderr, flush=True)
    except Exception as e:
        logging.warning(f"LM canonical hydration failed: {e}")
        print(f"  [7/7d.5] LM hydration error: {e}", file=sys.stderr, flush=True)

    # V10.13b: Log bootstrap status to confirm hydration completed
    print("  [7/7e] Logging bootstrap status...", file=sys.stderr, flush=True)
    log_bootstrap_status()
    print("  [7/7e] Bootstrap status logged ✓", file=sys.stderr, flush=True)

    # V10.13u+20: Log runtime mode configuration for P0.3 validation
    try:
        from src.core.runtime_mode import log_runtime_config
        log_runtime_config()
    except Exception as e:
        print(f"  [WARNING] Failed to log runtime config: {e}", file=sys.stderr, flush=True)

    # P0.7 (Evidence-First Strategy Expansion v2, §2.1): fail-closed startup
    # assertion. Deliberately OUTSIDE the try/except above — a real-order
    # misconfiguration must halt boot, not be reduced to a warning.
    from src.core.runtime_mode import assert_real_orders_prohibited
    assert_real_orders_prohibited()

    # §20 (2026-08-18, _workspace/37): fail-closed startup validation for
    # the P0.8+ pipeline's own configuration surface (negative fee/
    # slippage/spread, non-positive freshness windows). Same deliberate
    # placement as the assertion above -- outside any exception handler
    # that would reduce a real misconfiguration to a warning.
    from src.services.p0_8_plus_config_validation import assert_p0_8_plus_config_valid
    assert_p0_8_plus_config_valid()

    # Boot version marker — prevents confusion about which commit is running
    import os as _bv_os
    logging.info(
        "[BOOT_VERSION] git_sha=%s branch=%s mode=%s app_version=%s",
        _bv_os.getenv("GIT_SHA", "unknown"),
        _bv_os.getenv("GIT_BRANCH", "unknown"),
        _bv_os.getenv("TRADING_MODE", "paper_live"),
        _bv_os.getenv("APP_VERSION", "unknown"),
    )

    print("  [8/8] Running warmup indicators...", file=sys.stderr, flush=True)
    warmup()
    print("  [8/8] Warmup complete ✓", file=sys.stderr, flush=True)

    # Audit v5 §6/§13: the legacy :5000 stdlib dashboard (simple_dashboard) is
    # redundant with the canonical Flask :5001 read-model, is publicly scanned, and
    # runs INSIDE the trading process. It is now DISABLED BY DEFAULT and only starts
    # when LEGACY_DASHBOARD_5000_ENABLED is explicitly truthy. Metrics are served by
    # the separate :5001 Flask service (dashboard_web.py), which the Android app uses.
    if os.getenv("LEGACY_DASHBOARD_5000_ENABLED", "false").lower() in ("true", "1", "yes", "on"):
        print("  [8.5/8] Starting LEGACY :5000 dashboard (explicitly enabled)...", file=sys.stderr, flush=True)
        try:
            # NOTE: `threading` is imported at module level (top of file). A local
            # `import threading` here would make `threading` a function-local name in
            # main(), and because this block is conditional it would be UNBOUND when
            # the flag is off — breaking every later threading.Thread(...) in main()
            # with "cannot access local variable 'threading'". Use the module import.
            from simple_dashboard import run_server as run_dashboard
            dashboard_thread = threading.Thread(target=lambda: run_dashboard(port=5000), daemon=True)
            dashboard_thread.start()
            print("  [8.5/8] Legacy :5000 dashboard started ✓", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"  [WARNING] Legacy :5000 dashboard failed: {e}", file=sys.stderr, flush=True)
    else:
        print("  [8.5/8] Legacy :5000 dashboard DISABLED (default; set LEGACY_DASHBOARD_5000_ENABLED=1 to re-enable)", file=sys.stderr, flush=True)

    # V10.13s: Detect and correct stale warm-start contamination after reset
    print("  [V10.13s] Validating runtime state consistency...", file=sys.stderr, flush=True)
    try:
        from src.services.realtime_decision_engine import (
            validate_runtime_state_consistency,
            apply_reset_integrity_corrections,
            compute_effective_maturity
        )
        _val_result = validate_runtime_state_consistency()
        if _val_result.get("mismatch"):
            print(f"  [V10.13s] ⚠️  State mismatch detected — applying corrections", file=sys.stderr, flush=True)
            apply_reset_integrity_corrections()
            print(f"  [V10.13s] ✅ Stale metrics cleared", file=sys.stderr, flush=True)
        else:
            print(f"  [V10.13s] ✅ State consistency validated", file=sys.stderr, flush=True)

        # V10.13s: Compute unified maturity oracle — all modules read from this now
        print("  [V10.13s] Computing unified maturity oracle...", file=sys.stderr, flush=True)
        _maturity = compute_effective_maturity()
        print(f"  [V10.13s] ✅ Maturity computed: trades={_maturity.get('effective_trade_count')} "
              f"bootstrap={_maturity.get('bootstrap_mode')} cold_start={_maturity.get('cold_start_mode')}",
              file=sys.stderr, flush=True)
    except Exception as _v13s_err:
        import logging as _log_v13s
        _log_v13s.getLogger(__name__).debug(f"V10.13s validation error: {_v13s_err}")

    print("\n✅ BOOTSTRAP COMPLETE — Starting main event loop...\n", file=sys.stderr, flush=True)

    # READY marker (audit F2/F3 round 2): all mandatory init is done and the main
    # loop is about to start — record the SHA the autodeploy should treat as the
    # healthy running process (distinct from the early BOOT marker). Best-effort.
    try:
        from src.services.deploy_marker import write_ready_marker
        write_ready_marker()
    except Exception:
        pass

    # V10.13u+18e: ECON BAD diagnostics periodic heartbeat
    _last_econ_bad_diag_heartbeat_ts = 0.0
    _ECON_BAD_RUNTIME_HEARTBEAT_EVERY_S = 30.0

    t = threading.Thread(target=start)
    t.daemon = True
    t.start()

    # Phase 5: Start Audit Worker (Redis -> Firestore bridge)
    def _run_audit_worker():
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(src.services.audit_worker.start())

    t_audit = threading.Thread(target=_run_audit_worker)
    t_audit.daemon = True
    t_audit.start()

    def _run_signal_engine():
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(src.services.signal_engine.start())

    t_sig = threading.Thread(target=_run_signal_engine)
    t_sig.daemon = True
    t_sig.start()

    # ────────────────────────────────────────────────────────────────────────
    # EMERGENCY HEALTH MONITOR: Auto-detection & remediation
    # ────────────────────────────────────────────────────────────────────────
    def _get_recent_logs():
        """Helper to retrieve recent logs for emergency monitor.

        2026-09-01 (live investigation of a persistent false DASHBOARD_ZERO/
        LEARNING_STALL alert): this used a FIXED "-n 500" line count against
        a health-check interval of 60s (emergency_health_monitor.py's
        _CHECKS_INTERVAL_S). Directly measured live throughput on this
        service: ~147 log lines/second, i.e. ~4,400-4,600 lines between two
        consecutive periodic markers (e.g. [V5_BRIDGE_DASHBOARD_METRICS],
        which fires every ~30s). 500 lines therefore covered only ~3.4
        seconds of real history per fetch -- a ~1/9 to ~1/18 chance of even
        containing the marker for the interval being checked, not "missing
        it sometimes" but structurally almost-always-missing it. This is the
        most likely root cause of the RECON_FAILURE/DASHBOARD_ZERO/
        LEARNING_STALL false positives repeatedly observed and individually
        dismissed as noise across many monitoring cycles.

        Fixed: fetch by TIME window (via --since), sized with margin over
        the check interval, so the fetch is throughput-independent -- it
        always covers at least one full interval's worth of real logs
        regardless of how chatty the service currently is. See the matching
        fix in emergency_health_monitor.py's detector functions (removed
        their own additional fixed-size tail slicing, which had the exact
        same flaw one layer deeper).
        """
        import subprocess
        try:
            result = subprocess.run(
                ["journalctl", "-u", "cryptomaster.service", "--since", "90 seconds ago", "--no-pager"],
                capture_output=True, text=True, timeout=15
            )
            return result.stdout.split('\n') if result.returncode == 0 else []
        except:
            return []

    try:
        from src.services.emergency_health_monitor import start_monitoring_thread
        _monitor_thread = start_monitoring_thread(get_logs_fn=_get_recent_logs, interval_s=60)
        logging.info("[STARTUP] Emergency health monitor initialized")
    except Exception as e:
        logging.warning(f"[STARTUP] Emergency health monitor failed to start: {e}")

    # ────────────────────────────────────────────────────────────────────────
    # P0.8+ SHADOW EVALUATOR (Evidence-First Strategy Expansion v2, Gate G7
    # phase 1): periodically fetches live candles, runs the new cost-aware
    # strategies (trend/breakout/mean-reversion), and evaluates them through
    # the central router + risk guard -- LOGS ONLY. Cannot open a position:
    # no import of open_paper_position or any entry primitive anywhere in
    # p0_8_plus_shadow_evaluator.py (bypass-tested). Zero Firestore calls;
    # its only network activity is a rate-limited public REST candle fetch.
    # Gated by PAPER_P0_8_PLUS_SHADOW_ENABLED (default "true" -- safe to
    # leave on; set "false" to disable without a code change).
    # ────────────────────────────────────────────────────────────────────────
    try:
        from src.services.p0_8_plus_shadow_evaluator import start_shadow_monitoring_thread
        _p0_8_plus_shadow_thread = start_shadow_monitoring_thread(interval_s=60)
    except Exception as e:
        logging.warning(f"[STARTUP] P0.8+ shadow evaluator failed to start: {e}")

    # ────────────────────────────────────────────────────────────────────────
    # P0.8+ LIVE PIPELINE (Gate G7 phase 2, 2026-08-17): completes the wiring
    # _workspace/18_live_wiring_plan.md scoped and deliberately left inert.
    # Reuses the exact same evaluate_symbol() call as the shadow evaluator
    # above; the ONLY new behavior is opening a bounded, cost-gated,
    # risk-guarded paper position (P0_8_PLUS_EVIDENCE_COLLECTION bucket) for
    # an admitted candidate backed by a REAL (not synthetic) quote. Does not
    # flip evidence_only on any strategy registration -- see
    # p0_8_plus_live_pipeline.py's module docstring for the full safety
    # inventory (cost gate, P0 segment gate, risk guard, exploration
    # exposure caps, cost-floor TP/SL clamp all inherited, not reimplemented).
    # Gated by PAPER_P0_8_PLUS_LIVE_ENABLED (default "false" -- opt-in, not
    # opt-out, pending the orchestrator review's verdict on flipping it).
    # ────────────────────────────────────────────────────────────────────────
    try:
        from src.services.p0_8_plus_live_pipeline import start_live_pipeline_thread
        _p0_8_plus_live_thread = start_live_pipeline_thread(interval_s=60)
    except Exception as e:
        logging.warning(f"[STARTUP] P0.8+ live pipeline failed to start: {e}")

    # Experimental source shares this runtime; startup errors disable only Stonkfly.
    from src.services.stonkfly.runtime import initialize as initialize_stonkfly
    initialize_stonkfly()

    v5_interval_s = v5_periodic_interval_s()
    v5_passes_since_publish = None

    while True:
        time.sleep(10)
        from src.services.firebase_client import refresh_quota_snapshot
        refresh_quota_snapshot()

        # V10.14.b: Execution gate — block all operations when system is HALTED.
        # This ensures a HARD failure in any module (guard, auditor, invariants)
        # propagates here and stops all audit / metrics / trading activity.
        try:
            from src.core.system_state import is_halted as _sys_halted
            if _sys_halted():
                import logging as _log
                _log.getLogger(__name__).warning(
                    "[MAIN_LOOP] System HALTED — skipping cycle (manual guard.reset() required)"
                )
                continue
        except (ImportError, AttributeError):
            pass  # if import fails, continue normally (fail-open for monitoring)

        global _last_audit, _last_metrics, _last_pre_audit, _last_health_check, _last_dashboard_snapshot, _last_signal_summary
        now = time.time()

        # V10.13u+18e: Periodic ECON BAD diagnostics heartbeat
        try:
            if now - _last_econ_bad_diag_heartbeat_ts >= _ECON_BAD_RUNTIME_HEARTBEAT_EVERY_S:
                _last_econ_bad_diag_heartbeat_ts = now
                from src.services.realtime_decision_engine import maybe_emit_econ_bad_diag_heartbeat
                maybe_emit_econ_bad_diag_heartbeat(source="main", force=False)
        except Exception as e:
            try:
                import logging as _econ_bad_log
                _econ_bad_log.getLogger(__name__).warning(
                    "[ECON_BAD_DIAG_HOOK_ERROR] source=main phase=heartbeat error=%r", e
                )
            except Exception:
                pass

        # EMERGENCY (2026-04-25): Periodic observability logging for safe mode status
        # Logs dashboard state when safe mode is active
        try:
            from src.services.runtime_flags import get_dashboard_status, is_db_degraded_safe_mode
            if is_db_degraded_safe_mode():
                status = get_dashboard_status()
                if status:
                    logging.warning(
                        f"[SAFE_MODE] dashboard state={status['state']} "
                        f"entries={status['entries']} reason={status['reason']}"
                    )
        except Exception:
            pass  # Graceful degrade if service unavailable

        # HOTFIX (2026-04-26): Attempt to recover from stuck quota_429 safe mode
        # If quota_429 and Firebase probe succeeds, clear safe mode and re-enable entries
        try:
            from src.services.runtime_flags import try_recover_from_quota_safe_mode
            try_recover_from_quota_safe_mode()
        except Exception:
            pass  # Graceful degrade if service unavailable

        # EMERGENCY (2026-04-25): Periodic Firebase health refresh
        # Detects if Firebase has recovered from degradation and allows trading to resume
        # Checks only every 60 seconds to avoid quota impact
        if (now - _last_health_check) >= 60.0:
            _last_health_check = now
            try:
                from src.services.firebase_client import get_firebase_health
                from src.services.runtime_flags import set_db_degraded_safe_mode, is_db_degraded_safe_mode

                health = get_firebase_health()
                currently_degraded = health["read_degraded"] or health["write_degraded"]
                was_degraded = is_db_degraded_safe_mode()

                if was_degraded and not currently_degraded:
                    # Firebase has recovered — one-shot rehydrate then clear safe mode
                    from src.services.firebase_recovery import attempt_recovery_rehydrate
                    success, trades_loaded, model_loaded = attempt_recovery_rehydrate()
                    if success:
                        # Recovery rehydration succeeded — clear safe mode and resume entries
                        set_db_degraded_safe_mode(False)
                        logging.info(
                            "[SAFE_MODE] Recovery rehydrate OK; entries enabled "
                            f"(trades={trades_loaded} model_state={model_loaded})"
                        )
                    else:
                        # Recovery rehydration failed — keep safe mode active, retry on next interval
                        logging.warning(
                            "[SAFE_MODE] Recovery rehydrate failed; keeping entries blocked "
                            "(will retry after cooldown)"
                        )
                elif not was_degraded and currently_degraded:
                    # Firebase has degraded — activate safe mode
                    set_db_degraded_safe_mode(True, reason=health.get("reason"))
            except Exception as e:
                import logging as _log
                _log.getLogger(__name__).debug(f"Health check error: {e}")

        # V10.13d: Reset per-cycle signal generation stats at start of cycle
        try:
            from src.services.signal_generator import reset_cycle_stats
            reset_cycle_stats()
        except (ImportError, Exception):
            pass  # Fail silently if module not available

        # V10.13q: Reset per-cycle kill audit (entry rejection telemetry)
        try:
            from src.services.realtime_decision_engine import reset_kill_audit, reset_bootstrap_state
            reset_kill_audit()
            reset_bootstrap_state()  # V10.13r: Reset cycle-level bootstrap counters
        except (ImportError, Exception):
            pass  # Fail silently if not available

        # V10.13L: Advance fault clear timers (fault persistence grace period)
        try:
            from src.services.runtime_fault_registry import _tick_clear_timers
            _tick_clear_timers()
        except (ImportError, Exception):
            pass  # Fail silently if registry not available

        # ────────────────────────────────────────────────────────────────────
        # PATCH 5: Call watchdog to monitor trade frequency
        # ────────────────────────────────────────────────────────────────────
        watchdog(now)

        # V10.15k HOTFIX: Update paper positions (check exits, timeouts, TP/SL)
        # Previously missing from main loop - caused trades to hold hours beyond max_hold_s
        #
        # P1.1AR FIX (2026-08-18, forensic pass): update_paper_positions() is
        # ALSO called from trade_executor.on_price() (the WS tick handler),
        # racing against this main-loop call on the same shared _POSITIONS
        # state. Whichever caller observes a TP/SL crossing first pops the
        # closed position and gets it in its own return value; the other
        # caller never sees it (already gone). on_price() persists its return
        # value via _save_paper_trade_closed(); THIS call site discarded its
        # return value entirely -- any TP/SL close this loop happened to win
        # the race for was executed correctly (position closed, PnL realized
        # in-memory) but NEVER written to cache.sqlite/Firebase, and TP/SL has
        # no other persistence path (unlike TIMEOUT, which is independently
        # re-caught by check_and_close_timeout_positions()). Confirmed live:
        # 100% of TP/SL closes and ~25% of TIMEOUT closes were being lost this
        # way; cache.sqlite shows zero non-TIMEOUT exits since 2026-08-05
        # despite TP/SL still firing correctly every day since. This is the
        # root cause of the "100% TIMEOUT" pattern that many earlier cycles'
        # geometry-tuning attempts were (unknowingly) diagnosing against
        # corrupted data. Fix: persist this caller's return value the same
        # way on_price() does -- do not touch update_paper_positions() itself
        # or the price-map divergence question (why this loop sometimes wins
        # the race at all is a separate, not-yet-answered question, flagged
        # for follow-up, not blocking this fix).
        try:
            from src.services.paper_trade_executor import update_paper_positions
            m = get_metrics()
            lp = m.get("last_prices", {})
            _closed_papers = update_paper_positions(lp, now)
            if _closed_papers:
                from src.services.trade_executor import _save_paper_trade_closed
                for _closed_trade in _closed_papers:
                    _save_paper_trade_closed(_closed_trade)
        except Exception as e:
            import logging
            # warning (not debug): this block now also carries persistence
            # (_save_paper_trade_closed) -- a silent debug-level failure here
            # would be exactly the kind of invisible data loss this fix exists
            # to close. (safety-persist-fix review, cycle 106)
            logging.warning(f"[PAPER_UPDATE_ERROR] {e}")

        # ════════════════════════════════════════════════════════════════════
        # V5.1 ADAPTIVE RECOVERY CYCLE — Stall detection + self-healing
        # ════════════════════════════════════════════════════════════════════
        try:
            from src.services.adaptive_recovery import (
                update_adaptive_state,
                stall_recovery,
            )
            from src.services.learning_event import trades_in_window, METRICS

            # Count trades in last cycle and signals generated
            trades_last_60s = len(trades_in_window(60)) if hasattr(trades_in_window, '__call__') else 0
            signals_gen = METRICS.get("signals_generated", 0)
            # V10.12h: Use safe idle computation to prevent unix-time-sized values
            # Note: Use local var name to avoid shadowing global last_trade_ts list
            last_trade_ts_value = METRICS.get("last_trade_time") or now  # BUG FIX: last_trade_time (not last_trade_ts)
            no_trade_time = safe_idle_seconds(last_trade_ts_value, now)

            # Update adaptive systems
            stall_status = update_adaptive_state(
                trades_last_n=trades_last_60s,
                signals_generated=signals_gen,
                no_trade_time=no_trade_time,
            )

            if stall_status == "RECOVERY_TRIGGERED":
                print(f"🚨 [V5.1] STALL RECOVERY ACTIVATED at {now:.0f}s")
                # Reset filter counters and force exploration in next cycle
                METRICS["recovery_active"] = True
                METRICS["recovery_timestamp"] = now
        except Exception as e:
            import logging as _log
            _log.getLogger(__name__).debug(f"Adaptive recovery cycle error: {e}")

        # ────────────────────────────────────────────────────────────────────
        # PATCH: SELF-HEALING CYCLE (Autonomous Failure Detection & Recovery)
        # ────────────────────────────────────────────────────────────────────
        # This is the CRITICAL POSITION: after all operations, before audit
        if _anomaly_detector and _state_history:
            try:
                # V10.12i: Use safe idle computation instead of raw timestamp arithmetic
                safe_no_trade_duration = safe_idle_seconds(last_trade_ts[0], now)

                # Build current state snapshot from metrics
                current_state = type('State', (), {
                    'equity': float(get_metrics().get('equity', 1.0)),
                    'drawdown': float(get_metrics().get('max_dd', 0.0)),
                    'no_trade_duration': safe_no_trade_duration,
                    'signal_count': 0,  # Will be updated by signal generator
                })()
                
                # Check for anomalies
                anomalies = _anomaly_detector.check(current_state)

                # STEP 2: Self-heal suppression — skip escalations during SAFE_MODE
                from src.services.runtime_flags import is_db_degraded_safe_mode, get_db_degraded_reason
                if is_db_degraded_safe_mode():
                    reason = get_db_degraded_reason() or "unknown"
                    if anomalies:
                        _get_logger = __import__('logging').getLogger(__name__)
                        _get_logger.warning(f"[SAFE_MODE] self_heal escalation suppressed reason={reason}")
                    # Skip handle_anomaly during SAFE_MODE — existing positions managed normally via on_price
                    anomalies = []

                # Handle each anomaly
                for anomaly in anomalies:
                    handle_anomaly(anomaly, current_state)

                # Auto-rollback if critical
                current_state = _state_history.rollback_if_needed(current_state, anomalies)

                # Save snapshot for recovery
                _state_history.save(current_state)

                # Check failsafe
                if failsafe_halt(current_state):
                    bus = get_event_bus()
                    msg = "🛑 FAILSAFE: Trading disabled (safe_mode + DD>45%)"
                    bus.emit("LOG_OUTPUT", {"message": msg}, now)

            except Exception as _heal_ex:
                _log_heal = __import__('logging').getLogger(__name__)
                _log_heal.error(f"Self-heal cycle error: {_heal_ex}")

        # ════════════════════════════════════════════════════════════════════
        # CRITICAL: FORCE-CLOSE OLD POSITIONS (timeout-based exit)
        # ════════════════════════════════════════════════════════════════════
        # Positions older than 300 seconds must close to prevent indefinite holds
        try:
            from src.services.paper_trade_executor import close_paper_position

            _open_pos = get_open_positions()
            _MAX_POSITION_AGE_S = 600  # 10 minutes - revert to profitable baseline (V10.54 losses from 1200s timeout)

            if _open_pos:
                for pos in _open_pos:
                    try:
                        sym = pos.get("symbol", "")
                        # V10.52 FIX: Use entry_ts with fallback to created_at or entry_price context
                        # If entry_ts missing, position is stale/corrupt - skip it to avoid closing wrong positions
                        entry_ts = pos.get("entry_ts") or pos.get("created_at") or pos.get("opened_at_ts")
                        if not entry_ts:
                            logging.debug(f"[TIMEOUT_SKIP] {sym} has no entry timestamp, skipping stale check")
                            continue
                        age_s = int(now - float(entry_ts))

                        # Force close if position is too old (prevents indefinite holds)
                        if age_s >= _MAX_POSITION_AGE_S:
                            logging.info(
                                f"[EXIT_TIMEOUT] symbol={sym} age_s={age_s} closing due to max_age"
                            )
                            # V10.52 CRITICAL FIX: close_paper_position requires 4 args (was passing only 2)
                            entry_price = pos.get("entry_price", 0.0)
                            last_price = pos.get("last_price", entry_price)
                            pos_id = pos.get("position_id", sym)
                            close_paper_position(pos_id, last_price, now, "TIMEOUT")
                    except Exception as _pos_timeout_err:
                        logging.debug(f"Timeout close error {sym}: {_pos_timeout_err}")
        except Exception as _timeout_loop_err:
            logging.debug(f"Timeout close loop: {_timeout_loop_err}")

        if now - _last_audit >= AUDIT_INTERVAL:
            run_audit()
            _last_audit = now

        if now - _last_metrics >= METRICS_INTERVAL:
            _pos = get_open_positions()
            execution_data = None
            try:
                from src.services.dashboard_live import dashboard_snapshot, dashboard_metrics
                snap  = dashboard_snapshot(_pos)
                met   = dashboard_metrics()
                fscore = float(snap.get("failure", 0.0))
                # Serialise symbols dict: round float values for Firestore
                syms = {
                    sym: {"ev": round(float(v["ev"]), 5),
                          "size": round(float(v["size"]), 5),
                          "reg": str(v["reg"])}
                    for sym, v in snap.get("symbols", {}).items()
                }
                execution_data = {
                    "equity":       round(float(snap.get("equity",   1.0)), 6),
                    "drawdown":     round(float(snap.get("drawdown", 0.0)), 6),
                    "exposure":     round(float(snap.get("exposure", 0.0)), 4),
                    "failure_score": round(fscore, 3),
                    "control":      "HALT" if fscore > 3.0 else "WARN" if fscore > 1.5 else "OK",
                    "sharpe":       round(float(met.get("sharpe",   0.0)), 4),
                    "avg_edge":     round(float(met.get("avg_edge", 0.0)), 6),
                    "exec_winrate": round(float(met.get("winrate",  0.0)), 4),
                    "max_dd":       round(float(met.get("max_dd",   0.0)), 4),
                    "symbols":      syms,
                }
            except Exception as _ex:
                pass

            monitor_data = None
            try:
                from src.services.learning_monitor import lm_snapshot
                monitor_data = lm_snapshot()
            except Exception:
                pass

            # Refresh FX rate once per hour
            if time.time() - _fx_last_fetch > _FX_REFRESH_SECS:
                _refresh_fx_rate()

            save_metrics_full(get_metrics(), _pos,
                              execution=execution_data,
                              monitor=monitor_data,
                              fx_usd_czk=_fx_usd_czk or None)
            _last_metrics = now

            # V10.13x: Log simple paper learning status in plain Czech
            try:
                log_simple_paper_learning_status()
            except Exception as e:
                logging.warning(f"[PAPER_LEARNING_LOG] Error: {e}", exc_info=True)

            # V10.13s.1: Invalidate canonical state cache after metrics flush
            invalidate_cache()

            # Publish Android-readable snapshot to app_metrics/latest
            try:
                from src.services.firebase_client import publish_app_metrics_snapshot
                publish_app_metrics_snapshot()
            except Exception as _amp_e:
                logging.debug("[APP_METRICS_PUBLISH_SKIP] %s", _amp_e)

        # Publish dashboard_snapshot/latest every 30s for mobile dashboard
        if now - _last_dashboard_snapshot >= DASHBOARD_SNAPSHOT_INTERVAL:
            try:
                from src.services.firebase_client import publish_dashboard_snapshot
                publish_dashboard_snapshot()
            except Exception as _dbs_e:
                logging.warning("[DASHBOARD_SNAPSHOT_PUBLISH_ERROR] type=%s err=%s", type(_dbs_e).__name__, str(_dbs_e)[:100])

            # V5 Legacy Bridge: Publish metrics and flush outbox (Phase 4 hook)
            # Publication follows v5_interval_s; the outbox flush stays in this 30 s branch.
            v5_bridge = None
            try:
                from src.services.paper_trade_executor import _get_v5_bridge, get_paper_open_positions
                v5_bridge = _get_v5_bridge()
                if v5_bridge and not v5_periodic_due(v5_passes_since_publish, v5_interval_s):
                    v5_passes_since_publish += 1
                elif v5_bridge:
                    open_positions = get_paper_open_positions()
                    trading_stats = {
                        "open_positions": len(open_positions),
                        "closed_today": 0,  # Will be filled from paper_metrics
                        "entries_attempted": 0,
                        "entries_accepted": 0,
                        "entries_rejected": 0,
                        "reject_reasons": {},
                        "cost_edge_pass": 0,
                        "cost_edge_fail": 0,
                    }

                    # Phase 4E: Get live PAPER training metrics
                    paper_metrics = None
                    try:
                        from src.services.paper_training_metrics import get_paper_metrics
                        metrics_instance = get_paper_metrics()
                        if metrics_instance:
                            paper_metrics = metrics_instance.get_metrics(
                                open_positions_count=len(open_positions),
                                v5_outbox_pending_open=0,
                                v5_outbox_pending_close=0,
                                v5_outbox_pending_learning=0,
                            )
                    except Exception as _paper_metrics_e:
                        logging.debug(f"[V5_BRIDGE_PAPER_METRICS_GET] {_paper_metrics_e}")

                    if v5_bridge.publish_metrics(
                        trading_stats=trading_stats,
                        paper_metrics=paper_metrics,
                    ):
                        v5_passes_since_publish = 0
            except Exception as _v5_publish_e:
                logging.debug(f"[V5_BRIDGE_METRICS_PUBLISH_ERROR] {_v5_publish_e}")
            finally:
                if v5_bridge:
                    try:
                        v5_bridge.flush_outbox(limit=20)
                    except Exception as _v5_flush_e:
                        logging.debug(f"[V5_BRIDGE_FLUSH_ERROR] {_v5_flush_e}")

            # Czech Cycle Report: Kompletní český výpis stavu po každém cyklu
            try:
                from src.services.czech_cycle_report import CzechCycleReporter
                from src.services.firebase_client import get_quota_status
                from src.services.learning_monitor import lm_snapshot

                reporter = CzechCycleReporter()

                # Sbír metriky
                open_pos = get_paper_open_positions()
                closed_trades = []  # TODO: Sbírat ze session state

                # Learning stats
                lm_snap = lm_snapshot()
                learning_stats = {
                    "trades_in_lm": lm_snap.get("total_trades", 0),
                    "calibration_confidence": lm_snap.get("calibration_confidence", 0),
                    "dominant_attribution": lm_snap.get("dominant_attribution", "N/A"),
                    "attribution_pct": lm_snap.get("attribution_pct", 0),
                    "update_count": lm_snap.get("total_updates", 0),
                }

                # Trading stats
                trading_stats = {
                    "open_positions": len(open_pos),
                    "closed_today": len(closed_trades),
                    "entries_attempted": 0,
                    "entries_accepted": 0,
                    "entries_rejected": 0,
                    "cost_edge_pass": 0,
                    "cost_edge_fail": 0,
                }

                # Quota status
                quota = get_quota_status()
                quota_state = {
                    "reads": int(quota.get("reads", 0)),
                    "reads_limit": 20000,
                    "writes": int(quota.get("writes", 0)),
                    "writes_limit": 10000,
                    "state": quota.get("state", "unknown"),
                }

                # V5 Bridge status
                v5_status = None
                if v5_bridge:
                    v5_status = {
                        "enabled": True,
                        "components": {
                            "quota_guard": "READY",
                            "outbox": "READY",
                            "firebase_writer": "READY",
                            "learning_bridge": "READY",
                            "metrics_publisher": "READY",
                        },
                        "outbox_pending": 0,
                    }

                # Generuj a vytiskni report
                report = reporter.generate_cycle_report(
                    open_positions=open_pos,
                    closed_today=closed_trades,
                    learning_stats=learning_stats,
                    trading_stats=trading_stats,
                    quota_state=quota_state,
                    v5_bridge_status=v5_status,
                )
                print(report)

            except Exception as _czech_report_e:
                logging.debug(f"[CZECH_CYCLE_REPORT_ERROR] {_czech_report_e}")

            _last_dashboard_snapshot = now

        # Publish signal_summary/latest every 60s for signal log
        if now - _last_signal_summary >= SIGNAL_SUMMARY_INTERVAL:
            try:
                from src.services.firebase_client import publish_signal_summary
                publish_signal_summary()
            except Exception as _ss_e:
                logging.warning("[SIGNAL_SUMMARY_PUBLISH_ERROR] type=%s err=%s", type(_ss_e).__name__, str(_ss_e)[:100])
            _last_signal_summary = now

        # EMERGENCY (2026-04-25): Gate pre_live_audit on env flag + quota status
        if ENABLE_LIVE_AUDIT and now - _last_pre_audit >= PRE_AUDIT_INTERVAL:
            try:
                from src.services.firebase_client import get_quota_status
                quota = get_quota_status()
                reads_pct = float(quota.get("reads_pct", "0%").rstrip("%"))
                # Skip audit if Firebase reads are degraded (65%+) per Phase 1 patch
                if reads_pct >= 65:
                    logging.warning(f"[bot2] pre_live_audit skipped: quota degraded ({reads_pct:.1f}%)")
                else:
                    _run_pre_live_audit()
            except Exception as audit_guard_exc:
                logging.debug(f"[bot2] pre_live_audit guard check failed: {audit_guard_exc}")
            _last_pre_audit = now

        try:
            from src.services.learning_monitor import meta_update
            meta_update()
            # V10.13s.1: Invalidate canonical state after learning update
            invalidate_cache()
        except Exception:
            pass

        # ────────────────────────────────────────────────────────────────────
        # PATCH 3.2: Consolidate rendering — single atomic render per cycle
        # ────────────────────────────────────────────────────────────────────
        # Build unified snapshot (all metrics, positions, learning state)
        try:
            from src.services.learning_monitor import lm_snapshot
            lm_snap = lm_snapshot()
        except Exception:
            lm_snap = {}
        
        dashboard_snapshot_data = {
            "cycle_time": now,
            "positions": len(get_open_positions()),
            "learning": lm_snap,
        }
        
        # Single atomic render call (deduplication happens inside)
        atomic_render(dashboard_snapshot_data, "CYCLE SNAPSHOT")
        
        # Legacy dashboard calls (if needed for backward compatibility)
        # These will be deduplicated by atomic_render if content hasn't changed
        try:
            print_status()
        except Exception:
            pass
        
        try:
            dashboard_loop(get_open_positions())
        except Exception:
            pass

        try:
            from src.services.learning_monitor import print_learning_monitor
            print_learning_monitor()
        except Exception:
            pass

        # V10.13s.1: Print canonical state for diagnostic purposes
        try:
            print_canonical_state()
        except Exception:
            pass

        # ────────────────────────────────────────────────────────────────────
        # V10.13a: Print cycle summary with per-symbol block reasons
        # ────────────────────────────────────────────────────────────────────
        print_cycle_summary(now)

        # ────────────────────────────────────────────────────────────────────
        # V10.13g: Enhanced exit harvest summary — shows if harvests are working
        # ────────────────────────────────────────────────────────────────────
        try:
            from src.services.learning_event import _close_reasons as _cr
            
            # Core profit-harvest levels (V10.13g)
            _tp = _cr.get('TP', 0)
            _sl = _cr.get('SL', 0)
            _micro = _cr.get('MICRO_TP', 0)
            _be = _cr.get('BREAKEVEN_STOP', 0)
            _p25 = _cr.get('PARTIAL_TP_25', 0)
            _p50 = _cr.get('PARTIAL_TP_50', 0)
            _p75 = _cr.get('PARTIAL_TP_75', 0)
            _trail = _cr.get('TRAIL_SL', 0) + _cr.get('TRAIL_PROFIT', 0)
            _scratch = _cr.get('SCRATCH_EXIT', 0)
            _stag = _cr.get('STAGNATION_EXIT', 0)
            _harvest = _cr.get('HARVEST_PROFIT', 0)
            _tp_profit = _cr.get('TIMEOUT_PROFIT', 0)
            _tp_flat = _cr.get('TIMEOUT_FLAT', 0)
            _tp_loss = _cr.get('TIMEOUT_LOSS', 0)
            
            # Summary line with harvest breakdown
            print(
                f"[V10.13g EXIT] "
                f"TP={_tp} SL={_sl} "
                f"micro={_micro} be={_be} "
                f"partial=({_p25},{_p50},{_p75}) "
                f"trail={_trail} "
                f"scratch={_scratch} stag={_stag} "
                f"harvest={_harvest} "
                f"t_profit={_tp_profit} t_flat={_tp_flat} t_loss={_tp_loss}"
            )
            
            # Harvest rate calculation
            total_exits = (_tp + _sl + _micro + _be + _p25 + _p50 + _p75 + _trail +
                           _scratch + _stag + _harvest + _tp_profit + _tp_flat + _tp_loss)
            if total_exits > 0:
                harvested = _tp + _micro + _be + _p25 + _p50 + _p75 + _trail + _harvest
                harvest_pct = (harvested / total_exits) * 100
                print(f"  → Harvest rate: {harvest_pct:.1f}% ({harvested}/{total_exits})")
        except Exception as e:
            import logging
            logging.debug(f"Exit summary error: {e}")

        # ────────────────────────────────────────────────────────────────────
        # V10.13L: Runtime Safety State Dashboard
        # ────────────────────────────────────────────────────────────────────
        try:
            from src.services.runtime_fault_registry import (
                get_state as get_safety_state,
                is_trading_allowed,
                get_fault_snapshot,
            )

            safety_state = get_safety_state()
            trading_ok = is_trading_allowed()

            if safety_state != "OK":
                faults = get_fault_snapshot()
                print("\n⚠️  SAFETY STATE")
                print(f"  State: {safety_state}")
                print(f"  Trading: {'ENABLED' if trading_ok else 'DISABLED'}")

                fault_dict = faults.get("faults", {})
                if fault_dict:
                    for comp, fault_info in fault_dict.items():
                        error_msg = fault_info.get("error", "unknown error")
                        print(f"  Fault: {comp} — {error_msg}")
                else:
                    print(f"  State: {safety_state} (no active faults)")
        except Exception as e:
            pass

        # ────────────────────────────────────────────────────────────────────
        # V10.13m: Exit Attribution Audit Dashboard
        # ────────────────────────────────────────────────────────────────────
        try:
            from src.services.smart_exit_engine import smart_exit

            audit = smart_exit.get_audit_summary()

            if audit["winners"] or audit["near_miss"] or audit["top_rejects"]:
                print("\n📊 [V10.13m EXIT_AUDIT]")

                # Winners summary
                if audit["winners"]:
                    winner_str = " ".join(
                        [f"{exit_type}={count}" for exit_type, count in
                         sorted(audit["winners"].items(), key=lambda x: x[1], reverse=True)]
                    )
                    print(f"  winners: {winner_str}")

                # Near-miss summary
                if audit["near_miss"]:
                    near_miss_str = " ".join(
                        [f"{reason}={count}" for reason, count in
                         sorted(audit["near_miss"].items(), key=lambda x: x[1], reverse=True)]
                    )
                    print(f"  near_miss: {near_miss_str}")

                # Top rejection reasons
                if audit["top_rejects"]:
                    print("  top_rejects:")
                    for reason, count in audit["top_rejects"]:
                        print(f"    {reason}={count}")
        except Exception as e:
            pass


if __name__ == "__main__":
    main()
