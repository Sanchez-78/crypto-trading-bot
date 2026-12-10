"""Public Binance USDM 1m klines for the epoch (no keys, no account). Output: klines/<SYM>.json [[open_ms,o,h,l,c],...]
usage: python -I fetch_klines.py <out_dir> <start_ms> <end_ms>"""
import json, os, sys, time, urllib.request

SYMS = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT")
out, start, end = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
os.makedirs(out, exist_ok=True)
for s in SYMS:
    rows, t = [], start
    while t < end:
        url = "https://fapi.binance.com/fapi/v1/klines?symbol=%s&interval=1m&limit=1500&startTime=%d" % (s, t)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-client"}), timeout=30) as r:
            k = json.load(r)
        if not k:
            break
        rows += [[x[0], float(x[1]), float(x[2]), float(x[3]), float(x[4])] for x in k]
        t = k[-1][0] + 60_000
        time.sleep(0.15)
    with open(os.path.join(out, s + ".json"), "w") as fh:
        json.dump(rows, fh)
    print(s, len(rows))
