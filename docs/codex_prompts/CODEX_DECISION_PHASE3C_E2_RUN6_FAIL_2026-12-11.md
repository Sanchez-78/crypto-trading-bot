# Codex: E2 běh 6 = E2_FAIL (paměť v replay) – analýza + rozhodnutí (2026-12-11)

Česky, max. ~500 slov. Nic neměň. Analýzu i rozhodnutí dělej ty (šetříme kredity Claude); smíš spouštět read-only Python nad soubory.

## Vstupy
- Výsledek: `_workspace/2026-12-10_pdj_e2_run6_result.json` (malý JSON, čti celý).
- Kód: `scripts/research/pdj_e2_replay.py` (hlavně `load_prefix`, `replay`, ř. ~180–420), `scripts/research/pdj_e2.py` (`verdict` ř. ~940–1000, pořadí replay kroků v `run` ř. ~1060–1090, paměťové pravidlo `check_memory` ř. ~520–550). Čti cíleně.

## Fakta
- `verdict=E2_FAIL`, `reason=memory_unreclaimable_over_448MiB:477409280`, `highest_unreclaimable.step=replay`, anon 472 MB, oom/oom_kill 0, `max` 709 (jen záznam). Hotové: `off_x1`, `on_x1` (oba ok, p99 dispatch 49,6 vs 59,0 µs, žurnál čistý, opt_sandbox jen `learning.db`). Selhal až další krok (pravděpodobně `off_x3` = 1 800 s prefixu, 1,2 M řádků).
- Navíc `on_x1.projection_60d_bytes` = 6,45 GB (limit verdiktu 3 GiB) – `bytes_per_path` 240 kB, `path_parts` tabulka; to by samo vedlo na `projection_over_3GiB` i při projití paměti.
- Baseline: v rozestupech `tick complete` se pravidelně objevují ~3–7 s mezery (asi každý 7. interval) – posuď, zda to něco znamená (bot beze změny PID 1464589, nasazení A–C z 12:05–12:14 UTC).
- Úklid kompletní (cgroup pryč, řadiče `cpu memory pids`, work smazán, stage smazán). Bot nebyl restartován.

## Otázky
1. `PRICINA`: co drží 470 MB anon v replay (např. `load_prefix` načte celý 1 800 s prefix do Python n-tic)? Je to vlastnost testu, nebo žurnálu/bota?
2. `PROJEKCE`: je 6,45 GB/60 d chyba odhadu (krátké okno, 2 cesty) nebo skutečná vada návrhu žurnálu (velikost `path_parts`)? Co s tím (oprava žurnálu = nová fáze review, nebo oprava odhadu)?
3. `ROZHODNUTÍ`: konkrétní oprava (minimální), testy, a zda/kdy běh 7. Uveď i kritérium, kdy E2 přestat opakovat a žurnál přehodnotit.
4. `BASELINE_MEZERY`: význam krátkých mezer.
