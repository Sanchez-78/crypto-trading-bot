# Code review fáze 1, kolo 4 (úsporný): jádro žurnálu rozhodnutí

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH. Odpověz česky.

**Šetři tokeny:**
- čti jen to, co je uvedeno níže;
- starší review nečti a repo neprohledávej.

**Vstupy:**
- tvoje kolo 3: `_workspace/2026-12-04_codex_code_review_decision_journal_phase1_r3.md:9-30` (částečné vady 2, 3, 4, 9, R2/2, R2/3 a pět nových);
- změny: `git diff ede904a -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`;
- celý soubor otevírej jen kvůli kontextu.

**Rozsah:** fáze 1 je jádro bez hooků.

**Úkol:**
1. U všech vad z kola 3 urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady v diffu: look-ahead, blokace bota, poškození dat a chybné přijetí startu nebo konce. Ostatní je `NIT`.

**Formát odpovědi** (nejvýš ~400 slov):
1. První řádek: `APPROVE_PHASE1` nebo `CHANGES_REQUIRED`.
2. Tabulka se stavy.
3. Nové blokující vady: soubor:řádek a oprava, každá nejvýš 4 řádky.
4. `NIT`: nejvýš 4.
