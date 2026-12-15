# Stonkfly TimeoutError #2 (2026-12-15 07:05:55 UTC): evidence

All checks were read-only. Bot PID 3787769 (started 2026-12-14 11:20:21 UTC, NRestarts 0).

## Event
- **The failure:** at `07:05:55.232` the bot logged `[STONKFLY_DISABLED] reason=worker_error:TimeoutError` and `[STONKFLY_ERROR] type=TimeoutError circuit=open`.
  - The last `STONKFLY_SIGNAL` was at 06:59:32 and none followed.
  - The circuit stays open and nothing recovers it automatically.
- **Timeout path:**
  - `src/services/stonkfly/runtime.py:342` calls `_receive(config.inference_timeout_seconds)`.
  - `runtime.py:284-296` raises `TimeoutError("worker_timeout_or_shutdown")`.
  - The default timeout is 30 s (`config.py:68`). The env override `STONKFLY_INFERENCE_TIMEOUT_SECONDS` is validated against a 120 s maximum (`config.py:109`, `config.py:137-143`).
- **Research-eval did not cause it.** The two research-eval runs (12-14 17:47:20–17:48:40 and 12-15 05:47:03–05:48:26, CPUWeight=20) passed: 18 predictions in each window, 0 errors.

## Most likely trigger: Claude's own read-only SSH check
- **The SSH session:** `session-87016.scope` started 07:02:37, was deactivated 07:06:24 and consumed **2 min 7.9 s of CPU** in 3 min 47 s, about 0.56 of a CPU.
  - It ran `zcat` of `syslog.1.gz` (167 MB) up to 8 times plus `grep` over the 928 MB `/var/log/syslog`.
  - The timeout fired at 07:05:55, while that session was running.
  - Earlier, at 07:01:43, a separate session ran `max(decision_ms)` and window counts on the 12.5 GB `shadow_excursion.sqlite` (read-only).
- **Why it competes with the bot:**
  - SSH sessions run in `user.slice` with the default `CPUWeight=100`, the same as the whole of `system.slice`.
  - `nice` only orders processes inside a cgroup, not between cgroups.
- **sysstat CPU** (2 vCPU):

| Interval end | %user | %system | %iowait | %idle | ldavg-5 |
|---|---|---|---|---|---|
| 07:00:10 | 68.5 | 6.2 | 0.01 | 24.3 | 2.33 |
| 07:10:01 | 77.3 | 8.5 | 0.17 | 13.2 | 3.02 |
| 07:20:00 | 70.7 | 6.4 | — | 22.5 | 2.33 |

  - The baseline is about 70 % busy at all times (the 05:40–06:00 interval had 19–22 % idle), so headroom is small.
- **Memory:** `kbmemused` fell from 1,037,668 to 385,008 kB between 07:00 and 07:10, about 650 MB freed. The Stonkfly worker most likely exited when the circuit opened. Swap is 0 and `kbavail` was always above 2.4 GB, so memory was not the cause.
- **Cron:** at 07:05:01 only `debian-sa1` ran. The repeating `cron STAT FAILED (crontabs)` lines appear every minute and are unrelated.

## Earlier failure (2026-12-11 17:47:56)
It happened during research-eval, which ran then without CPUWeight (Nice=19 only, so no protection across cgroups). In both cases a CPU-heavy process outside the bot's cgroup ran while a 30 s inference deadline was pending.

## Current state
- Stonkfly has been disabled since 07:05:55. Paired evidence is lost, about 11 pairs per hour.
- An approved restart is already planned for about 11:37 UTC: the cooldown-60 drop-in deploy (Codex+Gemini 2026-12-14).
- Nothing has been changed.

## Poznámka k autorství zátěže
- SSH session 87016 (07:02:37–07:06:24) je úloha `bcflj12fe`: opakovaný `zcat syslog.1.gz` a `grep` přes `/var/log/syslog`.
- Spustilo ji původní sezení ještě před rozvětvením na dvě sezení Claude, takže ji „pamatují“ obě.
- Šlo o jediný běh, ne o dvě souběžné kontroly. V auth/systemd logu je v tom okně jen tato jedna root session.
