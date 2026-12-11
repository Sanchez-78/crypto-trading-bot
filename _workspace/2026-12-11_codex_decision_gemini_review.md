## 1. MOMENTUM_DODATEK_2

**Schvaluji potvrzovací období 2024-01 až 2026-11 se stejným vnořeným výběrem.** Původní hypotézou je výkon pravidla, které každého půl roku vybírá politiku. Zvolit jednoho vítěze podle výsledků 2022–2023 by tuto hypotézu změnilo. Hold-until-flip dává ekonomický smysl jako samostatný experiment. Vyžaduje však vlastní jednotku obchodu, účtování změn nominálu, vstupů a výstupů z vesmíru i nové prahy na jednotku obratu. Pouhé odstranění opakovaných poplatků by nadhodnotilo výsledek.

**Text dodatku 2 k uzamčení před prvním výpočtem výsledků**

> Původní čtyři testovací půlroky vyhodnotíme podle dosavadní preregistrace. K postupu musí původní posloupnost i následné potvrzení samostatně projít. Potvrzovací období má šest bloků od 2024-01-01 do 2026-12-01 UTC, s hranicemi 1. ledna a 1. července. Poslední blok má pět měsíců. Před každým blokem zopakujeme původní vnořený výběr pouze z předchozích dat, včetně původního pořadí při shodě. Použijeme stejný vesmír, embargo, funding, jednotku obchodu a plné náklady za každé obnovení. Bootstrap zachová skutečnou délku každého bloku. Pro potvrzení platí všechny původní brány, s požadavkem kladného čistého průměru alespoň v pěti ze šesti bloků při každé nákladové sazbě. Jedinou potvrzovací hypotézou je vybraná posloupnost. `GO_FILL_MODEL` vyžaduje průchod oběma obdobími. Selhání ekonomické brány znamená `STOP`, neúplné podklady `INSUFFICIENT`. Hold-until-flip se v tomto experimentu nevyhodnotí.

Jde o jednu společnou podmínku pro postup. Druhé období nemůže zachránit neúspěch prvního. Část kalendáře už projekt zkoumal na spotových datech, takže potvrzení je OOS pro tuto předem určenou politiku USDⓈ-M. [Dřívější výzkum](/C:/Projects/CryptoMaster_srv/RESEARCH_LONGHORIZON_FINDINGS.md:6)

**Změny k převzetí.** V `momentum_data.py` nahradit `main`. Rozšířený sběr spustit po doběhnutí současného procesu, aby dva procesy nesdílely rozpracovaný manifest.

```python
### FUNC: scripts/research/momentum_data.py::main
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
```

V `momentum_test.py` přidat následující funkci a ve vstupním bloku změnit `result = run()` na `result = run_confirmed()`. Původní `run()` dodává celý původní report včetně Bonferroniho intervalů. Stávající `verify()` ověřuje hashe všech souborů manifestu.

```python
### FUNC: scripts/research/momentum_test.py::run_confirmed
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
```

Momentum má stav `NOT_RUN`. Kód dodatku jsem do repozitáře nezapisoval.

## 2. UCENI_ODHAD

**`STOP`.** V ověřeném spojení je 5 320 unikátních obchodů CONTROL s pravděpodobností 1. První UTC den určuje počáteční práh selekce, dalších 17 dnů tvoří OOS. Jediná rozhodovací varianta dosáhla **IC +0,0370** při předem určené bráně **> +0,08**. Jednostranná dolní 99% bootstrapová mez byla +0,0147. Čistý přínos proti všem obchodům CONTROL byl +0,82 a +0,55 bps na vybraný obchod v obou polovinách.

| Odhad | Průměr denních IC | Přínos selekce, bps |
|---|---:|---:|
| Skutečný odhad z předvstupního tagu | −0,0414 | −1,27 |
| Denně zmrazený, okno 500, poločas 16, prior 5, net | +0,0007 | −0,63 |
| Celá historie, 16, 5, net | +0,0052 | −0,43 |
| Celá historie, 64, 5, net | +0,0372 | +0,71 |
| Celá historie, 64, 20, net | +0,0370 | +0,68 |
| **Rozhodovací varianta** — celá historie, 64, 20, gross | **+0,0370** | **+0,68** |

