"""Read-only PAPER volume metrics for one bot PID and UTC window (run on the server).

Usage: ssh ... 'python3 - PID START_ISO END_ISO' < scripts/tools/paper_volume_window.py
Sources: /var/log/syslog + rotated syslog*.gz (only lines of PID), and
local_learning_storage/cache.sqlite closed_trades via mode=ro + query_only.
"""
import calendar, collections, glob, gzip, itertools, os, re, sqlite3, sys, time

pid, start, end = sys.argv[1], sys.argv[2], sys.argv[3]
tag = f"[{pid}]".encode()
pats = {k: k.encode() for k in (
    "Traceback", "interrupted", "TRADES_PAPER_WRITE_FAILED", "PAPER_TRADE_SAVED",
    "STONKFLY_DISABLED", "STONKFLY_SIGNAL", "real_orders=True")}
cnt = collections.Counter(); sym = collections.Counter(); cool = collections.Counter()
ticks, opened_sum = [], 0
s_b, e_b = start.encode(), end.encode()
files = sorted(glob.glob("/var/log/syslog*.gz"), reverse=True) + ["/var/log/syslog"]
s_epoch = calendar.timegm(time.strptime(start[:19], "%Y-%m-%dT%H:%M:%S"))
for f in files:
    if os.path.getmtime(f) < s_epoch:  # rotated (= content ended) before window
        continue
    op = gzip.open if f.endswith(".gz") else open
    with op(f, "rb") as fh:
        first = fh.readline()
        if first[:19] > e_b:  # file starts after window
            continue
        for line in itertools.chain([first], fh):
            if tag not in line:
                continue
            ts = line[:26]
            if ts < s_b or ts >= e_b:
                continue
            for k, p in pats.items():
                if p in line:
                    cnt[k] += 1
            if b"tick complete:" in line:
                ticks.append(calendar.timegm(time.strptime(line[:19].decode(), "%Y-%m-%dT%H:%M:%S")))
                m = re.search(rb"tick complete: (\d+) opened", line)
                opened_sum += int(m.group(1)) if m else 0
            elif b"[PAPER_ENTRY]" in line and b"P0_8_PLUS" in line:
                cnt["PAPER_ENTRY_P0_8_PLUS"] += 1
                m = re.search(rb"symbol=(\S+)", line)
                sym[m.group(1).decode() if m else "?"] += 1
            elif b"reason=symbol_cooldown" in line:
                m = re.search(rb"symbol=(\S+)", line)
                cool[m.group(1).decode() if m else "?"] += 1
ticks.sort()
gaps = sorted(b - a for a, b in zip(ticks, ticks[1:]))
pct = lambda q: gaps[min(len(gaps) - 1, int(q * len(gaps)))] if gaps else None
n_t = len(ticks); n_e = cnt["PAPER_ENTRY_P0_8_PLUS"]
print(f"window {start} .. {end} pid {pid}")
print(f"ticks {n_t}  opened(sum of tick lines) {opened_sum}  P0.8+ entries {n_e}  "
      f"entries/100 ticks {100.0 * n_e / n_t if n_t else float('nan'):.2f}")
print(f"tick gap s p50 {pct(0.5)} p99 {pct(0.99)} max {gaps[-1] if gaps else None}")
print("counts", dict(cnt))
print(f"symbol_cooldown rejections {sum(cool.values())}")
tot = sum(sym.values()) or 1
print("entry concentration top5", [(s, n, round(100.0 * n / tot, 1)) for s, n in sym.most_common(5)],
      "symbols", len(sym))

c = sqlite3.connect("file:/opt/cryptomaster/local_learning_storage/cache.sqlite?mode=ro", uri=True)
c.execute("PRAGMA query_only=ON")
s_ts = calendar.timegm(time.strptime(start[:19], "%Y-%m-%dT%H:%M:%S"))
e_ts = calendar.timegm(time.strptime(end[:19], "%Y-%m-%dT%H:%M:%S"))
row = c.execute(
    "select count(*), avg(pnl_pct)*100, avg(case when pnl_pct>0 then 1.0 else 0 end)*100 "
    "from closed_trades where paper_source='p0_8_plus_evidence_collection' and entry_ts>=? and entry_ts<?",
    (s_ts, e_ts)).fetchone()
print(f"closed P0.8+ by entry_ts: n {row[0]}  mean bps {row[1] if row[1] is None else round(row[1], 2)}  "
      f"WR % {row[2] if row[2] is None else round(row[2], 1)}")
