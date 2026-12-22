# Final gate (one call, two items), 2026-12-22

Gemini went through the review rounds; you are the final gate before the parallel session deploys. Be brief: verdict per item + ≤3 blocking findings each. Check line ranges only.

## 1. V5 periodic cadence: `_workspace/2026-12-22_v5_cadence/`
- **History:** your r1 found the 60→90 s jitter. Gemini r2 required moving the counter reset after publish, measuring before the snapshot and snapping the clamp to {30,60}.
- **Current fix:** a pass counter of the 30 s branch (`v5_periodic_due(passes_since_publish, interval_s)`), no clock comparison, reset only after a successful `publish_metrics()`, clamp <45→30 / ≥45→60. The flush stays in `finally` on every pass. Gemini r3 APPROVE_CODE.
- **Files:** `artifact.diff`, `MANIFEST.sha256`, `tests/test_v5_periodic_cadence.py`; code in `bot2/main.py` (search for `v5_periodic`).
- **Deploy:** drop-in `PAPER_V5_PERIODIC_INTERVAL_S=60`, after the read_outcomes verdict.
- **KEEP:** see the end of `evidence.md`.

## 2. P1 decision log: `_workspace/2026-12-22_p1_decision_log/`
- Implements your `codex_design.md`. Gemini r1 CHANGES_REQUIRED → r2 APPROVE_CODE.
- **Deviations:**
  - `final_cost` comes from `edge_out` of `_revalidate_paper_probe`, which is called without `edge_out` when the flag is off.
  - Placeholders use the explicit `_ROUTER_PLACEHOLDER_CODES`.
  - `quote_age_ms` uses the probe's `now_ms`.
  - Emission clock is `_record_clock_ms()`.
- **Flag:** `PAPER_P0_DECISION_LOG_ENABLED=1` (default off).
- **Files:** `artifact.diff`, `MANIFEST.sha256`, `tests.diff`; code `src/services/p0_8_plus_live_pipeline.py:300-375` and the `run_live_tick` loop.

Full suite: `_workspace/2026-12-22_p1_decision_log/full_suite.txt`. The two known micro-recorder failures under Windows Git Bash are environment-only.

Verdict per item: `APPROVE_TO_DEPLOY` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
