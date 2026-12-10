"""Walk-forward check: would past-only context selection have made money? Read-only on a backup copy."""
import json, math, sqlite3, sys
from collections import defaultdict

db, since = sys.argv[1], float(sys.argv[2])
c = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
c.execute("PRAGMA query_only=ON")
rows = c.execute(
    "SELECT trade_id,symbol,side,regime,tp_sl_profile,entry_ts,exit_ts,pnl_pct,learning_source,tags_json,exit_reason "
    "FROM closed_trades WHERE paper_source='p0_8_plus_evidence_collection' AND entry_ts>=? ORDER BY entry_ts", (since,)
).fetchall()
T = []
for tid, sym, side, reg, prof, en, ex, pnl, src, tags, er in rows:
    try:
        net = float(pnl) * 100  # pnl_pct is percent
    except Exception:
        continue
    T.append(dict(tid=tid, sym=sym, side=side, reg=reg, src=src, en=en, ex=ex, net=net, er=er,
                  hour=int(en // 3600) % 24))
print("n", len(T), "mean net bps %.2f" % (sum(t["net"] for t in T) / len(T)))
# sanity: pnl units
print("sample net", [round(t["net"], 1) for t in T[:5]])

def wf(keyf, min_n, thr, halflife=None):
    """Only past closes (ex < this entry) of the same key; admit if mean > thr with n >= min_n."""
    hist = defaultdict(list)
    closed = sorted(T, key=lambda t: t["ex"])
    j = 0
    sel = []
    for t in T:
        while j < len(closed) and closed[j]["ex"] < t["en"]:
            hist[keyf(closed[j])].append(closed[j]["net"]); j += 1
        h = hist[keyf(t)]
        if len(h) >= min_n:
            vals = h[-halflife:] if halflife else h
            if sum(vals) / len(vals) > thr:
                sel.append(t["net"])
    if not sel:
        return "n=0"
    m = sum(sel) / len(sel)
    sd = math.sqrt(sum((x - m) ** 2 for x in sel) / max(1, len(sel) - 1))
    return "n=%d mean=%.2f se=%.2f win=%.2f" % (len(sel), m, sd / math.sqrt(len(sel)),
                                                  sum(1 for x in sel if x > 0) / len(sel))

keys = {
    "ctx(src,sym,reg,side)": lambda t: (t["src"], t["sym"], t["reg"], t["side"]),
    "src,sym,side": lambda t: (t["src"], t["sym"], t["side"]),
    "src,hour": lambda t: (t["src"], t["hour"]),
    "sym,side,hour": lambda t: (t["sym"], t["side"], t["hour"]),
}
for name, kf in keys.items():
    for min_n, thr, hl in ((20, 0, None), (30, 0, 100), (50, 3, None), (30, -3, 50)):
        print("%-22s min_n=%3d thr=%3d last=%s -> %s" % (name, min_n, thr, hl, wf(kf, min_n, thr, hl)))

# exit reason and source x side summary
agg = defaultdict(list)
for t in T:
    agg[(t["src"], t["side"])].append(t["net"])
for k, v in sorted(agg.items()):
    print("%-45s n=%5d mean=%.2f" % (k, len(v), sum(v) / len(v)))
