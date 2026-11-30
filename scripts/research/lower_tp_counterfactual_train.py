"""TRAIN-only model: what if the take-profit were a fixed L bps (below the current 35-47 bps zone)?

Read-only (SQLite mode=ro + query_only); streamed to the server:
``python3 -I -B - --db <cache.sqlite> --before <epoch_start_ts>``. Uses only trades with entry_ts < --before.

Logic: mfe_gross_bps is the best sampled price during the actual hold, so MFE >= L + margin means a sample at or
beyond L was seen before the actual exit; with an added TP at L the trade would close there for net = L - 9.
Trades whose MFE never reached L + margin keep their actual net (their path, and so their exit, is unchanged).
The margin (0/2/3 bps) is a sensitivity scenario. Not an exact replay (Codex audit 2026-11-30): the first sample
beyond L may fill above L (gap), and the trend branch may pre-empt the TP on that sample (hard stop / trailing
priority). Rev. 2: rewritten trades use the verified model cost of 9.0 bps (8 fee + 1 slippage) instead of the
rounded reconstructed cost, and WR uses the stored contract `outcome` for unchanged trades (rounding at the +5 bps
win boundary). Per-trade metric only; freed slots are ignored.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys

SOURCES = ("trend_cost_aware_paper_probe_v2", "sideways_mean_reversion_paper_probe_v2",
           "volatility_breakout_paper_probe_v2")
LEVELS = (6, 8, 10, 12, 14, 16, 18, 20, 25, 30)
MARGINS = (0, 2, 3)
WIN_BPS = 5.0
MODEL_COST_BPS = 9.0


def load(db, before):
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only=ON")
        rows = conn.execute(
            "SELECT entry_ts, side, entry_price, exit_price, pnl_pct, mfe_gross_bps, outcome FROM closed_trades "
            "WHERE entry_ts < ? AND exit_ts < ? AND predicted_net_edge_bps IS NOT NULL "
            "AND learning_source IN (?,?,?) ORDER BY entry_ts", (before, before, *SOURCES)).fetchall()
    finally:
        conn.close()
    out = []
    for ts, side, ep, xp, pnl, mfe, outcome in rows:
        if None in (ep, xp, pnl, mfe) or not ep:
            continue
        sign = -1.0 if str(side).upper() in ("SELL", "SHORT") else 1.0
        gross = sign * (float(xp) - float(ep)) / float(ep) * 1e4
        net = float(pnl) * 100
        out.append({"ts": float(ts), "net": net, "cost": gross - net, "mfe": float(mfe),
                    "win": str(outcome or "").upper() == "WIN"})
    return out


def summarize(rows, level=None, margin=0):
    nets, wins, hits = [], 0, 0
    for r in rows:
        if level is not None and r["mfe"] >= level + margin:
            v = level - MODEL_COST_BPS
            nets.append(v)
            wins += v > WIN_BPS
            hits += 1
        else:
            nets.append(r["net"])
            wins += r["win"]
    n = len(nets)
    return {"n": n, "mean": round(sum(nets) / n, 3), "wr": round(100 * wins / n, 1), "hit": round(100 * hits / n, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--before", type=float, required=True)
    a = ap.parse_args(argv)
    rows = load(a.db, a.before)
    cut = int(len(rows) * 0.6)
    fit, val = rows[:cut], [r for r in rows[cut:] if r["ts"] >= rows[cut - 1]["ts"] + 3600]
    costs = sorted(r["cost"] for r in rows)
    out = {"n": len(rows), "cost_bps_min_p50_max": [round(costs[0], 3), round(costs[len(costs) // 2], 3),
                                                    round(costs[-1], 3)],
           "actual": {"fit": summarize(fit), "validate": summarize(val)}, "grid": []}
    for m in MARGINS:
        for lv in LEVELS:
            out["grid"].append({"L": lv, "margin": m, "fit": summarize(fit, lv, m), "validate": summarize(val, lv, m)})
    json.dump(out, sys.stdout, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
