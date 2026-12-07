# Code review fáze 3c, E4 kolo 2 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 1: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e4.md`;
- změny skriptu: `git diff HEAD~1 -- scripts/research/pdj_e4.py`;
- výsledek ze serveru: `_workspace/2026-12-07_pdj_e4_result_r3.json` (`E4_PASS`, 14/14);
- mezivýsledek `_r2.json` (E4.1 `FAIL` kvůli mé chybné podmínce na literál `BUCKET`).

**Mapování vad kola 1:**
- **E4.1–2.**
  - `dashboard_v2.py`: `compile()` hlásí `SyntaxError line 39`, takže ho interpret nikdy nenačte. Zaznamenáno; nečitelný soubor (jiná chyba) by vedl na `FAIL`.
  - Kontrolují se všechna volání `open_paper_position`. Důvod se vyhodnotí z klíčového slova i ze 4. pozičního argumentu a konstanty modulu se rozvinou. Nevyhodnotitelný důvod → `FAIL`. Přesně jedno volání s `P0_8_PLUS_EVIDENCE_COLLECTION` (`run_live_tick`); `trade_executor.handle_signal` předává `reason` = `None`.
  - Vazba vlákna (AST): jediný `Thread(target=_loop)` ve `start_live_pipeline_thread`, `_loop` pohání `run_live_tick` a plánovač má výchozí `run_tick=run_live_tick`.
- **E4.3.** Ověřuje se tvar AST: první operace je `if _pdj is not None:`, v ní `try` a v něm první volání `_pdj.note_pipeline_tick()` bez argumentů. Postimage je svázán s hashem z `MANIFEST.sha256` (`--artifact-sha256`).
- **E4.4.**
  - (a) Staticky: ve všech načitatelných souborech se vypíšou všechny řetězce s `vfs`, `mmap_size` a `journal_mode` i klíčová slova `vfs`. Soubor, který zmiňuje kteroukoli DB, je nesmí obsahovat.
  - (b) Dynamicky, tedy účinné nastavení všech spojení běžícího bota:
    - žádné mapování DB v `/proc/MainPID/maps`, tedy `mmap_size` 0;
    - žádné `-wal`/`-shm`;
    - pozorované úplné cykly `-journal` vytvoř a smaž z provozních zápisů, tedy režim `DELETE`: `cache` 2×, `closes` 4× za 45 min.
- **E4.6.** `SQLITE_FCNTL_VFSNAME` přes `ctypes` na otevřeném spojení `main` každé kopie dává `unix`.
- **E4.10.** Porovnání s během 3b:
  - DB leží na stejném souborovém systému jako `/tmp` 3b testu;
  - boot předchází běhu 3b (stejné jádro);
  - odkazy na konkrétní případy `FAN_MODIFY` s PID.
- **Bezpečnostní nález** (automatická kontrola): interpret a knihovna z procesu bota se spustí jen tehdy, když odpovídají allowlistu (`/usr/bin/python3.X`, `/usr/lib/x86_64-linux-gnu/libsqlite3.so.0*`), vlastní je root a skupina ani ostatní do nich nemohou zapisovat (to platí i pro adresář). Jinak `NOT_VERIFIED` bez spuštění.

**Úkol:** přijmi, nebo odmítni E4 pro aktuální stav serveru.

**Formát** (nejvýš ~350 slov):
1. První řádek: `E4_ACCEPTED` nebo `E4_REJECTED`.
2. Blokující vady: soubor:řádek a oprava.
3. `NIT`: nejvýš 3.
