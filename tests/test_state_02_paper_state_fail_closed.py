"""STATE-02-CORE production-linked acceptance tests -- entrypoint stub.

RETIREMENT NOTICE (2026-08-25, `CLAUDE_STATE02_PHASE1_HARNESS_PROMPT_2026-08-24.md`,
Phase 1A): this file previously defined seven collectible, EXECUTABLE
synthetic-model test nodes (`TestPreFixModelReproducesTheConfirmedBug` ×2,
`TestPostFixModelIsFailClosedAndRetryable` ×5). None of them imported or
executed `src.services.paper_trade_executor` -- deleting or reverting the
production patch would not have made any of them fail. A `NON_ACCEPTANCE_
EVIDENCE` docstring label was added in the prior session but the nodes
remained collectible, so pytest could still report "7 passed," which is not
a fix for that finding (see EVIDENCE-04,
`CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md` Section 6).

Per that governing contract's explicit instruction, this file is REPLACED,
not merely re-labeled: the seven legacy node IDs below are no longer
collectible from this file, and no executable `_PreFixStateModel` /
`_PostFixStateModel` remains under `tests/`.

Retired node IDs (must be absent from `--collect-only`, not skipped/xfailed):
    tests/test_state_02_paper_state_fail_closed.py::TestPreFixModelReproducesTheConfirmedBug::test_pre_fix_model_has_no_way_to_represent_failure
    tests/test_state_02_paper_state_fail_closed.py::TestPreFixModelReproducesTheConfirmedBug::test_pre_fix_model_never_retries_after_a_failure
    tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_load_failure_sets_failed_not_ready
    tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_missing_state_is_a_legitimate_ready_empty_state_not_a_failure
    tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_retries_after_a_failure_and_can_succeed
    tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_idempotent_no_op_after_ready
    tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_permanently_failing_load_stays_failed_and_keeps_retrying_on_demand

A condensed historical description of what those seven nodes asserted is
preserved in `docs/remediation/AUDIT_REMEDIATION_REPORT.md`'s Addendum 4 and
`docs/remediation/ROLLBACK.md`'s corresponding note -- not reproduced here as
executable code.

WHAT REPLACES THEM: production-linked STATE-02 acceptance evidence (RED-A
through RED-F per `CLAUDE_STATE02_PRODUCTION_FIX_PROMPT_2026-08-24.md`) is
NOT authored in this file and NOT run by ordinary pytest collection at all.
It requires the hermetic Phase 1 isolation harness
(`tests/state02_isolation_bootstrap.py`) as its only valid entrypoint --
running `pytest tests/state02_isolation_bootstrap.py` or importing it under
ordinary collection is deliberately a no-op (see below): the harness's own
guarded pytest nodes are collected only inside a bootstrap-launched child
process with guards already active, never from the parent repository
process. Ordinary, unguarded pytest collection of this file intentionally
contains ZERO test items -- there is nothing here for a false-green result
to hide behind.

This file itself imports no project module and performs no I/O; it exists
only as the historical anchor for the retired node IDs above, so a reader
searching for them finds this notice instead of silently-vanished tests.
"""

# Deliberately zero test_* functions and zero Test* classes below this line.
# See tests/state02_isolation_bootstrap.py for the actual STATE-02 Phase 1
# harness entrypoint, and CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md
# Section 9 for its results.
