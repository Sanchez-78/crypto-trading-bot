### FILE: scripts/research/momentum_data.py

```python
"""Stažení a ověření dat Binance USDⓈ-M pro preregistraci 2026-12-11.

Historická evidence patří do C:/Projects/_data/binance_um/evidence/.

YYYY-MM.json má jednu ze dvou podob:
  {"snapshot": <source>}
  {"at_ms": <měsíční hranice UTC>, "complete": true,
   "sources": [<source>, ...], "symbols": [<řádky exchangeInfo>, ...]}

source = {"url": <oficiální URL Binance>, "file": <soubor vůči evidence/>,
          "sha256": <SHA-256 souboru>}.
U snímku se kontroluje serverTime. Druhá podoba je doložená rekonstrukce
z oznámení, včetně zalistování, pozastavení a ukončení. complete=true označuje
úplný historický seznam. Přepis oznámení připravuje a ověřuje člověk.

Nepovinný settlements.json obsahuje seznam:
  [{"symbol": ..., "time_ms": ..., "price": ..., "sources": [<source>]}]
Pro funding pouze z REST lze doložit celý měsíční kalendář souborem
funding/SYMBOL/YYYY-MM.json s poli times_ms a sources.
"""
import argparse
import calendar
import csv
import hashlib
import io
import json
import math
import re
import sys
import time
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path("C:/Projects/_data/binance_um")
H = 3_600_000
D = 24 * H
VISION = "https://data.binance.vision/"
INDEX = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
API = "https://fapi.binance.com/fapi/v1/"
M = {}


class Missing(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise Missing(msg)


@lru_cache(maxsize=64)
def month(i):
    y, m = divmod(2021 * 12 + i, 12)
    return calendar.timegm((y, m + 1, 1, 0, 0, 0)) * 1000


def label(t, fmt="%Y-%m"):
    return datetime.fromtimestamp(t / 1000, timezone.utc).strftime(fmt)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def encode(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def put(p, b):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    tmp.write_bytes(b)
    tmp.replace(p)


def record(rel, b, origin):
    M["files"][rel] = {"sha256": digest(b), "bytes": len(b), "source": origin}


def save(rel, obj):
    b = encode(obj)
    put(ROOT / rel, b)
    record(rel, b, "normalized-v1")


def evidence(rel):
    p = (ROOT / "evidence" / rel).resolve()
    need(p.is_relative_to((ROOT / "evidence").resolve()), "Cesta mimo evidence")
    need(p.is_file(), f"Chybí historický doklad {rel}")
    b = p.read_bytes()
    record(p.relative_to(ROOT.resolve()).as_posix(), b, "historická evidence")
    return b


def proof(src):
    host = urlsplit(src["url"])
    need(host.scheme == "https" and
         (host.hostname == "binance.com" or (host.hostname or "").endswith(".binance.com")),
         "Chybí odkaz na oficiální doklad Binance")
    b = evidence(src["file"])
    need(digest(b) == src["sha256"], f"Nesouhlasí doklad {src['file']}")
    return b


def proofs(obj):
    need(obj["sources"], "Chybí dobový pramen")
    for src in obj["sources"]:
        proof(src)


class Client:
    def __init__(self):
        self.last = 0.0

    def get(self, url, *, optional=False, cache=True):
        key = digest(url.encode())
        rel = f"raw/{key[:2]}/{key}"
        path = ROOT / rel
        stamp = path.with_suffix(".sha256")
        if cache and path.is_file() and stamp.is_file():
            b = path.read_bytes()
            if digest(b) == stamp.read_text("ascii"):
                record(rel, b, url)
                return b

        for attempt in range(7):
            time.sleep(max(0, self.last + 0.21 - time.monotonic()))
            self.last = time.monotonic()
            delay = 2 ** attempt
            try:
                req = Request(url, headers={"User-Agent": "research-client"})
                with urlopen(req, timeout=60) as response:
                    b = response.read()
                break
            except HTTPError as exc:
                if optional and exc.code == 404:
                    return None
                if exc.code not in (408, 418, 429, 500, 502, 503, 504):
                    raise
                wait = exc.headers.get("Retry-After", "")
                if wait.isdecimal():
                    delay = max(delay, int(wait))
                if attempt == 6:
                    raise
            except (URLError, OSError, HTTPException):
                if attempt == 6:
                    raise
            time.sleep(delay)

        put(path, b)
        put(stamp, digest(b).encode())
        record(rel, b, url)
        return b

    def api(self, endpoint, **params):
        return json.loads(self.get(API + endpoint + "?" + urlencode(params)))

    def listing(self, prefix, folders=False):
        params = {"list-type": "2", "prefix": prefix}
        if folders:
            params["delimiter"] = "/"
        seen = set()
        while True:
            tree = ElementTree.fromstring(self.get(INDEX + "?" + urlencode(params)))
            query = "{*}CommonPrefixes/{*}Prefix" if folders else "{*}Contents/{*}Key"
            yield from (e.text for e in tree.findall(query))
            if tree.findtext("{*}IsTruncated") == "false":
                return
            token = tree.findtext("{*}NextContinuationToken")
            need(token and token not in seen, "Neúplná stránka indexu Vision")
            seen.add(token)
            params["continuation-token"] = token

    def archive(self, key):
        url = VISION + quote(key)
        chk = self.get(url + ".CHECKSUM", optional=True)
        need(chk is not None, f"Chybí CHECKSUM {key}")
        fields = chk.decode("ascii").strip().split()
        need(len(fields) == 2 and fields[1].lstrip("*") == key.split("/")[-1]
             and re.fullmatch("[0-9a-fA-F]{64}", fields[0]), f"Vadný CHECKSUM {key}")
        b = self.get(url)
        if digest(b) != fields[0].lower():
            b = self.get(url, cache=False)
        need(digest(b) == fields[0].lower(), f"SHA-256 {key}")
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            names = z.namelist()
            need(len(names) == 1 and names[0].endswith(".csv"), f"Obsah ZIP {key}")
            with z.open(names[0]) as raw:
                yield from csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig"))


C = Client()


@lru_cache(maxsize=1024)
def keys(period, kind, symbol, interval):
    prefix = f"data/futures/um/{period}/{kind}/{symbol}/"
    if interval:
        prefix += interval + "/"
    return frozenset(k for k in C.listing(prefix) if k.endswith(".zip"))


def archives(kind, symbol, interval, i):
    ym = label(month(i))
    name = "-".join((symbol, interval or kind, ym))
    monthly = keys("monthly", kind, symbol, interval)
    hits = sorted(k for k in monthly if k.endswith("/" + name + ".zip"))
    if hits:
        return hits
    return sorted(k for k in keys("daily", kind, symbol, interval)
                  if k.rsplit("/", 1)[1].startswith(name + "-"))


def add(rows, t, value, ctx):
    if t in rows:
        M["duplicates"].append([ctx, t])
        need(rows[t] == value, f"Rozporná duplicita {ctx} {t}")
    rows[t] = value


def num(x, positive=False):
    a = float(x)
    need(math.isfinite(a) and (not positive or a > 0), f"Neplatná hodnota {x}")
    return a


def bar(row, step):
    t = int(row[0])
    need(t % step == 0 and int(row[6]) == t + step - 1, f"Čas svíčky {t}")
    vol = Decimal(str(row[7]))
    need(vol.is_finite() and vol >= 0, f"Obrat {t}")
    return t, (num(row[1], True), num(row[4], True), str(vol))


@lru_cache(maxsize=192)
def bars(symbol, interval, i):
    rows = {}
    step = D if interval == "1d" else H
    for key in archives("klines", symbol, interval, i):
        for r in C.archive(key):
            if r and r[0].lower() in ("open_time", "open time", "opentime"):
                continue
            t, v = bar(r, step)
            need(month(i) <= t < month(i+1), f"Měsíc svíčky {key}")
            add(rows, t, v, key)
    return rows


def series(s, interval, lo, hi, i):
    step = D if interval == "1d" else H
    result = {}
    for j in range(i - 2, i + 2):
        if month(j) < hi and lo < month(j + 1):
            result.update((t, v) for t, v in bars(s, interval, j).items() if lo <= t < hi)
    t = lo
    while t < hi:
        if t in result:
            t += step
            continue
        end = t + step
        while end < hi and end not in result and end - t < 499 * step:
            end += step
        gap = [s, interval, t, end, "nevyřešeno"]
        M["gaps"].append(gap)
        data = C.api("klines", symbol=s, interval=interval, startTime=t,
                     endTime=end-1, limit=499)
        for r in data:
            u, v = bar(r, step)
            need(t <= u < end, f"REST mimo mezeru {s}")
            add(result, u, v, f"REST {s} {interval}")
        need(all(u in result for u in range(t, end, step)), f"Mezera {s} {interval} {t}")
        gap[-1] = "doplněno REST"
        t = end
    return result


def members(i, delivery):
    a = month(i)
    doc = json.loads(evidence(label(a) + ".json"))
    if "snapshot" in doc:
        snap = json.loads(proof(doc["snapshot"]))
        need(snap["serverTime"] == a, "Snímek není k měsíční hranici")
        records = snap["symbols"]
    else:
        proofs(doc)
        need(doc["at_ms"] == a and doc["complete"] is True, "Neúplná rekonstrukce statusu")
        records = doc["symbols"]

    seen = set()
    eligible = []
    for r in records:
        s = r["symbol"]
        need(s not in seen, f"Dvojí status {s}")
        seen.add(s)
        if (r["quoteAsset"], r["contractType"], r["status"]) == ("USDT", "PERPETUAL", "TRADING"):
            if int(r["onboardDate"]) <= a - 30 * D:
                eligible.append(s)
    return sorted(eligible)


def choose(volumes):
    need(len(volumes) >= 30, "Méně než 30 způsobilých kontraktů")
    return sorted(volumes, key=lambda s: (-volumes[s], s))[:30]


def settlements():
    if not (ROOT / "evidence/settlements.json").exists():
        return {}
    out = {}
    for r in json.loads(evidence("settlements.json")):
        proofs(r)
        s = r["symbol"]
        need(s not in out, f"Nejednoznačné vypořádání {s}")
        out[s] = [int(r["time_ms"]), num(r["price"], True)]
    return out


@lru_cache(maxsize=12)
def mark_opens(s, i, interval):
    rows = {}
    step = H if interval == "1h" else 60000
    for key in archives("markPriceKlines", s, interval, i):
        for r in C.archive(key):
            if r and r[0].lower() in ("open_time", "open time", "opentime"):
                continue
            t = int(r[0])
            need(month(i) <= t < month(i+1) and t % step == 0, f"Čas mark {key}")
            add(rows, t, num(r[1], True), key)
    return rows


def mark(s, t, i):
    minute = t // 60000 * 60000
    interval = "1h" if minute % H == 0 else "1m"
    p = mark_opens(s, i, interval).get(minute)
    if p is not None:
        M["deviations"].append([s, t, f"Vision mark open {interval}", minute])
        return p
    for endpoint in ("markPriceKlines", "klines"):
        try:
            rows = C.api(endpoint, symbol=s, interval="1m", startTime=minute,
                         endTime=minute+59999, limit=1)
        except HTTPError as e:
            if e.code not in (400, 404):
                raise
            rows = []
        if rows and int(rows[0][0]) == minute:
            M["deviations"].append([s, t, endpoint, "open 1m", minute])
            return num(rows[0][1], True)
    raise Missing(f"Chybí cena pro funding {s} {t}")


def funding(s, i, start, end, keep_until=None):
    lo, hi = month(i), month(i+1)
    hist = {}
    for key in archives("fundingRate", s, "", i):
        for r in C.archive(key):
            if r and r[0].lower() == "calc_time":
                continue
            t = int(r[0])
            iv = int(r[1])
            need(lo <= t < hi and 0 < iv <= 24, f"Fundingový interval {key}")
            add(hist, t // H, (t, iv, num(r[2])), key)

    api = {}
    cursor = lo
    while cursor < hi:
        try:
            page = C.api("fundingRate", symbol=s, startTime=cursor, endTime=hi-1, limit=1000)
        except HTTPError as e:
            if e.code not in (400, 403, 404, 451) or not hist:
                raise
            break
        if not page:
            break
        last = cursor - 1
        for r in page:
            t = int(r["fundingTime"])
            need(r["symbol"] == s and cursor <= t < hi and t >= last, f"Funding REST {s}")
            p = r.get("markPrice")
            price = num(p, True) if p and num(p) != 0 else None
            add(api, t // H, (t, num(r["fundingRate"]), price), f"REST funding {s}")
            last = t
        cursor = last + 1
        if len(page) < 1000:
            break

    if hist:
        first = start // H
        need(first in hist, f"Nedoložený počáteční funding {s} {start}")
        previous = first
        for h, (_, iv, _) in sorted(hist.items()):
            if h < first:
                previous = h
                continue
            if h * H > end:
                break
            need(h == first or h - previous == iv, f"Vynechaný funding {s} {h}")
            previous = h
        need(end < (previous + hist[previous][1]) * H, f"Chybí koncový funding {s}")
        need(all(h in hist for h in api if start <= api[h][0] <= end),
             f"Nesouhlas kalendáře REST/Vision {s}")
    else:
        ev = json.loads(evidence(f"funding/{s}/{label(lo)}.json"))
        proofs(ev)
        expected = [int(t) for t in ev["times_ms"] if start <= int(t) <= end]
        need(sorted(expected) == sorted(t for t, _, _ in api.values() if start <= t <= end),
             f"Nedoložená úplnost fundingu {s}")

    out = []
    for h in sorted(hist.keys() | api.keys()):
        if h in api:
            t, rate, p = api[h]
            if h in hist:
                at, _, ar = hist[h]
                need(abs(at-t) < 60000 and math.isclose(rate, ar, abs_tol=1e-12),
                     f"Rozpor fundingu {s} {t}")
        else:
            t, _, rate = hist[h]
            p = None
        if start <= t <= end and (keep_until is None or t <= keep_until):
            out.append([t, rate, p if p is not None else mark(s, t, i)])
    return out


def collect(i, catalogue, delivery):
    a, b = month(i), month(i+1)
    volumes = {}
    for s in members(i, delivery):
        if s not in catalogue:
            M["symbols_without_data"].append([label(a), s])
            raise Missing(f"{s} chybí v historickém indexu")
        daily = series(s, "1d", a-30*D, a, i)
        volumes[s] = str(sum(Decimal(r[2]) for r in daily.values()))
    selected = choose({s: Decimal(v) for s, v in volumes.items()})
    payload = {"turnover": volumes, "selected": selected, "markets": {}}

    for s in sorted(set(selected) | {"BTCUSDT"}):
        event = delivery.get(s)
        if event:
            need(event[0] > a or s not in selected, f"Status po vypořádání {s}")
        stop = min(b, event[0]) if event else b
        high = stop // H * H + H
        if event and stop == event[0] and stop % H == 0:
            high -= H
        low = a - (31 if s == "BTCUSDT" else 13) * D
        rows = series(s, "1h", low, high, i)
        f = funding(s, i, a, min(b-1, stop)) if s in selected else []
        if s in selected and stop == b:
            # Událost v b patří končící pozici, událost v b+1 ms až další.
            f.extend(funding(s, i+1, b, b+59999, keep_until=b))
        payload["markets"][s] = {
            "start": low,
            "bars": [[rows[t][0], rows[t][1]] for t in range(low, high, H)],
            "funding": f,
            "settle": event,
        }
    save("months/" + label(a) + ".json", payload)


def main():
    M.update(version=1, files={}, gaps=[], errors=[], duplicates=[], deviations=[],
             symbols_without_data=[], months={}, symbols=[])
    try:
        try:
            info = json.loads(C.get(API+"exchangeInfo", cache=False))
            M["current_metadata_count"] = len(info["symbols"])
        except (OSError, ValueError, KeyError) as e:
            M["current_metadata_note"] = str(e)

        catalogue = {p.rstrip("/").rsplit("/", 1)[1]
                     for period in ("monthly", "daily")
                     for p in C.listing(f"data/futures/um/{period}/klines/", True)}
        need(catalogue, "Prázdný historický index")
        M["symbols"] = sorted(catalogue)
        for s in sorted(catalogue):
            if not s.endswith("USDT"):
                continue
            count = 0
            previous = None
            for i in range(-1, 36):
                for t in sorted(bars(s, "1d", i)):
                    if previous is not None and t > previous + D:
                        M["gaps"].append([s, "1d", previous+D, t, "archiv před doplněním"])
                    previous = t
                    count += 1
            if count == 0:
                M["symbols_without_data"].append(["2020-12/2023-12", s])

        delivery = settlements()
        for i in range(36):
            ym = label(month(i))
            try:
                collect(i, catalogue, delivery)
                M["months"][ym] = "OK"
            except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError,
                    zipfile.BadZipFile, ElementTree.ParseError, HTTPException) as e:
                M["months"][ym] = "INSUFFICIENT"
                M["errors"].append(f"{ym}: {e}")
            print(ym, M["months"][ym], flush=True)
    except Exception as e:
        M["errors"].append(f"{type(e).__name__}: {e}")
    M["status"] = "OK" if not M["errors"] and len(M["months"]) == 36 else "INSUFFICIENT"
    put(ROOT/"manifest.json", encode(M))
    print(M["status"], ROOT/"manifest.json")
    return int(M["status"] != "OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    if parser.parse_args().selftest:
        assert label(month(-1)) == "2020-12"
        assert choose({str(i): Decimal(i) for i in range(31)})[-1] == "1"
        assert bar([0, "100", 0, 0, "101", 0, H-1, "123.4"], H)[1][2] == "123.4"
        print("SELFTEST_OK")
    else:
        sys.exit(main())
```