Největší rozdíl mezi denně zmrazenými variantami přinesl delší poločas. Přechod na gross zachoval pořadí i selekci. Gross počítaný do skutečného výstupu stále obsahuje vliv exitu. Heterogenita kontextů sama nezaručuje přesné pořadí budoucích obchodů. Výsledek platí pro historicky otevřené pozice. Produkční `CONTROL=1` ponechat.

Skript jsem provedl v paměti s kořenem nastaveným na pracovní adresář. SQLite byla otevřena `mode=ro`, s `query_only` a dočasným řazením v RAM. Denní odhady používají pouze dřívější uzavření, práh je medián skóre předchozího dne. IC i přínos mají stejnou váhu pro každý OOS den.

```python
### FILE: scripts/research/learning_estimator_offline.py
import csv
import json
import math
import random
import sqlite3
from collections import defaultdict
from functools import cache
from itertools import groupby
from pathlib import Path
from statistics import correlation, mean, median

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "_workspace/2026-12-10_win_size/trades.csv"
DB = Path("C:/Projects/_backups/cryptomaster_learning/20261210_1209/"
          "local_learning_storage__cache.sqlite")
MODELS = [(500, 16, 5, "net"), (None, 16, 5, "net"), (None, 64, 5, "net"),
          (None, 64, 20, "net"), (None, 64, 20, "gross")]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load():
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        trades = list(csv.DictReader(f))
    ids = {r["trade_id"]: r for r in trades}
    require(len(ids) == len(trades) and ids, "Duplicitní nebo prázdné CSV")
    history = defaultdict(list)
    days = defaultdict(list)
    con = sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA temp_store=MEMORY")
        con.execute("PRAGMA query_only=ON")
        sql = """SELECT trade_id, learning_source, side, entry_ts, exit_ts,
                        entry_price, exit_price, pnl_pct, tags_json FROM closed_trades
                 WHERE paper_source=? ORDER BY exit_ts, trade_id"""
        for tid, source, side, entry, end, p, q, pct, raw in con.execute(
                sql, ("p0_8_plus_evidence_collection",)):
            tags = [t for t in json.loads(raw or "[]") if t.startswith("paper_source_learning_")]
            require(len(tags) <= 1, "Nejednoznačný tag")
            meta = json.loads(tags[0].partition(":")[2]) if tags else {}
            cohort, ctx = meta.get("policy_cohort"), meta.get("policy_context")
            gross = net = None
            if meta:
                require(side in ("BUY", "SELL") and 0 < p and 0 < q and entry <= end
                        and meta["policy_last_close_ms"] <= round(entry * 1000)
                        and meta["policy_action"] != "HOLD", tid)
                gross = (1 if side == "BUY" else -1) * 10000 * (q / p - 1)
                net = pct * 100
                require(all(map(math.isfinite, (gross, net, meta["policy_mean_net_bps"]))), tid)
            history[source].append((end, cohort, ctx, net, gross))
            if tid in ids:
                r = ids.pop(tid)
                require(meta.get("policy_action") == "CONTROL" and meta["policy_probability"] == 1
                        and (source, side) == (r["learning_source"], r["side"])
                        and all(float(r[k]) == v for k, v in zip(
                            ("entry_ts", "exit_ts", "entry_price", "exit_price", "pnl_pct"),
                            (entry, end, p, q, pct))), tid)
                days[int(entry // 86400)].append(
                    (source, cohort, ctx, meta["policy_mean_net_bps"], gross, net))
    finally:
        con.close()
    require(not ids, "Chybějící spojení s DB")
    return history, days


def estimate(rows, cohort, ctx, model):
    limit, half, strength, target = model
    groups = [[0., 0., 1.], [0., 0., 1.]]
    decay = 2 ** (-1 / half)
    for _, c, key, net, gross in reversed(rows[-limit:] if limit else rows):
        if c == cohort:
            g = groups[int(key == ctx)]
            g[0] += g[2] * (gross if target == "gross" else net)
            g[1] += g[2]
            g[2] *= decay
    prior, own = groups
    return (own[0] + strength * prior[0] / (prior[1] or 1)) / (own[1] + strength)


def ranks(values):
    out = [0.] * len(values)
    pos = 0
    ordered = sorted(range(len(values)), key=values.__getitem__)
    for _, group in groupby(ordered, values.__getitem__):
        indices = list(group)
        for i in indices:
            out[i] = pos + (len(indices) - 1) / 2
        pos += len(indices)
    return out


def evaluate(history, days, model):
    daily = []
    threshold = None
    for day, trades in sorted(days.items()):
        past = {s: [r for r in rows if r[0] < day * 86400] for s, rows in history.items()}

        @cache
        def score(s, c, k):
            return estimate(past[s], c, k, model)

        scores = [live if model is None else score(s, c, k) for s, c, k, live, _, _ in trades]
        if threshold is not None:
            gross = [t[-2] for t in trades]
            selected = [t[-1] for t, x in zip(trades, scores) if x > threshold]
            ic = (correlation(ranks(scores), ranks(gross))
                  if min(len(set(scores)), len(set(gross))) > 1 else 0.)
            require(selected, "Prázdná denní selekce")
            daily.append((ic, mean(selected) - mean(t[-1] for t in trades)))
        threshold = median(scores)
    return daily


def main():
    history, days = load()
    require(len(days) >= 15 and max(days) - min(days) + 1 == len(days), "Neúplné denní bloky")
    for model in [None, *MODELS]:
        daily = evaluate(history, days, model)
        ic, lift = zip(*daily)
        print(model, "IC", mean(ic), "delta_net_bps", mean(lift))

    rng = random.Random(20261211)
    n = len(ic)
    draws = []
    for _ in range(20000):
        starts = rng.choices(range(n), k=(n + 1) // 2)
        draws.append(mean([ic[(i + j) % n] for i in starts for j in (0, 1)][:n]))
    lower = sorted(draws)[199]
    halves = (mean(lift[:n // 2]), mean(lift[n // 2:]))
    print("GO" if mean(ic) > .08 and lower > 0 and min(halves) > 0 else "STOP",
          "IC_lower_99", lower, "lift_halves_bps", halves)


if __name__ == "__main__":
    main()
```

