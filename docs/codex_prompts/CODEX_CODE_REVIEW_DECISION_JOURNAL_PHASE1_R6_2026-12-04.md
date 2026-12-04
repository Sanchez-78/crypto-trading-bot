# Code review fáze 1, kolo 6 (úsporný): jádro žurnálu rozhodnutí

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH. Odpověz česky.

**Šetři tokeny:**
- čti jen to, co je uvedeno níže;
- starší review nečti a repo neprohledávej.

**Vstupy:**
- tvoje kolo 5: `_workspace/2026-12-04_codex_code_review_decision_journal_phase1_r5.md:9-32` (částečné body a čtyři vady);
- změny: `git diff 9a7150c -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`;
- celý soubor otevírej jen kvůli kontextu.

**Rozsah:** fáze 1 je jádro bez hooků.

**Úkol:**
1. U všech bodů z kola 5 urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady v diffu: look-ahead, blokace bota, poškození dat a chybné přijetí startu nebo konce. Ostatní je `NIT`.

**Formát odpovědi** (nejvýš ~400 slov):
1. První řádek: `APPROVE_PHASE1` nebo `CHANGES_REQUIRED`.
2. Tabulka se stavy.
3. Nové blokující vady: soubor:řádek a oprava, každá nejvýš 4 řádky.
4. `NIT`: nejvýš 4.

**Pozn. k opožděnému `COMMIT`:**
- Pokud se `COMMIT` vrátí po lhůtě, `end_kind` se dodatečně vynuluje.
- Pád mezi těmito kroky zanechá `end_kind`, který je pravdivý. Odčerpání i potvrzení zastavení byly totiž doložené už před transakcí.
- Lhůta 2 s v návrhu A5 chrání bota před čekáním na žurnál, ne pravdivost `end_kind`.
- Pokud to přesto považuješ za blokující, uveď konkrétní scénář chybného přijetí startu.
