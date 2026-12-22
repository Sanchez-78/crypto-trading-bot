# Výzkumný program: P0 audit (2026-12-22)

Program: `docs/research/RESEARCH_PROGRAM_2026-12-22.md`. Audit: Codex `codex_p0_audit.md`. Druhý názor: Gemini `gemini_p0_opinion.md`. Baseline: `baseline_7d.txt`.

## Baseline 7 d (cache.sqlite, read-only, 2026-12-15 → 12-22)

| Ukazatel | Hodnota |
|---|---|
| Obchody (vše P0.8+, 0 duplicit) | 2 455 |
| Průměr na obchod | −7,47 ± 1,04 bps |
| WR / PF | 35,0 % / 0,48 |
| Max DD | 18 699 bps |
| Držení p10 / p50 / p90 | 108 / 441 / 900 s |

**Strategie:**

| Strategie | Obchody | Průměr |
|---|---|---|
| trend | 1 864 | −7,16 bps |
| mean reversion | 462 | −9,42 bps |
| breakout | 129 | −4,95 bps |

**Výstupy:**

| Výstup | Obchody | Průměr |
|---|---|---|
| `HARD_STOP_VOLATILITY` | 495 | −36,4 bps |
| `TIMEOUT` | 533 | −8,4 bps |
| `TREND_INVALIDATED` | 201 | −16,5 bps |
| `SL` | 177 | −36,4 bps |
| `DYNAMIC_TARGET_EXIT` | 305 | +36,4 bps |
| `TP` | 106 | +29,6 bps |

## Nálezy P0 (Codex, `OVĚŘENO_V_KÓDU`, pokud není uvedeno jinak)
- **PAPER pojistka:** platí na nejnižší vrstvě (`execution_engine.market_order`) a start odmítne REAL konfiguraci.
- **Lokální deduplikace:** vstupy, uzavírací žurnál i outbox drží unikátní klíč.
- **`CHYBÍ`, ochrana pořadí projekcí V5:** open i close přepisují tentýž dokument `v5_trades/{id}`, takže opožděný open může přepsat close. Opakované `set()` navíc spotřebuje kvótu.
- **`CHYBÍ`, pevný strop 300 s pro `C_WEAK_EV_TRAIN`:** broker bere min(`max_hold_s`, `timeout_s`, 1 200 s). Živé využití tohoto bucketu je `NEOVĚŘENO`.
- **Chyba v nákladech V5:** `required_move_pct=0.23` se převádí na 2 300 bps místo 23.
- **Funding:** PAPER uzávěrka funding neúčtuje a evaluátor nepředává sazbu.
- **Chybí** jednotný záznam každého kandidáta (`experiment_id`, `model_version`, všechny časy, plný rozklad nákladů, výsledek exekutoru).
- **Firestore:** strop je 10 000 zápisů/den, aktuálně ~9 000. Tři periodické zápisy V5 spouští 30s větev `bot2/main.py:199` / `:2080`. Readiness a kvóta smí podle V5 kontraktu běžet po 60 s. Kompatibilita nasazeného Android klienta je `NEOVĚŘENO`.

## Rozhodnutí (Codex + Gemini se shodli)
1. **Před dalším objemem a před P1 krokem 3:**
   - (a) ochrana pořadí open/close ve V5;
   - (b) snížit periodické zápisy (readiness/quota na 60 s) po ověření Android klienta;
   - (c) opravit jednotky `required_move_pct`.
2. **P0 → P1:**
   1. rozšířit lokální rozhodovací log;
   2. offline párování `signal_id → trade_id → close`;
   3. shadow STATIC vs DYNAMIC brána na 5/15/60/240 min (funding se znaménkem, 0 zápisů do Firestore).
3. **Gemini, směr:** baseline potvrzuje, že krátké signály nemají hranu (hrubý zisk ~+1,5 bps proti ~9 bps nákladů). P1–P4 mají smysl hlavně jako shadow/offline výzkum delších horizontů (60–240 min) a nových zdrojů (H6 order flow, H2 momentum, H7 MR 1–4 h). Stávající PAPER se neomezuje.

Nasazování na server řeší paralelní relace (dohoda 2026-12-22). Tato relace připravuje kód, testy a review.
