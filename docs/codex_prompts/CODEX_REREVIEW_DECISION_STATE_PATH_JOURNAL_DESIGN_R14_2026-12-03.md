# Re-review R14 (úsporný): návrh žurnálu PAPER pozic

Auditor, ne implementátor. Nezapisuj, nespouštěj SSH ani testy. Česky.

**Šetři tokeny:**
- Čti **jen** uvedené rozsahy řádků (`sed -n 'a,bp'`).
- Celé soubory ani starší review nečti. Repo neprohledávej.
- Kód otevírej jen k ověření konkrétního tvrzení.

**Vstupy:**
- `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r13.md:24-48`: tvoje 4 připomínky R13.
- `_workspace/2026-12-01_decision_state_path_journal_design.md` (rev. 14):
  - 1–58: §0 a změny rev. 14;
  - 388–405: hlídač;
  - 515–560: A3, savepoint;
  - 750–800: `fanotify`;
  - 925–950: sesouhlasení `pnl_known`;
  - 1092–1105: zlomky;
  - 1238–1260 a 1318–1350: E1;
  - 1395–1402: E2;
  - 1428–1447: E4;
  - 1589–1596: mapování R13.
- Kód podle potřeby:
  - `src/services/paper_close_journal.py:95-115`;
  - `src/services/paper_trade_executor.py:1735, 3405-3420`;
  - `src/services/local_persistent_cache.py:300-360`.

**Úkol:** u každé připomínky R13 §1–§4 rozhodni, zda je vyřešená, částečně vyřešená, nebo nevyřešená. Pak uveď nové blokující vady rev. 14, pokud nějaké jsou.

**Blokující** (`CHANGES_REQUIRED`) je jen vada, která by při dodržení textu návrhu mohla:
- vytvořit look-ahead;
- zkreslit Δ nebo úplnost populace TEST k falešně kladnému verdiktu;
- ohrozit bota nebo runtime data.

Ostatní je `NIT`, zejména:
- konzervativní vyřazení nebo `INSUFFICIENT_DATA`;
- teoretické stavy, které jen zhorší přesnost nebo sílu testu;
- implementační body pokryté testy E1/E2/E4.

**Formát odpovědi**, nejvýš ~600 slov:
1. První řádek: `APPROVE_DESIGN` nebo `CHANGES_REQUIRED`.
2. Tabulka R13 §1–§4: stav a jedna věta.
3. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
4. `NIT`: nejvýš 5 položek, po jednom řádku.
