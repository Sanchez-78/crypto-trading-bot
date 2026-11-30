"""TRAIN-only search for ONE pre-entry exclusion rule that improves net P/L of the PAPER probe policy.

Read-only (SQLite mode=ro + query_only); streamed to the server:
``python3 -I -B - --db <cache.sqlite> --before <epoch_start_ts>``.
Uses ONLY trades with entry_ts AND exit_ts < --before (pre-epoch, outside the threshold measurement window). Never
reads the epoch, so the preregistered threshold rule and the later TEST/HOLDOUT stay untouched.

Protocol (rev. 2 after Codex audit 2026-11-30):
- Population: learning_source in the three *_paper_probe_v2 sources, predicted_net_edge_bps not null.
- Policy tags: both production prefixes `paper_source_learning_v1:` and `paper_source_learning_stonkfly_v1:`.
- Outcome: net bps = pnl_pct * 100 (after costs). Metric: mean net bps of the KEPT trades minus the baseline mean
  (per-trade quality of what is kept). Also reported: removed sum per original trade (the effect if freed slots
  were NOT refilled), which is not the decision metric because real slots are refilled.
- Candidate family (fixed): exclude one level of learning_source / symbol / side / regime / policy_action /
  UTC-hour block (6x4 h); or exclude trades below the FIT q20/q40 edge of policy_mean_net_bps, policy_n,
  policy_context_n, policy_probability, predicted_gross_move_bps, or the prediction reserve
  (predicted_gross_move_bps - predicted_net_edge_bps). predicted_net_edge_bps itself is left to the window rule.
- Chronological split: FIT = first 60 % by entry; VALIDATE starts >= 1 h after the last FIT entry; FIT trades must
  have exited before VALIDATE starts. Exactly ONE rule is selected on FIT only (largest FIT kept-minus-base with
  >= 50 excluded and >= 200 kept); VALIDATE is evaluated once for that rule, with a bootstrap over UTC days
  (B=2000, seed 7) of (kept mean - baseline mean). All other rules are reported descriptively only.
- Positive P/L for the goal needs the VALIDATE kept mean > 0 with the lower 95 % bound of the kept mean > 0.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
import time

SOURCES = ("trend_cost_aware_paper_probe_v2", "sideways_mean_reversion_paper_probe_v2",
           "volatility_breakout_paper_probe_v2")
TAG_PREFIXES = ("paper_source_learning_v1:", "paper_source_learning_stonkfly_v1:")
QUANT_KEYS = ("policy_mean", "policy_n", "policy_context_n", "policy_probability", "pgross", "pred_reserve")


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def load(db: str, before: float) -> tuple[list[dict], dict]:
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only=ON")
        rows = conn.execute(
            "SELECT entry_ts, exit_ts, symbol, side, regime, learning_source, pnl_pct, predicted_gross_move_bps, "
            "predicted_net_edge_bps, tags_json FROM closed_trades WHERE entry_ts < ? AND exit_ts < ? "
            "AND predicted_net_edge_bps IS NOT NULL AND learning_source IN (?,?,?) ORDER BY entry_ts",
            (before, before, *SOURCES)).fetchall()
    finally:
        conn.close()
    out, tagstat = [], {p: 0 for p in TAG_PREFIXES}
    tagstat["none"] = 0
    for ts, xts, sym, side, reg, src, pnl, pgross, pnet, tags in rows:
        if pnl is None or xts is None:
            continue
        pol, hit = {}, None
        try:
            for s in json.loads(tags or "[]"):
                if isinstance(s, str):
                    for p in TAG_PREFIXES:
                        if s.startswith(p):
                            pol, hit = json.loads(s[len(p):]), p
        except (ValueError, TypeError):
            pol, hit = {}, None
        tagstat[hit or "none"] += 1
        pg, pn = num(pgross), num(pnet)
        out.append({"ts": float(ts), "xts": float(xts), "day": time.strftime("%Y-%m-%d", time.gmtime(ts)),
                    "symbol": sym, "side": side, "regime": reg, "learning_source": src, "net": float(pnl) * 100,
                    "pgross": pg, "pred_reserve": (pg - pn) if pg is not None and pn is not None else None,
                    "policy_action": pol.get("policy_action"), "policy_mean": num(pol.get("policy_mean_net_bps")),
                    "policy_n": num(pol.get("policy_n")), "policy_context_n": num(pol.get("policy_context_n")),
                    "policy_probability": num(pol.get("policy_probability")),
                    "hour_block": f"h{int(time.gmtime(ts).tm_hour // 4) * 4:02d}"})
    return out, tagstat


def q(vals, p):
    s = sorted(v for v in vals if v is not None)
    return s[int(p * (len(s) - 1))] if s else None


def rules(fit: list[dict]) -> list:
    rs = []
    for key in ("learning_source", "symbol", "side", "regime", "policy_action", "hour_block"):
        for lvl in sorted({str(r[key]) for r in fit}):
            rs.append((f"exclude {key}={lvl}", lambda r, k=key, v=lvl: str(r[k]) == v))
    for key in QUANT_KEYS:
        for p in (0.2, 0.4):
            edge = q([r[key] for r in fit], p)
            if edge is not None:
                rs.append((f"exclude {key}<{edge:.4g} (fit q{int(p * 100)})",
                           lambda r, k=key, e=edge: r[k] is not None and r[k] < e))
    return rs


def effect(rows, excl):
    n = len(rows)
    removed = [r["net"] for r in rows if excl(r)]
    kept = [r["net"] for r in rows if not excl(r)]
    base = sum(r["net"] for r in rows) / n if n else 0.0
    km = sum(kept) / len(kept) if kept else None
    return {"n": n, "excluded": len(removed), "kept": len(kept), "base_mean": round(base, 3),
            "kept_mean": round(km, 3) if km is not None else None,
            "kept_minus_base": round(km - base, 3) if km is not None else None,
            "removed_sum_per_orig_trade": round(-sum(removed) / n, 3) if n else None}


def boot(rows, excl, b=2000, seed=7):
    days: dict = {}
    for r in rows:
        days.setdefault(r["day"], []).append(r)
    keys = sorted(days)
    rnd = random.Random(seed)
    diff, kmean = [], []
    for _ in range(b):
        pick = [days[rnd.choice(keys)] for _ in keys]
        allv = [r["net"] for d in pick for r in d]
        kept = [r["net"] for d in pick for r in d if not excl(r)]
        if kept and allv:
            diff.append(sum(kept) / len(kept) - sum(allv) / len(allv))
            kmean.append(sum(kept) / len(kept))
    diff.sort()
    kmean.sort()

    def ci(v):
        return [round(v[int(0.025 * len(v))], 3), round(v[int(0.975 * len(v))], 3)]
    return {"kept_minus_base_ci95": ci(diff), "kept_mean_ci95": ci(kmean), "days": len(keys)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--before", type=float, required=True)
    a = ap.parse_args(argv)
    rows, tagstat = load(a.db, a.before)
    cut = int(len(rows) * 0.6)
    val_start = rows[cut - 1]["ts"] + 3600
    fit = [r for r in rows[:cut] if r["xts"] < val_start]
    val = [r for r in rows[cut:] if r["ts"] >= val_start]
    out = {"n": len(rows), "tag_prefix_counts": tagstat,
           "fit": {"n": len(fit), "dropped_exit_after_val_start": cut - len(fit), "from": fit[0]["day"],
                   "to": fit[-1]["day"]},
           "validate": {"n": len(val), "from": val[0]["day"], "to": val[-1]["day"]},
           "base_fit_mean": round(sum(r["net"] for r in fit) / len(fit), 3),
           "base_val_mean": round(sum(r["net"] for r in val) / len(val), 3), "rules": []}
    best = None
    for name, ex in rules(fit):
        ef = effect(fit, ex)
        out["rules"].append({"rule": name, "fit": ef, "validate_descriptive": effect(val, ex)})
        if ef["excluded"] >= 50 and ef["kept"] >= 200 and ef["kept_minus_base"] is not None:
            if best is None or ef["kept_minus_base"] > best[2]["kept_minus_base"]:
                best = (name, ex, ef)
    if best is not None:
        name, ex, ef = best
        ev = effect(val, ex)
        out["selected_on_fit"] = {"rule": name, "fit": ef, "validate": ev, "validate_boot": boot(val, ex)}
    by_action: dict = {}
    for part, rs in (("fit", fit), ("validate", val)):
        for r in rs:
            g = by_action.setdefault(part, {}).setdefault(str(r["policy_action"]), [0, 0.0])
            g[0] += 1
            g[1] += r["net"]
    out["policy_action_n_mean"] = {p: {k: [v[0], round(v[1] / v[0], 2)] for k, v in d.items()}
                                   for p, d in by_action.items()}
    json.dump(out, sys.stdout, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
