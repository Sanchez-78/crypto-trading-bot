# Code review fáze 3a-2, kolo 4 (úsporné): export a štítky

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 3: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2_r3.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_export.py scripts/research/pdj_labels.py tests/test_pdj_export.py tests/test_pdj_labels.py`.

**Mapování:**
- **5.** `finalize` si nejdřív výhradně vezme sourozenecký zámek `<root>.finalize.lock` mimo archiv (`O_EXCL|O_NOFOLLOW`), teprve potom ověřuje manifest. Souběžná finalizace proto vždy vrátí `finalize_in_progress`. Zámek se uvolní ve `finally`.
- **6.** Duplicitní cesta v manifestu → `manifest_duplicate_path`.
- **9.** Konečnost se testuje jen u `float`. Celé číslo `10**400` nepůsobí `OverflowError`. Test jde přes `check()`.
- **Nová vada.** `remove_copy` odstraní vlastní kopii i `-wal`/`-shm`/`-journal` ve všech cestách selhání `finalize`.
- **NIT.** Test celočíselného `entry_wall` běží přes `check()`.

Výsledek: 95 testů 3a prošlo.

**Úkol:** ověř tyto body a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~250 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
