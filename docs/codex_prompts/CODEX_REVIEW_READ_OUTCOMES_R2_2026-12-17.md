# Re-review r2: read_outcomes fix (2026-12-17)

Your r1 (`_workspace/2026-12-17_read_outcomes/codex_review_r1.md`) returned `CHANGES_REQUIRED` because two tests were missing. The code, artifact and hashes are unchanged.

Added to `tests/test_paper_source_learning_router.py`. Both tests run through the router with the real `policy.read_outcomes` over a temporary DB that has the `closed_trades` schema:
- `test_exclusive_lock_through_router_reports_sqlite_busy`: a second connection holds `BEGIN EXCLUSIVE`. The test expects `admitted=False`, `P0_REJECT_PAPER_LEARNING`, `sqlite=SQLITE_BUSY` and `site=src.services.paper_source_learning.read_outcomes:`.
- `test_corrupt_db_through_router_reports_sqlite_notadb`: the file content is `b"not sqlite"*512`. The test expects the same, but with `sqlite=SQLITE_NOTADB`.

Results:
- Targeted run: 71 passed.
- Full suite r1: 4728 passed, 0 failed (`full_suite.txt`). Full suite r2 is in `full_suite_r2.txt` once it finishes.
- Server: Python 3.12.3, so `sqlite_errorname` is available.

Gemini agrees with the fix and with deploying it separately after the LINK evaluation (`gemini_opinion.md`).

Verdict: `APPROVE_TO_DEPLOY` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
