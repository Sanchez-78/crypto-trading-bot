"""Read-only coverage audit: can shadow_excursion.sqlite paths be paired with PAPER closed trades?

Stdlib only; streamed to the server: ``python3 -I -B - --shadow <shadow.sqlite> --cache <cache.sqlite> --start <ts>``.
Both DBs are opened with mode=ro + PRAGMA query_only=ON. No full scan of shadow_path_1s (only rowid bounds and
indexed lookups by observation_id). Writes only stdout (JSON). Descriptive only, decides nothing.
"""
from __future__ import annotations

import argparse
import bisect
import json
import sqlite3
import sys


def ro(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    conn.execute("PRAGMA query_only=ON")
    return conn


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shadow", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--match-s", type=float, default=5.0)
    a = ap.parse_args(argv)
    out: dict = {"start": a.start}

    s = ro(a.shadow)
    try:
        out["shadow_tables"] = [r[0] for r in s.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        out["shadow_obs_by_source"] = [
            {"source": r[0], "n": r[1], "min_ts_ms": r[2], "max_ts_ms": r[3], "horizon_ms": r[4],
             "ok": r[5], "observe_side": r[6]}
            for r in s.execute(
                "SELECT source, COUNT(*), MIN(signal_ts_ms), MAX(signal_ts_ms), MAX(horizon_ms), "
                "SUM(data_quality='ok'), SUM(side NOT IN ('BUY','SELL')) "
                "FROM shadow_excursion_observations GROUP BY source")]
        out["shadow_path_rowid_max"] = s.execute("SELECT MAX(rowid) FROM shadow_path_1s").fetchone()[0]
        if "shadow_strategy_predictions" in out["shadow_tables"]:
            out["predictions_by_strategy"] = [
                {"strategy": r[0], "n": r[1], "min_ms": r[2], "max_ms": r[3]}
                for r in s.execute("SELECT strategy_id, COUNT(*), MIN(observation_ms), MAX(observation_ms) "
                                   "FROM shadow_strategy_predictions GROUP BY strategy_id")]
        start_ms = int(a.start * 1000)
        obs = s.execute("SELECT observation_id, source, symbol, side, signal_ts_ms, horizon_ms, data_quality "
                        "FROM shadow_excursion_observations WHERE signal_ts_ms >= ? AND side IN ('BUY','SELL')",
                        (start_ms - 60_000,)).fetchall()
    finally:
        s.close()
    out["shadow_obs_in_epoch"] = len(obs)

    c = ro(a.cache)
    try:
        cols = [r[1] for r in c.execute("PRAGMA table_info(closed_trades)")]
        out["closed_trades_columns"] = cols
        trades = c.execute("SELECT trade_id, symbol, side, entry_ts, exit_ts FROM closed_trades WHERE entry_ts >= ?",
                           (a.start,)).fetchall()
        out["other_tables_cache"] = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    finally:
        c.close()
    out["epoch_trades"] = len(trades)

    idx: dict = {}
    for o in obs:
        idx.setdefault((o[2], o[3]), []).append(o)
    for v in idx.values():
        v.sort(key=lambda o: o[4])
    keys = {k: [o[4] for o in v] for k, v in idx.items()}
    matched = 0
    full_hold = 0
    qual: dict = {}
    for _tid, sym, side, ets, xts in trades:
        k = (sym, side)
        if k not in keys or ets is None:
            continue
        t_ms = float(ets) * 1000
        i = bisect.bisect_left(keys[k], t_ms - a.match_s * 1000)
        if i < len(keys[k]) and keys[k][i] <= t_ms + a.match_s * 1000:
            o = idx[k][i]
            matched += 1
            qual[o[6]] = qual.get(o[6], 0) + 1
            if xts is not None and o[5] >= (float(xts) - float(ets)) * 1000:
                full_hold += 1
    out["paired_within_s"] = a.match_s
    out["paired"] = matched
    out["paired_quality"] = qual
    out["paired_horizon_covers_hold"] = full_hold
    json.dump(out, sys.stdout, indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
