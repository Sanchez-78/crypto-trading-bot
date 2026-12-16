# DOT root cause (2026-12-16)

Read `_workspace/2026-12-16_candidate_funnel/evidence.md`, especially the section "DOT: ověření podle VERIFY_DOT_FIRST", and your `codex_decision_dot.md`.

DOT has had zero P0.8+ trades since 2026-08-19, and it never produces a decision line. Yet its candles and strategy generation work. Find the systematic exclusion in the code (exact `file:line`), for example:
- the blacklist read from an environment or `.env` source that the systemd environ does not show;
- `strategy_learner.py`;
- a quarantine, evidence-eligibility check, or registry that filters out symbols before `results.append`;
- a filter that drops a DOT signal silently.

Trace `evaluate_symbol` → `generate_candidates` → `results`, and check `_env_symbols` / `ensure_registered`.

Answer in Czech, ~400 words:
1. Root cause, with evidence. If it cannot be determined statically, give one safe, read-only server diagnostic. It must not write any runtime DB and must run in the throttled scope.
2. The minimal fix: env/drop-in or code diff + test, PAPER only, nothing in `stonkfly/`. Add the 24 h rule from your previous answer. Should the logging diff from `codex_decision_dot.md` ship together with it?

End with `DECISION: ...` and `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 lines).
