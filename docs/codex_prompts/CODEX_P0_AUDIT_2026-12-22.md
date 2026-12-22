# P0 audit podle výzkumného programu (2026-12-22)

Read first: `docs/research/RESEARCH_PROGRAM_2026-12-22.md`, then `docs/agents/SHARED_STATE.md` (state + log) and `AGENTS.md` item 00. You are read-only. Claude collects the runtime data; you analyse the code and existing evidence. Use line ranges, not whole files.

Answer in Czech, ~900 words, with `file:line` references:
1. **Flow map** of `market event → feature → signal → gate → paper fill → close → learning → metrics` for the live P0.8+ path. Mark where the legacy path still runs and what it does.
2. **Safety (PAPER_ONLY end-to-end):**
   - Is there a fail-closed guard on the lowest execution layer?
   - The state of `D_NEG_EV_CONTROL`: does that bucket still exist?
   - The 300 s limit for `C_WEAK_EV_TRAIN`: does it still exist?
   - Stale-feed handling for new entries.
   - Idempotency of `record_open`/`record_close` and of `decision_id`.

   Label each item `OVĚŘENO_V_KÓDU`, `NEOVĚŘENO` or `CHYBÍ`.
3. **Cost model:** is there a single net PnL and cost calculation (fee, spread, slippage, funding) shared by paper, shadow and evaluation? Any double counting, mixed bps/%, or a missing funding sign?
4. **Structured decision records:** which of the program's fields (`decision_id`, `experiment_id`, `strategy_version`, `model_version`, `event_time`, `processing_time`, `data_age_ms`, `predicted_gross_bps`, `expected_cost_bps`, `expected_net_bps`, `uncertainty_bps`, `decision`, `reject_reason`, …) already exist, where they are written (local / Firestore), and what is missing.
5. **Gaps against P1–P4 and what already exists:** for each hypothesis H1–H7, state what has already been tested and with what result (cite `_workspace/` and `SHARED_STATE`), and what is still `INSUFFICIENT_EVIDENCE`.
6. **Firestore:** the internal cap is 10k writes and current usage ~9k/day, of which ~8.3k is periodic (dashboard, readiness and quota, ~2,770 each). Locate the cadence (`file:line`) and say whether it can be safely reduced without breaking the Android contract.
7. **Recommended next 3 steps for P0→P1:**
   - smallest change, best measurability, zero effect on admission;
   - give the exact files, plus the tests and acceptance criteria;
   - no diff yet.

End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 4 lines).
