# Decision: next PAPER volume lever from the P0.8+ candidate funnel (2026-12-16)

Read `docs/agents/SHARED_STATE.md` and `_workspace/2026-12-16_candidate_funnel/evidence.md`.
- Locate in code (exact `file:line`) where `P0_REJECT_PAPER_LEARNING` and `REJECT_RISK_DENIED` are decided for P0.8+ evidence collection.
- For each code, list all sub-conditions.
- Map them to the env knobs that are currently live. Assume the server applies the `PAPER_*` values listed in `SHARED_STATE`; other values: read the defaults in the code.

Answer in Czech, ~600 words:

1. **Root cause.** Explain the ~104 `P0_REJECT_PAPER_LEARNING` decisions that are not `symbol_cooldown`, and the 67 `REJECT_RISK_DENIED`. Name the likely sub-conditions, for example open-position-per-symbol, same-side exposure, hourly budget, or a risk guard.
   - Say which log line or field Claude should extract to confirm the split.
   - If the reason is not logged, say so.
2. **The lever.** Pick the single minimal, PAPER-only change that raises admitted entries the most.
   - Prefer env/drop-in over code. No TP/SL or cost changes, nothing under `src/services/stonkfly/`, and REAL must stay unaffected.
   - Give the exact drop-in text, the expected gain from the counts above, and the risks (Firestore writes per day, under 20k; tick p99; outbox).
   - Compare it with adding symbols. Which is better first?
3. **Verification.** Give a pre-registered 24 h success rule. Under the user rule "never reduce PAPER volume", keep the change if volume is not lower and there is no harm. State the harm criteria.
4. If the evidence is insufficient, list the exact read-only extraction Claude must run before any change.

End with the verdict `DECISION: ...` and `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
