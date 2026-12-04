# Code review fáze 2a (úsporný): hooky do bota

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH a odpovídej česky.

**Šetři tokeny:** čti jen to, co je uvedeno níže, a repo neprohledávej.

**Artefakt** vzniká z ověřených serverových bajtů (`_workspace/decision_journal_20261204/server_copy/`,
`SHA256SUMS.server`) skriptem `_workspace/decision_journal_20261204/build_artifact.py`. Ten obsahuje všechny záplaty
jako dvojice kotva → náhrada a vypisuje manifest pre/post SHA-256.

Ke čtení:
- `build_artifact.py` celý: záplaty `market_stream.py`, `p0_8_plus_live_pipeline.py`, `paper_trade_executor.py`;
- `src/services/paper_decision_journal_v1.py` od `# ── phase 2a` do konce: `activate_runtime`, SIGTERM, `put_*`;
- `tests/test_paper_decision_journal_hooks.py` a `tests/pdj_hook_scenarios.py`;
- kontext serverového kódu jen kolem kotev, podle potřeby v `server_copy/*.py`;
- návrh `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 284–296: obal hooků;
  - 304–324: A0 bod 1;
  - 444–448 a 479–487: A2 značka a hranice;
  - 515–601: A3;
  - 625–636: A4 uzavření;
  - 661–673: A5 ukončení.

**Rozsah 2a** (vše nutné pro B):
- příjem ticků v `_dispatch` se `src` a `qty_present`;
- značka průchodu pipeline;
- značka `boundary` s `research_ref` těsně před kotvou;
- kotva `m0` / `entry_wall` / `m1`;
- událost pokusu u otevření;
- výzkumná pole executoru (`research`, `open_seq` pod zámkem, vrácení při `OSError`);
- kopie otevření;
- kontrola cizího zápisu JSON;
- close a `research_close` po `prepare` (běžná větev i `TIMEOUT_NO_PRICE`);
- close při obnově;
- odebrání `research` z `pos` pro `closed_trade` a `prepare` a ze tří getterů;
- aktivace v `start_live_pipeline_thread`;
- SIGTERM do 2 s s předáním původní obsluze.

**Mimo rozsah 2a** (fáze 2b): auditní záznamy odmítnutých pokusů a stupňů, čítače evaluátoru, důvod učení
z `paper_source_learning` a posun stopu. Fáze 3: export, dohled DB, evaluátor. Tyto položky nehlas.

**Úkol:** najdi chyby, které by mohly:
- změnit chování bota nebo provozní bajty, zvlášť s vypnutým flagem;
- propustit výjimku z hooku do bota;
- zablokovat volající vlákno;
- vytvořit look-ahead;
- poškodit nebo zkreslit doklady pro B (`open_seq`, identita, kotva, `research_close`).

Ostatní označ `NIT`.

**Formát** (nejvýš ~600 slov):
1. První řádek: `APPROVE_PHASE2A` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
3. `NIT`: nejvýš 5.
