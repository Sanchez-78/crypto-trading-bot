"""
market_stream.py — Real-time price feed via Binance WebSocket with REST fallback.

Primary:  wss://stream.binance.com:9443  (bookTicker + depth20)
Fallback: REST polling — Binance /api/v3/ticker/bookTicker (1 s interval)
          If Binance REST also returns 451 → CoinGecko /simple/price (2 s interval,
          no OBI — prices only; OBI set to 0.0)

451 geo-restriction detection: if WebSocket handshake returns HTTP 451,
_geo_blocked flag is set and start() immediately switches to _rest_poll_loop()
instead of retrying the WebSocket endlessly.

Reconnect: exponential back-off (1 s → 2 s → 4 s … capped at 30 s).
Back-off resets to 1 s after a healthy session (> 60 s uptime).
"""

import json
import logging
import os
import time
import urllib.request
import urllib.error

try:
    import websocket
except ImportError:
    websocket = None

from src.core.event_bus import publish
from src.services.learning_event import track_price
from src.services.portfolio_discovery import get_active_symbols

# V10.13u: Safe logging for exception messages (prevent secret leakage)
try:
    from src.services.safe_logging import sanitize, safe_log_exception
except ImportError:
    def sanitize(text):
        return str(text)
    def safe_log_exception(e):
        return f"{type(e).__name__}: {str(e)}"

log = logging.getLogger(__name__)

# ── Geo-block flag — set on HTTP 451; survives reconnect attempts ─────────────
_geo_blocked: bool = False

# ── Price cache for paper position evaluation ──────────────────────────────────
_symbol_prices: dict[str, float] = {}

# ── Decision journal (PAPER research, design rev. 16 §A0) — bound at activation; None = disabled ──────────
_J = None          # pre-bound paper_decision_journal_v1 ingest
_J_FAULT = None    # pre-bound paper_decision_journal_v1.hook_fault

# ── Per-tick debug (OFF by default) ───────────────────────────────────────────
# A raw per-tick log fires once per symbol per tick (~75+ lines/s) and floods
# the journal — the same slow-consumer hazard that gated the signal traces.
# Default is silent. When explicitly enabled it is BOTH sampled (1 in N ticks)
# and throttled (at most one line per interval), and prints only bounded numeric
# fields — never a raw payload or secret.
_TICK_DEBUG = os.getenv("MARKET_TICK_DEBUG", "0") == "1"
_TICK_DEBUG_SAMPLE_EVERY = max(1, int(os.getenv("MARKET_TICK_DEBUG_SAMPLE_EVERY", "1000")))
_TICK_DEBUG_MIN_INTERVAL_S = float(os.getenv("MARKET_TICK_DEBUG_MIN_INTERVAL_S", "30"))
_tick_debug_count = 0
_tick_debug_last_emit = 0.0


def _maybe_tick_debug(sym: str, bid: float, ask: float, p: float, obi: float) -> None:
    """Emit a sampled + throttled per-tick debug line. No-op unless MARKET_TICK_DEBUG=1."""
    if not _TICK_DEBUG:
        return
    global _tick_debug_count, _tick_debug_last_emit
    _tick_debug_count += 1
    if _tick_debug_count % _TICK_DEBUG_SAMPLE_EVERY != 0:
        return
    now = time.time()
    if now - _tick_debug_last_emit < _TICK_DEBUG_MIN_INTERVAL_S:
        return
    _tick_debug_last_emit = now
    log.debug("tick %s bid=%.4f ask=%.4f mid=%.4f obi=%.3f", sym, bid, ask, p, obi)


# ── Shared tick dispatcher ────────────────────────────────────────────────────

