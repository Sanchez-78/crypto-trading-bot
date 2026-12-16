# Decision: cooldown 60 s, 24 h evaluation (2026-12-16)

Read the following:
- `docs/agents/SHARED_STATE.md`
- `_workspace/2026-12-15_cooldown60/deploy.md` (your criteria)
- `_workspace/2026-12-15_cooldown60/eval_24h.md`
- `_workspace/2026-12-15_cooldown60/window_60.txt`
- `_workspace/2026-12-15_cooldown60/baseline_180.txt`

Answer in Czech, about 300 words.

1. Is the criterion met? Answer `KEEP_60` or `REVERT_180`. Note that the user wants maximum PAPER volume, PAPER losses are imaginary, and volume must never be reduced.
   - Does reverting to 180 s reduce volume, given that the measured difference is only +4.4 %?
   - Or do you keep 60 s as volume-neutral-or-better, since there is no harm (p99 and `interrupted` OK)?
   - Decide strictly by your pre-registered rule, but state explicitly whether that rule conflicts with the user's "never reduce PAPER volume". If it does, say which takes precedence.
2. If you choose revert: each change is its own separate step, and the bot is restarted at zero open positions, waiting at most 30 min.
3. What is the next lever for volume? It is limited by candidate supply, not by budget. Name 1–2 concrete, testable ideas, with no TP/SL or cost retune.

Give the verdict line as `DECISION: ...`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
