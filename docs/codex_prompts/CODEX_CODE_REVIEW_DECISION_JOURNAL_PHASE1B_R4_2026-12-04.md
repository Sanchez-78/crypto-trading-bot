# Code review fáze 1b, kolo 4 (úsporný)

Jsi auditor, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpovídej česky.

**Šetři tokeny:** čti jen to, co je uvedeno níže.

**Vstupy:**
- tvoje kolo 3: `_workspace/2026-12-04_codex_code_review_decision_journal_phase1b_r3.md:9-30` (jedna vada schématu, dva NIT);
- změny: `git diff 8243dd9 -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.

**Změny:**
- Existující DB, která má jiné sloupce než `SCHEMA`, start odmítne (`schema_mismatch`). Migrace na místě se nedělá. Kód zatím nikde neběžel, takže starší schéma v provozu neexistuje.
- `pending_overflow` se nastaví jen při předčasném odebrání ticku.
- Test selhání zápisu vyžaduje `(0,)`.

**Úkol:**
1. U vady a obou NIT z kola 3 urči stav.
2. Uveď nové blokující vady v diffu.

**Formát** (nejvýš ~250 slov):
1. První řádek: `APPROVE_PHASE1B` nebo `CHANGES_REQUIRED`.
2. Stavy bodů.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
