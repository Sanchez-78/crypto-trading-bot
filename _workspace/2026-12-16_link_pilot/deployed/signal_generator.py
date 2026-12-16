"""
Multi-indicator signal generator.

Regime-aware direction logic:
  BULL_TREND / BEAR_TREND  → trend-following (EMA × ADX × MACD)
  RANGING                  → mean-reversion  (RSI extremes + BB)
  QUIET_RANGE              → mean-reversion
  HIGH_VOL                 → confidence × 0.5 penalty (EV gate decides)

Confidence penalties (soft — EV gate is the sole filter):
  counter-trend            × 0.6
  weak EMA spread          × 0.7
  high volatility          × 0.5

Side balance:  if >60% one side in last 10 signals → penalise score −1
Time debounce: 30 s per symbol (dedup only)

Session gate (research-backed):
  08:00–21:00 UTC: active — London/NY session, peak liquidity, tightest spreads
  21:00–08:00 UTC: suppressed — Asia session, wider spreads, fake breakouts
  Bypassed during bootstrap (<150 trades) to preserve learning data flow.

OBI normalization:
  Raw OBI = (vol_bid - vol_ask) / total_vol is magnitude-dependent.
  Normalized OBI z-score = (obi - rolling_mean) / rolling_std allows
  a consistent threshold regardless of market depth conditions.
  Research (Cont et al. 2014, arXiv:2112.02947): normalized OFI achieves
  R²=83-86% for contemporaneous price change prediction vs ~60% for raw.

Relative volatility filter:
  recent_atr (last 20 ticks) / baseline_atr (last 60 ticks) ratio.
  Ratio < 0.5: market too dead — signals are noise (dead-flat consolidation).
  Bypassed during bootstrap to allow learning data collection.
"""

from src.core.event_bus       import subscribe_once, publish
from src.services.learning_event import track_generated, track_filtered
import math, time, os

prices     = {}   # symbol -> list[float], capped at 600
_macd_vals = {}   # symbol -> list[float]
_last_ts   = {}   # symbol -> float (last signal timestamp, time-based debounce)
_last_price_ts = {}   # symbol -> float (last price update timestamp for freshness check)
_side_hist = {}   # symbol -> deque[action], last 10 actions
_adx_hist      = {}   # symbol -> float (last adx, for slope)
_rsi_hist      = {}   # symbol -> float (last rsi, for slope)
_rsi_full_hist = {}   # symbol -> list[float], rolling RSI series for divergence
_obi_hist      = {}   # symbol -> list[float], rolling OBI for z-score normalization
_price_z_hist  = {}   # symbol -> list[float], rolling 20-price window for Z-score
_first_run = True  # V10.27 CYCLE 24 FIX: Flag to clear stale history on service restart
_dev_price_hist = {}  # symbol -> list[(ts, price)] for the DEV_FADE trailing-deviation gate

# ── V10.13d: Per-cycle signal generation tracking ──────────────────────────────
_cycle_ticks          = 0          # fresh ticks received this cycle
_cycle_symbols        = set()      # symbols updated this cycle
_cycle_candidates     = 0          # candidates created before RDE
_cycle_prefilter_drops = {}        # symbol -> reason (pre-filter drop tracking)
_cycle_start_ts       = 0.0        # when current cycle started

# Flat TP/SL (must match trade_executor._TP_MULT/_SL_MULT + realtime_decision_engine)
_TP_MULT = {"BULL_TREND": 1.0, "BEAR_TREND": 1.0,
            "RANGING":    1.0, "QUIET_RANGE": 1.0}
_SL_MULT = {"BULL_TREND": 0.8, "BEAR_TREND": 0.8,
            "RANGING":    0.8, "QUIET_RANGE": 0.8}
MIN_TP_PCT = 0.0025   # must match trade_executor.MIN_TP_PCT
MIN_SL_PCT = 0.0015   # must match trade_executor.MIN_SL_PCT

MIN_TICKS    = 100  # V10.27 CYCLE 24 FIX: Increased from 50 to 100 to ensure full indicator warmup post-restart. At 2s/tick = 200s minimum before trading. Prevents trading on invalid ADX/RSI error states.
DEBOUNCE_S   = 15    # seconds between signals per symbol (was 30 — halved to
                      # double evaluation throughput; portfolio gate caps execution rate)
SIDE_WINDOW  = 10    # signals to track for side balance
SIDE_MAX_PCT = 0.60  # penalise if > 60% one side

# ── DEV_FADE: validated mean-reversion strategy (2026-07-10) ────────────────────
# Fade moves > _DEV_GATE_BPS over a _DEV_LOOKBACK_S window (mean-reversion at the
# 5-15 min horizon). Evidence: recorder replay 21.6h ETH/SOL/ADA showed short-horizon
# (<3 min) price is a random walk (DA~50%, no edge — the bot's historical failure mode),
# while >25 bps deviations revert over ~15 min. Honest maker fill sim (adverse selection
# modelled) + OOS held-out 6 h: gross +7.4/+10.5 bps (lo95 +5.0/+6.2), DA ~63%, net
# +3.4/+6.5 bps at futures-maker cost (~4 bps rt). Env-gated (default OFF); safe to ship.
_DEV_FADE       = os.getenv("PAPER_DEVIATION_FADE", "false").lower() == "true"
_DEV_GATE_BPS   = float(os.getenv("PAPER_DEV_GATE_BPS", "25"))
_DEV_LOOKBACK_S = float(os.getenv("PAPER_DEV_LOOKBACK_S", "900"))

# DEV_FADE side filter (2026-07-16, evidence: side-tracked closes showed BUY-fades
# 71.7% WR /+0.17 vs SELL-fades 54.7% WR /-0.23 — fading rallies fights the crypto
# uptrend). Values: "both" (default, no change) | "buy_only" | "sell_only".
# Reversible via env; revert to "both" if a downtrend flips the edge.
_DEV_FADE_SIDES = os.getenv("PAPER_FADE_SIDES", "both").strip().lower()

# P0.5 debug trace (P0_5E/P0_5D/BULL_EDGE lines) fires per tick per BULL_TREND
# symbol (~75+ lines/s) and floods the journal — same slow-consumer hazard the
# TP_SL_EVAL gate fixed in 0da5256. Set PAPER_DEBUG_SIGNAL_TRACE=1 to re-enable.
_DEBUG_SIGNAL_TRACE = os.getenv("PAPER_DEBUG_SIGNAL_TRACE", "") == "1"


def _trailing_dev_bps(sym, now):
    """Price change (bps) over the trailing _DEV_LOOKBACK_S window, or None if the
    per-symbol history does not yet span the window. Drives the DEV_FADE gate."""
    h = _dev_price_hist.get(sym)
    if not h or h[0][0] > now - _DEV_LOOKBACK_S:
        return None  # history does not yet span the lookback
    cutoff = now - _DEV_LOOKBACK_S
    ref = next((px for ts, px in h if ts >= cutoff), None)
    if not ref:
        return None
    return (h[-1][1] - ref) / ref * 10000.0


# ── Indicators ────────────────────────────────────────────────────────────────

def _ema(series, n):
    if not series:
        return 0.0
    n = min(n, len(series))
    k = 2.0 / (n + 1)
    val = sum(series[:n]) / n
    for v in series[n:]:
        val = v * k + val * (1 - k)
    return val


def _rsi(series, n=14):
    gains  = [max(series[i] - series[i-1], 0) for i in range(1, len(series))]
    losses = [max(series[i-1] - series[i], 0) for i in range(1, len(series))]
    ag = _ema(gains[-n*3:],  n) or 1e-9
    al = _ema(losses[-n*3:], n) or 1e-9  # CYCLE 51: removed 1% floor that forced RSI=99 on flat/monotone data
    return 100 - 100 / (1 + ag / al)


