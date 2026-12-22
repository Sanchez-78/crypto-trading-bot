# Design: P1 step 1, extended local decision log (2026-12-22)

Your P0 audit (`_workspace/2026-12-22_research_p0/codex_p0_audit.md`, section 7, step 1) and Gemini's agreement are in `_workspace/2026-12-22_research_p0/README.md`. Program: `docs/research/RESEARCH_PROGRAM_2026-12-22.md`.

Design the exact minimal diff in `src/services/p0_8_plus_live_pipeline.py`, plus tests in `tests/test_p0_8_plus_live_pipeline.py`. Goal: each candidate returned by `run_live_tick` gets **one** structured local record, and its final executor state is recorded too.

Requirements:
- **Fields.** Use the program's fields where available:
  - IDs: `decision_id`/`signal_id`, `strategy_id`, `strategy_version`, `symbol`, `side`, `regime`;
  - times: `event_time`/candle ts, `processing_time`, `data_age_ms`, quote age;
  - costs: `predicted_gross_bps`, `expected_cost_bps` (breakdown fee/spread/slippage/funding where available, otherwise `null`), `expected_net_bps`, `uncertainty_bps`;
  - outcome: `decision` code, first reason, final executor state (`opened`/`blocked` + reason, `stale_quote`, exception);
  - `experiment_id="p0_8_plus_live"`, `model_version` (learning metadata version, if any).
- **Storage.** Local only, no Firestore. Choose JSONL with rotation in an existing log or data dir, or a syslog line with a fixed prefix (`[P0_DECISION_RECORD] {json}`). Justify the choice with respect to the disk (syslog is ~1 GB/day; how many records per day?) and to the throttled analysis we do.
- **No behaviour change.** No change to admission, ordering or tick latency (measure it in the test or estimate it). An exception in the logging must never block a tick.
- **Replay determinism.** The same inputs must give the same record apart from processing_time. Include a test.

Answer in Czech, ~700 words: the exact diff, the tests, the volume estimate, the risks. Verdict `DESIGN_READY` + `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
