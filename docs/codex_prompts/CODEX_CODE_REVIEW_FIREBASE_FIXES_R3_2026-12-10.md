# Codex: code review oprav Firebase/učení – kolo 3

Odpovídej česky, max. ~350 slov. Nic neměň. Tvoje kolo 2: `_workspace/firebase_fixes_20261210/codex_code_review_r2.md`.
Čti jen: `scripts/ops/learning_backup.py` (celý), `_workspace/firebase_fixes_20261210/artifact.diff` jen hunky `trade_executor.py` (`_num`) a `firebase_learning_persistence.py` (`_write_state_document`), testy podle potřeby (`tests/test_learning_backup.py` konec souboru, `tests/test_firebase_learning_fixes_20261210.py`).

## Opravy vad z kola 2
1. **COUNT(*) bez progress handleru**: `table_counts` počítá `COALESCE(SUM(1),0)` (smyčka VM po řádcích → handler se volá; test: handler na 20 000 řádcích je zavolán a dotaz přerušen) a kontroluje termín mezi tabulkami; termín kontrolován i po počtech a po otisku.
2. **Obsazená DB**: zdrojové spojení má `timeout = budget_s` (čekání je součást rozpočtu), `OperationalError` „locked/busy“ → `LockBudgetExceeded("busy")` → opakování sady. Test: `BEGIN EXCLUSIVE` jiného spojení, rozpočet 0,3 s → `LockBudgetExceeded`, doba < 2 s.
3. **source**: `verify` porovnává `source` přesně s `NAME_TO_SOURCE[name]` (relativní cesta ze `SQLITE_FILES`/`PLAIN_FILES`); test se stejnojmenným source bez lomítka.
4. **OverflowError**: `_num` chytá i `OverflowError`; test `10**400` → 1× `[PAPER_EXIT]`, 1× `.add`.
5. **Velikost před kvótou**: `_write_state_document` nejdřív serializuje a měří, `_StateTooLarge` dřív než kontrola `fc.db`/kvóty; test oversize s povolenou i vyčerpanou kvótou → nic nezapsáno, nic nečeká.

Testy: nové 50 passed; overlay existujících 170 passed + týž 1 předem padající test (padá i bez změn). Artefakt `py_compile` OK, EOL po řádcích ověřen proti bajtům serveru.

Nasazení beze změny proti kolu 2 (A trade_executor → B monitor+metrics → C persistence, každé zvlášť s ověřením; pak záloha SQLite).

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
