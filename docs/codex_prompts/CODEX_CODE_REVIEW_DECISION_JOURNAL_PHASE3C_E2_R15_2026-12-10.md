# Codex: code review E2 kolo 15 (opravy 3 vad z kola 14)

Odpovídej česky, max. ~400 slov. Čti jen uvedené rozsahy. Nic neměň.

Tvoje kolo 14: `_workspace/2026-12-10_codex_code_review_decision_journal_phase3c_e2_r14.md`. `scripts/research/pdj_e2.py` sha256 `f934314f…`.

Opravy:
1. ř. 286–296 `memory_events`: záporný povinný čítač → `ValueError` (→ `NotRun` před zátěží, `Fail` během).
2. ř. 523–546 `check_memory(unreadable)`: `mem_last` se uloží hned po čtení `memory.events`; růst `oom`/`oom_kill` se zjistí před čtením `memory.stat`; když `memory.stat` selže a OOM vzrostl, zastaví `Fail("memory_limit_event:<k>;memory_stat_unreadable:…")`, report má přírůstek OOM.
3. Tamtéž + ř. 1053: parametr `unreadable` platí jen pro chybějící/neplatná data; platný vzorek nad stop pravidlem (OOM růst, S > 448 MiB) je vždy `Fail` (= `E2_FAIL`), i ve vstupní kontrole.

Testy `tests/test_pdj_e2_memory.py` (celý soubor, ~150 řádků): 16 passed (nové: záporné čítače ×3 → Fail/NotRun; OOM + vadný memory.stat → Fail s oběma důvody a delta oom=1, i při `unreadable=NotRun`; vstupní kontrola s oom_kill růstem a S = 448 MiB + 1 → Fail, ne NotRun).

## Otázky
1. Jsou 3 vady opravené bez nové vady?
2. `VERDIKT: E2_RUN_APPROVED|CHANGES_REQUIRED`, vady s řádky.