def _rsi_divergence(sym, hist, rsi_now, window=30, price_th=0.003, rsi_th=3.0):
    """Detect classic RSI divergence over the last `window` ticks.

    Bullish divergence: price makes a lower low while RSI makes a higher low.
      → selling pressure exhausted; momentum already turning — reversal up likely.

    Bearish divergence: price makes a higher high while RSI makes a lower high.
      → buying pressure exhausted; momentum fading — reversal down likely.

    Thresholds:
      price_th = 0.3%  — minimum price move to qualify (filters flat markets)
      rsi_th   = 3.0   — minimum RSI counter-move (filters noise)
      window   = 30    — lookback ticks (~60s at 2s/tick)

    Returns (bullish: bool, bearish: bool).
    Returns (False, False) when fewer than `window` samples available.
    """
    rh = _rsi_full_hist.setdefault(sym, [])
    rh.append(rsi_now)
    if len(rh) > 300:
        rh.pop(0)

    if len(rh) < window or len(hist) < window:
        return False, False

    price_chg = (hist[-1] - hist[-window]) / (hist[-window] or 1e-9)
    rsi_chg   = rsi_now - rh[-window]

    # Bullish: price lower low (+RSI held / rose)
    bull = price_chg < -price_th and rsi_chg > rsi_th

    # Bearish: price higher high + RSI fell
    bear = price_chg > price_th and rsi_chg < -rsi_th

    return bull, bear


def _kc(series, atrs, n=20):
    mid = _ema(series, n)
    atr = _atr(series, n) if atrs else 0.0
    return mid - 2 * atr, mid, mid + 2 * atr


def _atr(series, n=14):
    diffs = [abs(series[i] - series[i-1]) for i in range(1, len(series))]
    return _ema(diffs[-n*3:], n) if diffs else 1e-9


def _adx(series, n=14):
    if len(series) < n * 2:
        return 20.0, 50.0, 50.0
    ups   = [max(series[i] - series[i-1], 0) for i in range(1, len(series))]
    downs = [max(series[i-1] - series[i], 0) for i in range(1, len(series))]
    trs   = [abs(series[i] - series[i-1])    for i in range(1, len(series))]
    tr_s  = _ema(trs[-n*3:],   n) or 1e-9
    di_p  = 100 * _ema(ups[-n*3:],   n) / tr_s
    di_m  = 100 * _ema(downs[-n*3:], n) / tr_s
    min_di = min(di_p, di_m)
    # CYCLE 51: removed `min_di = max(min_di, max_di * 0.01)` — the 1% floor
    # forced ADX=98 on monotone trends, the saturation it was meant to prevent.
    di_p, di_m = (di_p, min_di) if di_p > di_m else (min_di, di_m)
    adx   = 100 * abs(di_p - di_m) / ((di_p + di_m) or 1e-9)
    return adx, di_p, di_m


# ── Regime ────────────────────────────────────────────────────────────────────

def _htf_trend(series):
    """HTF proxy: EMA(50) vs EMA(150) from tick buffer (~100s vs ~300s)."""
    if len(series) < 150:
        return None
    e50  = _ema(series, 50)
    e150 = _ema(series, 150)
    if e50 > e150 * 1.0003: return "UP"
    if e50 < e150 * 0.9997: return "DOWN"
    return "FLAT"


def _regime(series, adx, di_p, di_m, atr_val):
    curr    = series[-1]
    atr_pct = atr_val / curr if curr else 0
    bb_lo, bb_mid, bb_hi = _kc(series, atr_val)
    bb_w = (bb_hi - bb_lo) / bb_mid if bb_mid else 0

    if atr_pct > 0.012:          return "HIGH_VOL"
    if adx > 25 and di_p > di_m: return "BULL_TREND"
    if adx > 25 and di_m > di_p: return "BEAR_TREND"
    if adx < 20 and bb_w < 0.015: return "QUIET_RANGE"
    return "RANGING"


# ── Score (regime-aware) ──────────────────────────────────────────────────────

def _score(action, curr, e10, e50, e200, rsi_v, rsi_slope,
           macd_l, macd_s, bb_lo, bb_hi, adx_v, regime, obi, htf=None,
           price_z=0.0):
    sc = 0
    reasons = []

    if action == "BUY":
        if e10 > e50:                              sc += 1; reasons.append("EMA↑")
        if curr > e200:                            sc += 1; reasons.append("HTF↑")
        if 45 < rsi_v < 70:                        sc += 1; reasons.append(f"RSI{rsi_v:.0f}")
        if macd_l > macd_s and macd_l > 0:         sc += 1; reasons.append("MACD0↑")
        elif macd_l > macd_s:                      sc += 1; reasons.append("MACD↑")
        if regime == "BULL_TREND":                  sc += 1; reasons.append("ADX↑")
        if curr <= bb_lo * 1.003 and rsi_v < 35:   sc += 2; reasons.append("KC↩L")
        elif curr <= bb_lo * 1.005 and rsi_v < 40: sc += 1; reasons.append("KClo")
        # OBI boost (z-score: >1.0 = significant bid-side imbalance)
        if obi > 1.0:                              sc += 1; reasons.append("OBI↑")
        
        # Mean-reversion bonus: RSI slope confirms bounce direction
        if regime in ("RANGING", "QUIET_RANGE"):
            if rsi_v < 30:
                if rsi_slope > 0: sc += 3; reasons.append("MR↓↓✓")
                else:             sc += 2; reasons.append("MR↓↓")
            elif rsi_v < 42:      sc += 1; reasons.append("MR↓")
            # Price Z-score: large negative deviation → mean-reversion BUY
            # Avellaneda & Lee (2010): |z| > 1.5 ≈ actionable deviation
            if price_z <= -1.5:   sc += 2; reasons.append("Zlo")
            elif price_z <= -1.0: sc += 1; reasons.append("Zlo-")
    else:
        if e10 < e50:                              sc += 1; reasons.append("EMA↓")
        if curr < e200:                            sc += 1; reasons.append("HTF↓")
        if 30 < rsi_v < 55:                        sc += 1; reasons.append(f"RSI{rsi_v:.0f}")
        if macd_l < macd_s and macd_l < 0:         sc += 1; reasons.append("MACD0↓")
        elif macd_l < macd_s:                      sc += 1; reasons.append("MACD↓")
        if regime == "BEAR_TREND":                  sc += 1; reasons.append("ADX↓")
        if curr >= bb_hi * 0.997 and rsi_v > 65:   sc += 2; reasons.append("KC↩H")
        elif curr >= bb_hi * 0.995 and rsi_v > 60: sc += 1; reasons.append("KChi")
        # OBI boost (z-score: <-1.0 = significant ask-side imbalance)
        if obi < -1.0:                             sc += 1; reasons.append("OBI↓")
        # Mean-reversion bonus: RSI slope confirms reversal
        if regime in ("RANGING", "QUIET_RANGE"):
            if rsi_v > 70:
                if rsi_slope < 0: sc += 3; reasons.append("MR↑↑✓")
                else:             sc += 2; reasons.append("MR↑↑")
            elif rsi_v > 58:      sc += 1; reasons.append("MR↑")
            # Price Z-score: large positive deviation → mean-reversion SELL
            if price_z >= 1.5:    sc += 2; reasons.append("Zhi")
            elif price_z >= 1.0:  sc += 1; reasons.append("Zhi-")

    # HTF alignment bonus (+1 if 5m trend agrees, no penalty if disagrees)
    if htf == "UP"   and action == "BUY":  sc += 1; reasons.append("HTFok")
    if htf == "DOWN" and action == "SELL": sc += 1; reasons.append("HTFok")

    return sc, reasons


