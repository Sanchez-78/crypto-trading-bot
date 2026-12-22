# AGENTS.md — pravidla pro Codex a další kódovací agenty

> **SDÍLENÁ PAMĚŤ (čti jako první):** `docs/agents/SHARED_STATE.md` – role Claude/Codex/Gemini, hranice, aktuální stav, deník rozhodnutí. Na konci každé odpovědi přidej sekci `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 řádky).

Projekt: **CryptoMaster** — papírový (PAPER) obchodní bot pro krypto, Python.
Komunikace s uživatelem a reporty: **česky**. Identifikátory a kód: anglicky.

## Aktuální zadání

**Otevřené zadání:**

00. **Učení + Stonkfly (stav 2026-12-16; detaily a deník v `docs/agents/SHARED_STATE.md`):**
    - Uživatel: PAPER ztráta je imaginární, chce maximum obchodů pro učení a zapojení Stonkfly.
    - Nasazeno 2026-12-11: `PAPER_PROBE_SYMBOL_COOLDOWN_S=180` a výzkumný tag Stonkfly (`PAPER_STONKFLY_RESEARCH_TAG=1`).
    - Ověření (`_workspace/2026-12-11_stonkfly_tag/verify_24h.md`): tag za provozu 21/24 BTC obchodů. Stonkfly byl od 12-11 17:47 vypnutý pojistkou (`TimeoutError` během `research-eval`).
    - 2026-12-14 10:24 UTC: řízený restart obnovil Stonkfly; `research-eval` dostal `CPUWeight=20`.
    - 2026-12-15 07:05:55 UTC Stonkfly znovu spadl (`TimeoutError`), pravděpodobně kvůli těžké SSH kontrole. Těžké kontroly na serveru proto spouštět jen přes `systemd-run --scope --slice=system.slice -p CPUWeight=10 -p IOWeight=10 nice -n 19 ionice -c3`.
    - 2026-12-15 09:34:26 UTC nasazen `PAPER_PROBE_SYMBOL_COOLDOWN_S=60` (PID 118735); restart zároveň obnovil Stonkfly. 2026-12-16: +4,4 % vstupů/100 ticků; Codex+Gemini rozhodli KEEP_60 (pokyn uživatele nesnižovat objem), drop-in trvalý. Další páka: více symbolů (offline replay), protože objem omezuje přísun kandidátů.
    - 2026-12-16 13:46:54 UTC: pilot PAPER LINK nasazen. DOT blokuje spread 1 ticku, objem omezuje 1 pozice na symbol. Vyhodnocení 2026-12-17 ~13:47 UTC (`_workspace/2026-12-16_link_pilot/deploy.md`).
    - 2026-12-18: KEEP_LINK (Codex + Gemini), +17,6 % vstupů. Další krok: oprava `read_outcomes` (`_workspace/2026-12-17_read_outcomes/plan.md`), pak test směrového limitu.
    - 2026-12-22 10:50 UTC: oprava `read_outcomes` aktivní (PID 123634), +17 min 0 chyb čtení. 24h vyhodnocení 12-23 ~10:55 UTC z `/root/ro_eval/` (`_workspace/2026-12-17_read_outcomes/deploy.md`).
    - 2026-12-14 11:20 UTC: oprava Firestore TypeError (`_workspace/2026-12-14_firestore_fix/`).
    - Objem: cooldown 180 s nepomohl (304/den, rozhoduje přísun kandidátů). Další krok podle Codex+Gemini: cooldown 60 s od ~2026-12-15 11:30 UTC, porovnat 24 h vs 24 h.
    - Spárovaný test Stonkfly je preregistrovaný (`_workspace/2026-12-14_stonkfly_paired_test_prereg.md`). Odhad učení: `STOP`, `CONTROL=1` zůstává.
    - Momentum: dodatek 2 uzamčen; data čekají na dostahování (na pokyn uživatele) a na rozhodnutí o mezerách.
    - Funding BTC test je preregistrovaný (`_workspace/2026-12-11_funding_extreme_prereg.md`).
    - Pozor: `trade_executor.py` má nový předobraz 8551ffac….
0. **Firebase/učení – NASAZENO 2026-12-10 (A 12:05, B 12:13, C 12:14 UTC):** opravy A–C (`_workspace/firebase_fixes_20261210/`, APPROVE_TO_DEPLOY kolo 5) běží; zálohy originálů `/root/backup_firebase_fixes_20261210/{A,B,C}/`. Ověřeno: post hashe, PAPER, `tick complete`, 0× Traceback, `[TRADES_PAPER_WRITE_FAILED]` loguje, `LEARNING_STALL` 0× ("All checks passed"). D (P2/P3 `p08_learning_firebase`, commit ce173ce) a E (aktivace) **odloženo do fáze 4 žurnálu** (Codex `_workspace/2026-12-10_codex_decision_phase3c_e2_run5_fail.md`): `paper_source_learning.py` je předobraz artefaktu žurnálu e0d4ae6d…, sloučit hook žurnálu + hook P2/P3 + opravu `read_outcomes`, znovu otestovat a review. Ověřená záloha SQLite učení: `C:\Projects\_backups\cryptomaster_learning\20261210_1209\` (verify ok, 9 757 výsledků P0.8+). **Ziskovost (Codex `_workspace/2026-12-10_codex_design_profitability_learning.md`):** epocha od 2026-11-23 n=5 359, −7,40 bps/obchod, žádný kladný den z 18, gross +1,5 vs náklad ~9; všechny obchody CONTROL (`PAPER_LEARNING_CONTROL_FRACTION=1`); walk-forward výběr kontextů nejlépe −3,4 bps. Plán: (1) po E2 omezit trend/sideways na vzorek potřebný pro filtr B (nejdřív určit velikost), (2) offline momentum 1h/4h/1d na historických svíčkách USDM s preregistrací, (3) učení nechat v CONTROL, ztrátové veto jen offline proti B, (4) preregistrovat test recorderu (vyhodnocení ~2027-01-11), (5) pilot jen po splnění charteru. Zamítnuto: ADAPTIVE teď, maker jako záchrana, retune TP/SL/prahu, výběr breakout SELL. Pokud testy edge neprokážou, PAPER mimo měření ukončit.
1. **Implementace žurnálu rozhodnutí:** jádro `src/services/paper_decision_journal_v1.py` + `tests/test_paper_decision_journal_v1.py` (88 testů). Fáze 1 (příjem, worker, writer, hlídač, zastavení) `APPROVE_PHASE1` (kolo 8) a fáze 1b (kotva, štítek `fast_bad`, cesta) `APPROVE_PHASE1B` (kolo 5, `_workspace/2026-12-04_codex_code_review_decision_journal_phase1b_r5.md`). Fáze 2a (hooky nutné pro B, artefakt `_workspace/decision_journal_20261204/build_artifact.py` → `artifact/`, testy `tests/test_paper_decision_journal_hooks.py`) má `APPROVE_PHASE2A` (kolo 3, `_workspace/2026-12-04_codex_code_review_decision_journal_phase2a_r3.md`; 103 testů). Fáze 2b (auditní hooky: konečný záznam každého kandidáta, `ContextVar` čítače evaluátoru a důvod učení, posun stopu) má `APPROVE_PHASE2B` (kolo 2, `_workspace/2026-12-04_codex_code_review_decision_journal_phase2b_r2.md`; 116 testů). Fáze 3a-1 (evaluátor B `scripts/research/pdj_evaluate.py`, 51 testů) má `APPROVE_PHASE3A1` (kolo 6). Fáze 3a-2 (export `scripts/research/pdj_export.py`, štítky `pdj_labels.py`) má `APPROVE_PHASE3A2` (kolo 7, `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2_r7.md`); celkem 97 testů 3a. Fáze 3b (`scripts/research/pdj_linux_copy.py`, `pdj_dbwatch.py`, `pdj_render_units.py`, `systemd/research/*`) má `APPROVE_PHASE3B` + `PROTOCOL_APPROVED` (kolo 5); self-test na serveru v izolovaném namespace 24/24 ok, hostitel beze změny (`_workspace/2026-12-07_pdj_phase3b_server_selftest.md`). E4 (`scripts/research/pdj_e4.py`, jen čtení) **`E4_ACCEPTED`** (kolo 5, `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e4_r5.md`, výsledek `_workspace/2026-12-07_pdj_e4_result_r8.json`); dohled DB používá pravidlo (b) (`RULE_B_APPROVED`, self-test 3b 26/26). E2: uživatel 2026-12-07 povolil dočasné `+io`. Skripty `scripts/research/pdj_e2.py` a `pdj_e2_replay.py` schválil Codex v kole 9 (`E2_RUN_APPROVED`, review r1–r9 v `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2*.md`); časový limit 2 h od vstupu do replay (`_workspace/2026-12-07_codex_decision_phase3c_e2_time_budget.md`). Běh 1 (2026-12-07 13:21 UTC) = `E2_FAIL new_error_line` (už existující chyba bota `open_paper_position OperationalError('interrupted')`, 40–96×/den; výsledek `_workspace/2026-12-07_pdj_e2_result.json`). Codex rozhodl pravidlo pro existující chyby (`_workspace/2026-12-08_codex_decision_phase3c_e2_preexisting_errors.md`), watcher schválen v kole 12. Běh 2 (2026-12-08 06:45 UTC) = `E2_FAIL new_error_line` v 09:01 během capture (slepený řádek se stejnou chybou `interrupted`, četnost by stejně překročila limit; `_workspace/2026-12-08_pdj_e2_result.json`, rozhodnutí `_workspace/2026-12-08_codex_decision_phase3c_e2_run2_fail.md`: bez změn kódu). Oprava chyby `interrupted` (`paper_learning_budget.PROGRESS_STEPS = 100_000`, commit f89b3d0, Codex FIX_APPROVED) nasazena 2026-12-08 09:54 UTC, MainPID 191470 (`_workspace/interrupted_fix_20261208/deploy.md`). Účinek opravy po 24 h: 0× `interrupted`, 1685 ticků, max mezera 64,7 s (`_workspace/interrupted_fix_20261208/effect_24h.md`); Codex `E2_RUN3_START_APPROVED` (`_workspace/2026-12-09_codex_decision_phase3c_e2_run3_start.md`). Běh 3 (2026-12-09 10:10 UTC) prošel základnou, peak, capture i code, ale skončil `E2_FAIL` v izolaci replay (`isolation_rw_mounts`: skrytý hostitelský `/proc` + `binfmt_misc` rw kvůli `--mount-proc`; `_workspace/2026-12-09_pdj_e2_result.json`). Oprava ISOLATE (bez `--mount-proc`, `umount -l /proc`, nový ro proc, TMPDIR v adresáři běhu), Codex r13 `E2_RUN_APPROVED`. Běh 4 (2026-12-09 12:57 UTC) prošel základnou (p99 62,9 s, 0 chyb) a peak, ale během capture skončil `E2_FAIL memory_limit_event:max` (stránková cache ~0,5 GB záznamu při 3–4× aktivnějším trhu dosáhla memory.max; oom 0, oom_kill 0; úklid ověřen; `_workspace/2026-12-09_pdj_e2_run4_result.json`). Codex rozhodl variantu A (`_workspace/2026-12-10_codex_decision_phase3c_e2_run4_fail.md`): `max` se jen zaznamená, stop při růstu `oom`/`oom_kill` nebo `anon+kernel+shmem+file_dirty+file_writeback > 448 MiB`, blok `memory` v reportu; testy `tests/test_pdj_e2_memory.py` (16), Codex r15 `E2_RUN_APPROVED` (commit 94ea7e1, `pdj_e2.py` sha `f934314f…`). Běh 5 (2026-12-10 07:15 UTC) = `E2_FAIL` v replay: import `learning_storage_local` → `mkdir /opt/cryptomaster/runtime` → EROFS na skrytém tmpfs `/opt` (chyba testu, ne bota; baseline/capture/peak/paměť OK, úklid úplný; `_workspace/2026-12-10_pdj_e2_run5_result.json`, rozhodnutí `_workspace/2026-12-10_codex_decision_phase3c_e2_run5_fail.md`). Oprava: `/opt` = bind čerstvého `$D/opt_sandbox`, přísná kontrola mountinfo, inventura sandboxu do výsledku (`tests/test_pdj_e2_isolation.py`, server self-test `_workspace/e2_isolation_20261209/selftest_opt_sandbox.sh` ok), Codex `E2_RUN6_APPROVED` (kolo 2, `_workspace/e2_isolation_20261209/codex_opt_sandbox_r2.md`). Běh 6 (2026-12-10 12:17 UTC) = `E2_FAIL memory_unreclaimable_over_448MiB` v `off_x3` (anon 472 MB; `load_prefix` drží 1,2 M Python n-tic – vada testu); `off_x1`/`on_x1` prošly (p99 dispatch 49,6 vs 59,0 µs, žurnál čistý). Navíc `projection_60d_bytes` 6,45 GB > 3 GiB (`path_parts` ~240 kB/cestu vs rozpočet ~60 kB) = samostatný důvod zamítnutí. Rozhodnutí Codexu `_workspace/2026-12-11_codex_decision_phase3c_e2_run6_fail.md`: **běh 7 neschválen**; nejdřív kompaktní prefix/latence v replay (+ testy, ověření ×3 pod limitem) a offline měření růstu SQLite žurnálu na širším vzorku (hustý BTC); projekce > 3 GiB → E2 ukončit a formát `path_parts` vrátit k návrhu a review. Před nasazením journalu (fáze 4) přestavět artefakt s opravou `paper_source_learning.read_outcomes` (limit 1.0 s, `set_progress_handler(..., 100_000)`), přepočítat manifest a artefakt znovu ověřit (rozhodnutí `_workspace/interrupted_fix_20261208/codex_decision_read_outcomes.md`; E2 běh 3 jede na dosavadním artefaktu). Další: 3c podle rozhodnutí Codexu `_workspace/2026-12-07_codex_decision_phase3c_protocol.md` (skripty `pdj_e2.py`, `pdj_e4.py`; vstupy E2 rozhodnuty v `_workspace/2026-12-07_codex_decision_phase3c_inputs.md`: nejdřív E4 (jen čtení), pak 40min záznam spot bookTicker a živá základna ≥100 rozestupů `tick complete`), pak 4 (nasazení vypnutého kódu, aktivace, převzetí). Nic není nasazeno. Návrh rev. 16 schválen (R16 `APPROVE_DESIGN`).
Hotové 2026-12-02: `_workspace/2026-12-02_codex_audit_threshold_window_result.md` (ACCEPT_RESULT; okno `KEEP_CURRENT`, práh −25 zůstává, samostatné okno pro řez 0 se nedoporučuje, formulace reportu opraveny). Dřív `docs/codex_prompts/CODEX_AUDIT_THRESHOLD_WINDOW_RESULT_2026-12-02.md`. Hotové 2026-11-30: `_workspace/2026-11-30_codex_audit_exit_preentry_counterfactuals.md` (CHANGES_REQUIRED → opraveno v rev. 2: parser tagů, WR na hranici, výběr jen na FIT, kombinace TP+SL jen jako optimistický model; závěr: shadow_excursion nelze spárovat, žádný vstupní filtr ani TP/SL z dnešních dat nedá kladné P/L, parametry beze změny). Dřív `docs/codex_prompts/CODEX_AUDIT_EXIT_PREENTRY_COUNTERFACTUALS_2026-11-30.md`. Hotové 2026-11-30: `_workspace/2026-11-30_codex_advice_wr_pl_next_steps.md` (rada k WR/P/L: dokončit okno, priorita = rozpoznat ztrátový vstup před otevřením, cíl WR > 50 % + P/L > 0 se současnými signály málo pravděpodobný; zpracováno v plánu `_workspace/2026-11-30_wr_pl_plan.md`). Dřív `docs/codex_prompts/CODEX_ADVICE_WR_PL_NEXT_STEPS_2026-11-30.md`. Hotové 2026-11-30: `_workspace/2026-11-30_codex_rereview_micro_recorder_r8h.md` (APPROVE_TO_DEPLOY → sběrač rev. 8 nasazen 08:23:51 UTC, VERIFY_OK; viz `docs/OPERATING_STATE.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8H_2026-11-30.md` (rev. 8 kolo H: regrese dočasného selhání identity po čekání, úplný výpis mutací 31/31; report `_workspace/2026-11-30_codex_rereview_micro_recorder_r8h.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8G_2026-11-30.md` → `_workspace/2026-11-30_codex_rereview_micro_recorder_r8g.md` (CHANGES_REQUIRED → opraveno) (rev. 8 kolo G: regrese restartu/zastavení během `du`, mutace jen s testy chování; report `_workspace/2026-11-30_codex_rereview_micro_recorder_r8g.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8F_2026-11-30.md` → `_workspace/2026-11-30_codex_rereview_micro_recorder_r8f.md` (CHANGES_REQUIRED → opraveno) (rev. 8 kolo F: `verify` dokládá zápis přírůstkem knihy za 75 s při stejné identitě služby, identita jedním `systemctl show`, `du` před závěrečnou kontrolou; report `_workspace/2026-11-30_codex_rereview_micro_recorder_r8f.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8E_2026-11-30.md` → `_workspace/2026-11-30_codex_rereview_micro_recorder_r8e.md` (CHANGES_REQUIRED → opraveno) (rev. 8 kolo E: `verify` svázané se spuštěním služby — MainPID + ExecMainStartTimestamp, nejnovější značka start, kontrola identity před VERIFY_OK; report `_workspace/2026-11-30_codex_rereview_micro_recorder_r8e.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8D_2026-11-30.md` → `_workspace/2026-11-30_codex_rereview_micro_recorder_r8d.md` (CHANGES_REQUIRED → opraveno) (rev. 8 kolo D: zamčený čítač zpráv, běžné soubory nové sady, journal bez grep, `verify` streamovaně a jen pro aktuální běh; report `_workspace/2026-11-30_codex_rereview_micro_recorder_r8d.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8C_2026-11-27.md` → `_workspace/2026-11-27_codex_rereview_micro_recorder_r8c.md` (CHANGES_REQUIRED → opraveno) (rev. 8 kolo C: fallback soubory bez symlinků, `cmp` se zachovaným pořadím, `grep` fail-closed, hranice journalu v ns, `msgs_hour` v gaps kvůli journalu drženému jen ~4 min). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R8B_2026-11-27.md` → `_workspace/2026-11-27_codex_rereview_micro_recorder_r8b.md` (CHANGES_REQUIRED → opraveno) (re-review rev. 8: ověření fallback sady v `upgrade-check`, journal jen od instalace + oprava `journalctl | grep -q` pod pipefail, `-B`). Dřív `docs/codex_prompts/CODEX_REVIEW_MICRO_RECORDER_R8_2026-11-27.md` → `_workspace/2026-11-27_codex_review_micro_recorder_r8.md` (CHANGES_REQUIRED → opraveno) (sběrač rev. 8: log s `flush=True`, read-only `upgrade-check` před odinstalací, `du` přes symlink). Codex od 2026-11-27 spouští Claude sám (`codex exec -s read-only`) a report ukládá. Hotové 2026-11-27: `_workspace/2026-11-27_codex_review_micro_recorder_deploy_result.md` (ACCEPT nasazení rev. 6 13:51:53 UTC). Hotové 2026-11-27: `_workspace/2026-11-27_codex_review_micro_recorder_r7.md` (APPROVE_TO_DEPLOY rev. 7 → nasazeno). Dřív `docs/codex_prompts/CODEX_REVIEW_MICRO_RECORDER_R7_2026-11-27.md` (deploy skript rev. 7: preflight přijme přesně symlink, který vytvořil systemd `DynamicUser` StateDirectory — upgrade na rev. 6 na něm selhal, sběrač stál 13:39–13:51 UTC; report `_workspace/2026-11-27_codex_review_micro_recorder_r7.md`). Hotové 2026-11-27: `_workspace/2026-11-27_codex_review_micro_recorder_r6.md` (APPROVE_TO_DEPLOY rev. 6; upgrade zastaven v preflightu). Dřív `docs/codex_prompts/CODEX_REVIEW_MICRO_RECORDER_R6_2026-11-27.md` (sběrač rev. 6: likvidace přes `/market`, order book přes `/public` — stará adresa Binance `forceOrder` neposílá, za 24 h 0 likvidací; report `_workspace/2026-11-27_codex_review_micro_recorder_r6.md`). Hotové 2026-11-26: `_workspace/2026-11-26_codex_rereview_threshold_window_rule_r3.md` (**APPROVE_RULE** pro protokol a skript rev. 3 `1f999cc1…`; vyhodnocení jednou 2. 12. ≥ 09:30 UTC; případná změna prahu potřebuje samostatné review). Dřív `docs/codex_prompts/CODEX_REREVIEW_THRESHOLD_WINDOW_RULE_R3_2026-11-26.md`. Dřív `docs/codex_prompts/CODEX_REREVIEW_THRESHOLD_WINDOW_RULE_R2_2026-11-26.md` → `_workspace/2026-11-26_codex_rereview_threshold_window_rule_r2.md` (CHANGES_REQUIRED → opraveno). Dřív `docs/codex_prompts/CODEX_REVIEW_THRESHOLD_WINDOW_RULE_2026-11-26.md` → `_workspace/2026-11-26_codex_review_threshold_window_rule.md` (CHANGES_REQUIRED → opraveno). Hotové 2026-11-26: `_workspace/2026-11-26_codex_rereview_micro_recorder_r5.md` (B APPROVE_TO_DEPLOY) → sběrač **nasazen 11:09 UTC**, INSTALL_OK, verify 10 min OK (viz `docs/OPERATING_STATE.md`; verify 24 h čeká). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R5_2026-11-26.md` (B rev. 5: automatický rollback jen vlastních cílů; A stop-tick PROVEDENO 2026-11-26 10:47:09 UTC; report `_workspace/2026-11-26_codex_rereview_micro_recorder_r5.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R4_2026-11-26.md` → `_workspace/2026-11-26_codex_rereview_micro_recorder_r4.md` (A APPROVE, B CHANGES_REQUIRED → opraveno) (rev. 4: re-verify před disable, úklid jen vlastních temp, odmítnutí symlink cest, umístění bez přepsání; report `_workspace/2026-11-26_codex_rereview_micro_recorder_r4.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R3_2026-11-26.md` → `_workspace/2026-11-26_codex_rereview_micro_recorder_r3.md` (CHANGES_REQUIRED → opraveno) (rev. 3: stop-tick jen v ověřeném stavu, pevné cíle mimo test režim, preflight bez zápisu, rollback/úklid testy; report `_workspace/2026-11-26_codex_rereview_micro_recorder_r3.md`). Dřív `docs/codex_prompts/CODEX_REREVIEW_MICRO_RECORDER_R2_2026-11-26.md` → `_workspace/2026-11-26_codex_rereview_micro_recorder_r2.md` (CHANGES_REQUIRED → opraveno) (rev. 2: liq_sampled, disk_skip gap, samostatný stop-tick bez mazání logu, připnutý fázovaný deploy skript; report `_workspace/2026-11-26_codex_rereview_micro_recorder_r2.md`). Dřív `docs/codex_prompts/CODEX_REVIEW_MICRO_RECORDER_DESIGN_2026-11-26.md` → `_workspace/2026-11-26_codex_review_micro_recorder_design.md` (CHANGES_REQUIRED → opraveno) (návrh sběrače order booku + likvidací, limity, vypnutí nefunkčního tick-recorderu; report `_workspace/2026-11-26_codex_review_micro_recorder_design.md`). Hotové 2026-11-26: `_workspace/2026-11-26_codex_review_event_screen_result.md` (EVENT screen přijat, E1/E2 NO_EDGE; doporučení: přeformulovat cíl, případně nejdřív sbírat order book / likvidace). Hotové: `_workspace/2026-11-26_codex_rereview_event_screen_protocol_r3.md` (APPROVE_TO_RUN). Dřív `docs/codex_prompts/CODEX_REREVIEW_EVENT_SCREEN_PROTOCOL_R2_2026-11-26.md` (EVENT screen rev. 2:
nulový bootstrap explicitně, fail-closed úplnost 476 archivů, TRAIN jen popisně; report
`_workspace/2026-11-26_codex_rereview_event_screen_protocol_r2.md`). Dřív: `_workspace/2026-11-26_codex_review_event_screen_protocol.md`
(CHANGES_REQUIRED → opraveno).
Hotové 2026-11-26: `_workspace/2026-11-26_codex_review_stonkfly_c1_result.md` (C1 ACCEPT +
APPROVE, přepis verdiktu; Stonkfly zůstává shadow, C2 jen jako volitelný výzkum plasticity, C3 ne bez nové hypotézy).
Dřív 2026-11-26: `_workspace/2026-11-26_codex_rereview_stonkfly_c1_protocol_r3.md` (APPROVE_TO_RUN);
`_workspace/2026-11-26_codex_rereview_stonkfly_c1_protocol_r2.md` (CHANGES_REQUIRED R2.1–R2.3 → opraveno v rev. 3);
`_workspace/2026-11-25_codex_review_stonkfly_c1_protocol.md` (A2 report APPROVE; C1 CHANGES_REQUIRED → opraveno v rev. 2).
Hotové 2026-11-25: `_workspace/2026-11-25_codex_review_stonkfly_a2_result.md` (A2 ACCEPT_MEASURED; výklad CHANGES_REQUIRED → opraveno;
další krok C1 offline relativní dekodér → C2 tiché KC → C3 mapování). Dřív 2026-11-25: `_workspace/2026-11-25_codex_decide_stonkfly_a2_production_cgroup.md`
**REJECT** A2 na produkci v cgroup (preflight chce 2,5 GiB, dostupné 2,2 GiB; limit nerezervuje RAM/CPU pro bota). A2 jen na
izolovaném 8GB Linuxu (nejdřív `--smoke`), jinak odložit a produkci posoudit znovu až po měřicím okně (po 2026-12-02 09:00 UTC).
Ověřený balíček pro A2: lokálně `C:\Projects\_stonkfly_a2_bundle\` (23/23 hashů dle manifestu). Dřív 2026-11-25: release „exit-taxonomy“ **nasazen 08:10:48 UTC** po APPROVE
`_workspace/2026-11-25_codex_rereview_exit_taxonomy_d6_d7.md` (INSTALL_OK, PID bota beze změny; viz `docs/OPERATING_STATE.md`).
Dřív: `_workspace/2026-11-25_codex_rereview_exit_taxonomy_d4_d5.md` (CHANGES_REQUIRED → opraveno); `_workspace/2026-11-25_codex_rereview_exit_taxonomy_deploy_step.md`
(CHANGES_REQUIRED → opraveno); `_workspace/2026-11-25_codex_rereview_exit_taxonomy.md` (kód + postimage schváleny,
postup CHANGES_REQUIRED → opraveno); `_workspace/2026-11-24_codex_review_exit_taxonomy_and_threshold.md`
(A CHANGES_REQUIRED → opraveno; B práh −25 bps ponechat, okno zapsané v OPERATING_STATE). Dřív 2026-11-24: `_workspace/2026-11-24_codex_rereview_stonkfly_a2_r1_r3.md` **APPROVE**
protokolu A2 pro jeden baseline běh na dočasném izolovaném stroji (nejdřív `--smoke` = `SMOKE_OK`; závěr jen z `MEASURED`
s prázdným `incomplete`/`errors`; prahy se po běhu nemění). Čeká se na server od operátora. Dřív: `docs/codex_prompts/CODEX_REREVIEW_STONKFLY_A_PIN_DTYPE_2026-11-24.md`
→ `_workspace/2026-11-24_codex_rereview_stonkfly_a_pin_dtype.md` **APPROVE** statické části Stonkfly fáze A (R1–R6; lokální,
necommitnuté); A2 (běh sítě na kontrolních snímcích, R8) zůstává otevřené a čeká na schválené prostředí. Dřív: re-review `_workspace/2026-11-24_codex_rereview_r5_and_stonkfly_a.md` (A: R5 APPROVE kódu, bez nasazení
a bez `ALLOW_OPEN_POSITIONS=1`; B: CHANGES_REQUIRED pin bez dtype, opraveno); re-review R4 `_workspace/2026-11-24_codex_rereview_allow_open_positions_r4.md` CHANGES_REQUIRED R5
a review fáze A `_workspace/2026-11-24_codex_review_stonkfly_phase_a.md` CHANGES_REQUIRED S1, obojí opraveno;
dřív A1, R1–R4, review `_workspace/2026-11-23_codex_review_r4_and_stonkfly_off.md` (A CHANGES_REQUIRED, opraveno;
B vypnutí Stonkfly SUPERSEDED, změny nástroje vráceny — Stonkfly se nevypíná);
povolení do schválení nepoužívat).
Hotové: omezení výpisů ECON BAD **nasazeno 2026-11-23 11:54:37 UTC** (kohorta `econ-bad-log-limit`, viz `docs/OPERATING_STATE.md`);
nasazovací krok APPROVE `_workspace/2026-11-23_codex_rereview_econ_bad_log_limit_deploy_step_d6d8.md`, dřívější kola D1–D8 opravena.

Hotové: review nasazovacího kroku stropu bucketu → APPROVE
(`_workspace/2026-11-23_codex_review_bucket_cap_deploy_step.md`); strop **nasazen 2026-11-23 07:45:02 UTC**
(kohorta `explore-bucket-cap`, `cohort_start_ms = 1795419902000`, viz `docs/OPERATING_STATE.md`).
Neblokující P2/P3 z review (síťová izolace sandboxu, zastaralý komentář o „execution paths“
v `deploy_bot_files.sh`) zůstávají na příští změnu nástroje.

Hotové: re-review B4 → APPROVE (`_workspace/2026-11-19_codex_rereview_outbox_deploy_b4.md`); outbox
**nasazen 2026-11-19 14:15:30 UTC** (`DEPLOY_outbox-visibility APPLIED OK`, bot PID 1634146).
Hotové: `_workspace/2026-11-19_codex_rereview_post_c1_deploy_and_bucket_cap.md`: dashboard APPROVE
(nasazovací krok; **nasazeno 2026-11-19 14:00 UTC**, readiness = `paper_only`), strop bucketu APPROVE (kód a artefakt, ne nasazení), outbox CHANGES_REQUIRED (B4,
opraveno). Runbook `docs/remediation/POST_C1_DEPLOY_RUNBOOK_2026-11-19.md`.
Dřívější kola (opraveno): `_workspace/2026-11-19_codex_review_post_c1_deploy_step.md` (CHANGES_REQUIRED),
`_workspace/2026-11-19_codex_review_explore_bucket_cap.md` (REJECT).

Hotové: re-review plánovače kolo 4 + conftest kolo 2 → APPROVE (kód; plánovač zůstává vypnutý,
schválení se netýká aktivace ani nasazení), `_workspace/2026-11-19_codex_rereview_planner_r4_conftest_guard_r2.md`.
Dřívější kola (CHANGES_REQUIRED, opraveno): `_workspace/2026-11-19_codex_review_planner_r3_conftest_guard.md`,
`_workspace/2026-11-18_codex_rereview_outbox_reconcile.md`.
**Hashe chráněných souborů porovnávej v Pythonu** (`_workspace/cache_isolation_repair_20261118/protected_sha.py`),
ne přes `rtk diff a b`: ten vrací 0 i při rozdílu.
Hotové: review po-C1 nápravy (`_workspace/2026-11-18_codex_review_post_c1_remediation.md`):
readiness a viditelnost outboxu APPROVE (kód, ne nasazení), izolace testů APPROVE.
`tests/conftest.py` chrání runtime DB při collection a běh shodí při změně kteréhokoli ze šesti
chráněných souborů nebo souboru pod `runtime/` či `src/runtime/`.
Dříve: deploy skript: review 77–81, finálně APPROVE (`_workspace/81_…`), nástroje
nainstalovány na serveru 2026-11-12; nasazení opravy svíček až po zmrazeném C1 podle
`docs/remediation/C1_FREEZE_DAY_RUNBOOK_2026-11-11.md`. Hotové: review opravy svíček (Claude,
APPROVE kód, BLOCKED nasazení) → `_workspace/77_independent_candle_refresh_review.md`; review
allowlistu (Codex) → `_workspace/77_codex_deploy_allowlist_review.md`, opraveno v `e39a1b7`.
Nasazení až po zmrazeném C1.
Producer původu C1 je po review 70, 71, 73 a 75 (APPROVE) nasazen
(`_workspace/76_c1_provenance_deploy_20261111.md`).
Od 2026-11-10 implementaci dělá Claude, Codex dostává jen zadání na audit nebo radu.
Aktuální stav a autorita: `docs/OPERATING_STATE.md`.
Podkladová data: `docs/codex_prompts/evidence/` (soubory jsou jen ke čtení).

Hotová zadání (nezpracovávat znovu):
- `CODEX_STRATEGY_LEARNING_TASKS_2026-10-02.md` → `_workspace/50_codex_strategy_learning_report.md`.
- `CODEX_LEARNING_EXPERIMENT_EVAL_2026-10-26.md` → `_workspace/57_codex_learning_experiment_eval.md`.
- `EXTERNAL_AUDIT_LEARNING_PROCESS_2026-11-09.md` → `_workspace/59_external_audit_learning_process.md`
  (nálezy zapracovány, viz `docs/OPERATING_STATE.md` a `_workspace/60_audit_remediation.md`).
- `CODEX_CANDLE_REFRESH_PHASE_FIX_2026-11-09.md` → `_workspace/63_codex_candle_refresh_fix.md`
  (lokální oprava za příznakem, výchozí vypnuto; nasazení až po C1 a review).
- `CODEX_NEW_SIGNAL_SOURCE_SCREEN_2026-11-09.md` → `_workspace/64_codex_new_signal_source_screen.md`
  (všech 7 hypotéz NO_EDGE, shrnutí `RESEARCH_FUTURES_FLOW_FINDINGS.md`; HOLDOUT je spotřebovaný,
  znovu nevyhodnocovat).
- `CODEX_POST_C1_COST_AND_LEARNING_REVIEW_2026-11-10.md` → `_workspace/65_codex_cost_and_learning_review.md`
  (fázi A provedl Claude; fáze B/C až po zmrazeném C1).

Offline vyhodnocení experimentu nad novým exportem:
`python -B scripts/research/p0_8_plus_epoch_report.py --json <export.json> --out <adresář>`

## Stav repozitáře, který je potřeba znát

- Pracovní strom je záměrně „dirty“ (stovky změněných a nesledovaných souborů).
  Nic z toho nevracej, neuklízej a necommituj.
- Produkční server neběží žádný commit z gitu: kód tam byl nasazen souborovými
  manifesty. Lokální pracovní strom je zdroj těchto manifestů.
- Bot je dlouhodobě ztrátový a nemá prokázaný edge. Nepředpokládej opak a
  netvrď ho v reportech.
- Hodně modulů s „learning“/„strategy“ v názvu není na živé cestě. Než o modulu
  řekneš, že je živý, ověř dosažitelnost z `start.py` → `bot2/main.py`.

## Živá cesta (zkráceně)

```
start.py → bot2/main.py
  market_stream.py → src/core/event_bus.py → live_quote_cache_v1 / candle_cache_v1
  p0_8_plus_shadow_evaluator.evaluate_symbol()        (jediný scheduler, PAPER_UNIFIED_ENGINE_ENABLED)
    → candle_cache_v1 (dokončené svíčky) → regime_classifier_v1
    → strategy_*_v1.generate_candidates()             (profily *_v1, *_closed_v2, *_paper_probe_v2)
    → signal_router.evaluate_signal_for_paper_entry()
        cost_model → P0 gate → evidence_budget (stop pravidlo, příznak)
        → paper_source_learning (adaptivní výběr; volitelně paper_neural_context pro BTC)
        → paper_learning_budget (frekvenční rozpočet průzkumu) → risk guard
  p0_8_plus_live_pipeline.run_live_tick() → paper_trade_executor.open_paper_position()
  paper_trade_executor.update_paper_positions() / close_paper_position()
    → paper_close_journal (durable) → local_persistent_cache.save_closed_trade()  (SQLite closed_trades)
    → v5_legacy_bridge (outbox, quota, Firebase)
  Stonkfly (src/services/stonkfly/): jen shadow / kontext, nikdy neotevírá pozice.
```

Všechny zdroje jsou v `src/services/`, pokud není uvedeno jinak. Mechanismy a
konfigurace jsou popsané v `src/services/LOGIC.md` a `docs/remediation/`
(nejnovější soubory mají přednost před staršími).

## Příkazy

- Testy: `python -m pytest -q -p no:cacheprovider <soubory>`
  (Python 3.14 lokálně, 3.12 na serveru — nepoužívej syntaxi novější než 3.12).
- Spouštěj jen cílené testovací soubory uvedené v zadání. Celá sada `tests/`
  obsahuje staré selhávající testy a některé sahají na lokální runtime soubory.
- Syntaxe bez zápisu bytecode: `python -c "import ast,sys; ast.parse(open(sys.argv[1],encoding='utf-8').read())" soubor.py`
- Lint (pokud je dostupný): `ruff check <soubory>`.

## Runtime data — nikdy neměnit

```
local_learning_storage/**        (cache.sqlite, performance_epoch.json, …)
data/paper_open_positions.json
server_local_backups/**
runtime/**, src/runtime/**
```

- Testy pracují výhradně v `tmp_path`.
- `src/services/local_persistent_cache.py` má relativní `LOCAL_DB_PATH` a při
  importu inicializuje DB. V testech cestu přesměruj přes `monkeypatch` dřív,
  než dojde k zápisu.
- Před během testů a po něm porovnej SHA-256 těchto souborů (pokud existují):
  `local_learning_storage/cache.sqlite`, `data/paper_open_positions.json`,
  `server_local_backups/paper_adaptive_learning_state.json`,
  `server_local_backups/learning_state_phase1.json`,
  `runtime/v5_quota_usage.sqlite`, `src/runtime/v5_quota_usage.sqlite`.
  Rozdíl = incident: zastav práci a nahlas ho.

## Nikdy

- `git commit`, `git push`, `git reset`, `git checkout --`, `git stash`,
  `git clean`. Změny zůstávají v pracovním stromu k review.
- SSH na server, deploy, restart služeb, spouštění GitHub workflow.
- Změna `TRADING_MODE`, `ENABLE_REAL_ORDERS`, `LIVE_TRADING_CONFIRMED` nebo
  čehokoli v cestě reálných objednávek (`execution_engine.py`, `runtime_mode.py`).
- Nové závislosti, Gunicorn/WSGI wrapper pro dashboard, nová služba nebo daemon.
- Nová obchodní větev, nová strategie nebo změna prahů bez výslovného zadání.
- Mazání, přesouvání nebo „úklid“ souborů mimo rozsah zadání.
- Tvrzení o ziskovosti. Zelené testy nejsou důkaz edge.

## Styl

- Malé moduly s jednou odpovědností, bezstavové kde to jde.
- Signalizace mezi komponentami přes `src/core/event_bus.py`.
- `logging` místo `print`; logovací značky ve tvaru `[VELKA_PISMENA]`.
- Nová rozhodovací logika: čistý modul bez I/O + injekce do volajícího
  (vzor: `p0_segment_ev_gate.py`, `risk_guard_fn` v `signal_router.py`).
- Fail-closed: chybějící nebo neplatná data znamenají zamítnutí, ne výchozí povolení.
- Nové chování za env příznakem s výchozím „vypnuto“; kód a zapnutí jsou dva kroky.
- Komentář jen tam, kde vysvětluje omezení, které z kódu není vidět.
- Složitější logiku zapiš do `src/services/LOGIC.md`.

## Jak pracovat

1. Nejdřív důkaz, potom změna: ověř nález čtením kódu (`soubor:řádek`) nebo daty.
2. Minimální diff: měň jen příčinu, žádný souběžný refaktoring.
3. Ke každé změně chování test, který bez ní selže (ověř mutací).
4. V reportu odděl ověřené od předpokládaného; `NOT_RUN` a `NOT_VERIFIED` jsou
   platné stavy.

## Kde hledat kontext

- `CLAUDE.md` — projektová pravidla a historie.
- `RESEARCH_PIVOT_CHARTER.md`, `RESEARCH_COSTWALL_FINDINGS.md`,
  `RESEARCH_LONGHORIZON_FINDINGS.md`, `RESEARCH_M5_COST_ARITHMETIC.md` —
  co už bylo otestováno a vyvráceno.
- `docs/remediation/` — stav po zářijovém auditu a nasazení.
- `_workspace/` — forenzní zápisy a reporty z jednotlivých kol.
