# Review: implementation of THROTTLE_V5_PERIODIC (2026-12-22)

Your decision is in `_workspace/2026-12-22_v5_cadence/codex_decision.md` (Gemini agrees).

## Artifact
- `server_copy/main.py` holds the server bytes, which equal the repo.
- `deployed/main.py` holds the new file, which equals `bot2/main.py`.
- See also `artifact.diff` and `MANIFEST.sha256`. EOL is preserved.

## Deviations from your diff
- The logic is extracted into module-level helpers `v5_periodic_interval_s()` (env, clamp 30..60, invalid value → 30 + warning) and `v5_periodic_due(now, last, interval_s)`. That makes them testable from the AST, because `bot2/main.py` cannot be imported in tests.
- The flush in `finally` is wrapped in its own try/except, so a flush exception cannot break the main loop.

## Tests
`tests/test_v5_periodic_cadence.py`:
- clamp and default parametrisation;
- simulation of the 30 s branch at 60 s: 3 publications and 6 flushes in 150 s;
- 30 s keeps the current behaviour;
- `DASHBOARD_SNAPSHOT_INTERVAL = 30` is unchanged;
- structure: the publication is gated by `v5_periodic_due`, the try body has no flush, and the flush sits in `finally`;
- the interval is read once before the loop.

Results: targeted run plus `test_bot2_main_persists_paper_closes` and `test_deploy_integrity`, 49 passed. Full suite: `full_suite.txt` once it finishes.

The parallel session deploys after the `read_outcomes` verdict, with the drop-in `PAPER_V5_PERIODIC_INTERVAL_S=60`.

Try to reject the change. Verdict: `APPROVE_TO_DEPLOY` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
