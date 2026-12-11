"""Stažení a ověření dat Binance USDⓈ-M pro preregistraci 2026-12-11.

Měsíční vesmír určuje pravidlo vision-prior-30d-v1.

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
    cutoff = month(i)
    start = cutoff - 30 * D
    days = range(start, cutoff, D)
    eligible = []
    M["universe_rule"] = "vision-prior-30d-v1"
    for s in M["symbols"]:
        if not s.endswith("USDT") or "_" in s:
            continue
        if s in delivery and delivery[s][0] <= cutoff:
            continue
        daily = dict(bars(s, "1d", i - 1))
        if start < month(i - 1):
            daily.update(bars(s, "1d", i - 2))
        if all(t in daily and Decimal(daily[t][2]) > 0 for t in days):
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
    intervals = ("1h", "1m") if minute % H == 0 else ("1m",)
    for interval in intervals:
        price = mark_opens(s, i, interval).get(minute)
        if price is not None:
            M["deviations"].append([s, t, f"Vision mark open {interval}", minute])
            return price

    try:
        rows = C.api("markPriceKlines", symbol=s, interval="1m",
                     startTime=minute, endTime=minute + 59999, limit=1)
    except HTTPError as exc:
        if exc.code not in (400, 404):
            raise
        rows = []
    if rows:
        need(len(rows) == 1 and int(rows[0][0]) == minute, f"Mark time {s} {t}")
        price = num(rows[0][1], True)
        M["deviations"].append([s, t, "REST mark open 1m", minute])
        return price

    end = t // H * H
    price = series(s, "1h", end - H, end, i)[end - H][1]
    M["deviations"].append([s, t, "trade close 1h", end - 1])
    return price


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
    stop = 71  # month(71) == 2026-12-01, exclusive
    M.clear()
    M.update(version=1, files={}, gaps=[], errors=[], duplicates=[], deviations=[],
             symbols_without_data=[], months={}, symbols=[])
    try:
        try:
            info = json.loads(C.get(API + "exchangeInfo", cache=False))
            M["current_metadata_count"] = len(info["symbols"])
        except (OSError, ValueError, KeyError) as exc:
            M["current_metadata_note"] = str(exc)

        catalogue = {
            prefix.rstrip("/").rsplit("/", 1)[1]
            for period in ("monthly", "daily")
            for prefix in C.listing(f"data/futures/um/{period}/klines/", True)
        }
        need(catalogue, "Prázdný historický index")
        M["symbols"] = sorted(catalogue)
        for symbol in M["symbols"]:
            if not symbol.endswith("USDT"):
                continue
            previous = None
            for i in range(-1, stop):
                for t in sorted(bars(symbol, "1d", i)):
                    if previous is not None and t > previous + D:
                        M["gaps"].append([symbol, "1d", previous + D, t,
                                          "archiv před doplněním"])
                    previous = t
            if previous is None:
                M["symbols_without_data"].append(["2020-12/2026-11", symbol])

        delivery = settlements()
        for i in range(stop):
            ym = label(month(i))
            try:
                collect(i, catalogue, delivery)
                M["months"][ym] = "OK"
            except (OSError, ValueError, KeyError, TypeError, IndexError,
                    ArithmeticError, zipfile.BadZipFile, ElementTree.ParseError,
                    HTTPException) as exc:
                M["months"][ym] = "INSUFFICIENT"
                M["errors"].append(f"{ym}: {exc}")
            print(ym, M["months"][ym], flush=True)
    except Exception as exc:
        M["errors"].append(f"{type(exc).__name__}: {exc}")
    M["status"] = "OK" if not M["errors"] and len(M["months"]) == stop else "INSUFFICIENT"
    put(ROOT / "manifest.json", encode(M))
    print(M["status"], ROOT / "manifest.json")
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