def _dispatch(sym: str, bid: float, ask: float, bid_qty: float = 0.0, ask_qty: float = 0.0,
              src: str = "unknown", qty_present=None) -> None:
    """Compute OBI, publish price_tick, push into SignalEngine."""
    if not sym or bid <= 0 or ask <= 0:
        return
    _jr = _J
    if _jr is not None:
        try:
            _jr(sym, bid, ask, bid_qty, ask_qty, qty_present, src)
        except Exception:
            try:
                _J_FAULT()
            except Exception:
                pass
    p     = (bid + ask) / 2.0
    vol_b = bid * bid_qty
    vol_a = ask * ask_qty
    total = vol_b + vol_a
    obi   = (vol_b - vol_a) / total if total > 0 else 0.0

    _maybe_tick_debug(sym, bid, ask, p, obi)

    _symbol_prices[sym] = p
    from src.services.paper_trade_executor import update_paper_positions
    # P1.1AR FIX (2026-08-18, forensic pass): this call's return value was
    # discarded, exactly like the analogous bot2/main.py main-loop call site
    # (see that fix's comment for the full root-cause writeup). This one is
    # the more important of the two: it fires on EVERY WS tick (this is the
    # `_dispatch()` tick handler) and runs BEFORE `publish("price_tick", ...)`
    # below -- which is what trade_executor.on_price() is subscribed to. So
    # THIS call almost always wins the race to observe a TP/SL price crossing
    # first (it pops the closed position from the shared _POSITIONS state
    # before on_price's own call even runs), and its return value -- the only
    # place that closed trade's data still existed -- was thrown away. This is
    # very likely the PRIMARY sink of the "0 TP/SL exits in cache.sqlite since
    # 2026-08-05" data loss, more so than the bot2/main.py site. Fixed the
    # same way: persist via _save_paper_trade_closed(), the same function
    # on_price() already uses.
    #
    # Why this specific pair (this call vs. on_price()'s own call, reached
    # via publish("price_tick", ...) below) cannot double-persist the same
    # trade: event_bus.publish() is fully SYNCHRONOUS (src/core/event_bus.py,
    # calls each handler inline on the caller's thread), and _dispatch() has
    # no threads/async of its own -- so within one tick, this call always
    # completes BEFORE on_price()'s call even begins, on the SAME thread. A
    # position closed here is already gone from _POSITIONS by the time
    # on_price() looks. This is NOT guaranteed by close_paper_position()'s
    # own _CLOSED_TRADES_THIS_SESSION dedup set in general (that set's
    # membership-check and mark happen in two separate lock acquisitions --
    # a real TOCTOU gap between genuinely concurrent callers, e.g. this
    # thread vs. the separate bot2/main.py main-loop thread); it is the
    # same-thread sequential ordering that makes THIS pair safe. Local
    # cache's INSERT OR REPLACE is additionally idempotent regardless.
    #
    # The evaluation call itself stays here (unchanged timing/order -- it's
    # what actually pops a closed position out of shared state); the
    # persistence write is deferred to AFTER publish() below so a slow/
    # blocking Firebase call cannot delay tick fan-out to downstream
    # consumers -- ordering the write after publish is safe precisely
    # because of the same-thread sequencing above, not because ordering is
    # irrelevant in general. Wrapped in try/except (this call site
    # previously had none -- see paper_trade_executor.py's CYCLE#11 comment
    # for a documented precedent of an unguarded exception here silently
    # killing price tracking/price_tick fanout/signal generation on every
    # tick) so an evaluation error cannot interrupt the WS tick dispatcher.
    _closed_papers = []
    try:
        _closed_papers = update_paper_positions(_symbol_prices, time.time())
    except Exception as e:
        log.warning(f"[PAPER_UPDATE_ERROR] {e}")

    track_price(sym, p)
    publish("price_tick", {"symbol": sym, "price": p, "obi": obi,
                           "bid": bid, "ask": ask})  # M1.2: executable quote for shadow recorder

    try:
        from src.services.signal_engine import SIGNAL_ENGINE_ENABLED, push_tick
        if SIGNAL_ENGINE_ENABLED:
            push_tick({"symbol": sym, "price": p, "obi": obi,
                       "bid": bid, "ask": ask,
                       "bid_qty": bid_qty, "ask_qty": ask_qty})
    except Exception as e:
        log.warning(f"signal_engine push failed: {e}")

    # Deferred to the very end of _dispatch() (past BOTH publish() and
    # push_tick()) so the blocking Firebase write fully realizes its intent
    # of not delaying any downstream tick consumer -- not just price_tick
    # subscribers, but the signal engine too. Safe regardless of position
    # in this function: close_paper_position() (called inside
    # update_paper_positions() above) has already popped the closed
    # position from _POSITIONS and marked it in _CLOSED_TRADES_THIS_SESSION
    # before returning -- nothing downstream in this tick can re-observe or
    # re-return it, so deferring the write changes only latency, not
    # correctness.
    if _closed_papers:
        try:
            from src.services.trade_executor import _save_paper_trade_closed
            for _closed_trade in _closed_papers:
                _save_paper_trade_closed(_closed_trade)
        except Exception as e:
            log.warning(f"[PAPER_SAVE_ERROR] {e}")


