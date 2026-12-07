# Code review fáze 3c, E4 kolo 3 + rozhodnutí o cizích zápisech (úsporné)

Jsi auditor a rozhodčí. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 2: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e4_r2.md`;
- změny skriptu: `git diff HEAD~1 -- scripts/research/pdj_e4.py`;
- výsledek ze serveru: `_workspace/2026-12-07_pdj_e4_result_r6.json`;
- mezivýsledky: `_r4.json` (cizí zapisovatelé, viz níže), `_r5.json`.

**Mapování vad kola 2:**
- **E4.4a.** Statická analýza rozvine cesty všech spojení v souborech, které mění nastavení: `vfs`, `mmap_size`, `journal_mode` nebo `ATTACH`.
  - Omezený `Resolver` umí:
    - literály, konstanty modulu i přiřazení na úrovni modulu;
    - f-řetězce, `Path`/`str`/`join` a operátor `/`;
    - `a or b`;
    - `os.getenv` a `os.environ.get` se **skutečným prostředím procesu bota** (`/proc/MainPID/environ`);
    - návratové hodnoty funkcí modulu včetně lokálních proměnných;
    - `self.<attr>` přes přiřazení ve třídě, výchozí hodnoty parametrů a argumenty u všech míst vytvoření instance.
  - Neznámý adresář se nahradí `<dir>/` a jméno souboru se zachová.
  - Kandidát se jménem `cache.sqlite` nebo `paper_open_positions.closes.sqlite`, případně soubor na disku, který je odkazem nebo má inode DB, znamená `FAIL`. Nevyřešené spojení znamená `NOT_VERIFIED`.
  - Spojení v souboru **bez** těchto nastavení může mít jen výchozí hodnoty SQLite, ať míří kamkoli.
  - Ověřeno lokálně i negativně: `LEARNING_ARCHIVE_DB=/x/cache.sqlite` → `FAIL`.
- **E4.4b.**
  - `maps` se vzorkují každou sekundu po **celé** okno (45 min, bez předčasného konce).
  - Události `fanotify` se ke konkrétní DB přiřazují přes inode z `fstat`.
  - Cyklus `-journal` musí jít v pořadí vytvoř→smaž (v každém průchodu se nejdřív čte `inotify`, pak fronta `fanotify`, kam se zápis řadí synchronně) a musí obsahovat zápis `MainPID` téže DB.
  - Každý zápis jiného PID se zaznamená (`pid`, `db`, `mask`, `comm`) a znamená `FAIL`.
- **E4.2.** AST ověřuje konkrétní volání `run_live_tick(...)` a `_run_neural_scheduler(...)` v obou větvích `_loop`. Volání nesmí přepsat `run_tick`. `run_tick` je jen-klíčový parametr s výchozí hodnotou `run_live_tick`, není přepsán a je volán.
- **E4.10.** `st_dev` pro `cache`, `closes` i `/tmp` se zaznamenává a musí být shodné.
- **NIT.** Kontrola prvního příkazu ověřuje i `not keywords`. `handle_signal` předává `reason=RDE_TAKE`, ne `None` (oprava popisu z kola 2).

**Nález z `_r4` k rozhodnutí:** během 45 min zapsaly do DB kromě `MainPID` (2 554 událostí) tři krátkodobé procesy, každý jednou (PID 3749322, 3759702, 3761903). Maska ani `comm` se tehdy nezaznamenaly.
- Čas prvního sedí na `daily-log-fix-prompt-bot.timer` (08:00, `python3 -m src.daily_log_fix_prompt_bot.main` v kódu bota).
- Import `local_persistent_cache` volá `_init_db()`: `sqlite3.connect(cache)` v režimu čtení i zápisu a `CREATE TABLE IF NOT EXISTS`. Zavření pak vyvolá `FAN_CLOSE_WRITE`, i když nic nezapíše.

Patnáctiminutový posluchač žádný cizí zápis nezachytil.

**Výsledek `_r6` (celé okno 45 min):** všechny položky `PASS` kromě E4.4b.
- E4.4a `PASS`. Kandidáti: `learning_archive.sqlite`, `learning_database.sqlite`, `shadow_excursion.sqlite`.
- Cykly `-journal`: `cache` 27/27 se zápisem `MainPID`, `closes` 36/36, žádné mimo pořadí. Vzorků `maps` 2 696 bez mapování.
- Zapisovatelé: `MainPID` 2 650 událostí, jinak **jediná** událost `{"pid": 3781907, "db": "cache", "mask": "0x8", "comm": "journalctl"}`, tedy samotný `FAN_CLOSE_WRITE` bez `FAN_MODIFY`. `comm` se čte až při vyprázdnění fronty, takže může patřit procesu po `exec` nebo jinému procesu s recyklovaným PID.

**Rozhodni:**
1. Přijímáš E4 pro aktuální stav serveru?
2. **Pravidlo dohledu (3b) pro cizí PID:**
   - (a) ponechat `FAN_CLOSE_WRITE` jako `foreign_db_write`, takže takové procesy zneplatní TEST, a pak je před převzetím vypnout nebo přesměrovat;
   - (b) za cizí zápis považovat jen `FAN_MODIFY` a samotný `FAN_CLOSE_WRITE` bez `FAN_MODIFY` zaznamenat jako `foreign_rw_close` (neblokující);
   - (c) jiné.

   Uvaž, že nepotvrzenou stránku vytvoří jen `write()` (`FAN_MODIFY`) a že `FAN_MODIFY` se slučuje, pokud není přečtená.
3. Jsou cizí zápisy z `_r4` (bez masky) blokující pro E4, nebo patří do rozhodnutí 2 a k převzetí ve fázi 4?

**Formát** (nejvýš ~450 slov):
1. První řádek: `E4_ACCEPTED` nebo `E4_REJECTED`.
2. Blokující vady: soubor:řádek a oprava.
3. Rozhodnutí 2 a 3.
4. `NIT`: nejvýš 2.
