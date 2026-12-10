# Codex: E2 běh 5 = E2_FAIL v replay – rozhodnutí (2026-12-10)

Odpovídej česky, max. ~500 slov. Nic neměň. Rozhoduješ ty.

## Výsledek (`_workspace/2026-12-10_pdj_e2_run5_result.json`, čti jen klíče `verdict`, `reason`, `memory`, `peak`, `teardown`, `baseline.error_baseline`, `capture` bez `per_symbol`)
- `verdict=E2_FAIL`, `reason=replay_failed_rc_1:local import … OSError: [Errno 30] Read-only file system: '/opt/cryptomaster'` (`replay_off_x1_rc_1`), tj. hned první replay (off, x1).
- Baseline OK (p99 rozestupů ticků 64,5 s, chybová základna 3× `paper_probe_final_freshness` / 1,67 h), capture OK (2 400 s, 1,36 M řádků, max mezera 0,26 s), peak OK (30 d pokryto, 8 554 zavření, 35/h), paměť: max/oom/oom_kill 0, nejvyšší S 95 MiB (≤ 448 MiB, `file_writeback` 78 MiB), teardown kompletní (cgroup pryč, řadiče `cpu memory pids`, work smazán). Bot MainPID 191470 beze změny po celou dobu. Žádná nová chybová řádka bota.
- Běh 5 je první, který došel do replay (3 = izolace, 4 = paměť při capture).

## Příčina
Replay importuje `market_stream` (artefakt) → `learning_event` → `learning_storage_local`, který při importu volá `init_storage()` → `Path("/opt/cryptomaster/runtime").mkdir(parents=True)`. V izolaci je `/opt` prázdný tmpfs `mode=000` přemontovaný ro (`scripts/research/pdj_e2.py` ř. 740–756) → `OSError` (ne `ImportError`, `learning_event` ř. 20–29 ji nezachytí) → import selže. Absolutní `/opt/cryptomaster/...` cesty jsou v src na ~25 místech (`learning_storage_local`, `recent_trades_cache`, `strategy_learning`, `firebase_trade_hydration`, `local_learning_storage`, …) – oprava musí být obecná v izolaci, ne v jednom modulu (produkční kód v E2 neměnit).

## Můj návrh opravy (posuď)
- `ISOLATE`: místo tmpfs na `/opt` `mkdir "$D/opt_sandbox"` (prázdný, uvnitř run dir) a `mount --bind "$D/opt_sandbox" /opt`; remount smyčka vynechá `$D` i `/opt`. `/run/systemd` zůstane skrytý tmpfs.
- `isolation_ok()` (`pdj_e2_replay.py` ř. 50–62): rw povoleno jen pro `RUN_DIR` a pro `/opt`, a `/opt` jen když je to bind se stejným zařízením (`major:minor`) jako run dir a kořenem (mountinfo pole 4) = `<root RUN_DIR>/opt_sandbox`; `/opt` musí být na začátku prázdný.
- Výsledek replay doplní seznam souborů vytvořených pod `/opt` (relativní cesta, velikost) – průkaz, že kód psal jen do sandboxu, nikdy na hostitelský `/opt`.
- Testy: pravidla `isolation_ok` nad syntetickým mountinfo (povolený bind / cizí rw / tmpfs / jiný kořen) a server self-test v izolaci (import `market_stream` uspěje, hostitelský `/opt` nedotčen).
- Alternativa: v ovladači před importem podstrčit stub `learning_storage_local` vyhazující `ImportError` – mění testovaný kód, ostatní absolutní cesty by padly později.

## Konflikt s nasazením oprav Firebase (schváleno tebou, čeká „po E2“)
- A–C (`trade_executor.py`, `emergency_health_monitor.py`, `v5_legacy_bridge/metrics_publisher.py`, `firebase_learning_persistence.py`) se s artefaktem žurnálu nepřekrývají (artefakt: `market_stream`, `p0_8_plus_live_pipeline`, `p0_8_plus_shadow_evaluator`, `paper_decision_journal_v1`, `paper_source_learning`, `paper_trade_executor`).
- D (P2/P3) mění `paper_source_learning.py`, jehož předobraz e0d4ae6d… je zároveň předobrazem artefaktu žurnálu (`_workspace/decision_journal_20261204/server_copy/SHA256SUMS.server`). Nasazení D zneplatní předobraz žurnálu (fáze 4 by musela artefakt přestavět se sloučeným háčkem a znovu projít review).

## Otázky
1. ROZHODNUTÍ_E2: přijmout výsledek jako E2_FAIL kvůli testu (ne bota)? Která oprava (návrh / alternativa / jiná)? Po opravě, review a self-testu běh 6?
2. ROZHODNUTÍ_DEPLOY: smím nasadit A–C hned (mezi E2 běhy; restart bota mezi běhy E2 neruší)? D+E: nasadit hned a žurnál později přestavět na novém předobrazu, nebo D odložit a sloučit háček P2/P3 do artefaktu žurnálu (fáze 4)?
3. Rizika.

Formát: `ROZHODNUTÍ_E2`, `ROZHODNUTÍ_DEPLOY`, `RIZIKA`.
