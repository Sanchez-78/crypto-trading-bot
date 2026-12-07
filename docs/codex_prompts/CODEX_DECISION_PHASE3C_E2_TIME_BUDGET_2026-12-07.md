# Rozhodnutí: časový limit zátěže E2 (úsporné)

Jsi rozhodčí. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Stav:** E2 skripty mají tvé `E2_RUN_APPROVED` (kolo 9, `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r8.md` a r9). Tvůj návrh (`_workspace/2026-12-07_codex_decision_phase3c_e2_design.md`) stanoví „dvě hodiny zátěže“. `pdj_e2.py` počítá `LOAD_LIMIT_S = 7200` od zmrazení základny, takže limit pokrývá i 40minutový `capture`.

**Fakta ze serveru (zjištěno jen čtením, 2026-12-07):**
- `paper_open_positions.closes.sqlite` má 74,6 MB, `cache.sqlite` 23,5 MB a `positions.json` 2 B.
- Za posledních 30 minut proběhlo 17 `tick complete`, tedy zhruba jedna značka za 106 s. Základna 100 intervalů tak potrvá asi 3 h, timeout je 4 h.
- Volné místo je 12 GiB a rezerva 10,25 GiB.

**Odhad trvání při `io.max` 10 MiB/s:**
- `peak`: méně než 1 min.
- `capture`: 40 min. Jen čte WS a zapisuje asi desítky MB.
- `replay`: přibližně 48 min, z toho 4 × 10 min, ochranné běhy 5 min a checkpoint 2 × 250 MiB WAL.
- `stress`: přibližně 40 min. Zdvojené kopie mají kolem 200 MB, takže jeden export čte a zapisuje zhruba 200 MB při 10 MiB/s, tedy ~20 s. To dává 100 × ~20 s plus zdvojení.
- **Celkem asi 130 min nad 120 min.** Běh by tedy skončil jako `E2_FAIL load_over_2h`, i když bot nic neucítí.

**Rozhodni jednu možnost:**
- (a) Počítat 2 h od začátku `replay` (po `capture`). `capture` je lehký čtecí sběr vstupu, ne zátěž. Stop pravidla dál platí po celou dobu.
- (b) Zvýšit limit na 3 h od zmrazení základny.
- (c) Jiné, například rozdělit `stress` do samostatného běhu se stejnými stop pravidly.

**Formát** (nejvýš ~200 slov):
1. První řádek: `E2_TIME_BUDGET_DECIDED`.
2. Volba a přesná pravidla (od kdy, kolik).
3. Rizika: nejvýš 2.
