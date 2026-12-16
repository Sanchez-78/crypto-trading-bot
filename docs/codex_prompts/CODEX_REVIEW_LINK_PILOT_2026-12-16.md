# Review: LINK PAPER pilot + diagnostic logging (2026-12-16)

You approved the design in `_workspace/2026-12-16_candidate_funnel/codex_decision_symbol.md` (`PAPER_LINK_24H`) and the logging diff in `codex_decision_dot.md`. Gemini agrees (`gemini_opinion_symbol.md`). Review the implementation and try to reject it.

## Files
- **Artifact:** `_workspace/2026-12-16_link_pilot/`, containing `server_copy/` (exact server bytes), `deployed/`, `artifact.diff` and `MANIFEST.sha256`.
- **Repo copies:** `src/services/{portfolio_discovery,market_stream,p0_8_plus_shadow_evaluator,signal_router,p0_8_plus_live_pipeline}.py` equal `deployed/`.
- **Deviations from your diff:**
  - `decision_reasons` is guarded as `(… or ("",))[0]`.
  - In `signal_router`, the traceback walk is guarded with `if tb is not None` and uses `f_globals.get`.

## Tests
- `tests/test_paper_link_feed.py`: your test plus a check that `get_active_symbols` is unchanged.
- `tests/test_paper_source_learning_router.py::test_learner_exception_reason_names_failure_site`.
- One new assertion in `tests/test_p0_8_plus_live_pipeline.py` (stale-age test).
- Targeted run: 84 passed. The full suite is running separately.

## Check specifically
1. **Consumers of market_stream LINK prices.** `market_stream` now publishes LINK prices/bookTicker into the event bus/legacy path. Do the legacy `signal_generator` / `trade_executor` / `paper_trade_executor` explore or trade LINK outside P0.8+, for example FORCED_EXPLORE or `PAPER_EXPLORE`? Is that acceptable in PAPER, and does it break any invariant (symbol-keyed state, learning buckets, dashboards, Firebase writes)? If it must be prevented, give the minimal fix.
2. **Correctness of the EOL-preserving edits.** The server files have mixed CRLF/LF.
3. **Other `get_active_symbols()` callers** that should or should not see LINK.
4. **REAL path:** unaffected?

## Deploy plan (Claude)
- Back up the 5 server files, verify the pre-hashes and install `deployed/`.
- Add the drop-in `zzzzzzzzzzzzzzzzzz-paper-link-pilot.conf` (18 z) with `Environment="PAPER_LINK_FEED_ENABLED=1"`.
- Run `daemon-reload` and wait up to 30 min for zero open positions, then do one restart.
- Verify:
  - PAPER mode;
  - 8 symbols in the startup line;
  - LINK `quote=live`;
  - ticks;
  - Stonkfly pair;
  - Traceback 0;
  - the new `signal_id=`/`reason=` fields.

The 24 h baseline is 2026-12-15 09:34 to 2026-12-16 09:34 at 60 s.

Verdict: `APPROVE_TO_DEPLOY` or `CHANGES_REQUIRED` (exact fixes). End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
