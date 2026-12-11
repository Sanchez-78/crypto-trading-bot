import argparse
import json
import math
from statistics import mean, pstdev

from momentum_data import D, H, ROOT, digest, label, month, need
from momentum_test import Market, Stats, bootstrap

STEP = 8 * H


def side_at(day, rates, market):
    # At 23:00 the latest scheduled settlement was at 16:00.
    slot = (day - STEP) // STEP
    history = [rates[i] for i in range(slot - 90, slot)]
    latest = rates[slot]
    z = (latest - mean(history)) / max(pstdev(history), 0.00005)
    closes = [market.price(day - k * 4 * H - H, 1) for k in range(12, 0, -1)]
    need(all(math.isfinite(p) and p > 0 for p in closes), "4h close")
    ema = closes[0]
    for close in closes[1:]:
        ema += (2 / 13) * (close - ema)
    if latest > 0 and z >= 2.5 and closes[-1] < ema:
        return -1
    if latest < 0 and z <= -2.5 and closes[-1] > ema:
        return 1
    return 0


def run(pin):
    raw = (ROOT / "manifest.json").read_bytes()
    need(digest(raw) == pin, "manifest SHA-256")
    manifest = json.loads(raw)
    rates, periods = {}, [[], []]
    totals = [Stats(), Stats()]
    for i in range(11, 60):  # December 2021 through December 2025
        a, b = month(i), month(i + 1)
        key = f"months/{label(a)}.json"
        need(manifest["months"].get(label(a)) == "OK", key)
        raw = (ROOT / key).read_bytes()
        need(digest(raw) == manifest["files"][key]["sha256"], key)
        obj = json.loads(raw)["markets"]["BTCUSDT"]
        market = Market(obj)
        need(not market.settle, "unexpected BTC settlement")
        for t, rate, mark in obj["funding"]:
            need(a <= t <= b and t % STEP < 60000, "BTC funding clock")
            need(math.isfinite(rate) and math.isfinite(mark) and mark > 0, "funding")
            if t < b:
                slot = t // STEP
                need(slot not in rates, "duplicate settlement")
                rates[slot] = rate
        need(all(s in rates for s in range(a // STEP, b // STEP)), key)
        if i == 11:
            continue
        period = int(i >= 36)
        days = []
        for day in range(a, b, D):
            side = side_at(day, rates, market)
            if side:
                _, long, short = market.trade(day, day + D)
                gross, net = long if side > 0 else short
                need(math.isfinite(gross) and math.isfinite(net), "P/L")
                totals[period].add(gross, net)
                days.append((1, gross, net))
            else:
                days.append((0, 0., 0.))
        periods[period].extend(days)
    reports = []
    for days, total in zip(periods, totals):
        ci = bootstrap([days], total, .05)["čisté_15"]["interval_bps"]
        passed = (total.n >= 40 and total.s[2] >= 15 * total.n
                  and ci[0] is not None and ci[0] > 0)
        reports.append(dict(total.report(), ci15=ci, passed=passed))
    return dict(manifest=pin, periods=reports, verdict=(
        "GO_FILL_MODEL" if all(r["passed"] for r in reports) else "STOP"))


def selftest():
    day = 32 * D
    market = Market(dict(start=day-3*D, bars=[[100., 110.-i] for i in range(97)],
                         funding=[[day, .02, 100.], [day+D, .001, 100.]], settle=None))
    slot = (day-STEP) // STEP
    rates = dict.fromkeys(range(slot-90, slot), 0.)
    rates[slot] = .001
    rates[slot+1] = -1.
    assert side_at(day, rates, market) == -1
    rates[slot] = 0.
    assert side_at(day, rates, market) == 0
    _, long, short = market.trade(day, day+D)
    assert (long, short) == ((0., -25.), (0., -5.))
    stats = Stats()
    stats.add(20., 5.)
    ci = bootstrap([[(1, 20., 5.)] * 14], stats, .05)
    assert ci["čisté_15"]["interval_bps"] == [5., 5.]
    print("SELFTEST_OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selftest", action="store_true")
    mode.add_argument("--manifest-sha")
    args = parser.parse_args()
    if args.selftest:
        selftest()
    else:
        try:
            print(json.dumps(run(args.manifest_sha), ensure_ascii=False, allow_nan=False))
        except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError) as exc:
            raise SystemExit(f"INSUFFICIENT: {exc}")