# ── WebSocket helpers ─────────────────────────────────────────────────────────

def _stream_url(symbols: list[str]) -> str:
    # M1.3b: subscribe to @aggTrade (aggressor trades) ONLY when observation-only
    # data-collection mode is on — it is high-frequency, so we don't add that feed
    # load in normal operation. (Env flag is read at startup; a mode change needs a
    # restart, which also re-reads it.)
    try:
        from src.services.shadow_excursion_recorder import enabled as _obs_enabled
        want_agg = _obs_enabled()
    except Exception:
        want_agg = False
    parts = []
    for s in symbols:
        sl = s.lower()
        parts.append(f"{sl}@bookTicker")
        parts.append(f"{sl}@depth20@100ms")
        if want_agg:
            parts.append(f"{sl}@aggTrade")
    return f"wss://stream.binance.com:9443/stream?streams={'/'.join(parts)}"


def _on_open(ws):
    short = "/".join(s.replace("USDT", "") for s in get_active_symbols())
    print(f"📡 MARKET LIVE (WebSocket bookTicker) — {short}")


def _on_message(ws, raw):
    try:
        msg    = json.loads(raw)
        stream = msg.get("stream", "")
        data   = msg.get("data", {})

        if "@depth20" in stream:
            sym  = stream.split("@")[0].upper()
            bids = data.get("bids", [])
            asks = data.get("asks", [])
            if sym and (bids or asks):
                try:
                    from src.services.order_book_depth import update_depth
                    update_depth(sym, bids, asks)
                except Exception:
                    pass
            return

        if "@aggTrade" in stream:
            # M1.3b: feed aggressor trades to the shadow recorder (observation-only,
            # default-off, wrapped — can never disrupt the price feed).
            try:
                from src.services import shadow_excursion_recorder as _sh
                if _sh.enabled():
                    _sh.record_aggtrade(
                        symbol=data.get("s", "").upper(),
                        price=float(data.get("p", 0) or 0),
                        qty=float(data.get("q", 0) or 0),
                        is_buyer_maker=bool(data.get("m", False)),
                        ts_ms=int(data.get("T", 0) or 0))
            except Exception:
                pass
            return

        _dispatch(
            sym     = data.get("s", "").upper(),
            bid     = float(data.get("b", 0)),
            ask     = float(data.get("a", 0)),
            bid_qty = float(data.get("B", 0)),
            ask_qty = float(data.get("A", 0)),
            src     = "binance_ws",
            qty_present = ("B" in data and "A" in data),
        )
    except Exception:
        pass


def _on_error(ws, error):
    global _geo_blocked
    err_str = str(error)
    import logging
    if "451" in err_str:
        _geo_blocked = True
        logging.warning("⚠️  WebSocket geo-blocked (HTTP 451) — switching to REST polling fallback")
    else:
        logging.error(f"⚠️  WebSocket error: {safe_log_exception(error)}")
        publish("market_error", {"type": "websocket_error", "error": sanitize(str(error))})


def _on_close(ws, code, msg):
    import logging
    logging.warning(f"📡 WebSocket closed (code={code})")
    publish("market_disconnected", {"code": code, "msg": msg})


# ── REST polling fallback — Binance ───────────────────────────────────────────

def _binance_rest_poll(symbols: list[str]) -> bool:
    """
    Poll Binance /api/v3/ticker/bookTicker for all symbols.
    Returns True on success, False on 451 / connection error.
    """
    import sys
    sym_json = json.dumps(symbols).replace(" ", "")
    url = f"https://api.binance.com/api/v3/ticker/bookTicker?symbols={urllib.request.quote(sym_json)}"
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            if resp.status == 451:
                print(f"⚠️  Binance returned 451 Geo-blocked", file=sys.stderr, flush=True)
                return False
            tickers = json.loads(resp.read())
            dispatched = 0
            for t in tickers:
                sym = t.get("symbol", "").upper()
                bid = float(t.get("bidPrice", 0))
                ask = float(t.get("askPrice", 0))
                if sym and bid > 0 and ask > 0:
                    _dispatch(
                        sym     = sym,
                        bid     = bid,
                        ask     = ask,
                        bid_qty = float(t.get("bidQty", 0)),
                        ask_qty = float(t.get("askQty", 0)),
                        src     = "binance_rest",
                        qty_present = ("bidQty" in t and "askQty" in t),
                    )
                    dispatched += 1
            if dispatched == 0:
                print(f"⚠️  Binance poll: {len(tickers)} tickers received but 0 valid _dispatch() calls", file=sys.stderr, flush=True)
            return True
    except urllib.error.HTTPError as e:
        if e.code == 451:
            print(f"⚠️  Binance HTTP 451 Geo-blocked", file=sys.stderr, flush=True)
            return False
        print(f"⚠️  Binance HTTP {e.code}: {e.reason}", file=sys.stderr, flush=True)
        return False
    except Exception as e:
        print(f"⚠️  Binance REST poll failed: {safe_log_exception(e)}", file=sys.stderr, flush=True)
        return False


