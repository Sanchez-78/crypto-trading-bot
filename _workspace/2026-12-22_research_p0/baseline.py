"""Read-only P0 baseline from cache.sqlite closed_trades (mode=ro, query_only). Usage: python3 - DAYS"""
import sqlite3, sys, time, statistics, collections, math
days = int(sys.argv[1]) if len(sys.argv) > 1 else 7
c = sqlite3.connect("file:/opt/cryptomaster/local_learning_storage/cache.sqlite?mode=ro", uri=True, timeout=2)
c.execute("PRAGMA query_only=ON")
cols = [r[1] for r in c.execute("pragma table_info(closed_trades)")]
print("columns", cols)
now = time.time(); A = now - days * 86400
want = [x for x in ("trade_id", "symbol", "side", "regime", "paper_source", "learning_source", "exit_reason",
                    "entry_ts", "exit_ts", "pnl_pct", "net_pnl_pct", "gross_pnl_pct", "fee_pct", "tp_sl_profile") if x in cols]
rows = [dict(zip(want, r)) for r in c.execute(f"select {','.join(want)} from closed_trades where exit_ts>=?", (A,))]
print(f"window last {days} d, closed {len(rows)}, dup trade_id {len(rows)-len({r['trade_id'] for r in rows})}")
def stats(rs, key="pnl_pct"):
    v = [r[key] for r in rs if r.get(key) is not None]
    if not v: return "n 0"
    bps = [x * 100 for x in v]  # pnl_pct is percent -> bps
    w = [x for x in bps if x > 0]; l = [x for x in bps if x <= 0]
    pf = sum(w) / -sum(l) if l and sum(l) < 0 else float("inf")
    eq = 0; peak = 0; dd = 0
    for x in bps: eq += x; peak = max(peak, eq); dd = max(dd, peak - eq)
    se = statistics.pstdev(bps) / math.sqrt(len(bps)) if len(bps) > 1 else float("nan")
    return f"n {len(v)} mean {statistics.mean(bps):.2f}±{1.96*se:.2f} bps WR {100*len(w)/len(v):.1f}% PF {pf:.2f} sum {sum(bps):.0f} maxDD {dd:.0f} bps"
rows.sort(key=lambda r: r["exit_ts"])
print("ALL", stats(rows))
for key in ("paper_source", "learning_source", "symbol", "regime", "side", "exit_reason"):
    if key not in want: continue
    g = collections.defaultdict(list)
    for r in rows: g[r[key]].append(r)
    print(f"-- by {key}")
    for k, rs in sorted(g.items(), key=lambda kv: -len(kv[1]))[:10]: print(f"   {k}: {stats(rs)}")
h = sorted(r["exit_ts"] - r["entry_ts"] for r in rows if r.get("entry_ts"))
if h: print("hold s p10/p50/p90/max", [round(h[int(q*(len(h)-1))]) for q in (0.1, 0.5, 0.9, 1.0)])
per_day = collections.Counter(time.strftime("%m-%d", time.gmtime(r["exit_ts"])) for r in rows)
print("closed per UTC day", dict(sorted(per_day.items())))
