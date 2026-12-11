# Codex: plán ziskovosti kroky 1 a 2 – návrh i rozhodnutí (2026-12-11)

Česky, max. ~900 slov. Nic neměň v repu; smíš spouštět read-only Python. Šetříme kredity Claude: návrh i rozhodnutí dělej ty, Claude jen provede. Tvůj plán: `_workspace/2026-12-10_codex_design_profitability_learning.md`.

## Nový stav
- E2 běh 6 = FAIL a projekce žurnálu 6,45 GB/60 d > 3 GiB → žurnál (a tím filtr B) je zablokovaný na nejistou dobu (`_workspace/2026-12-11_codex_decision_phase3c_e2_run6_fail.md`).
- Analýza výstupů: `NO_EXIT_FIX` (`_workspace/2026-12-10_win_size/codex_win_size.md`).
- PAPER dál ~300 obchodů/den, −7,4 bps/obchod, vše CONTROL (`PAPER_LEARNING_CONTROL_FRACTION=1`).
- K dispozici: `_workspace/2026-12-10_win_size/trades.csv` (5 320 obchodů epochy s regime/side/source), veřejné svíčky Binance USDM lze stáhnout skriptem `_workspace/2026-12-10_win_size/fetch_klines.py` (1m, 7 symbolů; rozšíření na víc symbolů/intervalů je triviální).

## Krok 1 – objem PAPER a filtr B
Při zablokovaném žurnálu: kolik obchodů trend/sideways ještě potřebujeme a k čemu? Má smysl dál sbírat ~300/den, nebo snížit (jak – přes které existující proměnné/rozpočet, bez změny kódu, pokud to jde: najdi v `src/services/paper_learning_budget.py`, `paper_source_learning.py`, cíleně)? Rozhodni konkrétní hodnoty, nebo „ponechat“ s důvodem.

## Krok 2 – preregistrace offline momentum testu
Napiš hotový preregistrační protokol (Claude ho uloží beze změn jako `_workspace/2026-12-11_momentum_prereg.md` a zamkne commitem před stažením dat): vesmír symbolů (pravidlo výběru bez survivorship, tj. symboly obchodovatelné k datu), období (tréninková/testovací okna, purge/embargo), intervaly 1h/4h/1d, přesně definované signály (time-series a cross-sectional momentum, lookbacky), držení, náklady (taker 9 i 15 bps round-trip + funding podle směru a délky), metriky a GO/STOP kritéria podle charteru, počet variant a korekce na vícenásobné testování, a co se nesmí měnit po zobrazení výsledků. Uveď i datové zdroje (veřejné endpointy klines/funding/exchangeInfo, Binance Vision archiv) a odhad objemu dat.

## Formát
`KROK1_ROZHODNUTÍ` (konkrétní hodnoty / ponechat + proč, jak ověřit), `KROK2_PROTOKOL` (celý text protokolu v Markdownu), `CLAUDE_UDELA` (číslovaný seznam akcí).