# ── REST polling fallback — CoinGecko (prices only, no OBI) ──────────────────

# CryptoMaster symbol → CoinGecko id
_CG_IDS: dict[str, str] = {
    "BTCUSDT": "bitcoin",
    "ETHUSDT": "ethereum",
    "ADAUSDT": "cardano",
    "BNBUSDT": "binancecoin",
    "DOTUSDT": "polkadot",
    "SOLUSDT": "solana",
    "XRPUSDT": "ripple",
    "LTCUSDT": "litecoin",
    "AVAXUSDT": "avalanche-2",
    "MATICUSDT": "matic-network",
    "LINKUSDT": "chainlink",
    "DOGEUSDT": "dogecoin",
}


def _coingecko_poll(symbols: list[str]) -> bool:
    """Poll CoinGecko /simple/price — price only, OBI=0. Returns True on success."""
    import sys
    ids = [_CG_IDS[s] for s in symbols if s in _CG_IDS]
    if not ids:
        print(f"⚠️  CoinGecko: no mapped symbols (have {len(symbols)}, mapped {len(ids)})", file=sys.stderr, flush=True)
        return False
    ids_str = ",".join(ids)
    url = f"https://api.coingecko.com/api/v3/simple/price?ids={ids_str}&vs_currencies=usd"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CryptoMaster/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status == 451:
                print(f"⚠️  CoinGecko HTTP 451 Geo-blocked", file=sys.stderr, flush=True)
                return False
            data = json.loads(resp.read())
            if not data:
                print(f"⚠️  CoinGecko: empty response", file=sys.stderr, flush=True)
                return False
            id_to_sym = {v: k for k, v in _CG_IDS.items()}
            dispatched = 0
            for cg_id, vals in data.items():
                sym = id_to_sym.get(cg_id)
                if sym and sym in symbols:
                    p = float(vals.get("usd", 0))
                    if p > 0:
                        # No bid/ask from CoinGecko — use midprice with zero spread proxy
                        _dispatch(sym=sym, bid=p * 0.9999, ask=p * 1.0001, src="coingecko", qty_present=False)
                        dispatched += 1
            if dispatched == 0:
                print(f"⚠️  CoinGecko: {len(data)} prices received but 0 dispatched", file=sys.stderr, flush=True)
                return False
            return True
    except urllib.error.HTTPError as e:
        print(f"⚠️  CoinGecko HTTP {e.code}: {e.reason}", file=sys.stderr, flush=True)
        return False
    except Exception as e:
        print(f"⚠️  CoinGecko poll failed: {safe_log_exception(e)}", file=sys.stderr, flush=True)
        return False