### FILE: scripts/research/momentum_test.py

```python
"""Offline test pevné preregistrace 2026-12-11. Čas je UTC v ms."""
import argparse
import bisect
import hashlib
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from momentum_data import D, H, ROOT, choose, digest, label, month, need, put

OUT = Path(__file__).resolve().parents[2] / "_workspace/2026-12-11_momentum_result"
VAR = [(h, lag, mode) for h in (1, 4, 24) for lag in (4, 12) for mode in ("TS", "XS")]
NAMES = [f"{h}h-L{lag}-{mode}" for h, lag, mode in VAR]
SEED = 20261211
REPS = 20000


def allowed(t, end, a, b):
    return a+D <= t < b-D and t < end <= b


def accounting(side, entry, exit_price, payments):
    gross = 10000 * side * (exit_price / entry - 1)
    funded = gross - 10000 * side * payments / entry
    return gross, funded - 15


class Market:
    def __init__(self, obj):
        self.base = obj["start"]
        self.bars = obj["bars"]
        self.settle = obj["settle"]
        self.times = []
        self.amounts = []
        for t, rate, mark in obj["funding"]:
            need(not self.times or self.times[-1] < t, "Neuspořádaný funding")
            self.times.append(t)
            self.amounts.append(rate * mark)

    def price(self, t, column):
        n = (t-self.base) // H
        need(t % H == 0 and 0 <= n < len(self.bars), f"Chybí hodina {t}")
        return self.bars[n][column]

    def change(self, t, span):
        # Close agregované svíčky je close její poslední dokončené hodiny.
        return self.price(t-H, 1) / self.price(t-span-H, 1) - 1

    def trade(self, t, end):
        entry = self.price(t, 0)
        if self.settle and t < self.settle[0] <= end:
            end, close = self.settle
        else:
            close = self.price(end, 0)
        left = bisect.bisect_right(self.times, t)
        right = bisect.bisect_right(self.times, end)
        amount = math.fsum(self.amounts[left:right])
        return end, accounting(1, entry, close, amount), accounting(-1, entry, close, amount)


def signals(scores, mode):
    if mode == "TS":
        return [(s, 1 if x > 0 else -1) for s, x in scores if x != 0]
    k = len(scores) // 5
    top = [s for s, _ in sorted(scores, key=lambda p: (-p[1], p[0]))[:k]]
    longs = set(top)
    bottom = [s for s, _ in sorted(scores, key=lambda p: (p[1], p[0])) if s not in longs][:k]
    return [(s, 1) for s in top] + [(s, -1) for s in bottom]


class Stats:
    def __init__(self):
        self.n = 0
        self.s = [0.0] * 3
        self.ss = [0.0] * 3
        self.win = [0.0] * 3
        self.loss = [0.0] * 3

    def add(self, gross, net):
        self.n += 1
        for j, v in enumerate((gross, net+6, net)):
            self.s[j] += v
            self.ss[j] += v*v
            if v > 0:
                self.win[j] += v
            else:
                self.loss[j] -= v

    def report(self):
        r = {"obchody": self.n}
        for j, name in enumerate(("hrubé", "čisté_9", "čisté_15")):
            pf = self.win[j] / self.loss[j] if self.loss[j] else (
                "∞" if self.win[j] else None)
            r[name] = {"průměr_bps": self.s[j]/self.n if self.n else None,
                       "součet_bps": self.s[j], "PF": pf}
        return r


class Book:
    def __init__(self):
        self.total = Stats()
        self.symbols = defaultdict(Stats)
        self.regimes = defaultdict(Stats)

    def add(self, symbol, regime, gross, net):
        for st in (self.total, self.symbols[symbol], self.regimes[regime]):
            st.add(gross, net)


def monthly(manifest, i):
    path = "months/" + label(month(i)) + ".json"
    b = (ROOT/path).read_bytes()
    need(digest(b) == manifest["files"][path]["sha256"], f"Změněná data {path}")
    obj = json.loads(b)
    universe = choose({s: Decimal(v) for s, v in obj["turnover"].items()})
    need(universe == obj["selected"], f"Nesoulad pořadí {path}")
    return universe, {s: Market(x) for s, x in obj["markets"].items()}


def windows(k):
    first = 12 + 6*k
    return ((first-6, first-3), (first-3, first), (first, first+6))


def trades(universe, markets, a, b, vi):
    hours, lag, mode = VAR[vi]
    step = hours * H
    for t in range(a, b, step):
        btc = markets["BTCUSDT"].change(t, 30*D)
        regime = "kladný" if btc > 0 else "záporný" if btc < 0 else "nulový"
        active = [s for s in universe if not markets[s].settle or t < markets[s].settle[0]]
        scores = [(s, markets[s].change(t, step*lag)) for s in active]
        for s, side in signals(scores, mode):
            end, long, short = markets[s].trade(t, t+step)
            gross, net = long if side > 0 else short
            yield t, end, s, regime, gross, net


def validate(man, k):
    stat = [Stats() for _ in VAR]
    quarters = []
    for left, right in windows(k)[:2]:
        counts = [0]*len(VAR)
        a, b = month(left), month(right)
        for i in range(left, right):
            universe, markets = monthly(man, i)
            for v in range(len(VAR)):
                for t, end, _, _, g, n in trades(universe, markets, month(i), month(i+1), v):
                    if allowed(t, end, a, b):
                        stat[v].add(g, n)
                        counts[v] += 1
        quarters.append(counts)
    valid = [v for v in range(len(VAR)) if stat[v].n]
    need(valid, f"Prázdná validace {k+1}")
    chosen = max(valid, key=lambda v: stat[v].s[2]/stat[v].n)
    return chosen, {"trénink_od": label(month(6*k)), "trénink_do_exkl": label(month(12+6*k)),
                    "počty_validace_Q1_Q2": quarters,
                    "validace_15_bps": [s.s[2]/s.n if s.n else None for s in stat],
                    "vybraná": NAMES[chosen]}


def samples(days, length):
    acc = []
    for d in range(len(days)-length+1):
        block = days[d:d+length]
        acc.append(tuple(sum(x[j] for x in block) for j in range(3)))
    return acc


def quantile(values, p):
    at = (len(values)-1)*p
    j = int(at)
    return values[j] + (at-j)*(values[min(j+1, len(values)-1)]-values[j])


def bootstrap(folds, total, alpha):
    # Společný tah dnů pro všechny symboly. Každý půlrok zachovává délku.
    strata = []
    counts = []
    for days in folds:
        full, tail = divmod(len(days), 7)
        strata.append((samples(days, 7), full))
        if tail:
            strata.append((samples(days, tail), 1))
        counts.append({"dny": len(days), "možné_7d": len(days)-6,
                       "tažené_7d": full, "zbytek_dnů": tail})

    rng = random.Random(SEED)
    gs, ns = [], []
    for _ in range(REPS):
        n = 0
        g = net = 0.
        for pool, count in strata:
            for size, x, y in rng.choices(pool, k=count):
                n += size
                g += x
                net += y
        if n:
            gs.append(g/n)
            ns.append(net/n)

    ans = {"alfa": alpha, "bloky_po_půlrocích": counts, "platné_replikace": len(ns)}
    for j, (name, vals, shift) in enumerate((
        ("hrubé", gs, 0), ("čisté_9", ns, 6), ("čisté_15", ns, 0)
    )):
        vals.sort()
        bounds = [None, None]
        neff = None
        if len(vals) == REPS:
            bounds = [quantile(vals, p) + shift for p in (alpha/2, 1-alpha/2)]
            vb = statistics.variance(vals)
            if vb > 0 and total.n > 1:
                variance = max(0., total.ss[j]-total.s[j]**2/total.n)/(total.n-1)
                neff = variance/vb
        ans[name] = {"interval_bps": bounds, "efektivní_n": neff}
    return ans


def gates(book, halves, ci):
    st = book.total
    lower = ci["hrubé"]["interval_bps"][0]
    tests = {"počet": st.n >= 200, "hrubá_mez": lower is not None and lower > 18}
    for j, name in enumerate(("čisté_9", "čisté_15"), 1):
        low = ci[name]["interval_bps"][0]
        tests[name] = {
            "průměr": st.n > 0 and st.s[j]/st.n >= 3,
            "mez": low is not None and low > 0,
            "PF": st.win[j] > 0 and st.win[j] >= 1.20*st.loss[j],
            "režimy": all(book.regimes[r].s[j] > 0 for r in ("kladný", "záporný")),
            "půlroky": sum(x.s[j] > 0 for x in halves) >= 3,
            "koncentrace": st.s[j] > 0 and all(
                x.s[j] <= 0.5*st.s[j] for x in book.symbols.values())
        }
    passed = all(all(v.values()) if isinstance(v, dict) else v for v in tests.values())
    return tests, "GO_FILL_MODEL" if passed else "STOP"


def verify():
    b = (ROOT/"manifest.json").read_bytes()
    man = json.loads(b)
    need(man["version"] == 1, "Nesprávná verze manifestu")
    need(man["status"] == "OK" and not man["errors"],
         " | ".join(man["errors"]) or "Nedokončený sběr")
    need(all(man["months"].get(label(month(i))) == "OK" for i in range(36)),
         "Neúplné měsíční podklady")
    for rel, item in man["files"].items():
        p = (ROOT/rel).resolve()
        need(p.is_relative_to(ROOT.resolve()), "Cesta mimo datový adresář")
        with p.open("rb") as f:
            need(hashlib.file_digest(f, "sha256").hexdigest() == item["sha256"],
                 f"Nesouhlasí SHA-256 {rel}")
    return man, digest(b)


def run():
    man, sha = verify()
    selected = Book()
    all_stats = [Stats() for _ in VAR]
    all_days = [[] for _ in VAR]
    selected_days, halves, details = [], [], []

    for k in range(4):
        vstar, detail = validate(man, k)
        left, right = windows(k)[2]
        a, b = month(left), month(right)
        n_days = (b-a)//D
        by_day = [[[0, 0., 0.] for _ in range(n_days)] for _ in VAR]
        half = Stats()
        for i in range(left, right):
            universe, markets = monthly(man, i)
            for v in range(len(VAR)):
                for t, end, s, regime, g, n in trades(universe, markets, month(i), month(i+1), v):
                    if not allowed(t, end, a, b):
                        continue
                    all_stats[v].add(g, n)
                    row = by_day[v][(t-a)//D]
                    row[0] += 1
                    row[1] += g
                    row[2] += n
                    if v == vstar:
                        selected.add(s, regime, g, n)
                        half.add(g, n)
        for v in range(len(VAR)):
            all_days[v].append(by_day[v])
        selected_days.append(by_day[vstar])
        halves.append(half)
        details.append(dict(detail, od=label(a), do_exkl=label(b), výsledek=half.report()))

    ci = bootstrap(selected_days, selected.total, .05)
    tests, verdict = gates(selected, halves, ci)
    variants = {name: {"výsledek": st.report(), "Bonferroni": bootstrap(days, st, .05/12)}
                for name, st, days in zip(NAMES, all_stats, all_days)}
    return {
        "verdikt": verdict, "manifest_sha256": sha, "seed": SEED, "replikace": REPS,
        "metoda": "Oboustranné percentilové intervaly. Blok podle UTC dne vstupu. "
                  "Režim BTC z poslední dokončené hodiny proti stejné hodině před 30 dny.",
        "pořadí_variant": NAMES, "půlroky": details,
        "vybraná_posloupnost": selected.total.report(), "intervaly": ci, "brány": tests,
        "symboly": {s: x.report() for s, x in sorted(selected.symbols.items())},
        "režimy_BTC": {s: x.report() for s, x in sorted(selected.regimes.items())},
        "jednotlivé_varianty": variants, "počet_odchylek_mark": len(man["deviations"]),
    }


def report(result):
    OUT.mkdir(parents=True, exist_ok=True)
    b = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False).encode()
    put(OUT/"report.json", b)
    lines = ["# Offline test momenta USDⓈ-M", "", "**Verdikt: " + result["verdikt"] + "**", ""]
    if "důvod" in result:
        lines.append(result["důvod"])
    else:
        def table(title, entries):
            lines.extend(["", "## "+title, "",
                          "| Skupina | Obchody | Hrubé bps | Čisté 9 bps | PF 9 | Čisté 15 bps | PF 15 |",
                          "|---|---:|---:|---:|---:|---:|---:|"])
            for name, st in entries:
                a, b9, c = [st[key] for key in ("hrubé", "čisté_9", "čisté_15")]
                vals = (name, st["obchody"], a["průměr_bps"], b9["průměr_bps"],
                        b9["PF"], c["průměr_bps"], c["PF"])
                lines.append("| " + " | ".join(f"{x:.4f}" if isinstance(x, float)
                             else "—" if x is None else str(x) for x in vals) + " |")

        table("Vybraná posloupnost", [("Celkem", result["vybraná_posloupnost"])])
        table("Půlroky", [(r["od"]+" "+r["vybraná"], r["výsledek"]) for r in result["půlroky"]])
        table("Režimy BTC", result["režimy_BTC"].items())
        table("Symboly", result["symboly"].items())
        table("Pevné varianty", [(s, r["výsledek"]) for s, r in result["jednotlivé_varianty"].items()])
        lines.extend(["", result["metoda"], "", "## Bootstrap a rozhodovací podmínky", "",
                      "```json", json.dumps({
                          "vybraná": result["intervaly"], "brány": result["brány"],
                          "Bonferroni": {s: r["Bonferroni"] for s, r in result["jednotlivé_varianty"].items()}
                      }, ensure_ascii=False, indent=2), "```"])
    put(OUT/"report.md", ("\n".join(lines)+"\n").encode())


