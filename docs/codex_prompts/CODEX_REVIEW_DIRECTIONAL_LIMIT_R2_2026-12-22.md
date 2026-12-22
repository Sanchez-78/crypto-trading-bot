# Re-review r2: directional-limit exemption (2026-12-22)

Your r1 is `_workspace/2026-12-22_directional_limit/codex_review_r1.md` (`CHANGES_REQUIRED`). Review only the fixes and the current artifact (`artifact.diff`, `MANIFEST.sha256`, regenerated).

1. `_directional_limit_exempt` now also requires the effective bucket (`training_bucket or explore_bucket`, the same one the caps use) to be P0.8+.
   - New test: `test_conflicting_training_bucket_keeps_block`.
2. New isolated test `test_import_time_live_indicator_is_remembered`.
   - It runs a subprocess with `TRADING_MODE=paper_train`, `ENABLE_REAL_ORDERS=1`, `PAPER_DIRECTIONAL_LIMIT_DISABLED=1`.
   - After the real import it checks `_PAPER_SAFETY_OVERRIDDEN is True`, the clamp to `paper_live`, and that the exemption is `False`.

Targeted run: 20 passed. Full suite r2: `full_suite_r2.txt` once it finishes.

Verdict: `APPROVE_CODE` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
