# Gemini: doporučení k implementaci (navazuje na výzkum algoritmů, 2026-12-11)

Česky, ~2 500 slov. Uživatel chce z výzkumu (příloha `_workspace/2026-12-11_gemini_research_crypto_bot_algorithms.md`) **rovnou konkrétní doporučení na implementaci do našeho bota**. Přiloženy jsou: architektura (`ARCHITECTURE.md`, `src/services/README.md`), kontrakt strategií (`src/services/strategy_contracts.py`), registr (`src/services/strategy_registry.py`) a ukázková existující strategie (`src/services/strategy_funding_observer_v1.py`). Smíš hledat na internetu (dokumentace Binance API, knihovny). Nevidíš zbytek repa – co nelze z příloh určit, označ `NEJISTE`.

Pravidla projektu: malé, jasné moduly, bez overengineeringu; nejdřív offline test s preregistrací (kauzálně, OOS, náklady, blokový bootstrap po dnech), teprve pak PAPER jako nový zdroj signálu vedle stávajících s kontrolním ramenem; žádné REAL obchodování; nesahat do `src/services/stonkfly/`; žádné nové per-tick zápisy do Firebase.

## Pro každý doporučený algoritmus (top 3 z výzkumu, seřazeno) dej
1. `CIL_A_HYPOTEZA`: přesná, testovatelná hypotéza (jeden předem daný parametr nebo malá mřížka ≤ 4 varianty).
2. `OFFLINE_SKRIPT`: název `scripts/research/<nazev>.py`, vstupní data (cesty/formáty: Binance Vision klines/funding/aggTrades, náš recorder depth20+likvidace, uzavřené obchody), výpočet signálu (vzorec), simulace vstupu/výstupu a nákladů (taker 4,5 bps/strana + skluz; maker varianta zvlášť), výstupní metriky a **GO/STOP** prahy. Kostra kódu v Pythonu (stdlib + případně numpy/pandas), funkce s docstringy, selftest.
3. `PAPER_INTEGRACE` (až po GO): nový modul `src/services/strategy_<nazev>_v1.py` podle přiloženého kontraktu – jaké třídy/funkce, vstupy, výstup kandidáta (side, entry, TP/SL/timeout nebo exit pravidlo), registrace v registru, konfigurační env proměnné (default vypnuto), logovací tagy, testy (`tests/test_strategy_<nazev>_v1.py`).
4. `RIZIKA`: look-ahead, survivorship, funding v backtestu, skluz, kapacita; jak je kód hlídá.
5. `PRACNOST`: odhad (h) a závislosti na datech, která musíme dostahovat.

Na konci: `PLAN_PRO_CODEX` – seznam úkolů v pořadí (Codex je posoudí a napíše kód, Claude nasadí) a `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 řádky).
