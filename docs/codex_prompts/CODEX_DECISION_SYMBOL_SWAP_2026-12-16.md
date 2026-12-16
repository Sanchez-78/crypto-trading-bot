# Decision: DOT is dead (tick spread). Add a symbol? (2026-12-16)

Read `_workspace/2026-12-16_candidate_funnel/evidence.md`, the last section in particular, and your `codex_decision_lever.md`, `codex_decision_dot.md` and `codex_decision_dot_root.md`.

The 15 bps spread cap is a valid cost guard; keep it. Answer in Czech, ~600 words:

1. Do you accept that DOT is a structural tick-spread exclusion?
2. Which symbol do you add first, and why? Choose from LINK, DOGE, LTC, TRX, AVAX, BCH, or another liquid USDT spot pair.
   Criteria:
   - 1-tick spread well below 15 bps;
   - liquidity;
   - low correlation with the existing six;
   - support in the PAPER executor and the fallback price map;
   - Firestore writes stay under 20k/day.
   Do you still require the offline replay first, or is a live PAPER A/B with the 24 h no-volume-drop rule enough? PAPER losses are imaginary, and the user's rule is to maximise volume.
3. If live: write the exact minimal code diff.
   - Code sites to cover: the `market_stream`/`portfolio_discovery` feed, the evaluator set and the executor.
   - PAPER only, behind a new env flag that defaults off. REAL paths are unaffected.
   - Do not touch `src/services/stonkfly/`.
   - Add tests: default set unchanged, flag on adds the symbol for both WebSocket and REST, flag ignored outside PAPER.
   - Give the drop-in text.
   - Should DOT stay in the set? It is harmless: zero candidates, but its candles are still fetched.
4. The deploy sequence. It is a separate step and is bundled with the logging diff from `codex_decision_dot.md` only if you approve that. Give the 24 h keep rule.

End with `DECISION: ...` and `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
