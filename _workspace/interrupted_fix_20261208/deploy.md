# Deploy of the `interrupted` fix (2026-12-08 09:54 UTC)

This was a separate step, done after E2 run 2 ended (`E2_FAIL`). The result was saved and the cleanup verified before the deploy.

1. Server file `/opt/cryptomaster/src/services/paper_learning_budget.py`: sha256 `53db37fa…876d` matched the expected value, so the deploy went ahead.
2. Backup: `/root/backup_paper_learning_budget_20261208.py` (`cp -p`; hash `53db37fa…`).
3. Upload to `/tmp/plb_new.py`.
   - Its sha256 `b44f423f…357d` was checked before installing.
   - Installed with `install -o root -g root -m 644`; the temporary file was then removed.
   - After installing: sha256 `b44f423f…357d`, owner `root:root 644`, `ast.parse` OK.
4. `systemctl restart cryptomaster` → `ActiveState=active`, MainPID 3840326 → **191470**, `NRestarts=0`.
5. After about 4 minutes:
   - 6× `[P0_8_PLUS_LIVE] tick complete`;
   - 0× `Traceback`/`ERROR`;
   - 0× `interrupted`;
   - `PAPER_STATE_LOAD open_positions=1`.
   - The environment of the process: `TRADING_MODE=paper_train`, `ENABLE_REAL_ORDERS=false`, `LIVE_TRADING_CONFIRMED=false`, `PAPER_ONLY_MODE=true`.

**Rollback:**

```
install -o root -g root -m 644 /root/backup_paper_learning_budget_20261208.py /opt/cryptomaster/src/services/paper_learning_budget.py && systemctl restart cryptomaster
```

**Effect check:** 24 h with no `interrupted` from PID 191470, so from 2026-12-09 09:54 UTC. Before the deploy there were 42 occurrences in that day's syslog. This 24 h result is also Codex's condition for starting E2 run 3 (`_workspace/2026-12-08_codex_decision_phase3c_e2_run2_fail.md`).
