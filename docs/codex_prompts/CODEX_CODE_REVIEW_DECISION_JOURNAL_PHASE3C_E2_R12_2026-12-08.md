# Code review fáze 3c: E2 watcher, kolo 12 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 11 (`CHANGES_REQUIRED`, 3 vady): `_workspace/2026-12-08_codex_code_review_decision_journal_phase3c_e2_r11.md`.

**Ke čtení:** v `scripts/research/pdj_e2.py` ze třídy `Watcher` jen metody `_judge_error`, `_read`, `check` a blok zmrazení v `baseline`.

**Opravy:**
1. **`check()`:** načtení poslední značky, vyhodnocení mezery i zápis důvodu stopu proběhnou v jednom bloku pod zámkem.
2. **Čas chyb:**
   - Společný `last_err_ts` platí pro všechny signatury. Při zmrazení se nastaví na čas poslední značky základny.
   - Tolerovaná chyba s `ts < last_err_ts` znamená `error_time_went_back`. To platí i pro první výskyt a pro různé signatury.
3. **Řádek s oběma vzory:** řádek, který odpovídá `ERROR_RE` i `TICK_RE`, se zpracuje jako chyba a do značek se nepočítá.

**Simulace:**
- tolerovaná chyba s časem před zmrazením → `error_time_went_back`;
- řádek s `tick complete` i `CloseDeliveryUncertain` → `new_error_line`, počet značek se nezměnil.

**Úkol:** ověř opravy 1–3 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí nový běh začít.

**Formát** (nejvýš ~300 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–3 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
