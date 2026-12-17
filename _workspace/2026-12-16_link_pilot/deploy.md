# Deploy: PAPER LINK pilot + diagnostic decision logging (2026-12-16 13:46:54 UTC)

**Approvals:**
- Codex `PAPER_LINK_24H` (`_workspace/2026-12-16_candidate_funnel/codex_decision_symbol.md`); Gemini agrees (`gemini_opinion_symbol.md`).
- Review r1 `CHANGES_REQUIRED`, then r2 `APPROVE_TO_DEPLOY` (`codex_review_r1.md`, `codex_review_r2.md`).
- Full test suite: 4726 passed, 0 failed (`full_suite_r2.txt`).

**Why:** DOTUSDT has never had a P0.8+ trade (since 2026-08-19). Its 1-tick spread (18.5 bps) is above the strategies' 15 bps cap. P0.8+ volume is limited by one position per symbol across 6 traded symbols. LINK has a spread of about 1.4 bps.

## Change (6 files, server bytes + diff, mixed EOL preserved; `artifact.diff`, `MANIFEST.sha256`)

| File | Change |
|---|---|
| `portfolio_discovery.py` | `paper_link_symbols()` returns LINK only when `PAPER_LINK_FEED_ENABLED=1` and `TRADING_MODE` is `paper_train`/`paper_live`. New `get_market_symbols()`. |
| `market_stream.py` | Feed (WS + REST) uses `get_market_symbols()`. CoinGecko ticks for LINK are sent without bid/ask, so they never act as a live quote. |
| `p0_8_plus_shadow_evaluator.py` | Default set = 7 + LINK. An explicit `PAPER_P0_8_PLUS_SYMBOLS` still takes precedence. |
| `signal_generator.py` | LINK never enters the legacy signal path, including during rollback. |
| `signal_router.py` | The learning-exception reason gets `site=module.func:line`. |
| `p0_8_plus_live_pipeline.py` | Decision line gets `signal_id=` and `reason=`. |

**Drop-in:** `/etc/systemd/system/cryptomaster.service.d/zzzzzzzzzzzzzzzzzz-paper-link-pilot.conf` (18 z) containing `Environment="PAPER_LINK_FEED_ENABLED=1"`.

**Backup:** `/root/backup_link_pilot_20261216/` (6 files).
- All 6 backup files equal the pre-hashes.
- All 6 live files equal the post-hashes, checked with Python against `deployed/`.

## Restart
- Waited 30 min; zero open positions never came up.
- Restarted at 13:46:54 UTC with 3 open positions, which are restored.
- New PID 783922, active since 13:46:58.

## Verification (+11 min)
- Environment: `TRADING_MODE=paper_train`, `PAPER_LINK_FEED_ENABLED=1`, `PAPER_PROBE_SYMBOL_COOLDOWN_S=60`.
- Startup line: `symbols=[...,'XRPUSDT','LINKUSDT']`, 8 symbols.
- Market feed: `MARKET LIVE (WebSocket bookTicker) — BTC/ETH/ADA/BNB/DOT/SOL/XRP/LINK`.
- Log counts:

| Signal | Count |
|---|---|
| Traceback | 0 |
| interrupted | 0 |
| tick complete | 12 |
| `[PAPER_ENTRY]` | 3 |
| STONKFLY_INIT | 1 |
| STONKFLY_SIGNAL | 4 |
| STONKFLY_DISABLED | 0 |
| TRADES_PAPER_WRITE_FAILED | 0 |
| `real_orders=True` | 0 |

- The new fields work, e.g. `signal_id=p0_8_plus:paper_probe_v2:trend_cost_aware:ETHUSDT:SELL:BEAR_TREND:… reason='paper_learning action=CONTROL n=499 p=1.0000'`.
- **Still open: LINK has no decision yet (0 after 11 min).** A short check follows within an hour.