## 3. STONKFLY_SPOJITE

**Souhlasím.** Po 24 hodinách ověřit pokrytí BTC, oba identifikátory v `shadow_strategy_predictions`, čas dostupnosti před rozhodnutím a nulový počet tagů mimo BTC. První ekonomické vyhodnocení uzamknout na **500 uzavřených tagovaných BTC obchodech**, alespoň 100 různých párech frozen/plastic a 20 UTC dnech. Při menším pokrytí pokračovat ve sběru. Jeden pár může označit více obchodů. [Formát a časová kontrola tagu](/C:/Projects/CryptoMaster_srv/src/services/paper_neural_context.py:308)

Na totožných obchodech chronologicky porovnat model bez Stonkfly, s frozen a s plastic. Základ zahrne stranu, předvstupní výnos, volatilitu, stáří a drift `10 000 × (vstup/reference − 1)` a při doložitelnosti také probuzení ticku párem. Přidat `right_hz`, `left_hz` a `gate_spikes`. Primární kontrast je přírůstek denního OOS IC frozen vůči základu, plastic je sekundární. Vykázat pásma 0–10 s, >10–60 s a >60–1 800 s, počty unikátních párů a intervaly po denních blocích. Řídké čerstvé pásmo označit `INSUFFICIENT`. Do té doby Stonkfly zůstává ve stínovém režimu.

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-11 · Codex · Schválen text dodatku 2: potvrzení 2024-01 až 2026-11 stejným vnořeným výběrem, průchod oběma obdobími, bez hold-until-flip. Momentum `NOT_RUN`.  
2026-12-11 · Codex · Odhad učení `STOP`: 5 320 CONTROL, 17 OOS dnů, IC +0,037 pod +0,08. Ponechat `CONTROL=1`.  
2026-12-11 · Codex · Stonkfly: spojité výstupy párovaně po 500 tagovaných BTC obchodech, ≥100 párech a ≥20 dnech, s kontrolou stáří a driftu.