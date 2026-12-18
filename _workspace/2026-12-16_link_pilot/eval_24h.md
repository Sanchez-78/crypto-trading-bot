# 24h vyhodnocení pilotu PAPER LINK (měřeno 2026-12-18)

Okna:
- **LINK:** 2026-12-16 13:47 → 12-17 13:47 UTC, PID 783922, 8 symbolů.
- **Baseline:** 2026-12-15 13:47 → 12-16 13:47 UTC, PID 118735, 7 symbolů, cooldown 60 s.

Měřeno read-only, omezeně (`systemd-run` CPUWeight=10). Zdroje: `window_link_24h.txt`, `window_baseline_24h.txt`, `extra_link_24h.txt`, `tracebacks_link_24h.txt`.

## Kritéria KEEP (Codex, `deploy.md`)

| Kritérium | Baseline | LINK | Výsledek |
|---|---|---|---|
| ≥ 1 vstup LINK | — | **52** (13,9 % vstupů) | OK |
| Vstupy P0.8+ celkem | 319 | **375** (+17,6 %) | OK |
| Vstupy / 100 ticků | 19,25 | **22,44** (+16,6 %) | OK |
| p99 rozestupu ticků ≤ 69,3 s | 63 s | 64 s (max 71) | OK |
| Outbox neroste | — | `src/runtime/v5_trade_outbox.sqlite` beze změny od 2025-09-25 (mtime) | OK |
| Firestore < 20k/den | V5 12-15: 8 969 | V5 12-16: 9 029, 12-17: 9 083; + `PAPER_TRADE_SAVED` 378 → ≈ 9,4k/den | OK |
| `TRADES_PAPER_WRITE_FAILED` / `interrupted` | 0 / 0 | 0 / 0 | OK |
| Nové tracebacky | 2 (asyncio `__del__`) | 2: 12-17 13:41:06, tentýž neškodný asyncio `streams.__del__`. EMERGENCY_MONITOR jen navrhuje restart, bez akce | OK (nejsou nové) |
| Neplánované restarty | — | `NRestarts` 0, PID beze změny | OK |
| Stonkfly | 516 signálů | 516 signálů, `STONKFLY_DISABLED` 0 | OK |

Uzavřené P0.8+ (podle času vstupu): baseline −9,8 bps, WR 31,3 %; LINK okno −5,24 bps, WR 40,8 %. Trh se mezi okny liší, nejde o kauzální srovnání.

## Rozhodovací trychtýř v okně LINK (2 588 rozhodnutí)

| Kód | Počet |
|---|---|
| ADMIT | 798 |
| P0_REJECT_PAPER_LEARNING | **1 051** |
| REJECT_RISK_DENIED (otevřená pozice na symbolu) | 666 |
| REJECT_NEGATIVE_NET_EDGE (jen ADA) | 71 |
| REJECT_EDGE_BELOW_BUFFER | 2 |

- LINK: 154 ADMIT, 164 odmítnutí učení, 81 risk.
- Ze 798 ADMIT se otevřelo 375. Zbytek zablokoval exekutor:
  - `buy_enforcement` / `sell_enforcement` (vyvážení BUY/SELL od 3 otevřených pozic), u LINK 52 + 43;
  - nebo cooldown symbolu (150).

**Důvody odmítnutí učení (1 051):**

| Důvod | Počet |
|---|---|
| `OperationalError` v `read_outcomes:389` | **856** |
| `OperationalError` v `read_outcomes:393` | 43 |
| skutečné `action=HOLD` | 152 |

→ 86 % odmítnutí učení jsou falešná, kvůli přerušenému čtení. Opravu (`_workspace/2026-12-17_read_outcomes/plan.md`) schválil Codex r2 i Gemini a čeká na toto rozhodnutí.

## Návrh
Všechna preregistrovaná kritéria KEEP jsou splněna → **KEEP_LINK**. Drop-in zůstane trvale. Potom jako samostatný krok nasadit opravu `read_outcomes`.

## Rozhodnutí: KEEP_LINK (Codex + Gemini se shodli)
- Codex `codex_decision_eval.md` i Gemini `gemini_opinion_eval.md` hodnotí stejně: všechna kritéria jsou splněna a 2 tracebacky nejsou nové.
- Drop-in `zzzzzzzzzzzzzzzzzz-paper-link-pilot.conf` zůstává trvale, na serveru se nic nemění.
- Oprava `read_outcomes` je odblokovaná. Baseline pro její 24h KEEP je 24 h bezprostředně před nasazením se stejnými 8 symboly.
- `buy_enforcement`/`sell_enforcement` zatím zůstává. Po vyhodnocení `read_outcomes` ho čeká samostatný preregistrovaný PAPER test (shoda obou).
