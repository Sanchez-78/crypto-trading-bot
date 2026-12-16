# Re-review r2: LINK PAPER pilot (2026-12-16)

Your r1 is `_workspace/2026-12-16_link_pilot/codex_review_r1.md`, verdict `CHANGES_REQUIRED`. Review only the r1 fixes and the current artifact. That artifact is now 6 files, because `signal_generator.py` was added; see `artifact.diff` and `MANIFEST.sha256`.

## Fix 1: CoinGecko quote
- `market_stream._dispatch()` gained `executable_quote: bool = True`. When it is False, `price_tick` and `push_tick` are sent without `bid`/`ask`, so `live_quote_cache_v1._on_price_tick` ignores the tick.
- `_coingecko_poll` passes `executable_quote=sym not in paper_link_symbols()`.
- Open positions are still priced, because `_symbol_prices` and `update_paper_positions` run before `publish`.

## Fix 2: LINK in the legacy path
- In `signal_generator.on_price()`, `if s in paper_link_symbols(): return` was added after the shadow observer block and before the blacklist.
- That guard also covers rollback: when `PAPER_P0_8_PLUS_SYMBOLS` is set back to the 7 symbols, the feed stays on.

## Tests
`tests/test_paper_link_feed.py` now has 10 tests.
- **CoinGecko test:** a LINK tick from CoinGecko carries no bid/ask and `get_last_quote(LINK)` is None, while BTC keeps its quote.
- **Legacy-path test (parametrised, including rollback):** checks that `on_price` adds no LINK history.
- **Negative check:** the same call without the guard adds history, so the test does catch a missing guard.

The targeted run and the full suite are being re-run.

Verdict: `APPROVE_TO_DEPLOY` or `CHANGES_REQUIRED`. End with `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 2 lines).