# ── Side balance ──────────────────────────────────────────────────────────────

def _side_penalty(s, action):
    """Return score penalty (0 or 1) if one side dominates last SIDE_WINDOW signals."""
    hist = _side_hist.setdefault(s, [])
    if len(hist) < SIDE_WINDOW:
        return 0
    dominant_cnt = max(hist.count("BUY"), hist.count("SELL"))
    if dominant_cnt / SIDE_WINDOW > SIDE_MAX_PCT:
        dominant = "BUY" if hist.count("BUY") > hist.count("SELL") else "SELL"
        return 1 if action == dominant else 0
    return 0


def _record_side(s, action):
    hist = _side_hist.setdefault(s, [])
    hist.append(action)
    if len(hist) > SIDE_WINDOW:
        hist.pop(0)


# ── Edge strategies ───────────────────────────────────────────────────────────

# ── V10.13d: Cycle management ──────────────────────────────────────────────────

def reset_cycle_stats():
    """Call at start of each live cycle to reset current-cycle counters."""
    global _cycle_ticks, _cycle_symbols, _cycle_candidates, _cycle_prefilter_drops, _cycle_start_ts
    _cycle_ticks = 0
    _cycle_symbols = set()
    _cycle_candidates = 0
    _cycle_prefilter_drops = {}
    _cycle_start_ts = time.time()


def get_cycle_stats():
    """Return dict of current-cycle signal generation stats."""
    return {
        "ticks": _cycle_ticks,
        "symbols_updated": len(_cycle_symbols),
        "candidates_generated": _cycle_candidates,
        "prefilter_drops": dict(_cycle_prefilter_drops),
    }


def _prefilter(hist, atr_v, price):
    """
    Volatility floor gate — blocks only fully dead-flat markets.
    Threshold lowered 0.60 → 0.05:

    Root cause: warmup loads 80 one-minute klines. At boot r20 and r50 are
    both computed from 1-min candle closes (same scale) → passes.
    Once real-time 2-second ticks start, r20 fills with tiny sub-second moves
    while r50 still holds the larger kline candle deltas → r20/r50 ≈ 0.15–0.25.
    The 0.60 threshold therefore blocked 100% of real-time signals after boot
    despite active markets (confirmed: 3 signals at MARKET LIVE then 0 for 37 min).
    0.05 blocks only truly dead markets (r20 < 5% of baseline range).
    """
    if len(hist) < 51:
        return False
    diffs = [abs(hist[i] - hist[i-1]) for i in range(1, len(hist))]
    r20   = sum(diffs[-20:]) / 20
    r50   = sum(diffs[-50:]) / 50
    return r20 > r50 * 0.05


def _score_direction(hist, e50, e200, breakout_up, breakout_down, mom5, action):
    """
    Score a directional setup across 7 binary features.
    All features are directionally symmetric (BUY/SELL mirrored).
    CYCLE 29 FIX: Pullback now means CONTINUATION-IN-TREND, not deep retrace.
    Prior `p <= e50` (BUY) admitted entries when price had fallen BELOW the 50-EMA
    — i.e. buying into weakness/reversal where the upward continuation move is already
    spent (forensic: 784 TIMEOUTs, median fwd move 0.099% vs 0.30% TP, MFE>=TP in 4.6%).
    A healthy continuation entry trades NEAR/ABOVE the moving average with live momentum,
    leaving the forward move available. New gate: price within a shallow band around
    e50 (not collapsed below, not over-extended above) AND short-term momentum aligned.
    Band = +-0.25% of e50; this catches the shallow-pullback continuation, shifting the
    MFE distribution right so TP (0.30%) becomes reachable.
    Returns (score, features_dict).
    """
    p      = hist[-1]
    is_buy = action == "BUY"

    # Vol expansion (proxy: 20-bar avg range vs 50-bar avg range)
    diffs = [abs(hist[i] - hist[i-1]) for i in range(1, len(hist))]
    r20   = sum(diffs[-20:]) / 20
    r50   = sum(diffs[-50:]) / 50

    # Wick: use recent 5-tick range as OHLC proxy
    hi5 = max(hist[-5:])
    lo5 = min(hist[-5:])
    rng = hi5 - lo5 or 1e-9

    # CYCLE 29 v2: REVERT to wider pullback band (±1.5%) for higher entry frequency
    # BUY  → price within 1.5% of e50 (>= e50*0.985) AND not over-extended
    #        above (<= e50*1.015) AND momentum up.
    # SELL → mirrored: price within band AND momentum down.
    # Evidence: ±1.5% achieved 54% WR in CYCLE 29 v2, vs ±0.25% plateau at 42% WR
    band_lo = e50 * 0.985
    band_hi = e50 * 1.015
    in_band = band_lo <= p <= band_hi
    pullback_cont = (in_band and mom5 > 0) if is_buy else (in_band and mom5 < 0)

    features = {
        "trend":    (e50 > e200)        if is_buy else (e50 < e200),
        "pullback": pullback_cont,
        "bounce":   (hist[-1] > hist[-2]) if is_buy else (hist[-1] < hist[-2]),
        "breakout": bool(breakout_up    if is_buy else breakout_down),
        "vol":      r20 > r50,
        "mom":      (mom5 > 0)          if is_buy else (mom5 < 0),
        "wick":     ((hi5 - p) / rng < 0.6) if is_buy else ((p - lo5) / rng < 0.6),
    }
    return sum(1 for v in features.values() if v), features


