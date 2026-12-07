# Code review fáze 3a-2, kolo 6 (úsporné): export

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 5: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2_r5.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_export.py tests/test_pdj_export.py`.

**Mapování:**
- **Původní bajty `meta.json`** se čtou jednou, na začátku, před vznikem kopie. Z nich se parsují i metadata.
- **Rollback po selhání zápisu.**
  1. Nejdřív `remove_copy(dst)`. Starý manifest pak znovu odpovídá sadě souborů, protože `write_manifest` i `write_json_replace` nahrazují až na konci.
  2. Teprve když nová metadata už byla nahrazena, se vrátí staré bajty. Selhání této obnovy dá `finalize_rollback_incomplete`.

  Test se selháním `write_json_replace` (`ENOSPC`) ověří, že metadata zůstanou původní, kopie zmizí a další pokus projde.
- **Zámek** se otevírá s `O_NONBLOCK`, takže FIFO nečeká. `fstat` musí ukázat běžný soubor, jinak `finalize_lock_not_a_regular_file`.

Výsledek: 34 testů exportu prošlo.

**Formát** (nejvýš ~200 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
