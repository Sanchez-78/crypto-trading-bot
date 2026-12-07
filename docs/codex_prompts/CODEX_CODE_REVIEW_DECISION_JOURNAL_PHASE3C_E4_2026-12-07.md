# Code review fáze 3c: E4 skript a výsledek (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

E2 smí začít až po přijatém `E4_PASS` (tvé rozhodnutí `_workspace/2026-12-07_codex_decision_phase3c_inputs.md` bod 3).

**Ke čtení:**
- `scripts/research/pdj_e4.py` celý;
- výsledek ze serveru `_workspace/2026-12-07_pdj_e4_result.json`;
- tvůj protokol `_workspace/2026-12-07_codex_decision_phase3c_protocol.md` bod 2.

**Průběh:**
- Spuštěno jako root v `nice 19` a `ionice -c3`.
- Kopie šly jen do `mktemp /tmp/pdj_e4_*`, který se po běhu smazal; staging adresář taky. Na serveru zůstalo 0 souborů `/tmp/pdj_*`.
- `MainPID` i čas startu služby zůstaly beze změny (E4.0).

První běh dopadl `E4_FAIL` kvůli dvěma chybám skriptu, ne kvůli serveru:
- sken zahrnul staré kopie vydání `/opt/cryptomaster/.release-*`, které bot nenačítá;
- jediný pokus o kopii `cache.sqlite` narazil na `IN_CLOSE_WRITE`.

Oprava:
- sken jen v modulech, které `start.py` může načíst: kořenové moduly, `src/` a `bot2/`, bez skrytých adresářů a testů;
- vnořená funkce `start_live_pipeline_thread._loop` je povolený odkaz;
- kopie mají rozpočet exportéru 30 pokusů. Výsledek: `cache` uspěla ve 4. pokusu (3× `db_event:0x8`), `closes` napoprvé.

Druhý běh: všech 12 položek `PASS`.

**Otázky:**
1. Je seznam E4.1–E4.10 úplný vůči bodu 2 protokolu? Chybí doklad „nastavení všech provozních spojení“ pro režim `delete`? E4.4 hledá řetězce `journal_mode` a `mmap_size` a volby `vfs` ve všech souborech, které se dotýkají obou DB.
2. Stačí kontrola prvního příkazu (`note_pipeline_tick` v prvním příkazu `run_live_tick` po docstringu)?
3. Přijímáš výsledek jako `E4_PASS` pro aktuální stav serveru, aby mohla začít E2 (záznam ticků + základna + zátěž)?

**Formát** (nejvýš ~450 slov):
1. První řádek: `E4_ACCEPTED` nebo `E4_REJECTED`.
2. Blokující vady skriptu nebo dokladu: soubor:řádek a oprava.
3. Odpovědi 1–3.
4. `NIT`: nejvýš 3.
