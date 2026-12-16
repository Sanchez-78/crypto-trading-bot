# Decision: volume lever after extraction (2026-12-16)

Read `_workspace/2026-12-16_candidate_funnel/evidence.md` (including the section "Extraction") and your `_workspace/2026-12-16_candidate_funnel/codex_decision.md`.

The extraction shows the volume limit is one P0.8+ position per symbol, not budgets.

Answer in Czech, ~450 words:
1. Why do 90 `P0_REJECT_PAPER_LEARNING` decisions coincide with an open same-side position? Which learning-policy or history check rejects them? Give `file:line`. Is that check meant to stay?
2. Choose the first lever:
   - (A) more symbols. Which ones, how are they added (env vs code), and what is the expected gain? Consider Firestore writes under 20k/day, recorder/market data, Stonkfly being BTC-only, and tick p99.
   - (B) allow 2 concurrent same-side positions per symbol. This is a code change in the risk guard and learning policy. Assess the correlated-sample impact on the learning evidence and the paired Stonkfly test.
   - (C) shorter max hold. No, that is an exit retune and is forbidden.
3. Give the exact implementation plan for the chosen lever.
   - Env/drop-in text, or a minimal code diff with tests.
   - A deploy and 24 h rule in which volume must not fall and the harm criteria from your previous answer apply.
4. The ~25 learning rejections with no open position that cooldown does not explain: what further logging or extraction is needed, if any?

End with `DECISION: ...` and `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
