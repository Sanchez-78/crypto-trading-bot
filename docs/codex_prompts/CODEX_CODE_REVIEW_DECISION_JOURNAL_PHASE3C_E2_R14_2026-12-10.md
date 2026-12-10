# Codex: code review E2 kolo 14 (paměťové stop pravidlo podle rozhodnutí po běhu 4)

Odpovídej česky, max. ~500 slov. Čti jen uvedené rozsahy. Nic neměň.

Tvoje rozhodnutí: `_workspace/2026-12-10_codex_decision_phase3c_e2_run4_fail.md` (varianta A).
Změna je jen v `scripts/research/pdj_e2.py` (sha256 `3cef4720…`) a v novém testu `tests/test_pdj_e2_memory.py`:
- ř. 17–21 docstring stop pravidel;
- ř. 64–69 `MEM_STOP_KEYS`, `MEM_STAT_KEYS`, `MEM_UNRECLAIMABLE_MAX = 448 MiB`;
- ř. 286–308 `memory_events` (beze změny) a nové `memory_stat` (5 klíčů, jen ASCII číslice, jinak výjimka);
- ř. 505–545 `Orchestrator.__init__` (mem_last, mem_max_s, current_step), `memory_report`, `check_memory(fail)`, `tick`;
- ř. 560–570 `step` nastaví `current_step` před úvodní kontrolou;
- ř. 1040–1048 před zátěží: výchozí čítače + `check_memory(NotRun)` (čitelnost všech klíčů → jinak `NOT_RUN`);
- ř. 1083–1090 `finally`: `report["memory"]` z posledních platných hodnot před `cgroup_stats` a teardown.

Ověření: lokálně `pytest tests/test_pdj_e2_memory.py` 11 passed (samostatný růst `max` = jen záznam; růst `oom` i `oom_kill` = Fail; přesně 448 MiB projde, +1 B = Fail a nejvyšší S zůstane v reportu; cache (`file`, `active_file`) se nepočítá; chybějící klíč, `-1`, `1.5`, `x` → Fail během běhu a NotRun před ním; chybějící soubory → Fail). Na serveru (jádro 6.8) `memory_stat()`/`memory_events()` přečetly skutečné soubory `system.slice` správně (jen čtení, soukromý /tmp adresář smazán).

## Otázky
1. Odpovídá implementace přesně specifikaci body 1–4? Najdi vady (pořadí kontrol, výjimky, přípustnost přesné hranice, report při zastavení, pre-check).
2. Verdikt: `E2_RUN_APPROVED` (smím spustit běh 5 stejným postupem) nebo seznam vad.

Formát: `VERDIKT: E2_RUN_APPROVED|CHANGES_REQUIRED`, vady s čísly řádků, rizika.
