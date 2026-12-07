# Code review fáze 3c, E4 kolo 5 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 4: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e4_r4.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_e4.py tests/test_pdj_e4_batch.py`;
- výsledek ze serveru: `_workspace/2026-12-07_pdj_e4_result_r8.json`.

**Mapování:**
- **Párování zápisu se smazáním.** Zpracování dávky je teď čistá funkce `process_batch`. Každá událost `FAN_MODIFY` DB od `MainPID` je jediný token. Smazání žurnálu ho spotřebuje nejvýš jednou: nejdřív token zapsaný během otevřeného žurnálu, pak ze zásoby dávky. Smazání bez tokenu je nejednoznačné, což vede na `NOT_VERIFIED`.
  - Regresní testy `tests/test_pdj_e4_batch.py` (5) pokrývají:
    - dvě smazání a jeden zápis (1 potvrzené, 1 nejednoznačné);
    - sloučený commit;
    - přenos tokenu do další dávky jen jednou;
    - cizí `MODIFY` a smazání bez vytvoření;
    - smazání jiným PID.
- **Konečný stav na disku.** Žurnál přítomný na konci okna u kterékoli DB znamená `FAIL` (`*_journal_present_at_end`), bez ohledu na `open`. Nedokončený sled událostí bez žurnálu znamená `NOT_VERIFIED`.

**Výsledek (celé okno 45 min):** `E4_PASS` 14/14.
- `cache`: 18 potvrzených, 0 nejednoznačných, 0 mimo pořadí.
- `closes`: 36 potvrzených, 0 nejednoznačných, 0 mimo pořadí.
- Žádný žurnál od jiného PID a žádný žurnál na konci.
- `MODIFY` jen od `MainPID` (70), 2 677 vzorků `maps` bez mapování, žádný cizí `MODIFY`.

**Rozhodni:** přijímáš E4 pro aktuální stav serveru, aby mohla začít E2?

**Formát** (nejvýš ~250 slov):
1. První řádek: `E4_ACCEPTED` nebo `E4_REJECTED`.
2. Blokující vady: soubor:řádek a oprava.
