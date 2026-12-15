# Codex: test isolation + failing tests (2026-12-15)

Read `docs/agents/SHARED_STATE.md` first. Answer in Czech, ~600 words max, with exact `file:line`.

## Evidence (Claude, local Windows run)

The run was `python -m pytest -q -p no:cacheprovider tests`, with a watch plugin that recorded every runtime file whose size or mtime changed after each test.

- **Result:** 14 failed, 4700 passed, 30 skipped.
- **Files:** `_workspace/2026-12-15_test_isolation/suite_tail.log` (failing tests) and `_workspace/2026-12-15_test_isolation/runtime_writes_per_test.log` (nodeid → files changed after that test).
- **Leaks found despite `tests/conftest.py:82-123` (`_redirect_paper_paths` plus the autouse fixture).** Each entry gives how many tests changed the file, then the main test files.
  - real `src/runtime/v5_trade_outbox.sqlite`: 114 tests. Main files: `test_paper_mode.py` 59, `test_p1_paper_exploration.py` 20, `test_timeout_revert_600s.py` 8, `test_paper_mode_p1_1ai.py` 7, `test_p11ab_stale_position_quarantine.py` 5.
  - real `data/paper_open_positions.json`: `test_timeout_revert_600s.py`, `test_dynamic_trend_exit_wiring.py`, `test_tp_sl_cost_floor_invariant.py`.
  - real `src/runtime/v5_quota_usage.sqlite`: `test_v5_legacy_bridge_learning_metrics.py::test_metrics_payload_includes_all_sections`.
  - new untracked file `data/paper_open_positions.closes.sqlite` appeared.
- **Individual runs don't leak.** These files run alone left the outbox hash unchanged: `test_p0_8_plus_live_pipeline.py`, `test_phase4d_outbox_flush_worker.py`, `test_v5_outbox_single_flush.py`, `test_v5_legacy_bridge_outbox.py`, `test_outbox_terminal_backlog.py`, `test_conftest_runtime_db_isolation.py`, `test_firebase_learning_fixes_20261210.py`, `test_emergency_health_monitor_crash_detection.py`, `test_v5_legacy_firebase_writer_outbox_replay_path.py`.
- **Earlier status.** 7 of the 14 failures (`test_p11ap_o1a_completion` ×6, `test_paper_mode::test_strict_take_disabled_for_training`) also failed on the pre-cleanup versions, so they predate the cleanup.

## Questions

1. **Root cause of each leak.** Which code path writes the real outbox, quota, positions and `.closes.sqlite` despite the conftest patch? Candidates: a path captured at import or as a default argument, an object created before the fixture, a path derived from `_STATE_FILE`, a cached bridge singleton, or order dependence. Give `file:line` for each.
2. **Minimal fix.** Prefer conftest or test-only changes; production code only if a test cannot reach the path otherwise. Never touch `src/services/stonkfly/`.
   - Write the exact patch as unified diff blocks.
   - Say how the existing sessionfinish guard (`conftest.py:126`) missed these files, and fix the guard too. `data/*` and `.closes.sqlite` are not in `_PROTECTED_FILES`.
3. **The 14 failures.** Classify each one:
   - (a) stale test vs changed product (fix the test),
   - (b) real bug (describe it, no fix yet),
   - (c) Windows-only or environment-only.
   Read the tests and product code yourself; you may run single tests read-only if the sandbox allows.
4. **Verdict:** `APPROVE_FIX_PLAN` or `NEEDS_MORE_EVIDENCE`, plus what Claude should run to verify after applying.

End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