## Rollback
- **Stop new LINK entries:** add `PAPER_P0_8_PLUS_SYMBOLS=BTCUSDT,ETHUSDT,ADAUSDT,BNBUSDT,DOTUSDT,SOLUSDT,XRPUSDT` as a drop-in, then `daemon-reload` and restart. Keep the LINK feed running until any open LINK position closes.
- **Then remove the pilot:** delete `zzzzzzzzzzzzzzzzzz-paper-link-pilot.conf`.
- **Code rollback, if needed:** restore from the backup.

## 24 h evaluation (Codex rule)
- **Windows:** 2026-12-16 13:47 → 2026-12-17 13:47 (PID 783922), against 2026-12-15 13:47 → 2026-12-16 13:47 (PID 118735, cooldown 60 s, 7 symbols).
- **KEEP requires all of:**
  - at least 1 LINK entry;
  - unique P0.8+ entries, both in total and per 100 completed ticks, at least equal to the baseline;
  - tick p99 ≤ 110 % of baseline (≤ 69.3 s);
  - outbox not growing;
  - Firestore under 20k writes per day, including direct `.add()`;
  - 0 new write errors, `interrupted`, new tracebacks, unexpected restarts and Stonkfly outages.
- **Otherwise:** roll back as above.

## Kontrola po spuštění (cron se zpozdil, měřeno 2026-12-17 07:04 UTC, tedy +17 h)

PID 783922 běží bez restartu (`NRestarts` 0). Všechny kontroly proběhly read-only v omezeném scope.

**Za celé okno 2026-12-16 13:47 → 2026-12-17 07:00** (`window_17h.txt`):

| Ukazatel | Hodnota |
|---|---|
| Ticky | 1 199 |
| Vstupy P0.8+ | **276** |
| Vstupy na 100 ticků | **23,02** (u 7 symbolů při 60 s bylo 20,20) |
| Rozestup ticků | p99 64 s, max 71 s |
| Traceback / `interrupted` / `TRADES_PAPER_WRITE_FAILED` / `STONKFLY_DISABLED` | 0 / 0 / 0 / 0 |
| `PAPER_TRADE_SAVED` | 276 |

- **Vstupy podle symbolu:** ETH 54, BTC 43, SOL 42, BNB 39, **LINK 39 (14,1 %)**. Obchoduje se na 7 symbolech, DOT dál 0.
- Uzavřené obchody podle času vstupu: n 276, průměr −4,72 bps, WR 43,5 %. Trh je jiný než v základním okně, nejde tedy o kauzální srovnání.

**Posledních ~40 min (60 MB syslogu):**
- LINK měl 13 rozhodnutí: 9 `CONTROL`, 4 `invalid_history_or_config`. Zahrnují `admitted=True` i `quote=live`.
- Několik přijatých LINK BUY zablokoval exekutor: `[P0_8_PLUS_LIVE_OPEN] ... status=blocked reason=buy_enforcement` (`paper_trade_executor.py:1802`, poměr BUY).

**Nové pole `site=` odhalilo hlavní zdroj nevysvětlených odmítnutí učení:**
- Rozpad: 42× `site=src.services.paper_source_learning.read_outcomes:389` (`OperationalError`), 1× `:393` a 5× `action=HOLD`.
- Řádek 389 je `connection.execute(SELECT … FROM closed_trades …)`. Má `timeout=0.2` a 0,5 s deadline v progress handleru.
- `cache.sqlite` (28 MB, 40 595 řádků) nemá žádný index pro tento dotaz: plán je `SCAN closed_trades` a `USE TEMP B-TREE FOR ORDER BY`.
- Samostatný read-only běh dotazu trvá 22–35 ms. Selhání tedy působí zámek, tj. zápis bez WAL, nebo soupeření o GIL/CPU v procesu bota. Text výjimky se neloguje.
- **V tomto okně tato chyba odmítla ~3× víc kandidátů, než kolik bylo vstupů.**

**Závěr:**
- LINK funguje a přidává vstupy.
- Další velká páka objemu je spolehlivé čtení historie učení v `read_outcomes`. O ní rozhodne Codex.