def _get_scored_edge(hist, e50, e200, breakout_up, breakout_down, mom5, reg, regime_conf=1.0, symbol=None):
    """
    Score BUY/SELL setups through sequential gates:
      regime_conf < 0.6 → skip ambiguous regimes
      base_score < SCORE_MIN → skip weak setups
      allow_combo → enforce session diversity
      rolling std < 0.07 → skip collapsed distribution
      ws < threshold → skip unless epsilon-explore (decaying 10%→2%)
    Returns (base_score, w_score, action, edge_type, features, explore).
    """
    # P0.5E: Debug entry
    if _DEBUG_SIGNAL_TRACE and reg == "BULL_TREND" and symbol:
        import sys
        print(f"[P0_5E_ENTRY] {symbol} BULL_TREND enter _get_scored_edge", file=sys.stderr, flush=True)

    if len(hist) < 51:
        # P0.5D: Log hist buffer failure (likely root cause!)
        if _DEBUG_SIGNAL_TRACE and symbol and reg == "BULL_TREND":
            try:
                logging.warning(
                    f"[P0_5D_HIST_GATE_0] symbol={symbol} regime={reg} "
                    f"hist_len={len(hist)} threshold=51 failed=True"
                )
            except Exception:
                pass
        return 0, 0.0, None, None, {}, False

    # Gate 1: regime confidence (reverted from 0.55 to 0.50)
    # CYCLE 53 REVERT: 0.55 gate created 0% WR on 13 new trades (over-filtering)
    # Entry quality gate (3.4% variance) is working at 49.12% WR
    # Revert to 0.50 and try alternative escalation: learning_blend boost
    if regime_conf < 0.5:
        # P0.5C: Log regime_conf failure
        if _DEBUG_SIGNAL_TRACE and symbol and reg == "BULL_TREND":
            try:
                logging.warning(
                    f"[BULL_EDGE_GATE_1] symbol={symbol} regime={reg} "
                    f"gate=regime_conf failed={regime_conf:.2f} threshold=0.50"
                )
            except Exception:
                pass
        return 0, 0.0, None, None, {}, False

    buy_sc,  buy_f  = _score_direction(hist, e50, e200, breakout_up, breakout_down, mom5, "BUY")
    sell_sc, sell_f = _score_direction(hist, e50, e200, breakout_up, breakout_down, mom5, "SELL")

    from src.services.realtime_decision_engine import (
        weighted_score as _ws, SCORE_MIN,
        get_ws_threshold as _thr, score_history as _sh,
        allow_combo, epsilon as _eps)

    # Gate 2: minimum base score + regime alignment
    # CYCLE 28 FIX: Enforce regime/direction alignment. Higher score alone doesn't guarantee
    # correct direction. In BULL_TREND, only allow BUY. In BEAR_TREND, only allow SELL.
    # RANGING allows both (pick higher score).
    candidate_buy  = buy_sc >= SCORE_MIN
    candidate_sell = sell_sc >= SCORE_MIN

    # Regime-aware filtering with soft preference (not hard blocking)
    # CYCLE 28B: Prefer regime-aligned direction but allow opposite if score spread < 1.0
    score_spread = abs(buy_sc - sell_sc)

    if reg == "BULL_TREND":
        if candidate_buy and (buy_sc >= sell_sc or score_spread < 1.0):
            action, base_score, features = "BUY", buy_sc, buy_f
        elif candidate_sell and score_spread < 1.0:  # Allow SELL if very close
            action, base_score, features = "SELL", sell_sc, sell_f
        else:
            action = None
    elif reg == "BEAR_TREND":
        if candidate_sell and (sell_sc >= buy_sc or score_spread < 1.0):
            action, base_score, features = "SELL", sell_sc, sell_f
        elif candidate_buy and score_spread < 1.0:  # Allow BUY if very close
            action, base_score, features = "BUY", buy_sc, buy_f
        else:
            action = None
    else:  # RANGING, QUIET_RANGE, HIGH_VOL
        if buy_sc >= sell_sc and candidate_buy:
            action, base_score, features = "BUY",  buy_sc,  buy_f
        elif sell_sc > buy_sc and candidate_sell:
            action, base_score, features = "SELL", sell_sc, sell_f
        elif candidate_buy:
            action, base_score, features = "BUY",  buy_sc,  buy_f
        elif candidate_sell:
            action, base_score, features = "SELL", sell_sc, sell_f
        else:
            action = None

    # 2026-07-08: env-gated MEAN-REVERSION test (PAPER_INVERT_SIGNAL). The bot's
    # ~27% overall WR (trend-following BUY 7% / SELL 76% in a falling window)
    # suggests lagging trend-following buys tops / sells bottoms in a mean-reverting
    # market. Fade the regime instead: flip the side, keep the conviction (base_score).
    # Pure direction test — measures whether WR flips >50%. Default off = no change.
    if action is not None and os.getenv("PAPER_INVERT_SIGNAL", "false").lower() == "true":
        action = "SELL" if action == "BUY" else "BUY"

    # Gate 2b: Reject if no action passed regime/score gates
    if action is None:
        if _DEBUG_SIGNAL_TRACE and symbol and reg == "BULL_TREND":
            try:
                logging.warning(
                    f"[P0_5D_GATE_2_REGIME_BLOCK] symbol={symbol} "
                    f"buy_sc={buy_sc:.2f} sell_sc={sell_sc:.2f} "
                    f"regime={reg} failed=True"
                )
            except Exception:
                pass
        return 0, 0.0, None, None, {}, False

    # Gate 3: combo diversity (max 3 uses per session)
    combo = tuple(sorted(k for k, v in features.items() if isinstance(v, bool) and v))
    if not allow_combo(combo):
        # P0.5D: Log Gate 3 combo failure
        if _DEBUG_SIGNAL_TRACE and symbol and reg == "BULL_TREND":
            try:
                logging.warning(
                    f"[P0_5D_GATE_3_COMBO] symbol={symbol} "
                    f"combo={combo} failed=True"
                )
            except Exception:
                pass
        return base_score, 0.0, None, None, {}, False

    # Weighted score (regime-aware)
    w_score = _ws(features, reg)
    _sh.append(w_score)

    # Gate 4: REMOVED — caused repeated deadlocks (n=50, n=200, and again when
    # market conditions produce uniform feature WR, making w_score std≈0 even
    # with 200+ trades of real data).  EV gate in realtime_decision_engine and
    # regime hard-block in trade_executor provide superior, deadlock-free filtering.

    # Gate 5: adaptive threshold with decaying epsilon-greedy exploration
    thr     = _thr()
    eps_val = _eps()
    explore = False

    if w_score < thr:
        import random
        rand_val = random.random()
        if rand_val < eps_val:
            explore = True    # below threshold but exploring
        else:
            # Below threshold and random failed
            return base_score, w_score, None, None, {}, False

    # Edge type for TP/SL selection
    if features["trend"] and features["pullback"] and features["bounce"]:
        edge = "trend_pullback"
    elif features["vol"] and features["breakout"]:
        edge = "vol_breakout"
    else:
        edge = "fake_breakout"

    return base_score, w_score, action, edge, features, explore


# ── Exploration mode ──────────────────────────────────────────────────────────

def _is_exploration():
    """True if no signal accepted in last 15 min, OR no signals ever sent (startup)."""
    if not _last_ts:
        return True   # startup: no signals yet → exploration from the start
    return all(time.time() - ts > 900 for ts in _last_ts.values())


# ── Session gate ──────────────────────────────────────────────────────────────

def _session_ok():
    """
    True during active sessions (08:00–21:00 UTC).
    Research: London/NY overlap (13:00–16:30 UTC) has tightest spreads and
    cleanest signals. Asia session (21:00–08:00 UTC) has lower volume, wider
    effective spreads, higher fake breakout rate.
    Weekend (Sat/Sun UTC): lower volume, bot-driven price action — confidence
    multiplied by 0.7 rather than fully blocked to preserve learning data.
    Returns (ok: bool, quality: float) — quality < 1.0 penalizes confidence.
    """
    import datetime
    now     = datetime.datetime.utcnow()
    hour    = now.hour
    weekday = now.weekday()  # 0=Mon, 5=Sat, 6=Sun

    # Active hours: 08:00-21:00 UTC (London open through US close)
    if 8 <= hour < 21:
        quality = 0.85 if weekday >= 5 else 1.0   # weekend: slight penalty
        return True, quality

    # Off-hours (21:00-08:00 UTC): suppressed
    # Peak of Asia session (02:00-06:00 UTC) is particularly noisy
    return False, 0.6


def _price_zscore(sym, price):
    """
    Rolling 20-price Z-score: z = (price - mean20) / std20.

    Used as a RANGING regime bonus — when price deviates significantly from
    its recent mean, mean-reversion probability increases.
    Research (Avellaneda & Lee 2010, Statistical Arbitrage): Z-score > 1.5
    or < -1.5 indicates a statistically meaningful deviation from fair value.

    Returns 0.0 if fewer than 20 samples are available (safe bootstrap).
    """
    hist = _price_z_hist.setdefault(sym, [])
    hist.append(price)
    if len(hist) > 60:        # 60-sample window for stable mean/std
        hist.pop(0)
    if len(hist) < 20:
        return 0.0
    mean = sum(hist) / len(hist)
    std  = (sum((x - mean) ** 2 for x in hist) / len(hist)) ** 0.5
    if std < 1e-9:
        return 0.0
    return (price - mean) / std


