# Code review fáze 2b (úsporné): auditní hooky

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

Fáze 2a je schválená: `_workspace/2026-12-04_codex_code_review_decision_journal_phase2a_r3.md`.

**Ke čtení:**
- změny fáze 2b: `git diff a52f2f8 -- _workspace/decision_journal_20261204/build_artifact.py src/services/paper_decision_journal_v1.py tests/pdj_hook_scenarios.py tests/test_paper_decision_journal_hooks.py tests/test_paper_decision_journal_v1.py`;
- serverový kontext jen kolem nových kotev:
  - `server_copy/p0_8_plus_live_pipeline.py` 263–365;
  - `server_copy/p0_8_plus_shadow_evaluator.py` 320–425;
  - `server_copy/paper_source_learning.py` 418–445;
  - `server_copy/paper_trade_executor.py` 2725–2840;
- návrh `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 345–346: fronta událostí;
  - 442–487: A2;
  - 635–636: posun stopu;
  - 649–651: objem odmítnutých pokusů.

**Rozsah 2b:**
- Jeden konečný záznam na každý vrácený kandidátský pokus. Stage je `router`, `quote`, `neural`, `probe`, `map` nebo `open`, outcome `pass`, `reject` nebo `error`, plus reason.
  - Identita: `attempt_seq` na kandidáta.
  - `eval_pre` se kopíruje před revalidací, `eval_post` po ní. Zástupné nuly routeru se ukládají jako `NULL`.
  - Vstupní `LastQuote` jen auditně.
  - Odmítnuté pokusy dostanou pozdní značku hranice (`boundary_kind=late`). Je volitelná: nad `MARK_CAP // 2` se jen spočítá a žurnál se nezastaví.
- `ContextVar` `EVAL_CTX` nastavuje `run_live_tick` kolem `evaluate_symbol` a ve `finally` provede reset. Do něj se zapisují:
  - pasivní čítače evaluátoru: málo svíček, výjimka generátoru, výjimka routeru;
  - učení: `action_before_budget`, `budget_reason` (`not_checked` mimo `PROBE_SOURCES`), `allowed`. Pokus si záznam se svým `signal_id` vezme jednou; bez záznamu dostane `learning_not_recorded`.
- Událost `eval` vznikne jen při nenulovém čítači nebo výjimce.
- Posun stopu: starý `sl`, mono a wall se čtou v zamčeném úseku. Událost `stop_move` se odešle po uvolnění zámku.

**Úkol:** najdi chyby, které by mohly:
- změnit chování bota nebo provozní bajty (zvlášť s vypnutým flagem; návratová hodnota `paper_source_learning.evaluate`, větve pipeline, výjimky);
- propustit výjimku z hooku do bota;
- zablokovat vlákno nebo zastavit žurnál kvůli auditu;
- narušit doklady pro B (2a pole otevření, `attempt_seq` a `research_ref`, `boundary` otevření).

Ostatní označ `NIT`. Mimo rozsah je fáze 3 (export, dohled DB, evaluátor B, zúžení podle E2).

**Formát** (nejvýš ~600 slov):
1. První řádek: `APPROVE_PHASE2B` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
3. `NIT`: nejvýš 5.
