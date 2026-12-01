# Re-review R3: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-01)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r3.md`.

**Tvoje předchozí review:**
- `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md` (rev. 1);
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md` (rev. 2).

Obě skončila CHANGES_REQUIRED.

**Návrh rev. 3:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Mapování R2 je v §F.

**Hlavní změna:** test výstupu C je z tohoto kroku vyřazen (replay nevyřešen) a zůstává jen popisná cesta. Odpadají
hooky v `update_paper_positions` a `bot2/main.py`. Payload `price_tick` se nemění, příjem jde přímým hookem v
`_dispatch`.

## Úkol

1. Ke každé připomínce R2 (tabulka i oddíly „Co zmrazit“ a „Provozní podmínky“) urči **vyřešeno / částečně /
   nevyřešeno**. U nevyřešených uveď konkrétní opravu.
2. Ověř proti kódu nová tvrzení rev. 3:
   - `_finalize_journal_close` (`paper_trade_executor.py:3362`) je jediné společné místo nového i obnoveného close
     a hook s vlastním `try/except` nemůže spustit `_block_paper_state_on_close_error`;
   - místo kopie vstupu po `_require_paper_state_save()` pod zámkem (`:2465`) a účinný limit (`:1235`);
   - přímý `ingest` v `_dispatch` s parametrem `src` od tří volajících (`market_stream.py:234/285/353`), hodnoty
     množství před dosazením nul;
   - hook důvodu v `paper_source_learning.evaluate` (`:440`) bez změny `LearningDecision` a tagů;
   - pořadí `seq` + `put` pod lokálním zámkem a čekání workeru na `seq ≤ boundary_seq`.
3. Najdi nové chyby nebo rizika rev. 3.
4. Je předregistrace B nyní dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E, implementace až po 2. 12. ≥ 09:30 UTC) /
`CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.
