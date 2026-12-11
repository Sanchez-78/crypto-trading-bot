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
    need(manifest.get("universe_rule") == "vision-prior-30d-v1",
         "Nesprávné pravidlo měsíčního vesmíru")
    path = "months/" + label(month(i)) + ".json"
    b = (ROOT / path).read_bytes()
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


def run_confirmed():
    man, sha = verify()
    need(all(man["months"].get(label(month(i))) == "OK" for i in range(71)),
         "Neúplné měsíční podklady dodatku 2")
    result = run()
    need(result["manifest_sha256"] == sha, "Manifest se během testu změnil")
    original = result["verdikt"]
    selected = Book()
    blocks, halves, details = [], [], []

    for k in range(4, 10):
        variant, detail = validate(man, k)
        left, right = windows(k)[2]
        right = min(right, 71)
        a, b = month(left), month(right)
        days = [[0, 0., 0.] for _ in range((b - a) // D)]
        half = Stats()
        for i in range(left, right):
            universe, markets = monthly(man, i)
            for t, end, symbol, regime, gross, net in trades(
                    universe, markets, month(i), month(i + 1), variant):
                if allowed(t, end, a, b):
                    selected.add(symbol, regime, gross, net)
                    half.add(gross, net)
                    day = days[(t - a) // D]
                    day[0] += 1
                    day[1] += gross
                    day[2] += net
        blocks.append(days)
        halves.append(half)
        details.append(dict(detail, od=label(a), do_exkl=label(b), výsledek=half.report()))

    ci = bootstrap(blocks, selected.total, .05)
    checks, base_verdict = gates(selected, halves, ci)
    passed = base_verdict == "GO_FILL_MODEL"
    for j, name in enumerate(("čisté_9", "čisté_15"), 1):
        enough = sum(half.s[j] > 0 for half in halves) >= 5
        checks[name]["půlroky"] = enough
        passed = passed and enough

    confirmation = "GO_FILL_MODEL" if passed else "STOP"
    result["původní_verdikt"] = original
    result["potvrzení"] = {
        "verdikt": confirmation, "výsledek": selected.total.report(),
        "intervaly": ci, "brány": checks, "bloky": details,
        "symboly": {s: st.report() for s, st in sorted(selected.symbols.items())},
        "režimy_BTC": {r: st.report() for r, st in selected.regimes.items()},
    }
    result["verdikt"] = "GO_FILL_MODEL" if original == "GO_FILL_MODEL" and passed else "STOP"
    result["metoda"] += (
        f" Původní období {original}. Potvrzení 2024-01 až 2026-11 {confirmation}."
        " Podrobné výsledky potvrzení obsahuje report.json."
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    if parser.parse_args().selftest:
        selftest()
    else:
        try:
            result = run_confirmed()
        except (OSError, ValueError, TypeError, ArithmeticError, IndexError, KeyError) as e:
            result = {"verdikt": "INSUFFICIENT", "důvod": f"{type(e).__name__}: {e}"}
        report(result)
        print(result["verdikt"], OUT/"report.md")
        sys.exit(int(result["verdikt"] == "INSUFFICIENT"))
