# Decision: why DOTUSDT never produces P0.8+ candidates (2026-12-16)

Read `_workspace/2026-12-16_candidate_funnel/evidence.md`, especially the section "DOTUSDT", and your `codex_decision_lever.md`.

Find in the code why P0.8+ produces no `[P0_8_PLUS_LIVE] DOTUSDT ... code=` decision, even though DOT has prices and is in both symbol lists.
- Candidate causes: candle refresh/symbol set for P0.8+ strategies, data_age or quote gate before logging, strategy registry symbol filter, a min-history requirement, or a DOT-specific exclusion.
- Give exact `file:line`.

Answer in Czech, ~350 words:
1. The cause, with evidence from the code, plus what Claude should extract read-only on the server to confirm it (throttled scope).
2. If enabling DOT is a smaller, safer lever than adding LTC (DOT already has a feed), give the minimal change: env/drop-in preferred, otherwise a code diff with tests. Also give the 24 h rule: volume must not drop, plus your harm criteria. Should it replace or precede the LTC replay?
3. Logging (your item 4): the exact minimal diff to add `signal_id` and `decision_reasons[0]`, plus the exception site/type to the `[P0_8_PLUS_LIVE]` decision line, with a test. Can it ship in the same restart as the DOT change, or must it ship separately?

End with `DECISION: ...` and `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
