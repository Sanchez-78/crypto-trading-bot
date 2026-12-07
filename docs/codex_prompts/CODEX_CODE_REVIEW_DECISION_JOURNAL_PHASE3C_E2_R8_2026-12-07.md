# Code review fáze 3c: E2 skripty, kolo 8 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 7 (`CHANGES_REQUIRED`, 3 vady): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r7.md`.

**Ke čtení** (jen změněná místa v `scripts/research/pdj_e2.py`):
- `JANITOR`;
- funkce `gone`;
- `TestCgroup.teardown`;
- v `run` výpočet `control_dir_removed` při selhání inicializace a `host_clean` spolu s `final` v bloku `finally`.

**Opravy:**

1. **`null` v záznamu.** Validace je ve větvi `else` příkazu `try`, takže každý úspěšně načtený obsah včetně `null` musí být úplný dict. Jinak janitor vrátí rc 4 ještě před úklidem.
2. **Ukončení janitoru.** Všechny výstupy janitoru používají `os._exit(rc)`, takže žádné druhé vyprázdnění rozbitého stdout nenastane. Rc 3/7 se týká startovního úklidu, rc 0/7 konce úklidu.
3. **Ověření nepřítomnosti.**
   - V janitoru i v orchestrátoru ji potvrzuje `gone()`, tedy `os.lstat()`. Nepřítomnost platí jen při `FileNotFoundError`, jiná chyba znamená nepotvrzeno.
   - Při obnově to vede na rc 6 a záznam zůstává, ve startovním úklidu na rc 7.
   - V reportu je odstranění označené jako nepotvrzené.

**Úkol:** ověř opravy 1–3 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~350 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–3 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
