# Decision: reduce V5 periodic writes (2026-12-22)

Read `_workspace/2026-12-22_v5_cadence/evidence.md`, `bot2/main.py:2075-2180` (the 30 s branch) and `src/services/v5_legacy_bridge/firebase_writer.py:190-280`. Also your P0 audit, `_workspace/2026-12-22_research_p0/codex_p0_audit.md`, section 6.

Goal: reduce the ~8,300 periodic V5 writes per day (dashboard, readiness, quota), which no consumer reads, without:
- breaking the Android contract;
- breaking the 30 s `dashboard_snapshot/latest`, which the app reads with a 60 s staleness window;
- breaking the outbox flush.

Rules: PAPER only, minimal change, no new service.

Answer in Czech, ~500 words:
1. `DECISION: THROTTLE_V5_PERIODIC` (pick the interval: 300 s by the existing `QUOTA_SNAPSHOT_INTERVAL_S`, or 60 s per the contract) or `KEEP`. Justify it.
2. **Exact diff:**
   - The outbox flush stays at 30 s.
   - Throttle only the three V5 publications.
   - Make the interval configurable by env, with clamp and validation, if that makes sense.
3. **Tests and acceptance:**
   - writes per day (expected decrease);
   - the outbox still flushes;
   - `dashboard_snapshot` stays at 30 s;
   - no Android regression;
   - the V5 counter stays well below 10k even at 2× trade volume.
4. **Deployment:** the parallel session deploys, after the `read_outcomes` decision on 2026-12-23. It may change Firestore metrics during the `read_outcomes` evaluation window, so say whether it must wait.

Verdict + `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
