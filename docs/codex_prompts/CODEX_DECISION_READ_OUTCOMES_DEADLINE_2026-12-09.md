# Rozhodnutí: limit v `read_outcomes` podle měření (úsporné)

Jsi auditor a rozhoduješ. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:**
- Tvé review opravy `interrupted` (`_workspace/interrupted_fix_20261208/codex_review.md`, bod 3): `read_outcomes` odložit a nejdřív změřit.
- Oprava rozpočtu je nasazena od 2026-12-08 09:54 UTC. Za 21 h je 0× `interrupted` (dřív 40–96×/den) a 1487 ticků (max mezera 64 s).

**Ke čtení:**
- `_workspace/interrupted_fix_20261208/read_outcomes_measurement.md`;
- `src/services/paper_source_learning.py`, funkce `read_outcomes`;
- `src/services/signal_router.py` ř. 354–367.

**Otázky:**
1. Je chyba `read_outcomes` pravděpodobně skrytá v `P0_REJECT_PAPER_LEARNING`? Stojí za to ji nejdřív prokázat logováním `p0_reason`? To by byla změna v `signal_router.py`, který v artefaktu není.
2. Pokud opravovat, tak čím:
   - jen `PROGRESS_STEPS`;
   - nebo i limit 0,5 s → 1 s;
   - nebo index (vyžaduje zápis do produkční DB, dosud zakázaný).
3. Kdy:
   - samostatně teď, a pak přepočítat `pre` hash v manifestu artefaktu a znovu ověřit artefakt;
   - nebo spolu s nasazením artefaktu decision journalu.
   - Má to vliv na E2 běh 3? Ten běží proti artefaktu, ne proti produkčnímu `paper_source_learning.py`.

**Formát** (nejvýš ~300 slov):
1. První řádek: `READ_OUTCOMES_DECIDED`.
2. Odpovědi 1–3, každá jednou až dvěma větami.
3. Konkrétní seznam změn: soubor, funkce, hodnota.
