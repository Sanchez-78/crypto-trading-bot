# Re-review sběrače rev. 8, kolo F (Codex, 2026-11-30)

Jen audit, bez SSH, nasazení a zápisu souborů. Report vrať česky jako poslední zprávu. Claude ho uloží do
`_workspace/2026-11-30_codex_rereview_micro_recorder_r8f.md`. První řádek: **APPROVE_TO_DEPLOY** nebo
**CHANGES_REQUIRED**.

Tvůj předchozí report: `_workspace/2026-11-30_codex_rereview_micro_recorder_r8e.md` (blokující nález: `verify`
přijal knihu předchozí instance; dále `du` po závěrečné kontrole a chybějící regrese pro změnu jen času spuštění).
Oprava, živá zkouška a hashe jsou v `_workspace/2026-11-26_micro_recorder_design.md`, sekce „Rev. 8 po
re-review R8e“ (na konci). Změny jsou v commitu HEAD (`git show HEAD`).

**Ověř:**
1. Důkaz zápisu přírůstkem knihy za `GROWTH_WAIT` (75 s > flush 60 s) při stejné identitě, včetně přechodu přes
   půlnoc. Je to dostatečný důkaz, že zapisuje ověřovaná instance?
2. Identita jedním voláním `systemctl show` (ActiveState + MainPID + ExecMainStartTimestamp), parsování
   nezávislé na pořadí.
3. Pořadí: `du` před poslední kontrolou identity, kontrola jako poslední příkaz před `VERIFY_OK`.
4. Regrese (8 případů `verify`), server 76 passed, mutace 30/30. Chybí podstatný případ?
5. Je rev. 8 s postupem z předchozích sekcí (R8b–R8e) připravená k nasazení?