def _obi_zscore(sym, obi_raw):
    """
    Normalize raw OBI to a z-score using rolling 100-sample history.
    Research (Cont et al. 2014, arXiv:2112.02947): normalized OFI at short
    horizon achieves R²=83-86% for contemporaneous price prediction vs ~60%
    for raw magnitude-dependent OBI values.
    Returns raw OBI if insufficient history (<20 samples).
    """
    hist = _obi_hist.setdefault(sym, [])
    hist.append(obi_raw)
    if len(hist) > 200:    # 200 samples for stable z-score (was 100)
        hist.pop(0)
    if len(hist) < 20:
        return obi_raw   # not enough history — return raw
    mean = sum(hist) / len(hist)
    std  = (sum((x - mean) ** 2 for x in hist) / len(hist)) ** 0.5
    if std < 1e-6:
        return 0.0   # dead market — OBI is flat
    return (obi_raw - mean) / std


def _relative_vol_ok(hist):
    """
    Check if market has enough relative volatility to trade.
    Compares recent 20-tick ATR to 60-tick baseline.
    Ratio < 0.4: market too flat — signals are pure noise.
    Research: volatility regime filtering is the highest-confidence PF
    improvement technique (GK estimator, ScienceDirect 2018). This is a
    simplified proxy using tick-level ATR ratios since we lack OHLCV in
    real-time (REST bookTicker returns mid-price only).
    """
    if len(hist) < 61:
        return True   # insufficient history — allow through
    diffs = [abs(hist[i] - hist[i-1]) for i in range(1, len(hist))]
    recent_atr   = sum(diffs[-20:]) / 20
    baseline_atr = sum(diffs[-60:]) / 60
    if baseline_atr < 1e-12:
        return False   # dead flat
    ratio = recent_atr / baseline_atr
    return ratio >= 0.40   # at least 40% of baseline movement


# ── Main handler ──────────────────────────────────────────────────────────────