def selftest():
    m = Market({"start": 0, "bars": [[100, 100], [100, 100], [102, 102]],
                "funding": [[H, .5, 100], [2*H, .001, 110], [2*H+1, .9, 100]], "settle": None})
    end, long, short = m.trade(H, 2*H)
    assert end == 2*H
    for actual, expected in zip((*long, *short), (200, 174, -200, -204)):
        assert math.isclose(actual, expected, abs_tol=1e-9)
    st = Stats()
    st.add(*long)
    assert math.isclose(st.s[1], 180)
    m.settle = [H+100, 99]
    assert math.isclose(m.trade(H, 2*H)[1][1], -115)
    assert allowed(D, 2*D, 0, 4*D)
    assert not allowed(D-1, D+1, 0, 4*D)
    assert not allowed(3*D, 3*D+H, 0, 4*D)
    assert not allowed(2*D, 4*D+1, 0, 4*D)
    assert m.change(2*H, H) == 0
    assert signals([("A", 0), ("B", -1)], "TS") == [("B", -1)]
    assert signals([(s, 1) for s in "EDCBA"], "XS") == [("A", 1), ("B", -1)]
    print("SELFTEST_OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    if parser.parse_args().selftest:
        selftest()
    else:
        try:
            result = run()
        except (OSError, ValueError, TypeError, ArithmeticError, IndexError, KeyError) as e:
            result = {"verdikt": "INSUFFICIENT", "důvod": f"{type(e).__name__}: {e}"}
        report(result)
        print(result["verdikt"], OUT/"report.md")
        sys.exit(int(result["verdikt"] == "INSUFFICIENT"))
```

`python -B scripts/research/momentum_data.py --selftest`  
`python -B scripts/research/momentum_test.py --selftest`  
`python -B scripts/research/momentum_data.py`  
`python -B scripts/research/momentum_test.py`

Oba syntetické selftesty prošly v Pythonu 3.14. Historický běh `NOT_RUN`.  
Pro úplný běh vložte dobové doklady do `C:/Projects/_data/binance_um/evidence/` ve formátu popsaném v prvním souboru. Chybějící doklad se propíše do verdiktu `INSUFFICIENT`.  
Odhad pro první stažení je několik hodin a stovky MB až jednotky GB podle počtu denních ZIPů a náhradních mark klines. Samotné vyhodnocení odhadem minuty až desítky minut. [Archiv Binance](https://github.com/binance/binance-public-data/blob/master/README.md)