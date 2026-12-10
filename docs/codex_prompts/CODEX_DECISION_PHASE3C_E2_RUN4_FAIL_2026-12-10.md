# Codex: rozhodnutí po E2 běhu 4 (E2_FAIL memory_limit_event:max)

Odpovídej česky, max. ~500 slov. Čti jen uvedené rozsahy. Nic neměň.

## Fakta
- Report: `_workspace/2026-12-09_pdj_e2_run4_result.json` (celý, 3,5 kB). Pro srovnání běh 3: `_workspace/2026-12-09_pdj_e2_result.json` (jen klíče `capture`, `cgroup_stats`).
- Běh 4: baseline OK (100 intervalů, p99 62,9 s, žádná chyba), peak OK, potom stop během kroku `capture` (v reportu chybí klíč `capture`; trvání 8420 s ≈ konec 2400s záznamu).
- `cgroup_stats` běh 4: `memory.events` max 1, oom 0, oom_kill 0; `memory.peak` 536870912 (= memory.max); io wbytes 592 MB, rbytes 0; CPU 314 s (throttled 207×).
- Běh 3: max 0, peak 169 MB, wbytes 209 MB při capture.jsonl 131 MB (892 135 řádků), CPU 112 s.
- Odhad: capture.jsonl v běhu 4 ≈ 0,5 GB (≈3–4× aktivnější trh); jeho stránková cache se účtuje skupině a při dosažení memory.max jádro reclaimovalo (čítač `max` = „usage was about to go over max“, roste i při úspěšném reclaimu cache). Žádný proces nebyl zabit.
- Úklid ověřen: cgroup pryč, řadiče `cpu memory pids`, `/tmp/pdj_e2_*` pryč; bot active, MainPID 191470 beze změny.
- Kód: `scripts/research/pdj_e2.py` ř. 1–25 (protokol), 61 (`MEM_KEYS`), 278–295, 489–498 (`tick`), 606–636 (`s_capture`). Replay (`pdj_e2_replay.py`) čte prefix capture až 1800 s a zapisuje SQLite deníku v téže skupině → i tam poroste cache.
- Designové rozhodnutí: `_workspace/2026-12-07_codex_decision_phase3c_e2_design.md` bod 1 (memory.max 512 MiB je pevný).

## Možnosti (moje doporučení A)
- **A.** Stop pravidlo podle neuvolnitelné paměti: `max` se dál zaznamenává do reportu, ale stop jen při růstu `oom`/`oom_kill`, nebo když v `memory.stat` platí `anon + kernel + shmem + file_dirty + file_writeback > 448 MiB` (7/8 limitu), čteno při každém ticku; nečitelný `memory.stat` = Fail jako dnes. Limit 512 MiB beze změny.
- **B.** Ponechat `max` jako stop a omezit cache: capture každých 8 MiB `flush + fdatasync + posix_fadvise(DONTNEED)`, totéž při sha256 a čtení v replay. Nepokryje zápisy SQLite uvnitř replay (kód bota), tam může `max` přijít znovu.
- **C.** Jiné.

## Otázky
1. Přijímáš verdikt běhu 4 jako `E2_FAIL` na stop pravidle testu (ne chyba deníku ani bota)? ANO/NE.
2. Kterou možnost volíš a s jakými přesnými podmínkami (prahy, klíče, co do reportu)?
3. Smím po opravě a code review (kolo 14) spustit běh 5 stejným postupem? Nějaká další podmínka?

Formát: `VERDIKT_BEH4: …`, `ROZHODNUTÍ: A|B|C`, přesná specifikace, `BEH5: POVOLEN_PO_REVIEW|NE`, rizika.