def on_price(data):
    global _cycle_ticks, _cycle_symbols, _cycle_candidates, _cycle_prefilter_drops, _first_run

    # V10.27 CYCLE 24 FIX: Clear all history on first run after service restart
    # This prevents stale indicator data (ADX=100, RSI=100) from causing forced signals
    if _first_run:
        import logging
        prices.clear()
        _macd_vals.clear()
        _adx_hist.clear()
        _rsi_hist.clear()
        _rsi_full_hist.clear()
        _obi_hist.clear()
        _price_z_hist.clear()
        logging.info("[STARTUP_INIT] Cleared stale price history to force fresh indicator warmup")
        _first_run = False

    s, p = data["symbol"], data["price"]
    # F8b observation-only (audit v5 §8): feed every tick to the shadow excursion
    # recorder so active observers capture the forward price path. No-op unless
    # PAPER_DATA_COLLECTION_ONLY is enabled. Placed BEFORE the blacklist gate so
    # observers keep getting ticks regardless of signal filtering. Never opens a
    # position or touches trading state.
    try:
        from src.services import shadow_excursion_recorder as _shadow
        if _shadow.enabled():
            _shadow.record_tick(
                s, float(p), int(float(data.get("ts", time.time())) * 1000),
                bid=data.get("bid"), ask=data.get("ask"))  # M1.2: executable spread
    except Exception:
        pass
    # 2026-12-16 LINK pilot (Codex review r1): LINK is P0.8+-only. Its ticks still
    # price open positions and feed observers above, but never legacy signals --
    # also during a rollback that removes LINK from the P0.8+ evaluator set.
    from src.services.portfolio_discovery import paper_link_symbols
    if s in paper_link_symbols():
        return
    # 2026-07-09: env-gated symbol blacklist (forward test). Symbol-filter analysis
    # of the inverted (mean-reversion) strategy showed BNB/XRP have anti-edge while
    # ETH/ADA/SOL/BTC show DA~62% (95% CI lower bound 54% > 50%). Skip blacklisted
    # symbols to forward-test whether the filtered edge holds out-of-sample. The
    # in-sample split is post-hoc, so this is validation, not a confirmed edge.
    # Default empty = no change.
    _bl = os.getenv("PAPER_SYMBOL_BLACKLIST", "")
    # .strip() each entry (2026-08-17, reviewer-agent nit on the
    # paper_trade_executor.py choke -- kept in lockstep here so the two
    # enforcement sites can never silently diverge on a spaced list value).
    if _bl and s in {x.strip() for x in _bl.split(",")}:
        return
    obi  = data.get("obi", 0.0)

    # V10.13d: Track market data freshness and tick arrival
    _cycle_ticks += 1
    _cycle_symbols.add(s)
    now = time.time()
    _last_price_ts[s] = now

    # V10.13d: Critical logging to detect if on_price is being called
    import logging
    logging.debug(f"on_price({s}, {p:.4f})")

    hist = prices.setdefault(s, [])
    hist.append(p)
    if len(hist) > 1800:   # 1800 ticks @ 2s/tick = 60 min of indicator history
        hist.pop(0)         # was 600 (20 min) — EMA(200) and HTF EMA(150) now
                            # have 3× more data to converge; HTF trend detection

    # DEV_FADE: maintain a time-indexed price ring (tick rate varies, so the
    # deviation gate must be time-based, not tick-count-based).
    if _DEV_FADE:
        dh = _dev_price_hist.setdefault(s, [])
        dh.append((now, p))
        _cut = now - _DEV_LOOKBACK_S - 60
        while dh and dh[0][0] < _cut:
            dh.pop(0)

    if len(hist) < MIN_TICKS:
        if s not in _cycle_prefilter_drops:
            _cycle_prefilter_drops[s] = "INDICATORS_NOT_READY"
            logging.warning(f"on_price({s}): INDICATORS_NOT_READY (have {len(hist)}/{MIN_TICKS} ticks)")
        return

    # V10.13d: Moved track_generated() here — only count when we have enough data
    # track_generated() counts all attempts; we move it to after edge generation

    # ── Indicators ────────────────────────────────────────────────────────────
    e10  = _ema(hist, 10)
    e50  = _ema(hist, 50)
    e200 = _ema(hist, min(200, len(hist)))
    rsi_v = _rsi(hist[-50:])
    atr_v = _atr(hist)

    bb_lo, bb_mid, bb_hi = _kc(hist, atr_v)

    e12    = _ema(hist, 12)
    e26    = _ema(hist, 26)
    macd_l = e12 - e26
    mv     = _macd_vals.setdefault(s, [])
    mv.append(macd_l)
    if len(mv) > 50:
        mv.pop(0)
    macd_s = _ema(mv, 9) if len(mv) >= 9 else macd_l

    adx_v, di_p, di_m = _adx(hist)
    adx_prev  = _adx_hist.get(s, adx_v)
    _adx_hist[s] = adx_v
    adx_slope = adx_v - adx_prev

    rsi_prev  = _rsi_hist.get(s, rsi_v)
    _rsi_hist[s] = rsi_v
    rsi_slope = rsi_v - rsi_prev
    div_bull, div_bear = _rsi_divergence(s, hist, rsi_v)

    reg = _regime(hist, adx_v, di_p, di_m, atr_v)
    htf = _htf_trend(hist)

    # ── Alpha features: breakout + momentum ───────────────────────────────────
    breakout_up   = int(p > max(hist[-21:-1])) if len(hist) >= 21 else 0
    breakout_down = int(p < min(hist[-21:-1])) if len(hist) >= 21 else 0
    returns       = [hist[i] / hist[i-1] - 1 for i in range(max(1, len(hist)-10), len(hist))]
    mom5          = sum(returns[-5:])  if len(returns) >= 5  else 0.0
    mom10         = sum(returns[-10:]) if len(returns) >= 10 else 0.0

    # ── Vol-shock guard: flash crash / spike protection ───────────────────────
    # If 5-tick price move > 3× ATR pct → abnormal move, skip
    if len(hist) >= 6:
        recent_move = abs(hist[-1] - hist[-6]) / (hist[-6] or 1)
        if recent_move > 3 * (atr_v / p):
            if s not in _cycle_prefilter_drops:
                _cycle_prefilter_drops[s] = "FLASH_CRASH_DETECTED"
            track_filtered()
            return

    # ── Volatility prefilter (hard gate — no exploration bypass) ─────────────
    if not _prefilter(hist, atr_v, p):
        if s not in _cycle_prefilter_drops:
            _cycle_prefilter_drops[s] = "MARKET_DEAD_FLAT"
        track_filtered()
        return

    # ── Relative volatility filter ────────────────────────────────────────────
    # Recent ATR vs baseline ATR ratio < 0.4 → market too flat to trade.
    # Research (ScienceDirect 2018): vol regime filtering is highest-confidence
    # PF improvement. Always active — 24h trading, no session gate.
    if not _relative_vol_ok(hist):
        if s not in _cycle_prefilter_drops:
            _cycle_prefilter_drops[s] = "LOW_RELATIVE_VOLATILITY"
        track_filtered()
        return

    # ── OBI normalization: compute z-score for consistent threshold ───────────
    # Raw OBI magnitude depends on market depth — normalizing makes the 0.3
    # threshold meaningful regardless of market conditions.
    obi_raw = data.get("obi", 0.0)
    obi     = _obi_zscore(s, obi_raw)   # z-score, >1.0 = meaningful imbalance

    # ── Price Z-score (RANGING mean-reversion feature) ────────────────────────
    # Tracks rolling 20-price deviation; passed to _score() for RANGING bonus.
    price_z = _price_zscore(s, p)

    # ── Time-based debounce (per symbol) ──────────────────────────────────────
    # Bypass during bootstrap (<30 trades): need fast data flow to fill lm_pnl_hist.
    # Once 30 trades close, debounce re-activates to prevent combo exhaustion.
    # Stamp _last_ts BEFORE _get_scored_edge — symbols that never emit must still
    # be throttled, or allow_combo exhausts in 40 s (confirmed in session log).
    try:
        from src.services.learning_event import get_metrics as _lgm
        _debounce_active = _lgm().get("trades", 0) >= 30
    except Exception:
        _debounce_active = False  # Bootstrap-safe: disable debounce when state unavailable
    if _debounce_active and time.time() - _last_ts.get(s, 0) < DEBOUNCE_S:
        if s not in _cycle_prefilter_drops:
            _cycle_prefilter_drops[s] = "DEBOUNCE_ACTIVE"
        track_filtered()
        return
    _last_ts[s] = time.time()   # stamp NOW

    # ── Edge scoring: 7-feature self-learning gate ────────────────────────────
    # Regime confidence: ADX-based (trend) or inverse-ADX (range)
    if reg in ("BULL_TREND", "BEAR_TREND"):
        regime_conf = min(adx_v / 35.0, 1.0)
    elif reg in ("RANGING", "QUIET_RANGE"):
        regime_conf = max(0.0, 1.0 - adx_v / 30.0) * 0.5 + 0.5
    else:
        regime_conf = 0.6  # HIGH_VOL: borderline confidence

    # P0.5D: Log BEFORE calling _get_scored_edge
    if _DEBUG_SIGNAL_TRACE and reg == "BULL_TREND":
        try:
            logging.warning(
                f"[P0_5D_BEFORE_CALL] symbol={s} regime={reg} "
                f"hist_len={len(hist)} regime_conf={regime_conf:.2f}"
            )
        except Exception:
            pass

    base_sc, w_sc, action, edge, edge_features, explore = _get_scored_edge(
        hist, e50, e200, breakout_up, breakout_down, mom5, reg, regime_conf, symbol=s)

    # ── DEV_FADE override: validated mean-reversion gate (2026-07-10) ─────────
    # When enabled, this supersedes the trend/forced candidate logic entirely:
    # only fire on >gate deviations, always fade them. Sub-gate ticks (the bot's
    # historical noise trades) are suppressed. action is set non-None here, so the
    # downstream `if action is None` forced-explore block is skipped naturally.
    if _DEV_FADE:
        dev_bps = _trailing_dev_bps(s, now)
        if dev_bps is None or abs(dev_bps) < _DEV_GATE_BPS:
            if s not in _cycle_prefilter_drops:
                _cycle_prefilter_drops[s] = "DEV_FADE_NO_DEVIATION"
            track_filtered()
            return
        action = "SELL" if dev_bps > 0 else "BUY"   # fade the move (mean-reversion)
        # Side filter: drop the anti-edge side when configured (default "both" = no-op).
        if (_DEV_FADE_SIDES == "buy_only" and action == "SELL") or \
           (_DEV_FADE_SIDES == "sell_only" and action == "BUY"):
            if s not in _cycle_prefilter_drops:
                _cycle_prefilter_drops[s] = f"DEV_FADE_SIDE_FILTERED_{action}"
            track_filtered()
            return
        edge = "DEV_FADE"
        edge_features = {"dev_bps": round(dev_bps, 1)}
        explore = False
        base_sc, w_sc = 5.0, 1.0

    # P0.5D: Log AFTER _get_scored_edge — what did it return?
    call_ts = time.time()
    if _DEBUG_SIGNAL_TRACE and reg == "BULL_TREND":
        try:
            logging.warning(
                f"[P0_5D_AFTER_CALL] ts={call_ts:.1f} symbol={s} regime={reg} "
                f"action={action} base_sc={base_sc:.2f} w_sc={w_sc:.2f}"
            )
        except Exception:
            pass

    # P0.5C: Log edge decision outcome for BULL_TREND
    if _DEBUG_SIGNAL_TRACE and reg == "BULL_TREND" and action is None:
        try:
            logging.warning(
                f"[BULL_EDGE_FAILED] ts={call_ts:.1f} symbol={s} regime={reg} "
                f"action=None base_sc={base_sc:.2f} w_sc={w_sc:.2f}"
            )
        except Exception:
            pass

    # ────────────────────────────────────────────────────────────────────────
    # P0.6: Gate 5 Relaxed Evidence Experiment (before FORCED)
    # ────────────────────────────────────────────────────────────────────────
    # If action=None but close to Gate 5 threshold, use relaxed BUY for ETHUSDT BULL_TREND
    if action is None and s == "ETHUSDT" and reg == "BULL_TREND":
        try:
            from src.services.realtime_decision_engine import (
                get_ws_threshold as _thr,
                SCORE_MIN as _score_min
            )
            thr = _thr()
            relaxed_ratio = 0.80

            # P0.6 Admission: base_sc >= SCORE_MIN AND w_score >= 80% threshold
            if base_sc >= _score_min and w_sc >= (thr * relaxed_ratio):
                action = "BUY"
                # Metadata for P0.6 tracking
                p0_6_metadata = {
                    "learning_source": "paper_bull_gate5_relaxed",
                    "strict_ev": False,
                    "readiness_eligible": False,
                    "p0_gate_reason": f"gate5_relaxed:{w_sc:.2f}vs{thr:.2f}"
                }
                logging.warning(
                    f"[P0_6_GATE5_RELAX_ADMIT] symbol={s} regime={reg} "
                    f"base_sc={base_sc:.2f} w_sc={w_sc:.2f} threshold={thr:.2f} "
                    f"relaxed_ratio={relaxed_ratio} action=BUY "
                    f"learning_source=paper_bull_gate5_relaxed strict_ev=false"
                )
        except Exception as e:
            logging.exception(
                f"[P0_6_ERROR] symbol={s} regime={reg} "
                f"base_sc={base_sc:.2f} w_sc={w_sc:.2f} "
                f"error={str(e)[:100]}"
            )
            # Fail closed: leave action=None if error

    # ────────────────────────────────────────────────────────────────────────
    # PATCH 3: Force Signal Generation — Fallback when no signal detected
    # ────────────────────────────────────────────────────────────────────────
    if action is None:
        # P0.5: Log BULL_TREND edge detection failure for diagnostic
        if reg == "BULL_TREND":
            try:
                logging.warning(
                    f"[BULL_EDGE_DIAG] symbol={s} regime={reg} candidate_type=failed "
                    f"reason=edge_generation_failed adx={adx_v:.1f} "
                    f"ema_fast={e10:.2f} ema_slow={e50:.2f} price={p:.2f} "
                    f"rsi={rsi_v:.1f} macd={macd_l:.6f} obi={obi:.2f} "
                    f"regime_conf={regime_conf:.2f} would_pass_relaxed_10pct=? "
                    f"would_pass_relaxed_20pct=?"
                )
            except Exception:
                pass

        # EMERGENCY (2026-04-25): Suppress forced explore when Firebase degraded
        # Do not attempt exploration when authoritative state unavailable
        try:
            from src.services.runtime_flags import (
                is_db_degraded_safe_mode,
                log_suppressed_forced_explore,
            )
            if is_db_degraded_safe_mode():
                # V10.22 FIX: Allow PAPER mode trading even if Firebase degraded
                # Only suppress in LIVE_REAL mode to prevent accidental live execution
                try:
                    from src.core.runtime_mode import get_trading_mode, TradingMode
                    mode = get_trading_mode()
                    if mode == TradingMode.LIVE_REAL:
                        # Only suppress in LIVE_REAL mode (safety first)
                        log_suppressed_forced_explore()
                        if s not in _cycle_prefilter_drops:
                            _cycle_prefilter_drops[s] = "FORCED_EXPLORE_SUPPRESSED_SAFE_MODE_REAL_ONLY"
                        track_filtered()
                        return
                    # PAPER modes continue (use local state instead of Firebase)
                except Exception:
                    # Graceful degrade: if mode check fails, allow trading to continue
                    pass
        except Exception:
            pass  # Graceful degrade if flags unavailable

        import random
        # V10.27 CYCLE 24 FIX: Relax health gate during consolidation
        # Real data shows ADX=100/RSI=100 during flat market consolidation (legitimate)
        # Only block if BOTH are extreme AND history too short (likely stale calc)
        # CYCLE 25 FIX: Adjust threshold from 99.9 to 97.0 (symmetric DI floor bounds ceiling at ~98.02)
        # CYCLE 57 EMERGENCY FIX: Reduce price range gate from 3.4% to 0.15% (was blocking all entries during saturation)
        if len(hist) >= 200 and adx_v >= 97.0 and rsi_v >= 97.0:
            # CYCLE 52+ QUALITY FIX: Entry quality gate relaxed for high-conviction regime signals
            # Root cause of 0% entries: 3.4% price movement gate too strict during saturation
            # Saturation + trend regime = valid signal, allow entry
            # CYCLE 59+ LEARNING FIX: Relax gate from 0.60% to 0.48% (learned optimal value from Phase 2)
            # Learning system validates 0.48% is safe with 90.4% success rate in [0.32%-0.48%] bounds
            recent_range = (max(hist[-50:]) - min(hist[-50:])) / (hist[-1] or 1e-9)
            if recent_range < 0.0048:  # Phase 2: Learned optimal gate from 6 experiments (90.4% success rate)
                if s not in _cycle_prefilter_drops:
                    _cycle_prefilter_drops[s] = "DEAD_FLAT_CONSOLIDATION"
                track_filtered()
                return

        # 30% chance to force generate a signal to maintain data flow
        if random.random() < 0.3:
            # V10.22 FIX: Action must match regime, not random!
            # BULL_TREND → BUY, BEAR_TREND → SELL, RANGING → random
            if reg == "BULL_TREND":
                action = "BUY"
            elif reg == "BEAR_TREND":
                action = "SELL"
            else:  # RANGING, HIGH_VOL, QUIET_RANGE
                action = random.choice(["BUY", "SELL"])
            # Synthesize confidence at mid-level for forced signals
            base_sc = 3  # 3/7
            w_sc = 0.5
            edge = "FORCED_EXPLORE"
            edge_features = {}
            explore = True
            # V10.13d: Track forced candidate generation
            _cycle_candidates += 1
            track_generated()
            # P0.5: Log BULL_TREND forced signals for diagnostic
            if reg == "BULL_TREND":
                try:
                    logging.warning(
                        f"[BULL_EDGE_DIAG] symbol={s} regime={reg} candidate_type=forced "
                        f"reason=fallback_30pct_chance adx={adx_v:.1f} "
                        f"ema_fast={e10:.2f} ema_slow={e50:.2f} price={p:.2f} "
                        f"rsi={rsi_v:.1f} macd={macd_l:.6f} obi={obi:.2f} "
                        f"regime_conf={regime_conf:.2f}"
                    )
                except Exception:
                    pass
            logging.warning(f"on_price({s}): Generated FORCED signal {action} (regime={reg})")
        else:
            if s not in _cycle_prefilter_drops:
                _cycle_prefilter_drops[s] = "NO_CANDIDATE_PATTERN"
                logging.warning(f"on_price({s}): NO_CANDIDATE_PATTERN (edge generation failed, forced signal failed 70% check)")

            # V10.13u+20 P1.1b: Wire paper exploration into NO_CANDIDATE_PATTERN reject
            # Safe check: action is None, so no side to safely infer
            # Only log skip; do not open paper with fake BUY direction
            try:
                logging.info(
                    "[PAPER_EXPLORE_SKIP] reason=no_side symbol=%s "
                    "original_decision=NO_CANDIDATE_PATTERN reject_reason=no_candidate_pattern",
                    s,
                )
            except Exception:
                pass

            track_filtered()
            return
    else:
        # V10.13d: Track valid candidate generation
        _cycle_candidates += 1
        track_generated()
        logging.info(f"on_price({s}): Generated valid signal {action} (edge={edge})")

    # Confidence penalty flags (soft, EV gate is authoritative)
    _high_vol      = reg == "HIGH_VOL"
    _counter_trend = (reg == "BULL_TREND" and action != "BUY") or \
                     (reg == "BEAR_TREND" and action != "SELL")
    _weak_spread   = abs(e10 - e50) < atr_v * 0.2

    # ── Score ─────────────────────────────────────────────────────────────────
    score, reasons = _score(
        action, p, e10, e50, e200, rsi_v, rsi_slope,
        macd_l, macd_s, bb_lo, bb_hi, adx_v, reg, obi, htf, price_z
    )

    # RSI divergence bonus — confirmed counter-move between price and momentum
    # +2 when divergence agrees with signal direction (strong confirmation)
    # Applied before confidence calc so _ind_conf weights it correctly ("DIV" → 1.0×)
    if div_bull and action == "BUY":
        score += 2; reasons.append("DIVb")
    if div_bear and action == "SELL":
        score += 2; reasons.append("DIVs")

    # Side-balance penalty
    score -= _side_penalty(s, action)

    # ── Confidence: indicator-weighted ────────────────────────────────────────
    # Weights per signal reason prefix — adjust which indicators to trust more
    _IND_W = {"EMA": 1.0, "HTF": 0.9, "MAC": 1.0, "RSI": 0.8,
              "ADX": 0.7, "BB":  1.2, "MR":  1.1}

    def _ind_conf(sc, rsns):
        if not rsns:
            return min(sc / 5.0, 1.0)
        w_sum = sum(_IND_W.get(r[:3], 1.0) for r in rsns)
        return min((sc / 5.0) * (w_sum / len(rsns)), 1.0)

    try:
        from bot2.auditor import get_strategy_weights
        ws = get_strategy_weights()
        # sym×regime weight takes priority, falls back to regime-only
        regime_w = ws.get(f"{reg}_{s}", ws.get(reg, 1.0))
    except Exception:
        regime_w = 1.0

    confidence = min(_ind_conf(score, reasons) * regime_w, 1.0)

    # Penalty multipliers (soft, not hard blocks — EV gate decides)
    if _high_vol:                              confidence *= 0.5   # extreme volatility
    if reg not in ("RANGING", "QUIET_RANGE"):
        if _counter_trend: confidence *= 0.6   # counter-trend signal
        if _weak_spread:   confidence *= 0.7   # weak EMA separation
    # Session quality penalty removed — 24h trading, no session gate.

    vol_pct = atr_v / p if p else 0

    # ── Record + emit ─────────────────────────────────────────────────────────
    # EV gate is handled exclusively in realtime_decision_engine (single calc)
    # _last_ts[s] already stamped above (before _get_scored_edge) — do not re-stamp
    _record_side(s, action)

    signal = {
        "symbol":     s,
        "action":     action,
        "price":      p,
        "ts":         time.time(),  # Timestamp for position entry time
        "confidence": confidence,   # raw penalised conf; RDE calibrates to win_prob
        "atr":        atr_v,
        "regime":     reg,
        "edge":       edge,
        "ws":         round(w_sc, 4),
        "explore":    explore,
        # P0.6: Add Gate 5 relaxed metadata if applicable
        **(p0_6_metadata if 'p0_6_metadata' in locals() else {}),
        "features": {
            # 7 boolean edge features (used for self-learning update_edge_stats)
            **edge_features,
            # Continuous indicators (stored for analysis, not for edge learning)
            "ema_diff":      e10 - e50,
            "rsi":           rsi_v,
            "rsi_slope":     round(rsi_slope, 4),
            "volatility":    vol_pct,
            "macd":          macd_l,
            "adx":           adx_v,
            "adx_slope":     round(adx_slope, 4),
            "mom5":          round(mom5, 6),
            "mom10":         round(mom10, 6),
            "obi":           round(obi, 4),
            "rsi_div_bull":  int(div_bull),
            "rsi_div_bear":  int(div_bear),
            "price_z":       round(price_z, 4),
            # Temporal AI Cognition
            "hour_utc":      __import__('datetime').datetime.utcnow().hour,
            "is_weekend":    __import__('datetime').datetime.utcnow().weekday() >= 5,
        },
    }

    short = s.replace("USDT", "")
    icon  = "🟢" if action == "BUY" else "🔴"
    expl  = "  [EXPLORE]" if _is_exploration() else ""
    active_f = [k for k, v in edge_features.items() if v]
    print(f"  {icon} {short} ${p:,.4f} | [{edge}] "
          f"sc:{base_sc}/7  ws:{w_sc:.2f} | {reg} | conf:{confidence:.0%} "
          f"[{','.join(active_f)}]{expl}")

    # DIAGNOSTIC: Temporary signal inversion test (SIGNAL_INVERT_TEST=1 enables)
    if os.getenv("SIGNAL_INVERT_TEST") == "1":
        original_action = signal["action"]
        signal["action"] = "SELL" if original_action == "BUY" else "BUY"
        icon = "🔴" if signal["action"] == "SELL" else "🟢"
        print(f"  [TEST INVERT] {short}: {original_action} → {signal['action']}")

    from src.services.realtime_decision_engine import evaluate_signal
    result = evaluate_signal(signal)

    dispatch_signal(signal, result)

    if not result:
        try:
            from bot2.main import track_symbol_block_reason
            track_symbol_block_reason(s, "RDE_REJECTED", "Rejected by realtime_decision_engine")
        except (ImportError, Exception):
            pass


