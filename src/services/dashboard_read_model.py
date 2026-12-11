"""Single authoritative dashboard read model (audit PR4 / P1.7).

Every dashboard API endpoint (`/api/dashboard/metrics`, `/api/dashboard/metrics/enhanced`,
`/api/trades/recent`) reads through THIS module so they can never disagree.

Authoritative sources (and nothing else):
  * cache.sqlite `closed_trades`  — recent window + session detail (read-only, ephemeral)
  * server_local_backups/paper_adaptive_learning_state.json — lifetime + durable fallback
  * data/paper_open_positions.json — open positions
  * local_learning_storage/decision_engine_snapshot.json — last recorded bot decisions

Explicitly NOT read (audit 8.2): the dead `learning_database.sqlite`/`trades` table,
`journalctl`/`os.system`/subprocess trade scraping, and the port-5000 network fallback.
No dead fallbacks that a downstream error could accidentally activate.

Metric definitions come from the PR3 contract (trade_metrics_contract): outcome is the
stored canonical WIN/LOSS/FLAT (±0.05pp net deadband), win rate is WIN/(WIN+LOSS+FLAT),
profit factor is the magnitude ratio (never ~1.0-for-any-positive). Legacy rows without a
stored `outcome` are classified at read time via the same canonical classifier.

Never raises: on missing/locked DB, missing column, empty cache, corrupt JSON or legacy
schema the public functions return a valid, fully-shaped JSON dict with `degraded: true`
and machine-readable `errors` — never a stack trace or server path.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import time
from datetime import datetime, timezone

from src.services.exit_taxonomy import add_exit, describe_trade, empty_distribution, group_labels
from src.core.trade_metrics_contract import (
    OUTCOME_POLICY_VERSION,
    TradeOutcome,
    classify_outcome,
    compute_profit_factor,
    compute_win_rate,
)

RECENT_WINDOW = 100
COST_FLOOR_BPS = 18  # modeled paper round-trip cost (15 fee + 3 slippage)


# ── paths ─────────────────────────────────────────────────────────────────────

def _paths():
    if os.path.exists("/opt/cryptomaster"):
        base = "/opt/cryptomaster"
    else:
        base = "."
    return (
        os.path.join(base, "local_learning_storage/cache.sqlite"),
        os.path.join(base, "server_local_backups/paper_adaptive_learning_state.json"),
        os.path.join(base, "data/paper_open_positions.json"),
        os.path.join(base, "local_learning_storage/quota_attribution_snapshot.json"),
    )


# Snapshot older than this can no longer be trusted as reflecting the bot's
# CURRENT Firebase state (see _load_firebase_quota_status() docstring) --
# firebase_client._persist_attribution_snapshot() writes it at least every
# 300s (periodic) and immediately on a 429, so anything past a few multiples
# of that periodic interval means the writer itself may be stuck/dead, not
# just "quota currently fine".
FIREBASE_QUOTA_STALE_AFTER_S = 900


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _ts_iso(ts):
    if not ts:
        return ""
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
    except (TypeError, ValueError, OSError):
        return ""


# ── source loaders (each records an error code instead of raising) ────────────

def _load_decision_status() -> dict:
    """Read bot-owned telemetry; this Flask process has no live router state."""
    try:
        from src.services.decision_metrics_snapshot import read_snapshot
        path = os.path.join(os.path.dirname(_paths()[0]), "decision_engine_snapshot.json")
        return read_snapshot(path)
    except Exception:
        # Optional observability must not erase valid financial metrics.
        return {
            "known": False, "stale": True, "snapshot_age_s": None,
            "generated_at_epoch": None, "writer_pid": None,
            "decision_engine": {}, "stonkfly": {},
        }


def _load_firebase_quota_status() -> dict:
    """Reads the quota-attribution snapshot the BOT process itself persists
    (firebase_client._persist_attribution_snapshot(), every ~300s and
    immediately on a 429). This is the only way this module can see the
    bot's live Firebase/quota state: dashboard_web.py runs as a SEPARATE
    systemd unit/process from cryptomaster.service (see CLAUDE.md's
    'DASHBOARD PERMANENT FIX' section), so there is no shared memory --
    only this shared file on disk.

    Deliberately NOT the same thing as this module's own `degraded` field
    below, which means "did dashboard_read_model itself fail to read
    cache.sqlite/learning_state.json/positions.json" -- a completely
    different question. Confirmed by direct investigation 2026-08-11
    (_workspace/22_quota_burn_confirmed_dashboard_lies.md): the dashboard's
    `degraded` field reported False continuously for ~5+ hours while the
    bot was genuinely in SAFE_MODE_FIREBASE_DEGRADED (entries blocked) --
    the two concepts share no relationship, and until this field existed
    nothing in the dashboard API expressed the Firebase-specific one at
    all. Every consumer checking `degraded` for "is Firebase OK" was
    checking the wrong field; this function exists so that stops being
    true. Never raises (module invariant) -- unavailability is expressed
    via `known: False`/`stale: True`, not an exception or a mutation of the
    unrelated top-level `errors`/`degraded` pair (a missing or stale quota
    snapshot is not itself evidence the DASHBOARD's own reads are broken).
    """
    path = _paths()[3]
    status = {
        "known": False,
        "quota_exhausted": False,
        "reads": None,
        "reads_limit": None,
        "writes": None,
        "writes_limit": None,
        "reason": None,
        "snapshot_age_s": None,
        "stale": True,
    }
    try:
        if not os.path.exists(path):
            return status
        with open(path) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return status

        generated_at = data.get("generated_at_epoch")
        try:
            age_s = (time.time() - float(generated_at)) if generated_at is not None else None
        except (TypeError, ValueError):
            age_s = None

        reads, reads_limit = data.get("reads"), data.get("reads_limit")
        writes, writes_limit = data.get("writes"), data.get("writes_limit")
        reason = data.get("reason")
        exhausted = bool(
            (isinstance(reads, (int, float)) and isinstance(reads_limit, (int, float))
             and reads_limit > 0 and reads >= reads_limit)
            or (isinstance(writes, (int, float)) and isinstance(writes_limit, (int, float))
                and writes_limit > 0 and writes >= writes_limit)
            or (isinstance(reason, str) and "429" in reason)
        )
        status.update({
            "known": True,
            "quota_exhausted": exhausted,
            "reads": reads, "reads_limit": reads_limit,
            "writes": writes, "writes_limit": writes_limit,
            "reason": reason,
            "snapshot_age_s": round(age_s, 1) if age_s is not None else None,
            "stale": age_s is None or age_s > FIREBASE_QUOTA_STALE_AFTER_S,
        })
        return status
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        return status


def _load_learning_state(errors):
    path = _paths()[1]
    try:
        if os.path.exists(path):
            with open(path) as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
            errors.append("learning_state_unreadable")  # valid JSON but not an object
    except (json.JSONDecodeError, OSError):
        errors.append("learning_state_unreadable")
    return {}


def _read_recent_rows(errors, limit=RECENT_WINDOW, since=None):
    """Newest <=limit closed_trades rows, read-only. Returns list of dicts."""
    cache_path = _paths()[0]
    if not cache_path or not os.path.exists(cache_path):
        errors.append("cache_missing")
        return []
    # `outcome`/`side` may be absent on a legacy schema — degrade the SELECT.
    select_variants = [
        "SELECT trade_id, symbol, entry_price, exit_price, pnl_usd, pnl_pct, "
        "exit_reason, entry_ts, exit_ts, regime, win, side, outcome "
        "FROM closed_trades ORDER BY exit_ts DESC LIMIT ?",
        "SELECT trade_id, symbol, entry_price, exit_price, pnl_usd, pnl_pct, "
        "exit_reason, entry_ts, exit_ts, regime, win, side, NULL AS outcome "
        "FROM closed_trades ORDER BY exit_ts DESC LIMIT ?",
        "SELECT trade_id, symbol, entry_price, exit_price, pnl_usd, pnl_pct, "
        "exit_reason, entry_ts, exit_ts, regime, win, NULL AS side, NULL AS outcome "
        "FROM closed_trades ORDER BY exit_ts DESC LIMIT ?",
    ]
    try:
        conn = sqlite3.connect(f"file:{cache_path}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        errors.append("cache_unopenable")
        return []
    try:
        rows = None
        for q in select_variants:
            try:
                parameters = (int(limit),)
                if since is not None:
                    q = q.replace("FROM closed_trades ORDER BY", "FROM closed_trades WHERE entry_ts>=? ORDER BY")
                    parameters = (float(since), int(limit))
                rows = list(conn.execute(q, parameters))
                break
            except sqlite3.OperationalError:
                continue
        if rows is None:
            errors.append("cache_schema_unreadable")
            return []
    except sqlite3.Error:
        errors.append("cache_locked")
        return []
    finally:
        conn.close()

    out = []
    for r in rows:
        tid, sym, ep, xp, pu, pp, reason, ets, xts, regime, win, side, outcome = r
        if since is not None:
            try:
                if (not all(math.isfinite(float(value)) for value in (pu, pp, ets, xts))
                        or float(ets) < since or float(xts) < float(ets)):
                    raise ValueError("Invalid period row")
            except (TypeError, ValueError, OverflowError):
                errors.append("performance_epoch_row_invalid")
                return []
        out.append({
            "trade_id": tid, "symbol": sym,
            "entry_price": _f(ep), "exit_price": _f(xp),
            "pnl_usd": _f(pu), "pnl_pct": _f(pp), "pnl_pct_null": pp is None,
            "exit_reason": reason, "entry_ts": _f(ets), "exit_ts": _f(xts),
            "regime": regime, "win": int(win or 0), "side": side, "outcome": outcome,
        })
    return out


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _session_aggregate(errors):
    """COUNT + SUM(pnl_usd) + exit-reason distribution over the full cache.

    Returns (n, net, exits, exits_by_reason). Every reason is counted (exit_taxonomy);
    the groups always add up to exits["total"].
    """
    cache_path = _paths()[0]
    exits, by_reason = empty_distribution(), {}
    if not cache_path or not os.path.exists(cache_path):
        return 0, 0.0, exits, by_reason
    try:
        conn = sqlite3.connect(f"file:{cache_path}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        errors.append("cache_unopenable")
        return 0, 0.0, exits, by_reason
    try:
        row = conn.execute(
            "SELECT COUNT(*), SUM(COALESCE(pnl_usd,0)) FROM closed_trades").fetchone() or (0, 0)
        session_n = int(row[0] or 0)
        session_net = float(row[1] or 0)
        for reason, cnt in conn.execute(
            "SELECT UPPER(COALESCE(exit_reason,'')), COUNT(*) "
            "FROM closed_trades GROUP BY UPPER(COALESCE(exit_reason,''))"
        ):
            add_exit(exits, by_reason, reason, int(cnt))
        return session_n, session_net, exits, dict(sorted(by_reason.items()))
    except sqlite3.Error:
        errors.append("cache_locked")
        return 0, 0.0, empty_distribution(), {}
    finally:
        conn.close()


# ── canonical outcome per row ─────────────────────────────────────────────────

def _row_outcome(row) -> TradeOutcome:
    """Prefer the stored canonical outcome; derive from net pct for legacy rows."""
    stored = row.get("outcome")
    if stored:
        try:
            return TradeOutcome(str(stored).strip().upper())
        except ValueError:
            pass
    return classify_outcome(row.get("pnl_pct", 0.0))


# ── recent-window headline (ONE definition, shared by all endpoints) ──────────

def _recent_headline(rows):
    """Canonical WR/PF/net over the recent window. Same numbers everywhere.

    Audit F7: profit factor is exposed on BOTH bases — normalized (pct-points,
    strategy-quality, size-independent) and economic (USD, real sizing impact) —
    because with variable position size the two differ. `recent_profit_factor`
    keeps the pct basis as the documented default.
    """
    outcomes = [_row_outcome(r) for r in rows]
    net_pct = [r.get("pnl_pct", 0.0) for r in rows]
    net_usd_vals = [r.get("pnl_usd", 0.0) for r in rows]
    pf_pct = round(compute_profit_factor(net_pct), 3)
    pf_usd = round(compute_profit_factor(net_usd_vals), 3)
    wins = sum(1 for o in outcomes if o is TradeOutcome.WIN)
    losses = sum(1 for o in outcomes if o is TradeOutcome.LOSS)
    flats = sum(1 for o in outcomes if o is TradeOutcome.FLAT)
    return {
        "recent_window_n": len(rows),
        "recent_win_rate_pct": round(compute_win_rate(outcomes) * 100.0, 2),
        "recent_profit_factor": pf_pct,                     # default = pct basis
        "recent_profit_factor_pct_basis": pf_pct,
        "recent_profit_factor_usd_basis": pf_usd,
        "profit_factor_default_basis": "pct_points",
        "recent_net_pnl_usd": round(sum(net_usd_vals), 6),
        "recent_net_pnl_pct": round(sum(net_pct), 4),
        "wins": wins,
        "losses": losses,
        "flats": flats,
        "win_rate_denominator": len(rows),
        "outcome_policy_version": OUTCOME_POLICY_VERSION,
    }


# ── list builders ─────────────────────────────────────────────────────────────

def _closed_trades_list(rows, limit=30):
    out = []
    for r in rows[:limit]:
        ep, xp, pu = r["entry_price"], r["exit_price"], r["pnl_usd"]
        pp = r["pnl_pct"]
        side = r.get("side")
        # Legacy NULL pnl_pct (matches old `if pp is None`): recompute long-formula
        # then correct sign for shorts. A genuine stored 0.0 is left untouched.
        if r.get("pnl_pct_null") and ep and xp:
            recomputed = (xp / ep - 1.0) * 100.0
            if (side or "").upper() in ("SELL", "SHORT"):
                recomputed = -recomputed
            elif side is None and pu and recomputed * pu < 0:
                recomputed = -recomputed
            pp = round(recomputed, 4) if recomputed else pp
        ets, xts = r["entry_ts"], r["exit_ts"]
        out.append({
            "trade_id": r["trade_id"], "symbol": r["symbol"], "side": (side or "BUY"),
            "entry_price": ep, "exit_price": xp,
            "pnl_pct": pp, "pnl_usd": pu,
            "reason": r["exit_reason"], "exit_reason": r["exit_reason"],
            # Plain-language fields: direction (a SHORT profits when exit < entry),
            # the raw market move and a Czech exit label (exit_taxonomy).
            **describe_trade(side, ep, xp, r["exit_reason"]),
            "hold_s": int(xts - ets) if (xts and ets) else 0,
            "regime": r["regime"] or "UNKNOWN", "win": r["win"],
            "outcome": _row_outcome(r).value,
            "exit_time": int(xts) if xts else 0,
            "entry_timestamp": _ts_iso(ets), "exit_timestamp": _ts_iso(xts),
        })
    return out


def _closed_trades_from_rolling(rolling, limit=30):
    """Durable fallback when the ephemeral cache is empty after a restart."""
    out = []
    for e in reversed(list(rolling)[-limit:]):
        if not isinstance(e, (list, tuple)) or len(e) < 3:
            continue
        pnl = e[0] if isinstance(e[0], (int, float)) else 0.0
        outcome = next((x.upper() for x in e if isinstance(x, str)
                        and x.upper() in ("WIN", "LOSS", "FLAT")), "")
        if not outcome:
            outcome = classify_outcome(float(pnl)).value
        seg = next((x for x in e if isinstance(x, str) and ":" in x), "::")
        parts = seg.split(":")
        ts = next((x for x in e if isinstance(x, (int, float)) and x > 1e9), 0)
        exit_iso = _ts_iso(ts)
        stored_side = parts[2] if len(parts) > 2 and parts[2] else None
        out.append({
            "trade_id": "", "symbol": parts[0] if parts and parts[0] else "?",
            "side": stored_side or "BUY",   # documented contract default; `direction` says UNKNOWN
            "entry_price": 0, "exit_price": 0,
            "pnl_pct": round(float(pnl), 4), "pnl_usd": 0.0,
            "reason": outcome, "exit_reason": outcome, "outcome": outcome,
            # Same plain-language fields as the cache path; the rolling window has no prices
            # and no exit reason, so the move is null and the reason unknown (review #3).
            **describe_trade(stored_side, None, None, None),
            "hold_s": 0, "regime": parts[1] if len(parts) > 1 else "UNKNOWN",
            "win": 1 if outcome == "WIN" else 0, "exit_time": int(ts),
            "entry_ts": "", "entry_timestamp": "",
            "exit_ts": exit_iso, "exit_timestamp": exit_iso,
        })
    return out


def _open_positions(errors):
    pos_path = _paths()[2]
    out = []
    try:
        if not os.path.exists(pos_path):
            return out
        with open(pos_path) as f:
            positions = json.load(f)
    except (json.JSONDecodeError, OSError):
        errors.append("positions_unreadable")
        return out
    # Valid JSON but not an object/array -> degrade ONLY positions, not the payload.
    if not isinstance(positions, (dict, list)):
        errors.append("positions_unreadable")
        return out
    now_ts = time.time()
    iterable = positions.items() if isinstance(positions, dict) else enumerate(positions)
    for pid, p in iterable:
        if not isinstance(p, dict):
            continue
        ets = _f(p.get("entry_ts", now_ts))
        ep = _f(p.get("entry_price", 0))
        cp = _f(p.get("last_price", p.get("entry_price", 0)))
        side = p.get("side", "BUY")
        pnl = ((cp / ep - 1.0) * 100.0) if ep else 0.0
        if str(side).upper() in ("SELL", "SHORT"):
            pnl = -pnl
        out.append({
            "trade_id": str(pid)[:12], "symbol": p.get("symbol", "N/A"),
            "side": side, "entry_price": ep, "current_price": cp,
            "tp": _f(p.get("tp", 0)), "sl": _f(p.get("sl", 0)),
            "entry_ts": ets, "age_seconds": int(now_ts - ets),
            "age_s": int(now_ts - ets), "current_hold_s": int(now_ts - ets),
            "hold_s": int(now_ts - ets), "regime": p.get("regime", "N/A"),
            "size_usd": _f(p.get("size_usd", 0.5)),
            "pnl_pct": round(pnl, 4), "status": "OPEN",
            "entry_timestamp": _ts_iso(ets),
        })
    return out


def _android_status_fields(state):
    rolling = state.get("rolling100") or state.get("rolling50") or []
    midnight = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0).timestamp()
    closed_today = sum(
        1 for e in rolling
        if isinstance(e, (list, tuple))
        and any(isinstance(x, (int, float)) and x > 1e9 and x >= midnight for x in e)
    )
    lifetime_n = int(state.get("lifetime_n", 0) or 0)
    if state.get("regime_tp_learning_enabled"):
        learning_status = "UČENÍ"
    elif lifetime_n > 0:
        learning_status = "PŘIPRAVEN"
    else:
        learning_status = "VYPNUTO"
    return {"closed_today": closed_today, "learning_status": learning_status,
            "recommendation": "ČEKAT"}


# ── public API ────────────────────────────────────────────────────────────────

def get_metrics() -> dict:
    """Primary Android contract payload. Never raises."""
    errors: list[str] = []
    iso = _now_iso()
    try:
        state = _load_learning_state(errors)
        lifetime_n = int(state.get("lifetime_n", 0) or 0)
        lifetime_pf = state.get("lifetime_pf", 0.0)
        lifetime_exp = state.get("lifetime_expectancy", 0.0)

        rows = _read_recent_rows(errors, RECENT_WINDOW)
        headline = _recent_headline(rows)
        session_n, session_net, exits, exits_by_reason = _session_aggregate(errors)

        rolling = state.get("rolling100") or state.get("rolling50") or []
        closed_list = _closed_trades_list(rows) if rows else _closed_trades_from_rolling(rolling)

        # Honest outcome-basis exit distribution when the ephemeral session is empty.
        if session_n == 0 and rolling:
            exits = dict(exits)
            exits["win"] = sum(1 for e in rolling if _rolling_outcome(e) == "WIN")
            exits["loss"] = sum(1 for e in rolling if _rolling_outcome(e) == "LOSS")
            exits["flat"] = sum(1 for e in rolling if _rolling_outcome(e) == "FLAT")
            exits["basis"] = "outcome"

        positions = _open_positions(errors)

        payload = {
            "closed_trades": lifetime_n,
            "total_trades": lifetime_n,
            **_android_status_fields(state),
            "session_closed_trades": session_n,
            "lifetime_closed_trades": lifetime_n,
            "open_positions": len(positions),
            "open_positions_list": positions,
            "closed_trades_list": closed_list,
            # Headline (canonical, shared by /enhanced): PR3 outcome-based WR/PF.
            "profit_factor": headline["recent_profit_factor"],
            "win_rate_pct": headline["recent_win_rate_pct"],
            "win_rate_window": headline["recent_window_n"],
            "net_pnl": round(session_net, 6),
            "net_pnl_window": headline["recent_net_pnl_usd"],
            # Additive scope tokens (audit 2026-07-19): make the flat top-level
            # trio self-documenting so a client never mis-reads the LIFETIME count
            # (closed_trades) as if WR/PF (a RECENT window) were over all of it.
            # Machine tokens like data_source — not user-facing, no translation.
            "closed_trades_scope": "lifetime",
            "win_rate_scope": f"recent_{headline['recent_window_n']}",
            "profit_factor_window": headline["recent_window_n"],
            "profit_factor_scope": f"recent_{headline['recent_window_n']}",
            # Audit F6: ONE explicit single-window headline object the frontend
            # must consume (never mix lifetime_n * recent WR; FLAT is its own
            # bucket, not a loss). All fields are from the SAME recent window.
            "headline": {
                "schema_version": 1,
                "window": f"recent_{headline['recent_window_n']}",
                "n": headline["recent_window_n"],
                "wins": headline["wins"],
                "losses": headline["losses"],
                "flats": headline["flats"],
                "win_rate_pct": headline["recent_win_rate_pct"],
                "profit_factor_pct_basis": headline["recent_profit_factor_pct_basis"],
                "profit_factor_usd_basis": headline["recent_profit_factor_usd_basis"],
                "profit_factor_default_basis": "pct_points",
                "net_pnl_pct": headline["recent_net_pnl_pct"],
                "net_pnl_usd": headline["recent_net_pnl_usd"],
                "source": "cache.sqlite:closed_trades",
                "generated_at": iso,
            },
            # Explicit windows + metadata (audit 8.4).
            "recent": {**headline, "source": "cache.sqlite:closed_trades",
                       "unit": "pct_points+usd", "generated_at": iso},
            "lifetime": {"lifetime_n": lifetime_n, "lifetime_profit_factor": lifetime_pf,
                         "lifetime_expectancy": lifetime_exp,
                         "source": "learning_state.json", "generated_at": iso},
            "session_n": session_n,
            "exit_distribution": exits,
            "exit_distribution_by_reason": exits_by_reason,
            "exit_group_labels": group_labels(),
            "timestamp": iso, "last_update": iso, "last_update_utc": iso,
            "data_source": "learning_state+cache.sqlite",
            "lifetime_metrics": {"lifetime_n": lifetime_n, "lifetime_pf": lifetime_pf,
                                 "lifetime_expectancy": lifetime_exp},
            "degraded": bool(errors),
            "errors": errors,
            # See _load_firebase_quota_status()'s docstring: NOT the same
            # signal as `degraded` above -- this reflects the bot process's
            # own Firebase/quota state, not this module's read health.
            "firebase_quota": _load_firebase_quota_status(),
            "decision_status": _load_decision_status(),
        }
        return _apply_performance_epoch(payload)
    except Exception:
        # Historical learning metadata cannot erase the explicit new scope.
        # Its independent cache query may still provide valid period metrics.
        payload = _degraded_envelope(["internal_error"], iso)
        try:
            return _apply_performance_epoch(payload)
        except Exception:
            return payload


def get_enhanced_metrics() -> dict:
    """Primary payload PLUS diagnostics. Headline metrics are IDENTICAL (audit 8.3)."""
    base = get_metrics()
    try:
        tp_zone = os.getenv("PAPER_TP_ZONE_BPS", "")
        sl_zone = os.getenv("PAPER_SL_ZONE_BPS", "")
        recent = base.get("recent", {})
        pf = base.get("profit_factor", 0.0)
        base["enhanced"] = {
            "cost_floor_bps": COST_FLOOR_BPS,
            "tp_zone_bps": tp_zone, "sl_zone_bps": sl_zone,
            # Canonical PF (audit 8.7) — never the legacy ~1.0-for-any-positive value.
            "profit_factor": pf,
            "health": "ok" if not base.get("degraded") else "degraded",
        }
    except Exception:
        base.setdefault("enhanced", {"health": "degraded"})
    return base


def get_recent_trades(limit=30) -> list:
    """Recent closed trades — same cache.sqlite the headline uses (audit 8.3).

    Never raises: the Flask wrapper has no guard of its own, so this is the
    never-500 boundary for /api/trades/recent.
    """
    errors: list[str] = []
    try:
        from src.services.performance_epoch import load_epoch
        epoch = load_epoch(_paths()[0])
        rows = _read_recent_rows(errors, max(limit, RECENT_WINDOW),
                                 since=epoch["started_at"] if epoch else None)
        if rows:
            return _closed_trades_list(rows, limit)
        if epoch:
            return []
        state = _load_learning_state(errors)
        rolling = state.get("rolling100") or state.get("rolling50") or []
        return _closed_trades_from_rolling(rolling, limit)
    except Exception:
        return []


def _rolling_outcome(e):
    if isinstance(e, (list, tuple)):
        for x in e:
            if isinstance(x, str) and x.upper() in ("WIN", "LOSS", "FLAT"):
                return x.upper()
        pnl = e[0] if e and isinstance(e[0], (int, float)) else 0.0
        return classify_outcome(float(pnl)).value
    return ""


def _degraded_envelope(errors, iso):
    """Fully-shaped, safe-default payload with degraded flag (never a 500)."""
    return {
        "closed_trades": 0, "total_trades": 0, "closed_today": 0,
        "learning_status": "VYPNUTO", "recommendation": "ČEKAT",
        "session_closed_trades": 0, "lifetime_closed_trades": 0,
        "open_positions": 0, "open_positions_list": [], "closed_trades_list": [],
        "profit_factor": 0.0, "win_rate_pct": 0.0, "win_rate_window": 0,
        "net_pnl": 0.0, "net_pnl_window": 0.0, "session_n": 0,
        # Scope tokens mirrored here so degraded responses keep the identical
        # key set (module invariant: get_metrics() and _degraded_envelope() agree).
        "closed_trades_scope": "lifetime", "win_rate_scope": "recent_0",
        "profit_factor_window": 0, "profit_factor_scope": "recent_0",
        # F6: zeroed headline so the shape is consistent even when degraded.
        "headline": {
            "schema_version": 1, "window": "recent_0", "n": 0,
            "wins": 0, "losses": 0, "flats": 0, "win_rate_pct": 0.0,
            "profit_factor_pct_basis": 0.0, "profit_factor_usd_basis": 0.0,
            "profit_factor_default_basis": "pct_points",
            "net_pnl_pct": 0.0, "net_pnl_usd": 0.0,
            "source": "degraded", "generated_at": iso,
        },
        "exit_distribution": empty_distribution(),
        "exit_distribution_by_reason": {},
        "exit_group_labels": group_labels(),
        "timestamp": iso, "last_update": iso, "last_update_utc": iso,
        "data_source": "degraded",
        "lifetime_metrics": {"lifetime_n": 0, "lifetime_pf": 0.0, "lifetime_expectancy": 0.0},
        "degraded": True, "errors": errors,
        "performance_epoch": None,
        # Independent of the failure that produced this envelope -- the
        # quota snapshot lives on its own file and _load_firebase_quota_status()
        # never raises, so it's worth trying even when everything else failed.
        "firebase_quota": _load_firebase_quota_status(),
        "decision_status": _load_decision_status(),
    }


def _apply_performance_epoch(payload):
    """One reporting scope for WR, PF, counts and P/L after an operator reset."""
    from src.services.performance_epoch import load_epoch, epoch_metrics
    payload["performance_epoch"] = None
    try:
        epoch = load_epoch(_paths()[0])
    except Exception:
        epoch = {"epoch_id": "unavailable"}
    if epoch is None:
        return payload
    historical_valid = (math.isfinite(float(payload["net_pnl"]))
                        and "internal_error" not in payload["errors"]
                        and not any(error.startswith("cache_") for error in payload["errors"]))
    payload["historical"] = {"closed_trades": payload["session_closed_trades"],
                             "net_pnl_usd": payload["net_pnl"] if historical_valid else None,
                             "scope": "all_stored_closed_trades", "available": historical_valid}
    if not historical_valid:
        payload["errors"].append("historical_aggregate_unavailable")
    summary = {**epoch, "n": 0, "wins": 0, "losses": 0, "flats": 0,
               "win_rate_pct": 0.0, "net_pnl_usd": 0.0, "net_pnl_pct": 0.0,
               "profit_factor_usd_basis": 0.0, "profit_factor_pct_basis": 0.0,
               "closed_today": 0, "exit_distribution": empty_distribution(),
               "exit_distribution_by_reason": {}, "available": False,
               "observed_goal_met": False, "statistical_wr_above_50": False,
               "wr_lower_95_pct": 0.0}
    rows = []
    try:
        summary.update(epoch_metrics(_paths()[0], epoch), available=True)
        rows = _read_recent_rows(payload["errors"], RECENT_WINDOW, since=epoch["started_at"])
    except Exception:
        payload["errors"].append("performance_epoch_unavailable")
    n = summary["n"]
    payload.update({
        "performance_epoch": summary, "closed_trades": n, "total_trades": n,
        "session_closed_trades": n, "session_n": n, "closed_today": summary["closed_today"],
        "net_pnl": summary["net_pnl_usd"], "net_pnl_window": summary["net_pnl_usd"],
        "win_rate_pct": summary["win_rate_pct"], "win_rate_window": n,
        "profit_factor": summary["profit_factor_usd_basis"], "profit_factor_window": n,
        "closed_trades_scope": "performance_epoch", "win_rate_scope": "performance_epoch",
        "profit_factor_scope": "performance_epoch", "exit_distribution": summary["exit_distribution"],
        "exit_distribution_by_reason": summary.get("exit_distribution_by_reason", {}),
        "closed_trades_list": _closed_trades_list(rows),
        "recent": {**_recent_headline(rows), "source": "cache.sqlite:closed_trades",
                   "unit": "pct_points+usd", "generated_at": payload["timestamp"]},
        "headline": {"schema_version": 1, "window": "performance_epoch", "n": n,
                     "wins": summary["wins"], "losses": summary["losses"], "flats": summary["flats"],
                     "win_rate_pct": summary["win_rate_pct"],
                     "profit_factor_pct_basis": summary["profit_factor_pct_basis"],
                     "profit_factor_usd_basis": summary["profit_factor_usd_basis"],
                     "profit_factor_default_basis": "usd", "net_pnl_pct": summary["net_pnl_pct"],
                     "net_pnl_usd": summary["net_pnl_usd"], "source": "cache.sqlite:closed_trades",
                     "generated_at": payload["timestamp"]},
    })
    payload["degraded"] = bool(payload["errors"])
    return payload
