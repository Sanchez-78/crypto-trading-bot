# Code review fáze 1b, kolo 2 (úsporný): kotva, štítek, cesta

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH a odpovídej česky.

**Šetři tokeny:** čti jen vstupy uvedené níže. Starší review ani repo nečti.

**Vstupy:**
- tvoje kolo 1 (7 vad, NIT): `_workspace/2026-12-04_codex_code_review_decision_journal_phase1b.md:9-30`;
- změny: `git diff 096d341 -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.

Hlavní změny v tomto kole:
- dotyky se vyhodnocují od `m0`, pokrytí štítku se počítá v celém okně;
- kotvu validuje `anchor_problem`. Neúplná kotva má expiraci od začátku cesty;
- buckets a překročení se zapisují až po 30 s (`HOLDBACK_NS` = mez `worker_lag`). Pozdější close nastaví `close_late`;
- `exec_60s` nezávisí na close;
- tabulky `paths` (start), `labels` (u `label_end`) a `path_complete` (poslední položka cestové FIFO, až po částech);
- raw se ukládá jako zabalený `bytearray`.

**Úkol:**
1. U vad 1–7 a NIT urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady v diffu. Za blokující se považuje: look-ahead, známý štítek tam, kde má být `unknown`, cizí spojení, blokace bota, poškození dat.
3. Ostatní je `NIT`.

**Formát** (nejvýš ~400 slov):
1. První řádek: `APPROVE_PHASE1B` nebo `CHANGES_REQUIRED`.
2. Tabulka stavů.
3. Nové blokující vady: soubor:řádek a oprava, každá nejvýš 4 řádky.
4. `NIT`: nejvýš 4.
