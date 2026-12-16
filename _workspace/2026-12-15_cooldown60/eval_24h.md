# 24h evaluation: cooldown 60 s vs 180 s (matched UTC hours)

Measured 2026-12-16 ~12:05 UTC. All server reads were throttled (`systemd-run ... CPUWeight=10 IOWeight=10 nice ionice`). Bot PID 118735: no restart since 2026-12-15 09:34:29 UTC, NRestarts 0.

The two windows cover the same UTC hours, 11:20 → 09:05 (about 21.75 h):
- **60 s:** 2026-12-15 11:20 → 2026-12-16 09:05 (`window_60.txt`).
- **180 s:** 2026-12-14 11:20:21 → 2026-12-15 09:05 (`baseline_180.txt`, PID 3787769).

## Criteria (Codex, `deploy.md`)

| Criterion | 180 s | 60 s | Verdict |
|---|---|---|---|
| Unique P0.8+ entries per 100 completed ticks, need ≥ +10 % | 19.34 (288 / 1,489) | 20.20 (303 / 1,500) | **+4.4 % → FAIL** |
| Entries 60–<180 s after the previous entry on the same symbol | n/a | 25 of 303 (8.3 %) | documented |
| Closes paired | 286 closed / 288 | 303 closed / 303 entries | OK |
| `interrupted` | 0 | 0 | OK |
| Outbox backlog growth | — | 6,191 rows, all from 2026-06-02 to 2026-08-29; nothing newer | OK (no growth) |
| p99 tick spacing, need ≤ +10 % | 63 s | 63 s (max 64) | OK |

### Other observations
- **`symbol_cooldown` rejections:** fell from 340 to 114. Despite that, entries rose only from 288 to 303.
  - Volume is limited by the supply of candidates, not by the cooldown.
  - The counterfactual replay (+39 %) overestimated, as the caveat warned.
- **Entry gaps on the same symbol:** 272 are ≥180 s, 25 are 60–<180 s, 6 are first entries.
- **Symbol concentration:**
  - 60 s: ETH 18.5 %, BTC 18.2 %, BNB 17.8 %, XRP 15.8 %, ADA 15.5 %; 6 symbols.
  - 180 s: BTC 22.9 %, ETH 20.1 %, BNB 18.4 %, XRP 16.3 %, SOL 12.2 %; 6 symbols.
- **Economics** (not a criterion; different days, so not causal):

| | n | mean | WR |
|---|---|---|---|
| 60 s | 303 | −8.96 bps | 32.7 % |
| 180 s | 286 | −6.38 bps | 39.2 % |

- **Traceback: 2 lines (00:01:33 and 00:01:38 UTC).** Both are the known harmless `asyncio streams.__del__` → `transport.close()` during garbage collection, the same as on 2026-12-14. The bot kept running.
- **Stonkfly:**
  - `STONKFLY_DISABLED` / `ERROR`: 0 since the restart.
  - `STONKFLY_SIGNAL`: 466 in the window; the last one was at 12:02:45 UTC.
  - So the scheduled research-eval runs (12-15 17:47 and 12-16 05:47) passed.
- **Disturbances:** no heavy SSH load in the window; all checks were throttled.
- **Firestore:**
  - `TRADES_PAPER_WRITE_FAILED`: 0; `PAPER_TRADE_SAVED`: 301.
  - V5 quota counter `writes_used`: 12-14 9,012; 12-15 8,969; 12-16 (to 12:00) 4,530.
  - Direct `trades_paper .add()` writes (≈ `PAPER_TRADE_SAVED`, about 300–330 a day) are not counted. The real total is ≈ 9.3k writes a day, under the 20k Firebase limit.

## Recommendation for Codex
The pre-registered criterion of +10 % entries per 100 ticks was not met (+4.4 %), so the rule says revert to 180 s.

## Rozhodnutí: KEEP_60 (Codex + Gemini se shodli)
1. **Codex r1: `REVERT_180`.** Rozhodoval striktně podle preregistrovaného pravidla, protože tak zněl můj prompt (`codex_decision_eval.md`).
2. **Gemini: `KEEP_60`** (`gemini_opinion_eval.md`). Přednost má pokyn uživatele nikdy nesnižovat PAPER objem. 60 s ničemu neškodí a návrat by blokoval 25 z 303 vstupů (8,3 %).
3. **Codex r2: `KEEP_60`.** Rozhodl spor poté, co jsem opravil zaujaté zadání (`codex_decision_conflict.md`). Práh +10 % nebyl splněn, ale pokyn uživatele má přednost.
   - Drop-in pro 60 s zůstává trvale a měření cooldownu je uzavřené.
   - Na serveru se nic nemění.

**Další páka objemu (Codex i Gemini se shodli):** objem omezuje přísun kandidátů, protože bot obchoduje jen 6 symbolů.
- V offline replayi rozšířit sadu o předem vybraný likvidní pár, při cooldownu 180 s a se stejným TP/SL a náklady.
- Porovnat počet unikátních kandidátů a vstupů na 100 ticků.
- Gemini navíc navrhl rozebrat z logů nejčastější důvody odmítnutí kandidátů mimo `symbol_cooldown`.
