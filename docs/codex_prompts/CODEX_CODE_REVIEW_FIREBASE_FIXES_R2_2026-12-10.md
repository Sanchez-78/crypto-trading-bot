# Codex: code review oprav Firebase/učení – kolo 2

Odpovídej česky, max. ~450 slov. Nic neměň. Tvoje kolo 1: `_workspace/firebase_fixes_20261210/codex_code_review_r1.md`.
Čti jen: `_workspace/firebase_fixes_20261210/artifact.diff` (celý, 332 ř.), `scripts/ops/learning_backup.py` (celý), testy podle potřeby (`tests/test_firebase_learning_fixes_20261210.py`, `tests/test_learning_backup.py`).

## Opravy vad z kola 1
1. **verify** (`learning_backup.py` `verify`): povinná sada `REQUIRED_NAMES`, jen `ALLOWED_NAMES`, `source` musí odpovídat jménu, SQLite musí mít `counts`, `cache.sqlite` neprázdné `outcomes`; SHA-256 ověřen před obnovou i na obnoveném souboru; kontrola SQLite pro každé jméno ze `SQLITE_NAMES` (už ne podle přítomnosti `counts`). Testy: vynechaný žurnál, vynechaný epoch JSON, chybějící counts, chybějící outcomes, cizí jméno, špatný source.
2. **Doba zámku** (`copy_sqlite`): rozpočet `LOCK_BUDGET_S = 2.0` od otevření transakce; progress handler (každých 1000 kroků) přeruší rozpracovaný dotaz, `backup()` po krocích 256 stránek s progress callbackem, který po rozpočtu vyhodí `LockBudgetExceeded` (CPython pak zálohu ukončí), kontrola i po kopii; `finally: conn.close()` vždy uvolní zámek; sada se pak opakuje (max. 5 pokusů, 5 s pauza). Test: rozpočet 0 → výjimka a hned poté zápis jiného spojení s `timeout=0` projde (zámek uvolněn); test opakování sady.
3. **Neúplný `[PAPER_EXIT]`**: bez `bucket` nebo `reason` se nezapočte; test 602 s bez alarmu.
4. **Jeden `[PAPER_EXIT]`**: bezpečné formátování čísel (`_num`: float → formát, jinak `str`), řádek se vypíše vždy právě jednou po lokálním uložení; test pro `None`, `"n/a"`, dict: 1× `[PAPER_EXIT]`, 1× `.add`. Značka `[PAPER_EXIT_LOG_FAILED]` zrušena.
5. **Velikost dokumentu**: `state_json` > 900 000 B → `_StateTooLarge`, snímek se zahodí (neopakuje se každých 5 min), test.
6. EOL: artefakt ověřen po řádcích – nezměněné řádky mají shodné bajty se serverem (server má smíšené CRLF/LF), nové řádky mají EOL podle převahy souboru.

Testy: nové 28 + 17 passed; existující testy dotčených modulů nad overlay repa s artefaktem 170 passed, 1 failed (týž předem padající `test_firebase_learning_persistence_schema::…restart_cycle_preserves_qualification`, padá i na nezměněném kódu).

## Nasazení – rozděleno podle úloh (každé samostatně, po skončení E2 běhu 5 a ověřeném úklidu)
- **A** `trade_executor.py` (log `trades_paper`, `[PAPER_EXIT]`) → restart → ověření (active, nový PID, PAPER, `tick complete`, po prvním zavření `[PAPER_EXIT]` z trade_executor a buď `[PAPER_TRADE_SAVED]` nebo `[TRADES_PAPER_WRITE_FAILED]`, 0× `LEARNING_WRITE_FAILED`).
- **B** `emergency_health_monitor.py` + `metrics_publisher.py` (úloha P1: alarm + označení metrik) → restart → ověření (žádný `LEARNING_STALL`, `scope=legacy_paper_adaptive` v obou logech, dashboard `curl /api/dashboard/metrics` beze změny chování).
- **C** `firebase_learning_persistence.py` → restart → ověření (`[LEARNING_FIREBASE] Async sync thread started`, žádná chyba).
- Každý krok: plné sha256 souboru = `pre` (jinak STOP), záloha, `py_compile`, `install -o root -g root -m 644`, ověřit `post`; rollback = záloha + restart.
- **Záloha SQLite** až po C: `snapshot` v soukromém `/tmp` adresáři na serveru, přenos na PC, `verify`, smazání serverového adresáře.

## Otázky
1. Jsou vady z kola 1 opravené bez nových?
2. `VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, vady s řádky.
