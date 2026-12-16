# P0.8+ candidate funnel, 2026-12-16 06:00 to 12:00 UTC

Bot PID 118735 runs with `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`. Data come from a throttled read-only syslog extract (`[P0_8_PLUS_LIVE]` decision lines).

## Decisions over 6 h

| Code | n | Share | Mean `net_edge` |
|---|---|---|---|
| `P0_ADMIT_EVIDENCE_COLLECTION` | 77 | 29.5 % | −11.6 bps |
| `P0_REJECT_PAPER_LEARNING` | 116 | 44.4 % | −11.9 bps |
| `REJECT_RISK_DENIED` | 67 | 25.7 % | −12.4 bps |
| `REJECT_NEGATIVE_NET_EDGE` | 1 | 0.4 % | −19.6 bps |
| **Total candidates** | **261** | | about 43.5 per hour |

- Only 12 of the 116 `P0_REJECT_PAPER_LEARNING` decisions carry a `[PAPER_LEARNING_BUDGET] reason=symbol_cooldown` line. The remaining ~104 come from other paper-learning reasons, still unknown.
- Mean `net_edge` is the same for admitted and rejected candidates. The rejections therefore do not select better candidates; they only cut volume.

## Strategies and markets
- Strategies seen: `trend_cost_aware` 224, `sideways_mean_reversion` 7, `volatility_breakout` 5. Nearly all are `SELL` with `regime=BEAR_TREND`.
- Symbols: BTC, ETH, BNB, XRP, SOL and ADA (6 traded). `tick complete` reports `across 7 symbol(s)` 181× and `across 1 symbol` 29×.

## Legacy path (not P0.8+)
`[PAPER_EXPLORE_SKIP] reason=no_side` appears about 53k times in 6 h, plus repeats. That is legacy exploration and is noise for P0.8+ volume.

## Context
- **Volume test:** cooldown 60 s gave +4.4 % entries per 100 ticks; the decision was `KEEP_60`.
- **User rule:** maximise PAPER volume (losses are imaginary) and never reduce it.
- **Hard limits:** no TP/SL or cost retune; REAL stays blocked.

## Extraction run under EXTRACT_FIRST (Codex), saved in `extraction.txt`

Throttled read-only run. Repeated syslog lines were expanded ("message repeated N times"), so the counts below differ slightly from the 6 h table above.

### Settings of the running process
- `PAPER_PROBE_HOURLY_ENTRIES=30`
- `PAPER_PROBE_DAILY_ENTRIES=480`
- `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`
- `PAPER_LEARNING_CONTROL_FRACTION=1.0`
- `PAPER_MAX_POSITIONS=50`

### Decision codes over the 6 h window

| Code | Count |
|---|---|
| `P0_REJECT_PAPER_LEARNING` | 131 |
| `P0_ADMIT_EVIDENCE_COLLECTION` | 86 |
| `REJECT_RISK_DENIED` | 75 |
| `REJECT_NEGATIVE_NET_EDGE` | 1 |

### Budget-limit rejections
`[PAPER_LEARNING_BUDGET]` lines total 15, all with `reason=symbol_cooldown`. The rolling day limit and rolling hour limit were never hit, so raising `HOURLY` to 60 would gain nothing.

### Overlap with open P0.8+ positions on the same symbol
Positions come from `closed_trades` (`entry_ts`/`exit_ts`) plus `paper_open_positions.json`.

| Decision | Same side open | Opposite side open | No position open |
|---|---|---|---|
| `REJECT_RISK_DENIED` | 72 | 3 | 0 |
| `P0_REJECT_PAPER_LEARNING` | 90 | 1 | 40 |
| `P0_ADMIT_EVIDENCE_COLLECTION` | 0 | 0 | 86 |

All 75 `REJECT_RISK_DENIED` decisions coincide with an open position on the same symbol, which matches the conflict check in `p0_risk_guard_v1.py:115`.

Of the 131 learning rejections, 91 coincide with an open position on the same symbol. The remaining 40 have no open position; at most 15 of those are explained by cooldown, which leaves about 25 unexplained.

### Conclusion: one position per symbol limits P0.8+ volume
- 6 symbols and a hold time of up to 900 s cap the number of entries.
- About 166 of 207 rejections (80 %) occur because the symbol already has an open position.