def _rest_poll_loop() -> None:
    """
    Main loop when WebSocket is geo-blocked.
    Priority: Binance REST (1 s) → CoinGecko (2 s)
    Prints source on first successful poll; retries silently on error.
    """
    import sys
    symbols = get_active_symbols()
    short   = "/".join(s.replace("USDT", "") for s in symbols)

    print(f"📡 Testing Binance REST polling... (symbols={len(symbols)})", file=sys.stderr, flush=True)
    # Test Binance REST first
    if _binance_rest_poll(symbols):
        print(f"📡 MARKET LIVE (REST polling — Binance) — {short}")
        print(f"📡 Binance REST working, poll_interval=1.0s", file=sys.stderr, flush=True)
        poll_interval = 1.0
        use_cg        = False
    else:
        print(f"📡 Binance REST failed — testing CoinGecko...", file=sys.stderr, flush=True)
        if _coingecko_poll(symbols):
            print(f"📡 MARKET LIVE (REST polling — CoinGecko fallback) — {short}")
            # V10.13e: CoinGecko has strict free tier rate limits (~10-15 req/min)
            # 7 symbols × 2.0s = 3.5 req/s = 210 req/min → 429 Too Many Requests
            # Increase to 30s = 14 req/min per symbol (safe margin)
            print(f"📡 CoinGecko working, poll_interval=30.0s (rate limit: ~2 req/min per symbol)", file=sys.stderr, flush=True)
            poll_interval = 30.0  # Was 2.0s → causing rate limiting
            use_cg        = True
        else:
            print(f"❌ Both Binance REST and CoinGecko failed!", file=sys.stderr, flush=True)
            poll_interval = 30.0  # Conservative interval even if both fail
            use_cg        = True

    consecutive_errors = 0
    poll_count = 0
    while True:
        t0 = time.time()
        try:
            poll_count += 1
            ok = _coingecko_poll(symbols) if use_cg else _binance_rest_poll(symbols)
            if ok:
                consecutive_errors = 0
                if poll_count % 20 == 0:  # Log every 20 successful polls
                    source_str = "CoinGecko" if use_cg else "Binance"
                    print(f"📡 {source_str} poll #{poll_count} OK", file=sys.stderr, flush=True)
            else:
                consecutive_errors += 1
                print(f"⚠️  REST poll failed (errors={consecutive_errors})", file=sys.stderr, flush=True)
                if consecutive_errors >= 5 and not use_cg:
                    print("📡 Binance REST failed 5× — switching to CoinGecko (30s rate-limit interval)")
                    use_cg        = True
                    poll_interval = 30.0  # Was 2.0 → caused 429s (210 req/min vs 15 limit)
                    consecutive_errors = 0
        except Exception as e:
            consecutive_errors += 1
            print(f"⚠️  REST poll exception: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

        elapsed = time.time() - t0
        sleep_t = max(0.0, poll_interval - elapsed)
        time.sleep(sleep_t)


# ── Entry point ───────────────────────────────────────────────────────────────

def start():
    """
    Open a persistent combined bookTicker stream.
    On HTTP 451 geo-block, switch to REST polling fallback automatically.
    """
    global _geo_blocked
    import sys

    print(f"📡 market_stream.start() — WebSocket available: {websocket is not None}", file=sys.stderr, flush=True)

    if websocket is None:
        print("⚠️  websocket-client not installed — using REST polling fallback")
        _geo_blocked = True

    if _geo_blocked:
        print("📡 Starting REST polling fallback...", file=sys.stderr, flush=True)
        _rest_poll_loop()
        return

    print(f"📡 Attempting WebSocket connection to Binance bookTicker...", file=sys.stderr, flush=True)
    backoff = 1
    connection_attempts = 0
    while True:
        connection_attempts += 1
        t_start = time.time()
        try:
            print(f"📡 WebSocket attempt #{connection_attempts}...", file=sys.stderr, flush=True)
            ws = websocket.WebSocketApp(
                _stream_url(get_active_symbols()),
                on_open    = _on_open,
                on_message = _on_message,
                on_error   = _on_error,
                on_close   = _on_close,
            )
            # ping_interval=0: disable client-side pings — let Binance drive
            # the heartbeat (they send a ping every ~3 min; websocket-client
            # auto-responds). Client-side pings with a 10s timeout triggered
            # false disconnects whenever Hetzner→Binance RTT spiked briefly.
            # 2026-07-09: ping_interval=0 (no client keepalive) left stalled/half-open
            # sockets undetected. Tolerant keepalive (180s/60s) recovers true stalls
            # while surviving Hetzner↔Binance RTT spikes that a short ping would false-trip.
            print(f"📡 Calling ws.run_forever() (ping_interval=180, ping_timeout=60)...", file=sys.stderr, flush=True)
            ws.run_forever(ping_interval=180, ping_timeout=60)
            print(f"📡 ws.run_forever() returned (closed)", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"⚠️  WebSocket exception (attempt #{connection_attempts}): {type(e).__name__}: {e}", file=sys.stderr, flush=True)

        if _geo_blocked:
            print(f"📡 Geo-blocked detected — switching to REST polling fallback...", file=sys.stderr, flush=True)
            _rest_poll_loop()
            return

        uptime = time.time() - t_start
        if uptime > 60:
            backoff = 1
            print(f"📡 WebSocket was healthy for {uptime:.1f}s — resetting backoff", file=sys.stderr, flush=True)

        print(f"🔄 WebSocket reconnecting in {backoff} s (uptime={uptime:.1f}s, attempt #{connection_attempts})...", file=sys.stderr, flush=True)
        time.sleep(backoff)
        backoff = min(backoff * 2, 30)
