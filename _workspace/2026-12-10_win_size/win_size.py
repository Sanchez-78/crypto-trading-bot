"""Why are winning trades small? Read-only on a verified backup copy (mode=ro, query_only).
usage: python -I win_size.py <cache.sqlite copy> <since_entry_ts>"""
import sqlite3, statistics as st, sys
from collections import defaultdict

c = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True)
c.execute("PRAGMA query_only=ON")
rows = c.execute(
    "SELECT exit_reason, pnl_pct, mfe_gross_bps, mae_gross_bps, time_to_mfe_ms, entry_ts, exit_ts, tp_sl_profile, "
    "learning_source FROM closed_trades WHERE paper_source='p0_8_plus_evidence_collection' AND entry_ts>=? "
    "AND learning_source LIKE '%probe_v2'", (float(sys.argv[2]),)).fetchall()
T = [dict(er=r[0], net=float(r[1]) * 100, mfe=r[2], mae=r[3], tmfe=r[4], hold=r[6] - r[5], src=r[8]) for r in rows]
COST = 9.0


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))] if v else float("nan")


win = [t for t in T if t["net"] > 0]
loss = [t for t in T if t["net"] < 0]
print("n=%d  win=%d (%.1f %%)  avg win %.1f  avg loss %.1f  payoff %.2f  mean %.2f bps"
      % (len(T), len(win), 100 * len(win) / len(T), st.mean(t["net"] for t in win), st.mean(t["net"] for t in loss),
         -st.mean(t["net"] for t in win) / st.mean(t["net"] for t in loss), st.mean(t["net"] for t in T)))
print("win net quantiles p25/p50/p75/p90: %.1f / %.1f / %.1f / %.1f" % tuple(q([t["net"] for t in win], p) for p in (.25, .5, .75, .9)))

print("\nexit reason      n   mean_net  mean_mfe  captured(net+cost)/mfe  med_hold_min")
by = defaultdict(list)
for t in T:
    by[t["er"]].append(t)
for er, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
    m = [t for t in v if t["mfe"] is not None and t["mfe"] > 0]
    cap = st.mean((t["net"] + COST) / t["mfe"] for t in m) if m else float("nan")
    print("%-22s %5d %8.1f %8.1f %10.2f %10.1f" % (er, len(v), st.mean(t["net"] for t in v),
          st.mean(t["mfe"] for t in m) if m else float("nan"), cap, st.median(t["hold"] for t in v) / 60))

# give-back: trades that were well in profit but ended <= 0
print("\nMFE bucket (gross bps)   n   ended<=0   mean_net   mean_mfe")
for lo, hi in ((10, 20), (20, 30), (30, 40), (40, 60), (60, 1e9)):
    v = [t for t in T if t["mfe"] is not None and lo <= t["mfe"] < hi]
    if v:
        print("%4d-%-6s %10d %9.1f%% %9.1f %9.1f" % (lo, "" if hi > 1e8 else int(hi), len(v),
              100 * sum(t["net"] <= 0 for t in v) / len(v), st.mean(t["net"] for t in v), st.mean(t["mfe"] for t in v)))

# how far do moves go at all: MFE vs |MAE| symmetry
mfe = [t["mfe"] for t in T if t["mfe"] is not None]
mae = [-t["mae"] for t in T if t["mae"] is not None]
print("\nMFE  p50/p75/p90/p95: %.1f / %.1f / %.1f / %.1f" % tuple(q(mfe, p) for p in (.5, .75, .9, .95)))
print("|MAE| p50/p75/p90/p95: %.1f / %.1f / %.1f / %.1f" % tuple(q(mae, p) for p in (.5, .75, .9, .95)))
for x in (40, 60, 80, 100, 150):
    print("MFE>=%3d: %5.1f %%   |MAE|>=%3d: %5.1f %%" % (x, 100 * sum(v >= x for v in mfe) / len(mfe),
                                                       x, 100 * sum(v >= x for v in mae) / len(mae)))