def dispatch_signal(signal: dict, decision: dict | None) -> None:
    """Only an admitted RDE decision reaches the execution subscribers.

    Rejected signals remain observable, but cannot open a fallback position.
    """
    if decision is not None:
        publish("signal_created", decision)
    else:
        publish("signal_rejected", signal)


def warmup(symbols=None, candles=120):
    """
    V10.13e: Robust warmup with fallback strategy.

    Attempts to load historical klines from Binance. If geo-blocked or unavailable,
    uses synthetic bootstrap data (flat prices) so signal generation can start immediately.
    This prevents INDICATORS_NOT_READY stalls when REST polling begins.
    """
    if symbols is None:
        from src.services.portfolio_discovery import get_active_symbols
        symbols = get_active_symbols()

    import sys
    import requests
    print("🌡️  Indicator warmup from Binance klines...", flush=True)

    loaded_count = 0
    synthetic_count = 0

    for s in symbols:
        try:
            r = requests.get(
                "https://api.binance.com/api/v3/klines",
                params={"symbol": s, "interval": "1m", "limit": candles},
                timeout=5,
            )
            r.raise_for_status()  # Check for HTTP errors
            data = r.json()

            # Debug: Check what we got
            if not data:
                print(f"   ⚠️  warmup {s}: empty response", file=sys.stderr, flush=True)
                continue
            if isinstance(data, dict):  # Error response
                print(f"   ⚠️  warmup {s}: API error: {data}", file=sys.stderr, flush=True)
                continue
            if not isinstance(data[0], list):  # Wrong structure
                print(f"   ⚠️  warmup {s}: unexpected structure: {type(data[0])}", file=sys.stderr, flush=True)
                continue

            # Parse close prices (index 4 in kline)
            closes = [float(c[4]) for c in data]
            if closes:
                prices[s]     = closes
                _macd_vals[s] = []
                short = s.replace("USDT", "")
                loaded_count += 1
                print(f"   {short}: {len(closes)} svíček načteno  "
                      f"(poslední: ${closes[-1]:,.4f})")
                continue
        except Exception as e:
            print(f"   ⚠️  warmup {s}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            import traceback
            print(f"       {traceback.format_exc()}", file=sys.stderr, flush=True)

        # V10.13e: Fallback — use synthetic data if Binance fails
        # This prevents INDICATORS_NOT_READY blocks when warmup can't reach Binance
        if s not in prices:
            # Create synthetic historical data: flat prices at a reasonable value
            # This allows indicators to converge quickly once real ticks arrive
            synthetic_price = 100.0  # Placeholder; will be replaced by first real tick
            # Tiny random noise so _prefilter r20/r50 > 0 instead of 0/0 = blocked
            import random as _rand
            synthetic_closes = [synthetic_price * (1 + _rand.uniform(-0.0001, 0.0001))
                                 for _ in range(candles)]
            prices[s] = synthetic_closes
            _macd_vals[s] = []
            synthetic_count += 1
            short = s.replace("USDT", "")
            print(f"   {short}: (synthetic {len(synthetic_closes)} ticks) — waiting for first real tick")

    print(f"🌡️  Warmup done: {loaded_count} from Binance + {synthetic_count} synthetic", flush=True)


subscribe_once("price_tick", on_price)
