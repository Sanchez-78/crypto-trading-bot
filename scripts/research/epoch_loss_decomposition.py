"""Read-only descriptive loss decomposition of the current PAPER performance epoch.

Stdlib only; streamed to the server: ``python3 -I -B - --db <cache.sqlite> --start <epoch_start_ts>``.
SQLite opened with mode=ro + PRAGMA query_only=ON; writes only stdout (JSON). Descriptive only: it makes no
decision and does not touch the preregistered threshold rule (_workspace/2026-11-26_threshold_window_decision_rule.md).
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys

COST_BPS = 9.0            # approximate round-trip cost used across the research notes


def load(db: str, start: float) -> list[dict]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(
            "SELECT trade_id, symbol, side, entry_ts, exit_ts, pnl_pct, exit_reason, regime, source, "
            "explore_bucket, mfe_gross_bps, mae_gross_bps, time_to_mfe_ms, predicted_net_edge_bps "
            "FROM closed_trades WHERE entry_ts >= ?", (start,))]
    finally:
        conn.close()


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def stats(rows: list[dict]) -> dict:
    net = [num(r["pnl_pct"]) * 100 for r in rows if num(r["pnl_pct"]) is not None]     # pct -> bps
    mfe = [num(r["mfe_gross_bps"]) for r in rows if num(r["mfe_gross_bps"]) is not None]
    mae = [num(r["mae_gross_bps"]) for r in rows if num(r["mae_gross_bps"]) is not None]
    hold = [(num(r["exit_ts"]) - num(r["entry_ts"])) for r in rows
            if num(r["exit_ts"]) is not None and num(r["entry_ts"]) is not None]
    n = len(net)

    def mean(a):
        return round(sum(a) / len(a), 2) if a else None

    def median(a):
        if not a:
            return None
        s = sorted(a)
        return round(s[len(s) // 2], 2)

    wins = sum(1 for v in net if v > 5.0)          # WIN_THRESHOLD_PCT 0.05 % = 5 bps
    return {"n": n, "wr_pct": round(100 * wins / n, 1) if n else None, "mean_net_bps": mean(net),
            "sum_net_bps": round(sum(net), 1), "mean_mfe_gross_bps": mean(mfe), "median_mfe_gross_bps": median(mfe),
            "mean_mae_gross_bps": mean(mae), "share_mfe_ge_cost_pct": round(100 * sum(1 for v in mfe if v >= COST_BPS)
                                                                             / len(mfe), 1) if mfe else None,
            "share_mfe_ge_2cost_pct": round(100 * sum(1 for v in mfe if v >= 2 * COST_BPS) / len(mfe), 1) if mfe else None,
            "median_hold_s": median(hold)}


def by(rows: list[dict], key: str, min_n: int = 20) -> dict:
    groups: dict = {}
    for r in rows:
        groups.setdefault(str(r.get(key)), []).append(r)
    out = {k: stats(v) for k, v in groups.items() if len(v) >= min_n}
    return dict(sorted(out.items(), key=lambda kv: kv[1]["sum_net_bps"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--start", type=float, required=True)
    a = ap.parse_args(argv)
    rows = load(a.db, a.start)
    out = {"start": a.start, "all": stats(rows)}
    for key in ("exit_reason", "source", "symbol", "side", "regime", "explore_bucket"):
        out["by_" + key] = by(rows, key)
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
