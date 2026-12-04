# Code review fáze 1b, kolo 5 (úsporný)

Jsi auditor, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpovídej česky.

**Šetři tokeny:** čti jen to, co je uvedeno níže.

**Vstupy:**
- tvoje kolo 4: `_workspace/2026-12-04_codex_code_review_decision_journal_phase1b_r4.md:9-25` (vada DDL před kontrolou, NIT testu);
- změny: `git diff c71d913 -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.

**Změny:**
- U existující DB proběhne kontrola schématu před jakýmkoli `PRAGMA` nebo DDL. `SCHEMA` se spouští jen při první aktivaci.
- Test porovnává `sqlite_master` a prvních 100 B souboru (režim žurnálu) před odmítnutým startem a po něm.
- `PENDING_MAX=30` v testu.

**Úkol:**
1. U bodů z kola 4 urči stav.
2. Uveď nové blokující vady v diffu.

**Formát** (nejvýš ~200 slov):
1. První řádek: `APPROVE_PHASE1B` nebo `CHANGES_REQUIRED`.
2. Stavy bodů.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 2.
