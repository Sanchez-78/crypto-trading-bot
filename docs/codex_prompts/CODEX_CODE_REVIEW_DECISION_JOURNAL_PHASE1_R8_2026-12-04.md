# Code review fáze 1, kolo 8 (úsporný): jádro žurnálu rozhodnutí

Jsi auditor, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpovídej česky.

**Šetři tokeny.** Čti jen to, co je uvedeno níže. Starší review ani repo nečti.

**Vstupy:**
- tvoje kolo 7: `_workspace/2026-12-04_codex_code_review_decision_journal_phase1_r7.md:9-20` (jedna vada v `_freeze_row`);
- změny: `git diff d66f6dc -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.

Pozn.: zadání R7 bylo nástrojem omylem zkráceno. Toto zadání je úplné.

**Rozsah.** Fáze 1 = jádro bez hooků do bota.

**Úkol:**
1. Urči stav vady z kola 7: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady v diffu: look-ahead, blokace bota, poškození dat, chybné přijetí startu nebo konce.

Ostatní je `NIT`.

**Formát** (nejvýš ~300 slov):
1. První řádek: `APPROVE_PHASE1` nebo `CHANGES_REQUIRED`.
2. Stav vady z kola 7 jednou větou.
3. Nové blokující vady: soubor:řádek a oprava, každá nejvýš 4 řádky.
4. `NIT`: nejvýš 3 položky.
