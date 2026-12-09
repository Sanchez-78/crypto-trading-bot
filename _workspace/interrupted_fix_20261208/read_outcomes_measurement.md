# `paper_source_learning.read_outcomes`: same deadline pattern, measured 2026-12-09 07:20 UTC

Measured on a private copy of `cache.sqlite` (24.2 MB, copy via `pdj_linux_copy.copy_once`, `/tmp/pdj_ro_*`, removed afterwards; `nice 19` / `ionice -c3`).

The query reads `closed_trades` with `paper_source='p0_8_plus_evidence_collection' AND learning_source=? AND exit_ts<=? ORDER BY exit_ts DESC, trade_id DESC LIMIT 500`.
- 38,036 rows in total; only the autoindex exists.
- `trend_cost_aware_paper_probe_v2` has 7002 rows.
- Deadline 0.5 s, check every 1000 steps (as in production).

| Condition | Steps per check | Duration | Checks | Result |
|---|---|---|---|---|
| idle | 1000 | 0.036 s | 290 | OK (×3) |
| 3 CPU-bound Python threads | 1000 | 0.42 / 0.51 / 0.53 s | 290 / 255 / 155 | OK, then `interrupted` ×2 |
| 3 CPU-bound Python threads | none | 0.45 / 0.29 s | 0 | OK |
| 3 CPU-bound Python threads | 100 000 | 0.40 / 0.40 / 0.28 s | 2 | OK |

## Production
- An error in `evaluate()` is caught in `signal_router.py:354-367`. It becomes `P0_REJECT_PAPER_LEARNING`, with `p0_reason="paper_learning invalid_history_or_config error=OperationalError"`.
- The pipeline log only records `code=P0_REJECT_PAPER_LEARNING`, which also covers ordinary rejections by learning. On 2026-12-09 there were 357× REJECT_PAPER_LEARNING against 166× ADMIT_EVIDENCE_COLLECTION.
- So it cannot be told from the logs how many of those rejections are this error. `p0_reason` is not logged.

## Conclusion
- The risk is the same as in the fixed budget read. On top of it, the 0.5 s deadline is close to the query time under contention even with no handler at all (0.29–0.45 s).
- A larger step count alone may not be enough. Raising the deadline (for example to 1 s) or adding an index on `(paper_source, learning_source, exit_ts)` would be an additional change.
- The file is pinned in the decision-journal artifact (`pre=e0d4ae6d…`).
