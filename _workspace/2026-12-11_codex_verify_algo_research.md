## OVERENI_ZDROJU

| Tvrzení Gemini | Verdikt a důkaz |
|---|---|
| 1. V kryptu existuje historický průřezový momentum faktor. | **POTVRZENO.** Liu, Tsyvinski a Wu publikovali v roce 2022 třífaktorový model trhu, velikosti a momenta. Studie neposuzuje současné plnění na Binance. [Journal of Finance](https://onlinelibrary.wiley.com/doi/abs/10.1111/jofi.13119) |
| 2. Momentum na likvidních kryptoměnách má v letech 2023–2026 spolehlivě kladný výnos po nákladech. | **NEPOTVRZENO.** Novější preprint na 832 Binance USDⓈ-M kontraktech od ledna 2020 do července 2026 uvádí u týdenního portfolia +0,573 % hrubě a +0,173 % čistě. Po nákladech neprošel žádný ze tří testů významnosti. Naše horizonty 1h/4h/1d vyžadují vlastní test. [Arefev, 2026, výsledky autora](https://karaptic.com/blog/cross-sectional-momentum-net-of-costs/) |
| 3. Krypto carry historicky dosahovalo dvouciferných anualizovaných hodnot. | **POTVRZENO.** BIS uvádí u rozdílu futures a spotové ceny průměr přes 10 % ročně a špičky až 60 %. Jde o bázi termínových kontraktů. [Schmeling, Schrimpf a Todorov](https://www.bis.org/publications/working-paper-1087-crypto-carry) |
| 4. Funding perpetualů v býčích epizodách roku 2024 překročil 25 % anualizovaně. | **POTVRZENO.** Coinbase v dubnu popsala pokles anualizované sazby ze 66 % přibližně na 12 %. Taková kotace sama neurčuje výnos za rok držení. [Coinbase Institutional, 12. 4. 2024](https://www.coinbase.com/institutional/research-insights/research/weekly-market-commentary/weekly-2024-04-12) |
| 5. Z výnosu sUSDe lze odvodit čistý retailový carry 10–25 % a jeho kompresi k dolarové sazbě do roku 2026. | **NEPOTVRZENO.** Ethena kombinuje funding, termínovou bázi, staking a výnos likvidních rezerv. Pro tvrzení Gemini chybí časová řada stejné dvounohé strategie po nákladech a financování. [Ethena, zdroje příjmů](https://docs.ethena.fi/resources/faq) |
| 6. Funding všech Binance USDⓈ-M lze účtovat pevně v 00/08/16 UTC. | **VYVRÁCENO.** Binance upravuje interval podle kontraktu. Účetnictví musí použít skutečné časy vypořádání. [Binance, Funding Rate Info](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data) |
| 7. Původní OFI podle Conta a kol. měří změny nabídky a poptávky na nejlepší kotaci. | **POTVRZENO.** Studie vysvětluje krátkodobé cenové změny na 50 amerických akciích. Připsání pěti hladin a následného obchodovatelného výnosu této práci je chybné. [Cont, Kukanov a Stoikov](https://arxiv.org/abs/1011.6402) |
| 8. Mikrostruktura BTC obsahuje předstihovou informaci i pod jednu sekundu. | **POTVRZENO.** Albers a kol. vysvětlili 10–37 % variability následných 500ms výnosů podle trhu. Taker simulace dosáhla jen okrajové ziskovosti na části trhů při výrazně snížených poplatcích. [Albers a kol., 2022](https://www.tandfonline.com/doi/abs/10.1080/1350486X.2022.2080083) |
| 9. Odložení vstupu podle OFI ušetří CryptoMasteru alespoň 1,5 bps na stranu. | **NEPOTVRZENO.** Citovaný výzkum měří jiný horizont i způsob exekuce. Pro ověření potřebujeme spárovat okamžitý a odložený vstup včetně ušlých příležitostí. [Albers a kol.](https://arxiv.org/abs/2108.09750) |

## ROZHODNUTI

**Schvaluji jeden nový offline experiment, kontrariánský BTC funding s držením 24 h.** Hypotéza zní, že po extrémním již vypořádaném fundingu a obratu čtyřhodinové ceny přinese opačná pozice alespoň +15 bps čistě na obchod. BTC volím předem kvůli jednoduchému ověření jediného kontraktu. Odhad převzetí skriptu, kontroly dat a vyhodnocení je **3–5 hodin** po dostupnosti úplných archivů.

Stávající momentum má přednost při dokončení dat. Jeho 12 variant, plný náklad při obnovení, vnořený výběr i nutnost průchodu obdobími 2022–2023 a 2024–2026 zůstávají závazné. Fundingový experiment má vlastní verdikt. Vynechává rok 2026, aby nepoužil spotřebovaný HOLDOUT dřívějšího testu funding × pohyb. [Preregistrace momenta a dodatek 2](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-11_momentum_prereg.md) · [Hranice dřívějšího HOLDOUT](/C:/Projects/CryptoMaster_srv/scripts/research/futures_flow_screen.py:57)

## PRVNI_KROK

**Text k uzamčení před výpočtem výsledků**

> BTCUSDT USDⓈ-M, samostatně 2022–2023 a 2024–2025. Každý den rozhodnutí ve 23:00 UTC. Sazbu ze 16:00 porovnáme s 90 předchozími vypořádáními, populační směrodatná odchylka má minimum 0,5 bps. Kladná sazba, Z ≥ 2,5 a poslední dokončený 4h close pod EMA znamenají SHORT. Záporná sazba, Z ≤ −2,5 a close nad EMA znamenají LONG. EMA se pokaždé inicializuje prvním z posledních 12 dokončených 4h close, α = 2/13. Vstup za následující půlnoční open, výstup za 24 h, stejný nominál. Funding podle mark ceny a skutečných událostí v `(vstup, výstup]`. Náklady 9 a 15 bps round-trip. V každém období samostatně požadujeme ≥40 obchodů, při 15 bps čistý průměr ≥+15 bps a dolní mez dvoustranného 95% intervalu >0. Bootstrap 20 000×, sedmidenní bloky včetně dnů bez obchodu, seed 20261211. Obě období musí projít pro `GO_FILL_MODEL`, jinak `STOP`. Neúplný měsíc, neshoda SHA nebo porušení předpokladu osmihodinového kalendáře BTC znamená `INSUFFICIENT`. Před během připnout SHA-256 dokončeného manifestu a verzi skriptu i použitých pomocných modulů. Jedno vyhodnocení, bez výběru variant.

### FILE: scripts/research/funding_extreme_btc.py

```python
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
```

**Ověření:** `SELFTEST_OK` v paměti s místními moduly. Historický výsledek `NOT_RUN`. Skript je předán v odpovědi v režimu read-only.

## ZAMITNUTO

- **Druhý momentum skript, hold-until-flip a fundingové veto.** Měnily by jednotku obchodu nebo výběr vstupů po uzamčení protokolu. Fundingové varianty Z=3, basis a maker odkládám, aby první experiment měl jedinou rozhodovací hypotézu.
- **Přesný OFI-L5, 200ms plnění, průchod depth20 a maker fill z dnešního recorderu.** Ukládají se sekundové odvozené řádky s nejlepší kotací, její velikostí a pásmovými součty. Pořadí a množství na jednotlivých hlubších hladinách nelze rekonstruovat. Pro lednový protokol připadají v úvahu například uložená `imbalance_10bps` a následná nejlepší kotace. [Schéma recorderu](/C:/Projects/CryptoMaster_srv/scripts/research/micro_recorder.py:50)
- **PAPER integrace po jediném backtestu a diagnóza „non-wired“.** `GO_FILL_MODEL` opravňuje pouze k ověření proveditelných plnění. Spouštění PAPER pipeline z `bot2/main.py` a volání routeru z evaluátoru jsou v kódu přímo dohledatelné. [Start pipeline](/C:/Projects/CryptoMaster_srv/bot2/main.py:1718) · [Volání routeru](/C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_shadow_evaluator.py:400)

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-11 · Codex · Schválen jeden nový offline test BTC funding + 4h obrat, držení 24 h. `SELFTEST_OK`, historie `NOT_RUN`, preregistrace k uzamčení.  
Momentum pokračuje podle dodatku 2 po vyřešení mezer. Recorder ukládá sekundové agregáty, přesný OFI-L5 ani depth20 plnění z nich nelze ověřit.