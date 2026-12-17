# Decision: read_outcomes OperationalError as the main learning-rejection cause (2026-12-17)

Read:
- `docs/agents/SHARED_STATE.md`
- `_workspace/2026-12-16_link_pilot/deploy.md`, last section "Kontrola po spuštění"
- `src/services/paper_source_learning.py:381-395`
- your earlier `_workspace/interrupted_fix_20261208/codex_decision_read_outcomes.md`, if it exists

Facts:
- **42 of ~48 learning rejections** in about 40 min are `OperationalError` at `read_outcomes:389`. That is about 3× the number of entries.
- **Query and indexes:** the `closed_trades` query has no usable index (`SCAN` + temp B-tree). The table has 40,595 rows and the file is 28 MB.
- **Measured run time:** a standalone read-only run takes 22–35 ms.
- **Unknown:** the exception text (locked vs interrupted) is not logged.

Answer in Czech, ~500 words:
1. **Most likely cause:** a writer lock without WAL, hitting the 0.2 s busy timeout; the 0.5 s progress-handler deadline under GIL/CPU contention; or something else. What one read-only check settles it? Examples: `PRAGMA journal_mode` via `mode=ro`, or the writer pattern in code. Name exact `file:line`.
2. **Minimal fix** that removes these false rejections without weakening fail-closed semantics for real corruption. Options:
   - (a) a retry with backoff;
   - (b) a longer busy timeout or deadline;
   - (c) an index. This is a schema write on the runtime DB, so state whether it is acceptable and how to do it safely. The hard rule for Claude is no migrations without explicit approval.
   - (d) caching the history per learning_source for N seconds;
   - (e) logging `str(exc)`.

   Give the exact diff plus tests, the expected volume gain, and the risks (tick latency, `interrupted`, Stonkfly).
3. **`buy_enforcement` in the executor** (`paper_trade_executor.py:1802`) blocks admitted LINK BUY entries. Is it relevant to P0.8+ evidence collection, and should it stay?
4. **Deployment:** can this ship after the LINK 24 h evaluation (2026-12-17 ~13:47 UTC) as a separate step, and what is the 24 h keep rule?

Verdict `DECISION: ...` + `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
