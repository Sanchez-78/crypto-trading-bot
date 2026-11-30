# Re-review sběrače rev. 8, kolo D (Codex, 2026-11-30)

Jen audit, bez SSH, nasazení a zápisu souborů. Report vrať česky jako poslední zprávu. Claude ho uloží do
`_workspace/2026-11-30_codex_rereview_micro_recorder_r8d.md`. První řádek: **APPROVE_TO_DEPLOY** nebo
**CHANGES_REQUIRED**.

Tvůj předchozí report je `_workspace/2026-11-27_codex_rereview_micro_recorder_r8c.md`. Opravy najdeš v
`_workspace/2026-11-26_micro_recorder_design.md`, sekce „Rev. 8 po re-review R8c“ (na konci), postup v sekci
„Postup upgradu rev. 6 → rev. 8 (platný…)“ s doplňkem z R8c. Hashe jsou v tabulce sekce R8c. Změny jsou
v commitu HEAD (`git show HEAD`).

Nové od R8c: zpětné verify 24 h rev. 6 (2026-11-30) v `docs/OPERATING_STATE.md`, sekce sběrače. Je OK:
kniha ~99,99 %, 4 082 likvidací, žádný výpadek, RSS stabilně 30 MB.

**Ověř:**
1. `MessageCounts` (zámek, atomické `take`, log mimo zámek, souhrn před `flush`) a souběhový test.
2. Kontrola běžných souborů nové sady v `release_checks`.
3. Hledání v journalu přímo v Bashi.
4. `verify`: start marker běžícího pid, přírůstek knihy, streamované čtení. Je správné hledat start od
   nejnovějšího dne zpět a přírůstek jen v nejnovějším souboru knihy?
5. Pravidla pro výzkum a doplněk postupu (WARN po rollbacku → stop, dva časy přechodu).
6. Testy: server 71 passed, lokálně 61 passed / 10 skipped, mutace 23/23. Chybí podstatná regrese?
