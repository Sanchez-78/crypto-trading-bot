# Codex: code review P1–P3 „učení P0.8+ a Firebase“ (2026-12-10)

Odpovídej česky, max. ~550 slov. Nic neměň. Tvůj návrh: `_workspace/firebase_fixes_20261210/codex_design_learning_improvement.md`.
Čti jen: `_workspace/firebase_fixes_20261210/p08/src/services/p08_learning_firebase.py` (celý, ~300 ř.), `_workspace/firebase_fixes_20261210/p08/paper_source_learning.diff` (23 ř.), `tests/test_p08_learning_firebase.py` podle potřeby.

## P1 – výsledek auditu odběratelů (server, nasazený kód, jen čtení)
- Vstup P0.8+: `p0_8_plus_live_pipeline` → `p0_8_plus_shadow_evaluator.evaluate_symbol` → `signal_router` → `paper_source_learning.evaluate` → `open_paper_position`. V `signal_router`, `evidence_budget`, `p0_8_plus_shadow_evaluator`, `paper_source_learning`, `paper_learning_budget`, třech strategiích ani `regime_classifier_v1` není `load_history`, `firebase`, `learning_monitor`, RDE, auditor ani `strategy_weights` (grep 0 shod).
- `open_paper_position` (ř. 1713–2545): pro `P0_8_PLUS_EVIDENCE_COLLECTION` přeskakuje starou bránu P0.3B; `_should_skip_segment_by_profitability` vypnuto (`PAPER_MIN_SEGMENT_PF` nenastaveno), `_should_skip_time_of_day` vypnuto (`PAPER_TIME_BASED_FILTERING=false`), naučený TP 0× použit; žádné `is_halted`/`get_position_size_mult`/auditor.
- Odběratelé `load_history`: RDE `evaluate_signal` (kalibrátor, `lm_pnl_hist`) a `signal_generator` (váhy auditoru přes `bot2/strategy_weights`) = jen starý tok; `bot2/main` (souhrnné statistiky konzole), `firebase_recovery` (rehydratace canonical_state při safe mode), `learning_monitor`, `auto_walkforward`, `pre_live_audit`.
- Závěr: žádný doložený rozhodovací odběratel P0.8+ → podle tvého P1 čtečky nepřepínám, `trades_paper` beze změny.

## P2 + P3 – implementace (nový modul + 1 háček)
- Háček na konci `evaluate()` po konečném rozhodnutí (včetně zásahu rozpočtu): `note_evaluation(context, outcomes, decision, budget_hold)` v `try/except: pass`. Test: rozhodnutí staré a nové verze `evaluate` shodné (asdict) i když telemetrie vyhodí výjimku; zásah rozpočtu se předá.
- `note_evaluation`: jen paměť, omezené (`MAX_SEEN_IDS` 20 000, `MAX_CONTEXTS` 60), nikdy nevyhodí, při vypnutém příznaku nic. První čtení po startu = základna (nové ID se nepočítají). Vlákno se spustí líně při prvním zavolání.
- Vlákno každých 900 s: (P2) export řádků `closed_trades` s `paper_source='p0_8_plus_evidence_collection'` a `id > watermark` (INSERT OR REPLACE dává nahrazenému řádku nové id → pozdní i nahrazená zavření se najdou), pole přesně jako `read_outcomes` + `learning_source`; `create()` pod `trade_id` (bezpečné id, jinak `sha256_…`), při AlreadyExists 1 čtení a porovnání otisku → `same`/`conflict` (log, nikdy nepřepíše); watermark se posune až po úspěchu a ukládá atomicky do `local_learning_storage/p08_outcome_export_state.json`. Počáteční watermark = těsně pod nejstarším řádkem v okně `MAX_HISTORY` každého `learning_source`. Tempo: 50 zápisů/cyklus, strop 3 000/den, každý zápis `_can_write(1)`; vyčerpaná kvóta = stop do dalšího cyklu. SQLite: `mode=ro`, `query_only`, timeout 0,2 s, rozpočet dotazu 0,5 s.
  (P3) dokument `learning_p08/current`: počty evaluací, nových unikátních ID, zásahů rozpočtu, poslední nové ID, `baseline_only`, posledních 60 kontextů (akce, `policy_n`, `policy_context_n`, `policy_mean_net_bps` po prioru, pravděpodobnost, důvod rozpočtu, `training_hash`) a stav exportu. Log `[P08_LEARNING_FIREBASE] new_ids=… evaluations=…` každý cyklus.
- Příznak `PAPER_P08_LEARNING_FIREBASE_ENABLED`, výchozí vypnuto (nasazení ≠ aktivace).
- Nemění: `decide()`, rozpočet, TP/SL, náklady, Stonkfly, `trades_paper`, monitor (nový alarm P0.8+ zatím nepřidávám; jen marker v logu a dokumentu).
- Testy 16 passed; existující testy učení nad overlay 297 passed (3 chyby jen chybějící datové soubory v overlay; v repu passed).

## Nasazení (plán)
Po nasazení a ověření oprav A–C: instalace 2 souborů (pre = sha serveru / ABSENT), restart, ověření; pak aktivace = přidat `PAPER_P08_LEARNING_FIREBASE_ENABLED=1` do systemd drop-inu (není obchodní parametr) + restart. Ověření za 24 h podle tvého P2/P3 (obnova okna do temp SQLite, shoda ID/otisků, `training_hash`; 96 snímků vs lokální události, p99 rozestupů ticků, chyby SQLite).

## Otázky
1. Vady? (Hlavně: bezpečnost háčku v `evaluate`, souběh vlákna/zámků, správnost watermarku, kvóta, otisk.)
2. Je počáteční watermark dostatečný pro reprodukci okna `read_outcomes`?
3. Aktivace přes drop-in env – souhlas, nebo jinak?

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, vady s řádky.
