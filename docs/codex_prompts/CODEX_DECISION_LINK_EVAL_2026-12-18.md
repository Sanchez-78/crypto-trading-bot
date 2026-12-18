# Decision: 24 h evaluation of the PAPER LINK pilot (2026-12-18)

Read:
- `docs/agents/SHARED_STATE.md` (state section)
- `_workspace/2026-12-16_link_pilot/eval_24h.md`
- `_workspace/2026-12-16_link_pilot/deploy.md`, the "24 h evaluation" and "Rollback" sections (your pre-registered rule)
- Raw outputs, if needed: `window_link_24h.txt`, `window_baseline_24h.txt`, `extra_link_24h.txt`, `tracebacks_link_24h.txt`

Decide impartially by the pre-registered rule. User context: they want the maximum PAPER volume, and losses are imaginary. That does not replace the rule; apply the rule.

Answer in Czech, ~400 words:
1. `DECISION: KEEP_LINK` or `ROLLBACK_LINK`, checked against each criterion. Say whether the 2 tracebacks (asyncio `__del__`, also 2 in the baseline) count as "new".
2. If KEEP: is anything else required, e.g. making the drop-in permanent? Is the separately approved `read_outcomes` fix (`_workspace/2026-12-17_read_outcomes/plan.md`) now unblocked? Name the baseline for its 24 h KEEP rule: the 24 h before deployment, same 8 symbols.
3. `buy_enforcement`/`sell_enforcement` blocked about 389 of the 798 ADMITs. Reconsider it given the user's rule ("max PAPER volume"). Is it a candidate for a separate pre-registered PAPER test after `read_outcomes`, or should it stay? Give a short justification only, no diff.

End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
