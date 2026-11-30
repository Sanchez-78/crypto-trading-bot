"""TRAIN-only scenarios: what if the initial stop were a fixed S bps (tighter than the actual ~29 bps)?

Read-only (SQLite mode=ro + query_only); streamed: ``python3 -I -B - --db <cache.sqlite> --before <ts>``.
Only trades with entry_ts and exit_ts < --before.

Tighter stop alone (MODEL with fill at the barrier): mae_gross_bps is the worst sampled price during the actual
hold, so |MAE| >= S means a sample at or beyond -S was seen before the actual exit; with an added tighter stop that
has priority on that sample the trade stops there: net = -S - m - 9 (m = 0/2/4 bps gap/slippage scenarios).
|MAE| < S keeps the actual net. Not exact: the first sample beyond -S can gap further (Codex audit 2026-11-30).

Combined TP L + stop S, "TP first" (OPTIMISTIC MODEL, not a general bound): when both were reached, assume the TP
came first: MFE >= L -> L - 9; elif |MAE| >= S -> -S - 9; else actual. Valid only for two ADDED fixed barriers
tighter than the original ones (S <= 25, L <= 30 here), with fill exactly at the barrier and unchanged entries; it
ignores the trend branch priorities (trailing / invalidation) and slot refilling. The grid point is selected on FIT
only and then evaluated on VALIDATE. Rev. 2: model cost 9.0 bps and stored contract `outcome` for WR.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys

SOURCES = ("trend_cost_aware_paper_probe_v2", "sideways_mean_reversion_paper_probe_v2",
           "volatility_breakout_paper_probe_v2")
STOPS = (6, 8, 10, 12, 15, 20, 25)
TPS = (8, 10, 12, 15, 18, 20, 25, 30)
WIN_BPS = 5.0
MODEL_COST_BPS = 9.0


def load(db, before):
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only=ON")
        rows = conn.execute(
            "SELECT entry_ts, pnl_pct, mae_gross_bps, mfe_gross_bps, outcome FROM closed_trades "
            "WHERE entry_ts < ? AND exit_ts < ? AND predicted_net_edge_bps IS NOT NULL "
            "AND learning_source IN (?,?,?) ORDER BY entry_ts", (before, before, *SOURCES)).fetchall()
    finally:
        conn.close()
    return [{"ts": float(ts), "net": float(pnl) * 100, "mae": abs(float(mae)), "mfe": float(mfe),
             "win": str(outcome or "").upper() == "WIN"}
            for ts, pnl, mae, mfe, outcome in rows if None not in (pnl, mae, mfe)]


def summarize(rows, stop=None, slip=0.0, tp=None):
    nets, wins = [], 0
    for r in rows:
        if tp is not None and r["mfe"] >= tp:
            v = tp - MODEL_COST_BPS
            nets.append(v)
            wins += v > WIN_BPS
        elif stop is not None and r["mae"] >= stop:
            nets.append(-stop - slip - MODEL_COST_BPS)
        else:
            nets.append(r["net"])
            wins += r["win"]
    n = len(nets)
    return {"n": n, "mean": round(sum(nets) / n, 3), "wr": round(100 * wins / n, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--before", type=float, required=True)
    a = ap.parse_args(argv)
    rows = load(a.db, a.before)
    cut = int(len(rows) * 0.6)
    fit, val = rows[:cut], [r for r in rows[cut:] if r["ts"] >= rows[cut - 1]["ts"] + 3600]
    out = {"n": len(rows), "actual": {"fit": summarize(fit), "validate": summarize(val)}, "stop_model": [],
           "combined_tp_first": []}
    for s in STOPS:
        for m in (0, 2, 4):
            out["stop_model"].append({"S": s, "slip": m, "fit": summarize(fit, s, m), "validate": summarize(val, s, m)})
    for s in STOPS:
        for lv in TPS:
            out["combined_tp_first"].append({"S": s, "L": lv, "fit": summarize(fit, s, 0.0, lv),
                                             "validate": summarize(val, s, 0.0, lv)})
    out["combined_tp_first_selected_on_fit"] = max(out["combined_tp_first"], key=lambda g: g["fit"]["mean"])
    json.dump(out, sys.stdout, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
