# Decision: Stonkfly TimeoutError #2 (2026-12-15)

Read `docs/agents/SHARED_STATE.md` and `_workspace/2026-12-15_stonkfly_timeout2/evidence.md`. Verify the cited code lines yourself. Never propose edits under `src/services/stonkfly/`, which is hashed. PAPER only; REAL stays blocked.

Answer in Czech, ~500 words, in these sections:

1. **Cause:** do you accept the evidence that CPU contention from outside the bot's cgroup caused it, and how confident are you?
2. **Restore:**
   - Restore Stonkfly now with a separate controlled restart, or bundle it into the planned cooldown-60 restart at ~11:37 UTC (about 4.5 h of paired evidence lost)?
   - Should the cooldown step stay at 11:37, or move because its 24 h baseline was disturbed? The Stonkfly outage does not change the P0.8+ open count.
3. **Permanent measure (choose and justify):**
   - (a) Agent protocol: all heavy read-only server checks run via `systemd-run --scope -p CPUWeight=10 -p IOWeight=10 nice ionice -c3 ...`, avoid full-syslog greps, use journald/pre-filtered files.
   - (b) Raise `STONKFLY_INFERENCE_TIMEOUT_SECONDS` (env, max 120) to, for example, 60 or 90. Effects on paired evidence?
   - (c) Raise `CPUWeight` of `cryptomaster.service` (e.g. 400) via a separate drop-in.
   - (d) Lifecycle supervisor outside `stonkfly/` that re-enables after a timeout.
   - Combinations are allowed. Each env/unit change must be a separate step, verified on its own. Give the exact drop-in text and the order relative to the cooldown step.
4. **Monitoring:** cheap detection of `STONKFLY_DISABLED` without full-syslog scans.

Verdict line: `DECISION: <restore-plan>; <measures>`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
