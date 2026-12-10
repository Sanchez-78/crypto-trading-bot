# Firebase a proces učení – revize 2026-12-10 (jen čtení, server /opt/cryptomaster, MainPID 191470)

## Kde se učí (skutečný stav)
- Hlavní tok obchodů = P0.8+ (`paper_source=p0_8_plus_evidence_collection`, trade_id `paper_decision_…`), ~280–340 zavření/den (syslog 12-06: 323, 12-07: 344, 12-08: 280).
- Jeho učení je **lokální**: `paper_source_learning` čte vlastní kanonické výsledky z lokální SQLite (close journal; `read_outcomes`), `paper_learning_budget` taky lokálně. Firebase v této smyčce nefiguruje.
- Starý `PaperAdaptiveLearning.record_close` (segment_weights, regime_tp_strategy, rolling metriky) bere jen `ELIGIBLE_PAPER_SOURCES = {training_sampler, paper_evidence_collection, strict_take}` (`paper_close_pipeline.py:42`, brána `paper_trade_executor.py:3437`). P0.8+ tam záměrně není (N4/F5: `docs/remediation/DECISION_STATUS_2026-10-15.md` ř. 84–93, `_workspace/57_codex_learning_experiment_eval.md` ř. 32).
- Starý tok vymírá: `PAPER_CANONICAL_LEARNING_UPDATE` 12-06: 36, 12-07: 2, 12-08 a dál: 0. Poslední 2026-12-07 01:24:25 (`paper_fc1619f18c76`, `[LEARNING_PERSIST] Saved: 29880 trades, PF 0.65x`).
- Důsledek: `server_local_backups/learning_state_phase1.json` i `paper_adaptive_learning_state.json` mají mtime 2026-12-07 01:24:25 – stav starého učení je od té doby zmrazený.

## Co jde do Firebase (FIRESTORE_READ_TRACE_SUMMARY, kumulativně od restartu 12-08 09:54, ~45,5 h)
- `v5_legacy_bridge/firebase_client_wrapper.py:62` 16 921 zápisů (V5 bridge: `v5_trades/*` open/close přes outbox, `v5_dashboard/current`, `v5_readiness/current`, `v5_metrics/*`, `v5_quota/{date}`). Denně ~8 900/10 000 vlastního stropu V5 (12-08: 8909, 12-09: 8928, `state=normal`). Většina je telemetrie (~6 zápisů/min trvale), ne obchody.
- Starý klient: `metrics/auditor` (ř. 2168) 1313, `save_bot2_advice` (ř. 2245) 1313, `metrics/latest` (ř. 2154) 538, app metrics (ř. 1293) 538, dashboard snapshot (ř. 1446) 527, signal summary (ř. 1565) 263, `collection.add` 580. Čtení: `system/stats` (ř. 1173) 537, cache read (ř. 746) 47. Celkem ~11,6 k zápisů/den (free tier 20 k), čtení zanedbatelná.
- Záloha stavu starého učení: `firebase_learning_persistence` píše primárně lokální JSON, do Firestore (`learning_state/regime_tp_strategy` přes `save_batch`) jen asynchronně – neomezená FIFO fronta, vlákno odebere 1 položku / 5 min, starší stav jde první. Načítání je jen z lokálního JSON (`load_learning_state`), stav > 24 h vrátí None → `paper_adaptive_learning._load_state` spadne na druhý JSON (bez kontroly stáří). Firebase se při startu pro učení nečte.
- RDE `save_model_state`/`load_model_state` (`weights`, `model_state`) a `rl_agent`/`dqn_agent` `save_weights` existují; v trace nejsou mezi top 10.

## Vady / nesoulady
1. **`[LEARNING_WRITE_FAILED]` (`trade_executor.py:1698`) u ~75–80 % zavření**: 12-06 257 fail / 102 ok, 12-07 279/67, 12-08 223/57. Příčina: `db.collection(col("trades_paper")).add(paper_record)` (ř. ~1667) dostane `closed_trade` s objektem `TrendFeatures` (dataclass, `np.float64`) → `Cannot convert to a Firestore Value`. Lokální `save_closed_trade` předtím projde (0× LOCAL_CACHE_SAVE_FAILED). `firebase_client._sanitize_doc` existuje, tady se nepoužívá. Kolekce `trades_paper` je duplikát `v5_trades` + lokálního journalu; v trace se z ní nečte. Název logu („LEARNING“) je zavádějící – učení se to netýká.
2. **Falešný `LEARNING_STALL`** (`emergency_health_monitor.py:157–175`): hledá jen `V5_BRIDGE_LEARNING_UPDATE`/`PAPER_CANONICAL_LEARNING_UPDATE`, které P0.8+ nikdy nevypíše; `last_learning_update` začíná na 0 → hlášení „1796887172s without update“ (40× za ~20 min journalu). Stejně tak `V5_BRIDGE_READINESS_METRICS learning_updates=0 … reason=need_50_more_trades` a `closed_today=0` v dashboard metrikách – telemetrie popisuje jen starý tok.
3. **Fronta asynchronní zálohy** je neomezená a FIFO (při > 1 uložení / 5 min roste a Firestore nese čím dál starší stav). Dnes nehraje roli (0 uložení od 12-07).
4. RDE log ukazuje `bootstrap active (global_trades=3<100 | p20_pair_n=3<15)` – i in-memory metrika RDE nedostává P0.8+ zavření (mimo Firebase, jen poznámka).

## Omezení
- Na serveru běží E2 běh 5 (od 2026-12-10 07:15 UTC, ~do 10–11 UTC); restart bota by ho zastavil → nasazení jakékoli opravy až po něm.
- TP/SL, náklady a obchodní parametry se nemění; Stonkfly beze změny.

## Ověření P1 po revizi Codexu (2026-12-10, server, jen čtení)
Ovlivňuje zmrazený `PaperAdaptiveLearning` vstupy P0.8+? Dnes ne:
- `_should_skip_segment_by_profitability` (`paper_trade_executor.py:695`, volá se v `open_paper_position` ř. 1963): `PAPER_MIN_SEGMENT_PF` není v prostředí procesu → `_MIN_SEGMENT_PF=0.0` → brána vypnutá.
- Naučený TP (`get_regime_tp_target`, ř. 2086): dnes 0× `LEARNING_TP_USED` a 0× `LEARNING_ADAPTATION` v syslogu → TP se z něj nebere.
- `get_admission_controls_state()` (cooldowny, karantény) čte jen `paper_training_sampler.py:227/424`; `trading_agent_supervisor` jen čte pro přehled. Na vstupní cestě P0.8+ se nepoužívá.
- Případné riziko až při restartu: `learning_state_phase1.json` je > 24 h starý → `load_learning` vrátí None → načte se `paper_adaptive_learning_state.json` bez kontroly stáří (stejný obsah z 12-07). Vstupy P0.8+ to podle výše uvedeného nemění.
