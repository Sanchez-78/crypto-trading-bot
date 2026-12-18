"""Read-only extras for the LINK 24 h eval (run on server): decisions per symbol/code,
learning-rejection reasons, buy_enforcement blocks, LINK opens. Usage: python3 - PID START END"""
import calendar, collections, glob, gzip, itertools, os, re, sys, time
pid, start, end = sys.argv[1:4]
tag = f"[{pid}]".encode(); s_b, e_b = start.encode(), end.encode()
s_epoch = calendar.timegm(time.strptime(start[:19], "%Y-%m-%dT%H:%M:%S"))
dec = collections.Counter(); reasons = collections.Counter(); blocked = collections.Counter()
link_entries = 0
for f in sorted(glob.glob("/var/log/syslog*.gz"), reverse=True) + ["/var/log/syslog"]:
    if os.path.getmtime(f) < s_epoch:
        continue
    with (gzip.open if f.endswith(".gz") else open)(f, "rb") as fh:
        first = fh.readline()
        if first[:19] > e_b:
            continue
        for line in itertools.chain([first], fh):
            if tag not in line or not (s_b <= line[:26] < e_b):
                continue
            if b"[P0_8_PLUS_LIVE] " in line and b" code=" in line:
                m = re.search(rb"\] (\S+) (\S+) (BUY|SELL) .* code=(\S+)", line)
                if m:
                    dec[(m.group(1).decode(), m.group(4).decode())] += 1
                    if m.group(4) == b"P0_REJECT_PAPER_LEARNING":
                        r = re.search(rb"reason='([^']*)", line)
                        r = r.group(1).decode() if r else "?"
                        r = re.sub(r" n=\d+ p=[\d.]+", "", r)
                        r = re.sub(r"error=(\w+).*?site=(\S+)", r"error=\1 site=\2", r)
                        reasons[r[:120]] += 1
            elif b"[P0_8_PLUS_LIVE_OPEN]" in line and b"status=blocked" in line:
                m = re.search(rb"\] (\S+) .*reason=(\S+)", line)
                blocked[(m.group(1).decode(), m.group(2).decode()) if m else "?"] += 1
            elif b"[PAPER_ENTRY]" in line and b"P0_8_PLUS" in line and b"symbol=LINKUSDT" in line:
                link_entries += 1
print(f"window {start}..{end} pid {pid}")
codes = collections.Counter(); per_sym = collections.defaultdict(collections.Counter)
for (s, c), n in dec.items(): codes[c] += n; per_sym[s][c] += n
print("codes", dict(codes.most_common()))
for s in sorted(per_sym): print(" ", s, dict(per_sym[s].most_common()))
print("learning reject reasons", reasons.most_common(10))
print("executor blocked", blocked.most_common(12))
print("LINK P0.8+ entries", link_entries)
