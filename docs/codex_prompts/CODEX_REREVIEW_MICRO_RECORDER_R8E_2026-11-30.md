# Re-review sběrače rev. 8, kolo E (Codex, 2026-11-30)

Jen audit, bez SSH, nasazení a zápisu souborů. Report vrať česky jako poslední zprávu. Claude ho uloží do
`_workspace/2026-11-30_codex_rereview_micro_recorder_r8e.md`. První řádek: **APPROVE_TO_DEPLOY** nebo
**CHANGES_REQUIRED**.

Tvůj předchozí report je `_workspace/2026-11-30_codex_rereview_micro_recorder_r8d.md` (jediný blokující nález:
`verify` může potvrdit jiný běh). Oprava a hashe jsou v `_workspace/2026-11-26_micro_recorder_design.md`,
sekce „Rev. 8 po re-review R8d“ (na konci). Změny jsou v commitu HEAD (`git show HEAD`).

**Ověř:**
1. `run_identity()` (MainPID + ExecMainStartTimestamp v µs, `LC_ALL=C`): je to správné svázání s konkrétním
   spuštěním?
2. Výběr nejnovější značky `start` napříč dny a podmínky `pid` a `ts_ms ≥ systemd start`: odmítne každý
   případ, kdy data nepatří běžící instanci?
3. Závěrečná kontrola `is-active` + stejná identita před `VERIFY_OK`.
4. Regrese (6 případů `verify`) a mutace 26/26, server 74 passed. Chybí podstatný případ?
5. Je teď rev. 8 včetně postupu z předchozích sekcí (R8b, R8c, R8d) připravená k nasazení?
