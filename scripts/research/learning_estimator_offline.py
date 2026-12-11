import csv
import json
import math
import random
import sqlite3
from collections import defaultdict
from functools import cache
from itertools import groupby
from pathlib import Path
from statistics import correlation, mean, median

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "_workspace/2026-12-10_win_size/trades.csv"
DB = Path("C:/Projects/_backups/cryptomaster_learning/20261210_1209/"
          "local_learning_storage__cache.sqlite")
MODELS = [(500, 16, 5, "net"), (None, 16, 5, "net"), (None, 64, 5, "net"),
          (None, 64, 20, "net"), (None, 64, 20, "gross")]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load():
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        trades = list(csv.DictReader(f))
    ids = {r["trade_id"]: r for r in trades}
    require(len(ids) == len(trades) and ids, "Duplicitní nebo prázdné CSV")
    history = defaultdict(list)
    days = defaultdict(list)
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA temp_store=MEMORY")
        con.execute("PRAGMA query_only=ON")
        sql = """SELECT trade_id, learning_source, side, entry_ts, exit_ts,
                        entry_price, exit_price, pnl_pct, tags_json FROM closed_trades
                 WHERE paper_source=? ORDER BY exit_ts, trade_id"""
        for tid, source, side, entry, end, p, q, pct, raw in con.execute(
                sql, ("p0_8_plus_evidence_collection",)):
            tags = [t for t in json.loads(raw or "[]") if t.startswith("paper_source_learning_")]
            require(len(tags) <= 1, "Nejednoznačný tag")
            meta = json.loads(tags[0].partition(":")[2]) if tags else {}
            cohort, ctx = meta.get("policy_cohort"), meta.get("policy_context")
            gross = net = None
            if meta:
                require(side in ("BUY", "SELL") and 0 < p and 0 < q and entry <= end
                        and meta["policy_last_close_ms"] <= round(entry * 1000)
                        and meta["policy_action"] != "HOLD", tid)
                gross = (1 if side == "BUY" else -1) * 10000 * (q / p - 1)
                net = pct * 100
                require(all(map(math.isfinite, (gross, net, meta["policy_mean_net_bps"]))), tid)
            history[source].append((end, cohort, ctx, net, gross))
            if tid in ids:
                r = ids.pop(tid)
                require(meta.get("policy_action") == "CONTROL" and meta["policy_probability"] == 1
                        and (source, side) == (r["learning_source"], r["side"])
                        and all(float(r[k]) == v for k, v in zip(
                            ("entry_ts", "exit_ts", "entry_price", "exit_price", "pnl_pct"),
                            (entry, end, p, q, pct))), tid)
                days[int(entry // 86400)].append(
                    (source, cohort, ctx, meta["policy_mean_net_bps"], gross, net))
    finally:
        con.close()
    require(not ids, "Chybějící spojení s DB")
    return history, days


def estimate(rows, cohort, ctx, model):
    limit, half, strength, target = model
    groups = [[0., 0., 1.], [0., 0., 1.]]
    decay = 2 ** (-1 / half)
    for _, c, key, net, gross in reversed(rows[-limit:] if limit else rows):
        if c == cohort:
            g = groups[int(key == ctx)]
            g[0] += g[2] * (gross if target == "gross" else net)
            g[1] += g[2]
            g[2] *= decay
    prior, own = groups
    return (own[0] + strength * prior[0] / (prior[1] or 1)) / (own[1] + strength)


def ranks(values):
    out = [0.] * len(values)
    pos = 0
    ordered = sorted(range(len(values)), key=values.__getitem__)
    for _, group in groupby(ordered, values.__getitem__):
        indices = list(group)
        for i in indices:
            out[i] = pos + (len(indices) - 1) / 2
        pos += len(indices)
    return out


def evaluate(history, days, model):
    daily = []
    threshold = None
    for day, trades in sorted(days.items()):
        past = {s: [r for r in rows if r[0] < day * 86400] for s, rows in history.items()}

        @cache
        def score(s, c, k):
            return estimate(past[s], c, k, model)

        scores = [live if model is None else score(s, c, k) for s, c, k, live, _, _ in trades]
        if threshold is not None:
            gross = [t[-2] for t in trades]
            selected = [t[-1] for t, x in zip(trades, scores) if x > threshold]
            ic = (correlation(ranks(scores), ranks(gross))
                  if min(len(set(scores)), len(set(gross))) > 1 else 0.)
            require(selected, "Prázdná denní selekce")
            daily.append((ic, mean(selected) - mean(t[-1] for t in trades)))
        threshold = median(scores)
    return daily


def main():
    history, days = load()
    require(len(days) >= 15 and max(days) - min(days) + 1 == len(days), "Neúplné denní bloky")
    for model in [None, *MODELS]:
        daily = evaluate(history, days, model)
        ic, lift = zip(*daily)
        print(model, "IC", mean(ic), "delta_net_bps", mean(lift))

    rng = random.Random(20261211)
    n = len(ic)
    draws = []
    for _ in range(20000):
        starts = rng.choices(range(n), k=(n + 1) // 2)
        draws.append(mean([ic[(i + j) % n] for i in starts for j in (0, 1)][:n]))
    lower = sorted(draws)[199]
    halves = (mean(lift[:n // 2]), mean(lift[n // 2:]))
    print("GO" if mean(ic) > .08 and lower > 0 and min(halves) > 0 else "STOP",
          "IC_lower_99", lower, "lift_halves_bps", halves)


if __name__ == "__main__":
    main()
