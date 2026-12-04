# Code review fáze 1b, kolo 3 (úsporný): kotva, štítek, cesta

Jsi auditor, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpovídej česky.

**Šetři tokeny:** čti jen to, co je uvedeno níže, ne starší review ani repo.

**Vstupy:**
- tvoje kolo 2: `_workspace/2026-12-04_codex_code_review_decision_journal_phase1b_r2.md:9-35`. Obsahuje částečné body 2, 3, 4, 6 a 5 nových vad;
- změny: `git diff 3251739 -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.

**Hlavní změny:**
- `_finite` odmítá `bool`;
- čas založení cesty se bere z `cfg.mono_ns()`;
- začátek okna musí doložit pozorování symbolu (`first_mono ≤ m0 − 5 s`);
- close bez `close_mono_ns` nebo pozdní close nastaví `close_late`. Pozdní close odstraní překročení a buckety, které leží celé po close;
- `path_complete.completed=1` se v transakci zápisu ověří proti uloženým částem nebo deterministické poznámce o zahození;
- odložené ticky mají strop `PENDING_MAX` s příznakem `pending_overflow`.

**Úkol:**
1. U bodů z kola 2 urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady v diffu: look-ahead, známý štítek tam, kde má být `unknown`, cizí spojení, blokace bota, poškození dat.

Ostatní je `NIT`.

**Formát** (nejvýš ~400 slov):
1. První řádek: `APPROVE_PHASE1B` nebo `CHANGES_REQUIRED`.
2. Tabulka stavů.
3. Nové blokující vady: soubor:řádek a oprava, každá nejvýš 4 řádky.
4. `NIT`: nejvýš 4.
