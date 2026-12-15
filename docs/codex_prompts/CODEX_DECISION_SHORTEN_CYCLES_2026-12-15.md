# Decision: shorten the 24 h evaluation cycles? (2026-12-15)

User asks whether the 24 h cycles can be shortened. Read `docs/agents/SHARED_STATE.md`, `_workspace/2026-12-14_codex_decision_verify_24h.md` (section 2) and `_workspace/2026-12-15_stonkfly_timeout2/codex_decision.md`. Answer in Czech, ~400 words.

## New data (Claude, throttled read-only)
- Events: `_workspace/2026-12-15_cooldown60/events_20261214T1120_20261215T0850.txt`. Bot PID 3787769, 2026-12-14 11:20 to 2026-12-15 08:50 UTC (21.5 h).
  - 1399 ticks, 287 P0.8+ entries, 328 `symbol_cooldown` rejections.
  - Entries per hour: mean 13.0, sd 6.5, min 2, max 28.
- Counterfactual replay: each rejection is treated as a candidate; it is accepted when the time since the last entry on that symbol is at least the cooldown, under a rolling cap of 30 per hour.

| Cooldown | Entries in 21.5 h | Per day |
|---|---|---|
| 180 s (validation: actual 287) | 298 | 333 |
| 120 s | 368 | 411 |
| 90 s | 388 | 433 |
| 60 s | 413 | 461 |

  - So 60 s gives about +39 % over 180 s and stays under the daily cap of 480.
  - Caveat: an earlier step 300→180 s gave no measurable volume gain (304 vs 313.7 per day). The replay may therefore overestimate, for example if open positions on the same symbol or other gates would block re-entry.
- Stonkfly has been down since 07:05:55. The planned restart at 11:37 UTC (cooldown 60) is what restores it, so restarting now would recover about 2.5 h of pairs.
- Firestore fix: `TRADES_PAPER_WRITE_FAILED` was 0 for about 21.5 h since deploy.

## Questions
1. Deploy cooldown 60 now (baseline 21.5 h instead of 24 h) instead of 11:37 UTC? Restoring Stonkfly earlier is the gain.
2. Evaluation window for 60 vs 180: is 24 h needed, or is 12 h acceptable? With 12 h, compare the same UTC hours of the 180 baseline. Give power reasoning from the hourly sd above and explain how to treat the replay caveat. If you shorten it, state the exact success and revert rule.
3. Can the Firestore 24 h check be closed now?
4. Which other waits can be shortened, and which cannot? Examples: paired Stonkfly test (≥20 days, locked prereg), momentum/funding (data-bound).

Verdict line `DECISION: ...`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