## DOTUSDT: ceny ano, kandidáti P0.8+ ne
- **Seznamy symbolů:** DOT je v `_DEFAULT_SYMBOLS` evaluátoru (`p0_8_plus_shadow_evaluator.py:189`) i v `portfolio_discovery.get_active_symbols()`.
- **Blacklist:** efektivní `PAPER_SYMBOL_BLACKLIST` je prázdný (poslední drop-in `zzzzzzzzzz-probe-volume.conf` i `.env`). Dva starší drop-iny měly DOT na blacklistu, ale tyto hodnoty se přepisují.
- **Logy za posledních ~80 MB syslogu** (PID 118735): DOT má 304× `[BULL_EDGE_DIAG]`, 130× `[PAPER_EXPLORE_SKIP] reason=no_side` a 70× `[FORCED_EXPLORE]`. Dostává tedy ceny a legacy cesta ho zpracovává.
- **P0.8+:** za 6 h ani 24 h nemá DOT **žádný** řádek `[P0_8_PLUS_LIVE] ... code=`. V okně 60 s je 0 vstupů na DOT a obchodovaných symbolů je 6.

## DOT: ověření podle VERIFY_DOT_FIRST
- **Efektivní sada P0.8+ (PID 118735):** startovní řádek obsahuje `pipeline thread started (interval=60s, symbols=['BTCUSDT','ETHUSDT','ADAUSDT','BNBUSDT','DOTUSDT','SOLUSDT','XRPUSDT'])`. `PAPER_P0_8_PLUS_SYMBOLS` není nastaveno v environ, drop-inech ani `.env`.
- **Svíčky na serveru:** read-only test ve venv bota (`binance_client.fetch_candles` + `CandleCache(completed_only=True)`) vrátil pro DOTUSDT 260 staženo / 259 dokončených. ETHUSDT dopadl stejně, chyba žádná.
- **Strategie offline** (`dot_replay.py`): spot 1m klines (1000), 740 klouzavých oken po 260 svíčkách, syntetický bid/ask, stejné `_STRATEGY_MODULES` a `classify_regime`.

  | Symbol | trend + cost_rejected | breakout | mean_reversion + cost_rejected |
  |---|---|---|---|
  | DOT | 173 | 3 | 6 |
  | ETH | 191 | 4 | 4 |
  | ADA | 173 | 3 | 7 |

  DOT tedy kandidáty generuje stejně jako ostatní.
- **Živě:** za 24 h žádný DOT řádek `[P0_8_PLUS_LIVE] ... code=`. Chybí i `evaluate_symbol failed`, `generate_candidates failed` a `router evaluation failed`.
- **Historie `closed_trades` P0.8+ (od 2026-08-19): DOT má 0 obchodů za celou dobu.** Počty ostatních symbolů:

  | Symbol | Obchodů | Od |
  |---|---|---|
  | ADA | 1 987 | 08-20 |
  | ETH | 2 200 | 08-19 |
  | SOL | 1 969 | 08-19 |
  | BTC | 2 231 | 10-23 |
  | BNB | 1 682 | 11-09 |
  | XRP | 1 587 | 11-09 |

  Data od BTC/BNB/XRP sedí s historickým odstraňováním z `PAPER_SYMBOL_BLACKLIST`. Starší drop-iny `99-...managed-runtime` a `zzzzzzzz-paper-probes` mají DOT na blacklistu. Efektivní hodnota je prázdná a v environ procesu proměnná vůbec není. `.env` obsahuje `PAPER_SYMBOL_BLACKLIST=`.
- **Dílčí závěr:** jde o systematické vyřazení DOT na živé cestě, nikoli o chování strategií.

## Potvrzení: DOT vyřazuje spread daný velikostí ticku (2026-12-16 ~12:45 UTC, veřejný Binance `bookTicker`)
- **DOTUSDT:** bid 0,539 / ask 0,540, tick 0,001. Spread **18,54 bps** je nad limitem strategií **15 bps** (`strategy_trend_cost_aware_v1.py:293`, `strategy_volatility_breakout_v1.py:314`, `strategy_sideways_mean_reversion_v1.py:233`). Při ceně pod ~0,67 USD je i spread o velikosti 1 ticku vždy >15 bps, takže DOT nikdy neprojde. Odpovídá to nule obchodů od 2026-08-19.
- **Ostatní obchodované symboly:** ETH 0,07 bps, XRP 1,36 bps, ADA 8,35 bps (tick 0,0001 při ceně 0,1197).
- **Kandidáti na náhradu** (`candidate_symbols_spread.txt`):

  | Symbol | Spread |
  |---|---|
  | LINK | 1,44 bps |
  | DOGE | 2,29 bps |
  | LTC | 2,44 bps |
  | TRX | 3,55 bps |
  | AVAX | 3,58 bps |
  | BCH | 5,62 bps |
- **Přidání symbolu vyžaduje změnu kódu.** Živé kotace (`quote_source=live`, podmínka otevření) dodává `market_stream` jen pro pevnou sadu `portfolio_discovery.BASE_SYMBOLS`. Samotný env `PAPER_P0_8_PLUS_SYMBOLS` nestačí.
