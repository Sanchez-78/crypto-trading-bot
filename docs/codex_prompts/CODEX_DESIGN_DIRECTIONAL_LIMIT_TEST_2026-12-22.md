# Design: pre-registered PAPER test of the directional limit buy/sell_enforcement (2026-12-22)

You and Gemini agreed on 2026-12-18 (`_workspace/2026-12-16_link_pilot/eval_24h.md`, last section) that this limit is a candidate for a separate pre-registered PAPER test after the `read_outcomes` evaluation. That evaluation ends on 2026-12-23 ~10:55 UTC (`_workspace/2026-12-17_read_outcomes/deploy.md`). Design the test now; it will not be deployed before that decision.

Code: `src/services/paper_trade_executor.py:1789-1805`. From 3 open positions it blocks BUY when buy_ratio > 0.65 and SELL when buy_ratio < 0.35. It applies to every caller, including P0.8+.

Data:
- `_workspace/2026-12-16_link_pilot/extra_link_24h.txt`: ~389 blocks out of 798 ADMIT in 24 h.
- `_workspace/2026-12-17_read_outcomes/extra_baseline_24h.txt`: ~350 blocks out of 738 ADMIT.
- After the `read_outcomes` fix, ADMIT is expected to rise (first 17 min: 12 ADMIT out of 22 decisions), so the limit will bind even more.

Rules:
- The user wants maximum PAPER volume, and losses are imaginary.
- REAL must not change; `TRADING_MODE` gating is required.
- No change to TP/SL, costs, the 15 bps spread cap, or `PAPER_MAX_POSITIONS=50`.
- Firestore < 20k/day. Stonkfly must not be affected.
- `PAPER_TRADE_SAVED` is about 1 write per trade.

Answer in Czech, ~600 words:
1. **Minimal change.** For example, an env flag `PAPER_DIRECTIONAL_LIMIT_DISABLED=1` that is effective only when `TRADING_MODE` is `paper_train`/`paper_live`, scoped to P0.8+ evidence collection or global (choose and justify). Give the exact diff, the tests (including real/legacy unchanged and missing flag = current behaviour), and the log line for counting.
2. **Risks:**
   - learning sample bias (BUY/SELL imbalance in `read_outcomes` history and in the adaptive policy);
   - higher concurrent exposure in a single direction;
   - Firestore growth;
   - tick latency;
   - the Stonkfly paired test (`docs/agents/SHARED_STATE.md`).
3. **Pre-registered 24 h KEEP rule:** volume metrics and their thresholds, the side-balance metric, and the operational limits. Baseline = the 24 h just before deployment, after the `read_outcomes` decision. Also the rollback.
4. Can it ship as the next separate step right after a `read_outcomes` KEEP, or is something else needed first?

Verdict `DESIGN_READY` or `NOT_WORTH_TESTING` + `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
