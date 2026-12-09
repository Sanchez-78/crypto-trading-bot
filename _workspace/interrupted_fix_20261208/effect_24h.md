# Effect of the `interrupted` fix after 24 h (checked 2026-12-09 10:09 UTC)

Read only, from a stream of `syslog.1.gz` + `syslog`. The window runs from 2026-12-08 09:54:26 to 2026-12-09 10:09:16 UTC (24.25 h).

## Service
`cryptomaster`: `ActiveState=active`, `MainPID=191470`, `NRestarts=0`, started 2026-12-08 09:54:26 UTC.

## Errors
- `OperationalError('interrupted')`: **0** across all processes and 0 from PID 191470. Before the fix there were 40–96 per day; on 2026-12-08 there were 42 up to 09:54.
- PID 191470 logged 0 lines containing `Traceback`, `CloseDeliveryUncertain` or `tick failed`.

## `[P0_8_PLUS_LIVE] tick complete` (PID 191470)
- 1685 marks in total.
- Gaps between marks: min 0.0 s, p50 59.7 s, p99 62.3 s, max 64.7 s, 0 gaps over 125 s.
- 230 gaps were shorter than 30 s. Example: `tick complete: 0 opened across 7 symbol(s)` at xx:33, then `… across 1 symbol(s)` 3–6 s later.
  - This is an additional single-symbol tick, not a gap.
  - In the E2 run 2 baseline (2026-12-08 07–09 UTC, old process) the minimum gap was 56.7 s.
  - An extra mark only shortens the measured gaps. In the E2 baseline it could lower p99, and with it the 2×p99 limit; it cannot hide a gap.
