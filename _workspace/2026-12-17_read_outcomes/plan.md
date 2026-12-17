# read_outcomes fix: deployment plan (approved, waiting for the LINK evaluation)

## Approvals
- Codex decision: `codex_decision.md`.
- Review: r1 `CHANGES_REQUIRED` (2 tests missing), then r2 `APPROVE_TO_DEPLOY`.
- Gemini agrees: `gemini_opinion.md`.
- Full suite: 4730 passed, 0 failed (`full_suite_r2.txt`).

## Change (2 files, server bytes + diff, EOL preserved)
- **`paper_source_learning.py`:** the `read_outcomes` deadline goes from 0.5 s to 1.0 s, and the progress handler runs every 100_000 steps instead of every 1000.
- **`signal_router.py`:** a learning exception now carries `sqlite=<sqlite_errorname> detail='…'` (server Python 3.12.3).

## Deployment: separate step, only after the LINK 24 h decision (2026-12-17 ~13:47 UTC)
1. Check the pre-hashes of the 2 server files against `server_copy/` (`MANIFEST.sha256`).
   - `signal_router.py` on the server must equal the LINK pilot `deployed/` version, which is this `server_copy/`.
   - If LINK was rolled back in code, stop and rebuild the artifact.
2. Back up to `/root/backup_read_outcomes_20261217/`, install `deployed/`, then check the post-hashes in Python.
3. Restart while 0 positions are open (wait at most 30 min, otherwise restart with the positions restored). Verify:
   - paper_train;
   - Traceback 0, interrupted 0;
   - tick complete;
   - a Stonkfly pair;
   - the new `sqlite=` field on any rejection.

## 24 h KEEP rule (Codex)
Compare two 24 h windows with the same symbol set. KEEP only if all of these hold:
- `OperationalError` from `read_outcomes` per 100 read attempts drops by ≥ 90 %;
- unique entries do not fall, in total or per 100 ticks;
- tick p99 ≤ 110 % of baseline;
- outbox is not growing;
- Firestore stays < 20k/day;
- no `interrupted`, no new write error, no traceback, no unplanned restart, no Stonkfly outage.

Otherwise restore both files from the backup.
