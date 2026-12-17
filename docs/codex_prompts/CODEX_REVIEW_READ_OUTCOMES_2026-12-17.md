# Review: read_outcomes fix (2026-12-17)

Your decision is in `_workspace/2026-12-17_read_outcomes/codex_decision.md`. The artifact folder holds `server_copy/` (the server bytes, equal to the repo), `deployed/`, `artifact.diff` and `MANIFEST.sha256`. The repo copies of `src/services/paper_source_learning.py` and `src/services/signal_router.py` equal `deployed/`.

## Tests
1. `tests/test_paper_source_learning.py::test_read_outcomes_progress_handler_is_bounded_but_coarse`
   - Checks that the handler interval is 100_000.
   - With a controlled clock it checks the callback: 0 at 0.75 s, 1 at 1.01 s.
2. `tests/test_paper_source_learning_router.py::test_learner_sqlite_error_reason_names_sqlite_code`
   - Raises a real `SQLITE_INTERRUPT` inside a function named `read_outcomes`.
   - Asserts `sqlite=SQLITE_INTERRUPT detail='interrupted'` and `site=…read_outcomes:`.

Targeted run: 69 passed. The full suite is running.

Deploy after the LINK 24 h decision (~13:47 UTC) as a separate step, using your KEEP rule.

Try to reject the change. Verdict: `APPROVE_TO_DEPLOY` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
