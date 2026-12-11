## DODATEK

**Schválit s úpravami. Text k uzamčení před stažením dat:**

> K 00:00 UTC prvního dne měsíce vezmeme sjednocení úplných denních a měsíčních indexů `futures/um/klines` Binance Vision včetně později vyřazených symbolů. Kandidátem je symbol končící `USDT`, bez `_`, s ověřenou denní svíčkou a kladným USDT obratem v každém z 30 předchozích dokončených UTC dnů. Kontrakt s doloženým vypořádáním nejpozději v okamžiku výběru vyřadíme. Vybereme prvních 30 podle součtu obratů sestupně, při shodě podle symbolu vzestupně. Méně než 30 kandidátů znamená `INSUFFICIENT`.
>
> Členství měří aktivitu pozorovanou v archivu. Přesný burzovní status o půlnoci zůstává neověřený. Svíčka začínající v den výběru se k členství nepoužije, protože první obchod může přijít až po půlnoci. Chybějící vstup vybraného symbolu po povoleném doplnění přes REST znamená `INSUFFICIENT`. Náhradní symbol se nedosazuje.
>
> Při delistingu během držení použijeme doloženou oficiální cenu a čas vypořádání. Samotná mezera může znamenat také výpadek dat. Chybějící vypořádání nebo nevyřešená mezera v potřebných hodinách znamená `INSUFFICIENT`.
>
> Pro funding má přednost `markPrice` události, potom mark open z Vision a REST. Pokud mark chybí, použijeme trade close bezprostředně předchozí dokončené UTC hodiny. Zdroj a čas náhrady zapíšeme do `deviations`. Chybějící cena znamená `INSUFFICIENT`. Ostatní ustanovení preregistrace platí.

Binance dokumentuje open time, close time a quote asset volume jako samostatná pole svíčky. [Formát archivu Binance](https://github.com/binance/binance-public-data#usd-m-futures)

## KOD

V `scripts/research/momentum_data.py` nahraď řádky 3–14 docstringu větou `Měsíční vesmír určuje pravidlo vision-prior-30d-v1.` Popis dokladů pro settlement a funding od řádku 16 zachovej. Nahraď funkce na řádcích 286–307 a 341–359.

```python
### FUNC: momentum_data.py::members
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
```

```python
### FUNC: momentum_data.py::mark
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
```

V `scripts/research/momentum_test.py` nahraď řádky 115–122. Kontrola identifikátoru zabrání vyhodnocení manifestu ze staré preregistrace.

```python
### FUNC: momentum_test.py::monthly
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
```

Synteticky ověřeno v paměti přes krátký únor, chybějící den, nulový obrat, vypořádání přesně na hranici a náhradní cenu fundingu na přelomu měsíce. Historický test `NOT_RUN`.