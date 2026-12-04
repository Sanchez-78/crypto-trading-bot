# Re-review R16 (úsporný): návrh žurnálu PAPER pozic

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpověz česky.

**Šetři tokeny:**
- čti **jen** uvedené rozsahy řádků (`sed -n 'a,bp'`);
- celé soubory ani starší review nečti a repo neprohledávej;
- kód otevírej jen k ověření konkrétního tvrzení.

**Vstupy:**
- `_workspace/2026-12-04_codex_rereview_decision_state_path_journal_r15.md:11-25`: tvoje R15 (1 vada, 1 NIT).
- `_workspace/2026-12-01_decision_state_path_journal_design.md` (rev. 16):
  - 39–48: změny rev. 16;
  - 388–393: writer a prioritní fronta;
  - 539–556: A3, `research_close` přes frontu žurnálu;
  - 646–652: kontrola disku;
  - 850–866 a 960–968: §B, kde se čte `research_close`;
  - 1379–1397: E1;
  - 1654–konec: mapování R15.
- Kód podle potřeby: `src/services/paper_trade_executor.py:3405-3420`.

**Úkol:**
1. U R15 §1 a NIT urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady rev. 16, pokud nějaké jsou.

**Blokující** (`CHANGES_REQUIRED`) je jen vada, která by při dodržení textu návrhu mohla:
- vytvořit look-ahead;
- zkreslit Δ nebo úplnost populace TEST k falešně kladnému verdiktu;
- ohrozit bota nebo runtime data.

Ostatní je `NIT`. Patří sem:
- konzervativní vyřazení nebo `INSUFFICIENT_DATA`;
- teoretické stavy, které jen sníží přesnost nebo sílu testu;
- implementační body pokryté E1/E2/E4.

**Formát odpovědi** (nejvýš ~600 slov):
1. První řádek: `APPROVE_DESIGN` nebo `CHANGES_REQUIRED`.
2. Tabulka R15: stav a jedna věta.
3. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
4. `NIT`: nejvýš 5 položek, každá na jeden řádek.
