# Code review fáze 3b (úsporné): linuxová kopie, dohled, jednotky a protokol testu na serveru

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

Fáze 3a je schválená (`APPROVE_PHASE3A1`, `APPROVE_PHASE3A2`). Protokol testů na serveru plyne z tvého rozhodnutí `_workspace/2026-12-04_codex_decision_phase3_plan.md` §2. **Před prvním spuštěním na serveru musíš protokol schválit.**

**Ke čtení:**
- `scripts/research/pdj_linux_copy.py` celý: kroky 0–5, `/proc` držitelé, inotify přes ctypes, Linux `Env`, `main`;
- `scripts/research/pdj_dbwatch.py` celý: fanotify, pravidlo `MainPID`, identita, heartbeat, `drained`, sken horkých žurnálů;
- `scripts/research/pdj_render_units.py` a `systemd/research/*`;
- `tests/pdj_linux_selftest.py` a `tests/pdj_linux_run.sh`;
- kontext z návrhu `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 722–824: kopie a dohled;
  - 1262–1302: E1 export a dohled.
- v `scripts/research/pdj_export.py` jen `Env`, `dbwatch_verdict` a `RECORD_TYPES`, kvůli kontraktu.

**Fakta o serveru** (zjištěno jen čtením):
- kernel 6.8, `/usr/bin/python3` 3.12, SQLite 3.45;
- `/tmp` i `/opt` jsou ext4 na `/`, volných 14 GB, 2 CPU, 3,8 GB RAM;
- `fanotify` je k dispozici; `inotify` a `fanotify` mají `max_queued_events` 16384;
- bot běží jako root, `WorkingDirectory=/opt/cryptomaster`, `ExecStart /usr/bin/python3 -u start.py`;
- `pytest` na serveru není a nic se instalovat nebude, proto existuje samostatný self-test bez závislostí.

**Protokol běhu** (`pdj_linux_run.sh`):
- `mktemp -d /tmp/pdj_test_XXXX` s režimem 0700 a kopiemi jen čtyř souborů;
- `unshare --pid --fork --mount --mount-proc --propagation private`; uvnitř se `/opt` a `/run/systemd` zakryjí prázdným tmpfs (`mode=000`);
- `nice 19`, `ionice -c3`, `prlimit` (paměť, CPU, velikost souboru) a `timeout -s KILL 900`;
- self-test odmítne běžet, pokud cwd není `/tmp/pdj_test_*`, pokud jsou vidět `/opt/cryptomaster` nebo `/run/systemd/private`, nebo pokud PID namespace není soukromý;
- z hostitele se jen čte `ActiveState`, `MainPID` a `ExecMainStartTimestampMonotonic` před během a po něm (změna → exit 3);
- smaže se jen ověřený vlastní adresář.

**Otázky k rozhodnutí:**
1. Smí dbwatch ve fázi 3b zapisovat `finding` typu `nlink_changed` už při startu? Jde o stav při převzetí, ne o změnu.
2. Stačí `ReadWritePaths` na `-shm`/`-wal` výzkumné DB pro read-only zálohu, nebo raději jiný postup?
3. Je timer `finalize` jako pátý soubor v pořádku? Plán uváděl čtyři.

**Úkol:** najdi chyby, které by mohly:
- přijmout kopii, kterou §B přijmout nesmí;
- propustit cizí zápis;
- ohrozit produkci při testu nebo provozu (blokace bota, zápis mimo archiv, zásah do služeb);
- dát falešně zelený self-test.

Rozhodni otázky 1–3. Ostatní označ `NIT`.

**Formát** (nejvýš ~700 slov):
1. První řádek: `APPROVE_PHASE3B` nebo `CHANGES_REQUIRED`. Druhý řádek: `PROTOCOL_APPROVED` nebo `PROTOCOL_CHANGES`.
2. Blokující vady: soubor:řádek, protipříklad a oprava.
3. Rozhodnutí 1–3.
4. `NIT`: nejvýš 5.
