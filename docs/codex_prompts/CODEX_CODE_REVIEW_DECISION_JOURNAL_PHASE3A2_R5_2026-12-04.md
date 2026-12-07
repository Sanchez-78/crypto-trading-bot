# Code review fáze 3a-2, kolo 5 (úsporné): export a štítky

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 4: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2_r4.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_export.py tests/test_pdj_export.py`.

**Mapování:**
- **Zámek finalize.**
  - Sourozenecký soubor `<root>.finalize.lock` se otevře přes `O_CREAT|O_NOFOLLOW` a drží se zámkem jádra: `fcntl.flock(LOCK_EX|LOCK_NB)`, na Windows `msvcrt.locking(LK_NBLCK)`.
  - Zámek uvolní zavření deskriptoru i zánik procesu. Soubor zůstává a neblokuje.
  - Testy: držený zámek dává `finalize_in_progress` a po uvolnění projde; zbylý soubor bez držitele neblokuje.
- **Selhání zápisu po kopii.** Když selže `write_json_replace(meta)` nebo `write_manifest`:
  - obnoví se původní bajty `meta.json` (přes `mkstemp` + `replace`);
  - kopie se odstraní i s vedlejšími soubory;
  - manifest zůstane původní, protože `write_manifest` nahrazuje až nakonec;
  - výsledek je `INSUFFICIENT_DATA` (`finalize_write_failed`) a archiv je znovu konzistentní čekající archiv, takže další pokus projde. Pokrývá to test.

Výsledek: 46 testů exportu a štítků prošlo.

**Úkol:** ověř oba body a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~200 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
