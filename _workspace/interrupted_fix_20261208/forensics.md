# Bot error `open_paper_position failed …: OperationalError('interrupted')` (2026-12-08)

## Symptom
- syslog 2026-12-08: 27× `[P0_8_PLUS_LIVE] open_paper_position failed for <SYM>/trend_cost_aware: OperationalError('interrupted')` and 1× `<SYM>/sideways_mean_reversion`. Other days: 40–96 per day (seen in the E2 baseline).
- The admitted probe candidate is not opened.

## Code path (server = git HEAD, sha256 `53db37fa…` for `paper_learning_budget.py`)
1. `p0_8_plus_live_pipeline.py` open loop → `_revalidate_paper_probe()`.
2. `_revalidate_paper_probe()` → `paper_learning_budget.current_reason()` → `read_entries()`.
3. `read_entries()`:
   - opens the closes DB read-only;
   - sets `deadline = monotonic() + 1.0`;
   - calls `set_progress_handler(lambda: monotonic() > deadline, 1000)`;
   - queries `paper_close_journal`, with `json_extract` over all rows.
4. When the deadline passes, SQLite raises `OperationalError('interrupted')`. The pipeline's `except Exception` catches it and logs the warning.

The only other `set_progress_handler` in the code is `paper_source_learning.read_outcomes` (0.5 s, 1000). Its failure would surface in evaluate, not in this message.

## Measurement
Done on a private copy (`/tmp/pdj_intr_*`, mode=ro, removed afterwards; `nice 19` / `ionice -c3`).

Production data: 9072 rows, 31 MB of JSON, no index on the JSON. The query returns 249–300 rows.

| Condition | Steps per check | Duration | Checks | Result |
|---|---|---|---|---|
| idle | 1000 | 0.09 s | 224 | OK |
| 3 CPU-bound Python threads | 1000 | 1.0 s (×3) | 90–177 | `interrupted` |
| 3 CPU-bound Python threads | none | 0.37 s | – | OK |
| 3 CPU-bound Python threads | 10 000 | 0.59–0.85 s | 22 | OK, close to the limit |
| 3 CPU-bound Python threads | 100 000 | 0.27–0.35 s | 2 | OK |
| 3 CPU-bound Python threads, slow cross join | 100 000 | 1.03 s | – | `interrupted` (the bound works) |

## Root cause
The deadline callback is Python code, so every call must take the GIL. With other busy bot threads, each of the ~220 calls waits for the GIL; Python's switch interval is 5 ms. The 1 s deadline then expires during a query that takes 0.1 s of actual work. Data volume is not the cause.

## Fix
- `PROGRESS_STEPS = 100_000` (about 2 calls per query; one step block is about 40 ms of SQLite work).
- The 1 s deadline itself is unchanged, and a slow query is still interrupted.

## Tests
- New file `tests/test_paper_learning_budget_deadline.py`, using a simulated clock that advances 5 ms or 0.6 s per check, and 10 000 rows:
  - with the old interval, the first test fails;
  - with the new interval, both pass.
- `tests/test_paper_learning_budget.py`: 69 passed.
- Related suites: 129 passed.

## Not in this patch
`paper_source_learning.read_outcomes` has the same pattern. That file is pinned in the decision-journal artifact (`pre=e0d4ae6d…`), so changing it would break the artifact pre-check. It is left for Codex to decide.

## Deploy
Only after E2 run 2 ends, because a restart would stop E2. This is a PAPER-only code path: no orders, no TP/SL, no parameters.
