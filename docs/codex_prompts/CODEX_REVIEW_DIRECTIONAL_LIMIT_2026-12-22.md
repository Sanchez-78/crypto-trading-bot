# Review: implementation of the directional-limit exemption (2026-12-22)

Your design is in `_workspace/2026-12-22_directional_limit/codex_design.md`. Decision and caps: `README.md` in the same folder. Deployment waits for `read_outcomes` KEEP and the Stonkfly sample lock (~2027-01-03); this is a code review only.

## Artifact
- `server_copy/paper_trade_executor.py` holds the server bytes, which equal the repo.
- `deployed/` holds the new file, which equals `src/services/paper_trade_executor.py`.
- See also `artifact.diff` and `MANIFEST.sha256`. EOL is preserved per match (the file has mixed EOL).

## Deviations from your diff
- The condition is extracted into `_directional_limit_exempt(reason, extra)`, defined just before `open_paper_position`. The logic is the same.

## Tests
`tests/test_paper_directional_limit.py` has 18 tests, run on the `initialized_paper_executor` fixture:
- BUY/SELL without the flag are blocked as before.
- With the flag, P0.8+ passes and logs `[PAPER_DIRECTIONAL_BYPASS]`.
- These keep the block: a flag of `true`/`0`; `TRADING_MODE` `live_real`/`replay_train`; `ENABLE_REAL_ORDERS=1`; `LIVE_TRADING_CONFIRMED=yes`; import-time `_PAPER_SAFETY_OVERRIDDEN`; any other caller or bucket.
- Fewer than 3 positions never block.
- `_enforce_paper_safe_mode` returns a bool.
- Integration: an exempted entry opens through the normal path (`status=opened`), and the bucket cap (`max_open_per_bucket`) still binds.

The full suite is running.

Try to reject it. Verdict: `APPROVE_CODE` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
