# SDÍLENÁ PAMĚŤ – Claude · Codex · Gemini (CryptoMaster)

Jediný zdroj pravdy o stavu práce pro všechny tři agenty. Čti celý před každým úkolem. Česky, stručně.
Zapisuje jen **Claude** (Codex = read-only, Gemini nemá přístup k repu). Codex/Gemini na konci každé odpovědi dají sekci
`ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 řádky: rozhodnutí + důvod); Claude ji vloží do Deníku rozhodnutí.

## Role a protokol (závazné)
- **Uživatel** – cíle a hranice; jeho slovo má přednost.
- **Claude** – připravuje data, implementuje, nasazuje, commituje, udržuje tento soubor. Šetří své kredity: analýzy a rozhodnutí deleguje.
- **Codex** (`codex exec -s read-only`, vidí repo, smí spouštět read-only příkazy) – hlavní analytik a rozhodčí; review kódu před každým nasazením.
- **Gemini** (`scripts/tools/ask-gemini.ps1`, model `gemini-4-hydrogen`; nevidí repo, jen přiložené soubory) – nezávislý druhý názor; co nelze rozhodnout z příloh, označí `NEJISTE`.
- Shoda Codex + Gemini → Claude provede. Rozpor → rozhoduje Codex (ověří v repu). Nevratné kroky (mazání, nasazení) jen se souhlasem Codexu.
- Zadání píše Claude do `docs/codex_prompts/<AGENT>_<TÉMA>_<DATUM>.md`, odpovědi jdou do `_workspace/<datum>_<agent>_<téma>.md`.

## Pevné hranice
- Jen PAPER; REAL zablokovaný. Neměnit TP/SL/náklady bez doloženého důkazu mimo vzorek.
- PAPER ztráta je imaginární → **neomezovat objem obchodů**; cíl = co nejvíc obchodů s čistým učebním signálem (kontrolní rameno, známé pravděpodobnosti).
- Stonkfly nevypínat, `src/services/stonkfly/` needitovat (hashované).
- SQLite na serveru jen `mode=ro` + `query_only`; testy nesmí psát do skutečných runtime DB.
- Nasazení: záloha → pre/post hash → `py_compile` → restart → ověřit PAPER, `tick complete`, bez Traceback; artefakt = bajty serveru + diff (EOL dle serveru). Nikdy necommitovat tajemství (`.env*`, `.claude/settings.local.json`).
- Server: `root@78.47.2.198`, kód v `/opt/cryptomaster` (nenasazuje se z gitu), služba `cryptomaster`.

## Aktuální stav (aktualizovat při každé změně)
- **Ekonomika:** epocha od 2026-11-23: n=5 359, WR 30 %, −7,4 bps/obchod, gross +1,5 vs náklad ~9 bps; žádný kladný den. Výstupy nejsou příčina (`NO_EXIT_FIX`, 84 variant). Učení: všechny obchody CONTROL (`PAPER_LEARNING_CONTROL_FRACTION=1`), odhad výsledky neřadí (ρ −0,01).
- **Nasazeno 2026-12-14:**
  - 10:23:59 UTC řízený restart: Stonkfly byl od 12-11 17:47:56 vypnutý pojistkou (`TimeoutError` během `research-eval` v 17:47). Teď běží znovu.
  - `research-eval` dostal `CPUWeight=20` (drop-in). Ověřeno: Stonkfly přežil běhy 12-14 17:47 a 12-15 05:47 (DISABLED/ERROR/Timeout 0, predikce běžely dál). Dál kontrolovat `STONKFLY_DISABLED` po každém běhu (pojistka se sama neobnoví).
  - 11:20:21 UTC oprava Firestore TypeError (`trade_executor._firestore_value`, post 8551ffac…, PID 3787769); `TRADES_PAPER_WRITE_FAILED` 0. `_workspace/2026-12-14_firestore_fix/`.
- **Ověření z 2026-12-14** (`_workspace/2026-12-11_stonkfly_tag/verify_24h.md`):
  - Tag Stonkfly za provozu pokryl 21/24 BTC obchodů (87,5 %).
  - Cooldown 180 s objem nezvýšil: 304/den. Limity nebrzdí, objem určuje přísun kandidátů.
  - Po nasazení −10,5 bps/obchod, WR 28 %.
- **Nasazeno 2026-12-15 09:34:26 UTC (PID 118735):** `PAPER_PROBE_SYMBOL_COOLDOWN_S=60` (drop-in `zzzzzzzzzzzzzzzzz-probe-cooldown-60.conf`). Stejný restart obnovil Stonkfly, který spadl v 07:05:55 UTC na `TimeoutError`.
  - Příčinou pádu byla pravděpodobně těžká read-only SSH kontrola Clauda. **Pravidlo: těžké kontroly na serveru jen přes `systemd-run --scope --slice=system.slice -p CPUWeight=10 -p IOWeight=10 nice -n 19 ionice -c3`.**
  - Timeout Stonkfly zůstává 30 s.
  - Baseline při 180 s (21,7 h): 19,34 vstupu/100 ticků, p99 ticku 63 s.
  - Odhad z logů: +39 % vstupů (horní mez).
  - **Vyhodnoceno 2026-12-16:** 20,20 vs 19,34 vstupu/100 ticků (+4,4 %, práh +10 % nesplněn). p99 63 s, interrupted 0, outbox neroste, Stonkfly běží.
    - Rozhodnutí **KEEP_60** (Codex r2 + Gemini): pokyn uživatele nesnižovat PAPER objem má přednost. Drop-in je trvalý. `_workspace/2026-12-15_cooldown60/eval_24h.md`.
    - Firestore ~9,3k zápisů/den (V5 ~9k + přímé `.add()` ~300) < 20k.
  - Firestore oprava funkčně přijata (21,5 h bez chyby). Denní kvóta se ještě ověří.
- **Nasazeno 2026-12-16 13:46:54 UTC (PID 783922): pilot PAPER LINK + diagnostické logování.**
  - DOT nikdy neobchodoval: spread 1 ticku (18,5 bps) je nad stropem strategií 15 bps. Strop i DOT zůstávají.
  - Objem P0.8+ omezuje 1 pozice na symbol: 80 % odmítnutí připadá na symbol s otevřenou pozicí. Hodinový a denní limit nikdy nevázal.
  - Přidán `LINKUSDT` za příznakem `PAPER_LINK_FEED_ENABLED=1` (jen PAPER; drop-in `zzzzzzzzzzzzzzzzzz-paper-link-pilot.conf`).
  - Šest souborů (`portfolio_discovery`, `market_stream`, `p0_8_plus_shadow_evaluator`, `signal_generator`, `signal_router`, `p0_8_plus_live_pipeline`), záloha `/root/backup_link_pilot_20261216/`.
  - Rozhodovací řádek má nová pole `signal_id=`/`reason=`, výjimka učení navíc `site=`.
  - Codex r2 APPROVE, Gemini souhlasí, testy 4726 passed.
- **Spárovaný test Stonkfly** je preregistrovaný: `_workspace/2026-12-14_stonkfly_paired_test_prereg.md` (≥500 obchodů, ≥100 párů, ≥20 UTC dnů).
- **Nasazeno 2026-12-10:** Firebase/učení opravy A–C (`LEARNING_STALL` 0×); D/E (export P0.8+ do Firebase) odloženo do přestavby žurnálu.
- **Žurnál rozhodnutí (filtr B):** E2 běh 6 FAIL; projekce 6,45 GB/60 d > 3 GiB → běh 7 neschválen; nejdřív kompaktní replay + offline měření růstu, jinak redesign `path_parts`. Nové předobrazy: `p0_8_plus_live_pipeline.py` 7839958e…, `paper_neural_context.py` 6bce4313….
- **Momentum test (offline):** preregistrace uzamčena (`_workspace/2026-12-11_momentum_prereg.md` + dodatek 1); stahování dat běží (`C:/Projects/_data/binance_um/`). Dodatek 2 uzamčen (potvrzení 2024-01→2026-11 stejným vnořeným výběrem, nutný průchod oběma obdobími; hold-until-flip ne). První stahování `INSUFFICIENT` (10/36 měsíců: chybí funding ICP/TLM, vynechaný funding SOL 2022-11, mezera BNX 1h 2023-01) → **test NESPOUŠTĚT, dokud Codex nerozhodne ošetření mezer**; rozšířené stahování do 2026-11 běží.
- **Úklid git stromu (hotovo 2026-12-11):** 5 commitů podle Codexu (17e0f23…24d839b); runtime DB a `.claude/settings.local.json` odsledovány + `.gitignore`; 92 vyřazených souborů (`src/clean_core`, `src/v5_bot`, testy) + 2 spouštěče smazány; 7 souborů = přesné bajty serveru (`-text`); smazán `audit_pytest/` a 16 fixture adresářů `decision-rollback-*`. Unikátní `_workspace/*-before*` snímky zůstávají lokálně (nejsou v historii). Otevřené: 7 testů selhává už před úklidem (`test_p11ap_o1a_completion` ×6, `test_paper_mode::test_strict_take_disabled_for_training`); plný běh testů stále zapisuje lokální `src/runtime/v5_trade_outbox.sqlite` (chybí izolace v jiném testu).

## Otevřené úkoly (pořadí)
0. Momentum: rozšířené stahování do 2026-11 znovu spuštěno 2026-12-15 07:31 UTC na pokyn uživatele (běží lokálně, PID 30572). Po doběhnutí: Codex rozhodne o mezerách v datech (před výsledky), pak momentum test (dodatek 2) a funding test (jednou, s `--manifest-sha`).
1. ~~Izolace testů~~ HOTOVO 2026-12-15: celá sada na Windows rc 0, 4715 passed, 0 failed, 0 zápisů do runtime souborů (`_workspace/2026-12-15_test_isolation/`).
2. **24h vyhodnocení pilotu LINK** 2026-12-17 ~13:47 UTC podle `_workspace/2026-12-16_link_pilot/deploy.md`.
   - Ověřit, že LINK dostává rozhodnutí a vstupy.
   - Rozebrat ~25 nevysvětlených odmítnutí učení pomocí nových polí `reason=`/`site=`.
3. Momentum test → verdikt `INSUFFICIENT`/`STOP`/`GO_FILL_MODEL`.
4. Žurnál: kompaktní replay + měření růstu SQLite.
5. Recorder order book/likvidace: preregistrovaný test ~2027-01-11.

## Deník rozhodnutí (append-only, nejnovější dole; 1 řádek = datum · kdo · rozhodnutí · odkaz)
- 2026-12-10 · Codex · E2 běh 5 FAIL = vada testu (/opt EROFS) → opt_sandbox, běh 6 · `_workspace/2026-12-10_codex_decision_phase3c_e2_run5_fail.md`
- 2026-12-10 · Codex · Ziskovost: žádný edge; momentum offline, učení v CONTROL, bez retune · `_workspace/2026-12-10_codex_design_profitability_learning.md`
- 2026-12-10 · Codex · `NO_EXIT_FIX` – větší výhry výstupy nezískáme · `_workspace/2026-12-10_win_size/codex_win_size.md`
- 2026-12-11 · Codex · E2 běh 6 FAIL; běh 7 neschválen (paměť replay + projekce 6,45 GB) · `_workspace/2026-12-11_codex_decision_phase3c_e2_run6_fail.md`
- 2026-12-11 · Uživatel · Neomezovat PAPER objem (ztráta imaginární); zamítnut `PAPER_DATA_COLLECTION_ONLY` · —
- 2026-12-11 · Codex · Momentum preregistrace + dodatek 1 (vesmír z Vision) · `_workspace/2026-12-11_momentum_prereg.md`
- 2026-12-11 · Codex · Cooldown 300→180 s; tag Stonkfly (APPROVE_TO_DEPLOY r2) · `_workspace/2026-12-11_codex_review_learning_stonkfly.md`, `_workspace/2026-12-11_stonkfly_tag/`
- 2026-12-11 · Uživatel · Zapojit Gemini (nejvyšší model) jako druhého poradce; sdílená paměť v tomto souboru · —
- 2026-12-11 · Gemini · Oponentura: momentum prereg jen 2022–2023 (doplnit 2024–2026, hold-until-flip); diagnostikovat rozpor kontexty p=0,011 vs odhad ρ=−0,01; Stonkfly jen spojité výstupy; metrika učení = OOS IC; nezapínat ADAPTIVE, neladit exity · `_workspace/2026-12-11_gemini_review_learning_profit_plan.md`
- 2026-12-11 · Codex (+Gemini shoda na jádru) · Úklid stromu: odsledovat runtime/tajemství, potvrdit 92 vyřazení, převzít bajty Firebase oprav, snímky `*-before` ponechat lokálně · `_workspace/2026-12-11_codex_decision_dirty_tree.md`
- 2026-12-11 · Uživatel · Gemini má dělat webový výzkum algoritmů krypto botů + rovnou doporučení k implementaci (`-Search`, čeká na kvótu) · `docs/codex_prompts/GEMINI_RESEARCH_CRYPTO_BOT_ALGORITHMS_2026-12-11.md`
- 2026-12-11 · Codex · Dodatek 2 momenta uzamčen; odhad učení `STOP` (OOS IC +0,037 < +0,08, 17 dnů) → `CONTROL=1` zůstává; Stonkfly spojité výstupy párovaně po ≥500 tagovaných BTC obchodech, ≥100 párech, ≥20 dnech · `_workspace/2026-12-11_codex_decision_gemini_review.md`
- 2026-12-11 · Claude · Google Search grounding nedostupný ani s novým klíčem (429 všechny modely); webové ověřování dělá `codex --search` · —
- 2026-12-11 · Codex (`--search`) · Ověření výzkumu Gemini: 5 potvrzeno, 3 nepotvrzeno, 1 vyvráceno (funding není pevně 00/08/16 UTC); momentum v kryptu po nákladech 2020–2026 nevýznamné (Arefev 2026). Schválen 1 offline test: kontrariánský BTC funding Z≥2,5 + 4h obrat, držení 24 h, 2022–23 a 2024–25, GO jen při ≥+15 bps čistě v obou. Zamítnuto: hold-until-flip, OFI-L5/depth20 plnění (recorder ukládá jen sekundové agregáty), PAPER integrace po jediném backtestu · `_workspace/2026-12-11_codex_verify_algo_research.md`
- 2026-12-14 · Codex+Gemini · Řízený restart kvůli obnově Stonkfly (proveden). Další krok objemu: cooldown 60 s, porovnat 24 h vs 24 h. Preregistrace spárovaného testu Stonkfly uzamčena. Do logování nezasahovat (rotace funguje) · `_workspace/2026-12-14_codex_decision_verify_24h.md`, `_workspace/2026-12-14_gemini_decision_verify_24h.md`
- 2026-12-14 · Codex · `CPUWeight=20` pro research-eval (nainstalováno). Příčina timeoutu zůstává neověřená · `_workspace/2026-12-14_codex_decision_stonkfly_timeout.md`
- 2026-12-14 · Codex · Oprava Firestore `APPROVE_TO_DEPLOY`. Nasazena 11:20 UTC, 0 chyb · `_workspace/2026-12-14_firestore_fix/`
- 2026-12-15 · Claude · Kontrola po research-eval: Stonkfly přežil 2 běhy s CPUWeight=20, Traceback 0, TRADES_PAPER_WRITE_FAILED 0, interrupted 0; žádné rozhodnutí potřeba · `_workspace/2026-12-14_firestore_fix/research_eval_check.md`
- 2026-12-15 · Codex (r1 `CHANGES_REQUIRED`, r2 doplněk, finál `APPROVE`) + Gemini (souhlas 4/4) · Izolace testů: conftest přesměruje outbox/kvóty/pozice/stav učení před kolekcí i pro každý test, snapshot SHA+mtime včetně `data/*`; opraveny testy (UTF-8, kvalifikační vstupy, časová závislost prahů), zastaralý env test smazán; workflow blacklist odmítá vstup z bílých znaků. 4715 passed, 0 zápisů · `_workspace/2026-12-15_test_isolation/`
- 2026-12-15 · Codex · Timeout Stonkfly č. 2 (07:05:55) pravděpodobně způsobila zátěž SSH. Obnova jedním restartem, těžké kontroly jen v omezeném scope, timeout zůstává 30 s · `_workspace/2026-12-15_stonkfly_timeout2/`
- 2026-12-15 · Codex (Gemini 503) · Cooldown 60 nasadit hned kvůli dřívější obnově Stonkfly. Vyhodnotit po 24 h, ne po 12 h (malá síla testu). Firestore funkčně přijato · `_workspace/2026-12-15_cooldown60/codex_decision_shorten.md`
- 2026-12-15 · Claude · Nasazeno 09:34:26 UTC (PID 118735). Ověřeno: hodnota 60 v procesu, PAPER, Traceback 0, interrupted 0, pár Stonkfly v 09:35:45 · `_workspace/2026-12-15_cooldown60/deploy.md`
- 2026-12-16 · Codex r1 `REVERT_180` → Gemini `KEEP_60` → Codex r2 `KEEP_60` (shoda) · Cooldown 60 s: +4,4 % vstupů (práh +10 % nesplněn), bez škody; má přednost pokyn uživatele nesnižovat PAPER objem; drop-in trvalý. Další páka: rozšířit sadu symbolů v offline replayi · `_workspace/2026-12-15_cooldown60/eval_24h.md`
- 2026-12-16 · Codex (+Gemini) · Funnel: 80 % odmítnutí kvůli otevřené pozici na symbolu. DOT je strukturálně vyřazen spreadem 1 ticku. Pilot PAPER LINK 24 h bez povinného replaye · `_workspace/2026-12-16_candidate_funnel/`
- 2026-12-16 · Codex r1 CHANGES_REQUIRED (CoinGecko quote, legacy LINK) → r2 APPROVE_TO_DEPLOY · nasazeno 13:46:54 UTC, PID 783922, 8 symbolů, Traceback 0 · `_workspace/2026-12-16_link_pilot/`
- 2026-12-17 · Kontrola LINK +17 h · 276 vstupů (23,02/100 ticků oproti 20,20), LINK 39, chyby 0. Pole `site=` ukázalo `read_outcomes:389` OperationalError jako hlavní příčinu odmítnutí učení (~3× víc než vstupů) · `_workspace/2026-12-16_link_pilot/deploy.md`
- 2026-12-17 · Codex (+Gemini) · Oprava `read_outcomes` (1,0 s / 100 000 kroků + diagnostika `sqlite=`): r1 CHANGES_REQUIRED (chyběly testy BUSY/NOTADB), r2 APPROVE_TO_DEPLOY. Nasadit samostatně po rozhodnutí o LINK; `buy_enforcement` zůstává · `_workspace/2026-12-17_read_outcomes/plan.md`
- 2026-12-18 · Codex + Gemini · KEEP_LINK: 52 vstupů LINK, celkem 375 oproti 319 (+17,6 %), 22,44 oproti 19,25 na 100 ticků, p99 64 s, 0 nových chyb. Drop-in trvalý. 86 % odmítnutí učení = `read_outcomes` OperationalError (899/1051). Směrový limit buy/sell_enforcement (~389 blokací) = budoucí samostatný test · `_workspace/2026-12-16_link_pilot/eval_24h.md`
- 2026-12-22 · Claude · Oprava `read_outcomes` aktivní: soubory od 12-18 12:08, restart až 12-22 10:50:24 UTC (PID 123634), protože lokální relace skončila před restartem. +17 min: OperationalError 0 (baseline 39,5/100 pokusů), Traceback 0. Restarty a sběr dat teď spouštět na serveru (systemd-run). 24h data: timer `cm-ro-eval` 12-23 10:55 UTC → `/root/ro_eval/` · `_workspace/2026-12-17_read_outcomes/deploy.md`
- 2026-12-22 · Codex DESIGN_READY + Gemini CEKAT_NA_STONKFLY (shoda) · PAPER pilot vypnutí směrového limitu jen pro P0.8+ až po `read_outcomes` KEEP a uzamčení vzorku Stonkfly (~2027-01-03). Účinné stropy: `PAPER_MAX_OPEN_POSITIONS=100` (.env), bucket P0.8+ 7, `PAPER_MAX_POSITIONS=50` se nečte. Souběh dnes ~3, max 7 · `_workspace/2026-12-22_directional_limit/README.md`
- 2026-12-22 · Codex P0 audit + Gemini (shoda) · Výzkumný program `docs/research/RESEARCH_PROGRAM_2026-12-22.md`. Baseline 7 d: 2 455 obchodů, −7,47 bps, PF 0,48. Chybí: pořadí open/close ve V5, 300 s strop C_WEAK_EV_TRAIN, funding v PAPER; chyba V5 `required_move_pct` 23→2300 bps. Firestore cap 10k/den, užito ~9k (8,3k periodické). Další: oprava V5 pořadí + jednotek, cadence readiness/quota 60 s (po ověření Androidu), pak P1 krok 1 (rozhodovací log) · `_workspace/2026-12-22_research_p0/README.md`
- 2026-12-22 · Codex r2 APPROVE_CODE · Výjimka směrového limitu implementována, nenasazena (čeká na read_outcomes KEEP + uzamčení Stonkfly) · `_workspace/2026-12-22_directional_limit/`
- 2026-12-22 · Codex + Gemini (shoda) · THROTTLE_V5_PERIODIC 60 s (`PAPER_V5_PERIODIC_INTERVAL_S`, clamp 30–60; flush a dashboard_snapshot dál 30 s). Android `v5_*` nečte; celkem ~11,8k zápisů/den, V5 ~9,07k. Nasadit až po verdiktu read_outcomes · `_workspace/2026-12-22_v5_cadence/`
- 2026-12-22 · Uživatel · Změna rolí: více vytěžovat Gemini, šetřit Codex. Gemini dělá analýzy, návrhy a kola review (r1, r2…). Codex jen jednou na položku jako finální brána před nasazením, při konfliktu nebo když je třeba prohledat repo či spustit kód. Pravidlo „jednat jen při shodě, spor rozhodne Codex“ pro nasazení platí dál.
- 2026-12-22 · Claude · Fronta nasazení po verdiktu `read_outcomes` (12-23), každé zvlášť: (1) THROTTLE_V5_PERIODIC 60 s (artefakt od paralelní relace, `_workspace/2026-12-22_v5_cadence/`); (2) výjimka ze směrového limitu (Codex APPROVE_CODE, 16c3cd5e) až po uzamčení vzorku Stonkfly ~2027-01-03. Známé: 2 selhání v `tests/test_deploy_micro_recorder_script.py` závisí na prostředí (dřív skip kvůli chybějícímu bash, teď Git Bash a symlink layout StateDirectory pod Windows), nejde o regresi. Ověřit na serveru v privátním /tmp
- 2026-12-22 · Gemini r2 APPROVE_CODE + Codex APPROVE_TO_DEPLOY · P1 krok 1: rozhodovací log `[P0_DECISION_RECORD]` za příznakem `PAPER_P0_DECISION_LOG_ENABLED` (výchozí vypnuto, 0 zápisů do Firestore). Nenasazeno, nasadit po verdiktu read_outcomes · `_workspace/2026-12-22_p1_decision_log/`
- 2026-12-22 · Codex (finální brána) CHANGES_REQUIRED → opraveno · V5 kadence: počítadlo průchodů, nuluje se jen když `publish_metrics()` vrátí True (nově False při částečném selhání). Čeká na opakovanou finální bránu · `_workspace/2026-12-22_v5_cadence/`
