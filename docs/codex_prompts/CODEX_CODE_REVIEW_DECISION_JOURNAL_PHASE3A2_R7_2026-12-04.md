# Code review fáze 3a-2, kolo 7 (úsporné): export

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 6: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2_r6.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_export.py tests/test_pdj_export.py`.

**Mapování:**
- **Test `ENOSPC`** zakáže i `tempfile.mkstemp`, takže ověřuje, že rollback po selhání nahrazení metadat žádný další zápis nepotřebuje. S kódem kola 5 by neprošel.
- **Zámek.** Selhání `os.open` (např. `ENXIO` u FIFO bez čtenáře, `ELOOP` u odkazu) vrátí `finalize_lock_unusable`, ne výjimku.
- **Rollback.** Selhání `remove_copy` se zachytí. Obnova již nahrazených metadat proběhne i tak a výsledek je `finalize_rollback_incomplete`. Pokrývá to test.

Výsledek: 35 testů exportu prošlo.

**Formát** (nejvýš ~150 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
