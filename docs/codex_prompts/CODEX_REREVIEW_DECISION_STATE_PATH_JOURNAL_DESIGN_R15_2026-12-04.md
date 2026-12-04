# Re-review R15 (úsporný): návrh žurnálu PAPER pozic

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpověz česky.

**Šetři tokeny:**
- čti **jen** uvedené rozsahy řádků (`sed -n 'a,bp'`);
- celé soubory ani starší review nečti a repo neprohledávej;
- kód otevírej jen k ověření konkrétního tvrzení.

**Vstupy:**
- `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r14.md:10-30` — tvoje R14 (2 vady, 1 NIT).
- `_workspace/2026-12-01_decision_state_path_journal_design.md` (rev. 15):
  - 39–51: změny rev. 15;
  - 530–552: A3, výzkumný zápis po provozním commitu;
  - 795–813: vyprázdnění fronty dohledu;
  - 950–956: `outcome`;
  - 1276–1287 a 1376–1398: E1;
  - 1644–end: mapování R14.
- Kód podle potřeby:
  - `src/services/paper_close_journal.py:95-115`;
  - `src/services/paper_trade_executor.py:3405-3420`.

**Úkol:**
1. Ke každé připomínce R14 (§1, §2, NIT) urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady rev. 15, pokud nějaké jsou.

**Blokující** (`CHANGES_REQUIRED`) je jen vada, která by při dodržení textu návrhu mohla:
- vytvořit look-ahead;
- zkreslit Δ nebo úplnost populace TEST k falešně kladnému verdiktu;
- ohrozit bota nebo runtime data.

Ostatní je `NIT`. Patří sem:
- konzervativní vyřazení nebo `INSUFFICIENT_DATA`;
- teoretické stavy, které jen sníží přesnost nebo sílu testu;
- implementační body pokryté E1/E2/E4.

**Formát odpovědi**, nejvýš ~600 slov:
1. První řádek: `APPROVE_DESIGN` nebo `CHANGES_REQUIRED`.
2. Tabulka R14: stav a jedna věta.
3. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
4. `NIT`: nejvýš 5 položek po jednom řádku.
