"""F8b — shadow (observation-only) excursion recorder.

External audit v5 §7/§8. The DEV_FADE paper strategy has no proven net edge and
actual paper execution is paused. To gather the intra-trade price-path evidence
that an offline E1–E4 TP/SL counterfactual needs — WITHOUT opening paper positions
or polluting learning/dashboard/Firebase — this module records, for every signal
that WOULD have opened a position, the 1-second directional price path and the
first-crossing time of each candidate barrier level, over a fixed horizon.

Design invariants (audit v5 §8):
  * HOT PATH is in-memory only: `on_tick` updates active observers, the current
    1s directional OHLC bucket, and the first-crossing ladder. No per-tick SQLite,
    no per-tick Firebase, no per-tick log.
  * Persistence happens ONCE per observation, when its horizon completes: one
    transaction writing shadow_excursion_observations + shadow_path_1s +
    shadow_first_crossing to a SEPARATE local sqlite (never the learning cache,
    never Firestore).
  * NO trading side effects: this module never opens a position, never writes a
    close, never touches learning/readiness/dashboard/real-order paths.
  * Default OFF: `enabled()` is False unless PAPER_DATA_COLLECTION_ONLY is truthy,
    so the integration hook is a cheap no-op in normal operation.

bps sign policy matches trade_excursion.py: signed favorable-direction bps —
positive = favorable (toward the side's profit), negative = adverse, side-aware.
"""
from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar

_SELL_SIDES = {"SELL", "SHORT"}
_TRUTHY = {"true", "1", "yes", "on"}
_EPS = 1e-9  # absorbs float representation error at exact ladder boundaries

DEFAULT_LADDER_BPS = "5,10,15,20,30,40,54,75,100"
DEFAULT_HORIZON_S = 300
DEFAULT_SECOND_MS = 1000
_WriteResult = TypeVar("_WriteResult")
_logger = logging.getLogger(__name__)


def enabled() -> bool:
    """Master switch. Observation-only data collection is OFF unless explicitly
    enabled — so the per-tick integration hook is a no-op in normal operation."""
    return os.getenv("PAPER_DATA_COLLECTION_ONLY", "false").strip().lower() in _TRUTHY


def _favorable_bps(side: str, entry_ref: float, price: float) -> float:
    """Signed favorable-direction bps (side-aware). +ve favorable, -ve adverse."""
    if entry_ref <= 0:
        return 0.0
    frac = (price - entry_ref) / entry_ref
    if str(side or "BUY").upper() in _SELL_SIDES:
        frac = -frac
    return frac * 10000.0


def _parse_ladder(raw: Optional[str]) -> List[int]:
    out: List[int] = []
    for tok in (raw or DEFAULT_LADDER_BPS).split(","):
        tok = tok.strip()
        if not tok:
            continue
        try:
            v = int(round(float(tok)))
        except ValueError:
            continue
        if v > 0 and v not in out:
            out.append(v)
    return sorted(out)


class _Observer:
    """One in-memory observation. All updates are O(ladder) and allocation-light."""
    __slots__ = (
        "observation_id", "symbol", "side", "regime", "signal_ts_ms",
        "entry_ref_price", "horizon_ms", "features_json", "ladder",
        "buckets", "_cur_sec", "_cur", "first_cross", "sample_count",
        "feature_schema_version", "agg", "last_tick_ms", "source",
    )

    def __init__(self, observation_id: str, symbol: str, side: str, regime: str,
                 signal_ts_ms: int, entry_ref_price: float, horizon_ms: int,
                 ladder: List[int], features_json: str, feature_schema_version: int,
                 source: Optional[str] = None):
        self.observation_id = observation_id
        self.source = source
        self.symbol = symbol
        self.side = side
        self.regime = regime
        self.signal_ts_ms = signal_ts_ms
        self.entry_ref_price = entry_ref_price
        self.horizon_ms = horizon_ms
        self.features_json = features_json
        self.feature_schema_version = feature_schema_version
        self.ladder = ladder
        self.buckets: List[Dict[str, Any]] = []
        self._cur_sec: Optional[int] = None
        self._cur: Optional[Dict[str, Any]] = None
        # (direction, level_bps) -> first_cross_ms ; direction in {"fav","adv"}
        self.first_cross: Dict[Tuple[str, int], int] = {}
        self.sample_count = 0
        self.last_tick_ms = signal_ts_ms
        # M1.3b: aggressor traded volume per second_offset -> [buy_qty, sell_qty].
        # A separate dict (not the price buckets) avoids a bucket-creation race at
        # record time. NB: path_rows only emits buckets, so an aggTrade in a second
        # with NO price tick has no bucket and is dropped at persist — rare, since
        # bookTicker is high-frequency (such sparse seconds are flagged by data_quality).
        self.agg: Dict[int, List[float]] = {}

    def _flush_current(self) -> None:
        if self._cur is not None:
            self.buckets.append(self._cur)
            self._cur = None
            self._cur_sec = None

    def update(self, price: float, ts_ms: int, second_ms: int,
               spread_bps: Optional[float] = None) -> None:
        if ts_ms < self.signal_ts_ms or ts_ms < self.last_tick_ms:
            return
        self.last_tick_ms = ts_ms
        bps = _favorable_bps(self.side, self.entry_ref_price, price)
        sec = (ts_ms - self.signal_ts_ms) // second_ms
        if sec != self._cur_sec:
            self._flush_current()
            self._cur_sec = sec
            self._cur = {
                "second_offset": int(sec),
                "open_bps": bps, "high_bps": bps, "low_bps": bps, "close_bps": bps,
                "first_high_ms": ts_ms, "first_low_ms": ts_ms,
                "sample_count": 0,
                # M1.2: accumulate the executable quote spread this second (mean at
                # persist). Optional — NULL if the feed didn't carry bid/ask.
                "spread_sum": 0.0, "spread_n": 0,
            }
        b = self._cur
        if bps > b["high_bps"]:
            b["high_bps"] = bps
            b["first_high_ms"] = ts_ms
        if bps < b["low_bps"]:
            b["low_bps"] = bps
            b["first_low_ms"] = ts_ms
        b["close_bps"] = bps
        b["sample_count"] += 1
        self.sample_count += 1
        if spread_bps is not None:
            b["spread_sum"] += spread_bps
            b["spread_n"] += 1
        # first-crossing ladder (favorable +L and adverse -L), record earliest ts.
        # _EPS absorbs float representation error so a price meant to sit exactly on
        # a level (e.g. +10.0 bps that computes as 9.99999999999) still registers.
        for lvl in self.ladder:
            if bps >= lvl - _EPS and ("fav", lvl) not in self.first_cross:
                self.first_cross[("fav", lvl)] = ts_ms
            if bps <= -lvl + _EPS and ("adv", lvl) not in self.first_cross:
                self.first_cross[("adv", lvl)] = ts_ms

    def record_agg(self, is_buyer_maker: bool, qty: float, ts_ms: int, second_ms: int) -> None:
        """M1.3b: accumulate aggressor traded volume into the observation's second.
        is_buyer_maker True => aggressor was the SELLER (market sell); False => BUYER."""
        sec = (ts_ms - self.signal_ts_ms) // second_ms
        if sec < 0 or sec * second_ms >= self.horizon_ms:
            return
        slot = self.agg.get(sec)
        if slot is None:
            slot = [0.0, 0.0]
            self.agg[sec] = slot
        slot[1 if is_buyer_maker else 0] += qty

    def path_rows(self) -> List[Dict[str, Any]]:
        self._flush_current()
        rows = []
        for b in self.buckets:
            first_extreme = "high" if b["first_high_ms"] <= b["first_low_ms"] else "low"
            sn = b.get("spread_n", 0)
            spread_bps = (b["spread_sum"] / sn) if sn else None
            ab = self.agg.get(b["second_offset"], (0.0, 0.0))
            rows.append({**b, "first_extreme": first_extreme, "spread_bps": spread_bps,
                         "agg_buy_qty": ab[0], "agg_sell_qty": ab[1]})
        return rows


_SCHEMA = """
CREATE TABLE IF NOT EXISTS shadow_excursion_observations (
    observation_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    regime TEXT NOT NULL,
    signal_ts_ms INTEGER NOT NULL,
    entry_ref_price REAL NOT NULL,
    horizon_ms INTEGER NOT NULL,
    feature_schema_version INTEGER NOT NULL,
    features_json TEXT,
    completed INTEGER NOT NULL,
    data_quality TEXT NOT NULL,
    sample_count INTEGER NOT NULL,
    created_at_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS shadow_path_1s (
    observation_id TEXT NOT NULL,
    second_offset INTEGER NOT NULL,
    open_bps REAL NOT NULL,
    high_bps REAL NOT NULL,
    low_bps REAL NOT NULL,
    close_bps REAL NOT NULL,
    first_high_ms INTEGER,
    first_low_ms INTEGER,
    first_extreme TEXT,
    sample_count INTEGER NOT NULL,
    spread_bps REAL,
    agg_buy_qty REAL,
    agg_sell_qty REAL,
    PRIMARY KEY (observation_id, second_offset)
);
CREATE TABLE IF NOT EXISTS shadow_first_crossing (
    observation_id TEXT NOT NULL,
    direction TEXT NOT NULL,
    level_bps INTEGER NOT NULL,
    first_cross_ms INTEGER NOT NULL,
    PRIMARY KEY (observation_id, direction, level_bps)
);
"""


class ShadowExcursionRecorder:
    """Thread-safe in-memory observer manager with once-per-observation persistence.

    Market time is passed IN via ts_ms so path evaluation is deterministic.
    Only the optional bounded SQLite retry uses a monotonic timeout clock.
    """

    def __init__(self, db_path: Optional[str] = None, horizon_s: Optional[int] = None,
                 ladder_bps: Optional[str] = None, second_ms: Optional[int] = None,
                 source: str = "dev_fade_shadow", *, write_retry_budget_seconds: float = 0.0,
                 data_loss_check: Optional[Callable[[], bool]] = None,
                  sqlite_wal: bool = False, research_sources: Tuple[str, ...] = ()):
        if research_sources:
            from src.services.strategy_safety import is_research_source
            if (not isinstance(research_sources, tuple) or len(research_sources) > 2
                    or source not in research_sources
                    or any(not is_research_source(s) or len(s) > 80 for s in research_sources)):
                raise ValueError("invalid_shadow_research_sources")
        self._research_sources = frozenset(research_sources)
        if (isinstance(write_retry_budget_seconds, bool)
                or not math.isfinite(write_retry_budget_seconds)
                or not 0 <= write_retry_budget_seconds <= 1):
            raise ValueError("invalid_shadow_write_retry_budget")
        if not isinstance(sqlite_wal, bool):
            raise ValueError("invalid_shadow_sqlite_wal")
        # Opt-in for the Stonkfly evidence thread. Existing recorders retain
        # their 10s SQLite timeout and do not retry Python operations.
        self._write_retry_budget_seconds = write_retry_budget_seconds
        self._sqlite_timeout = min(0.05, write_retry_budget_seconds) if write_retry_budget_seconds else 10.0
        self._data_loss_check = data_loss_check
        self._sqlite_wal = sqlite_wal
        self.write_retries_total = 0
        self.db_path = db_path or os.getenv(
            "SHADOW_DB_PATH", "local_learning_storage/shadow_excursion.sqlite")
        self.horizon_ms = int(horizon_s if horizon_s is not None
                              else os.getenv("SHADOW_HORIZON_S", DEFAULT_HORIZON_S)) * 1000
        self.second_ms = int(second_ms if second_ms is not None
                             else os.getenv("SHADOW_SECOND_MS", DEFAULT_SECOND_MS))
        self.ladder = _parse_ladder(ladder_bps if ladder_bps is not None
                                    else os.getenv("SHADOW_LADDER_BPS"))
        self.source = source
        self._lock = threading.Lock()
        self._active: Dict[str, _Observer] = {}
        self._by_symbol: Dict[str, List[str]] = {}
        self._conn: Optional[sqlite3.Connection] = None
        # Throttled global sweep, clocked by the incoming tick ts (see on_tick), so
        # observers on a symbol that goes silent are still finalized without any
        # external scheduler or wall-clock read. Sweep at most once per horizon.
        self._sweep_interval_ms = self.horizon_ms
        self._last_sweep_ms = 0

    # ── persistence ────────────────────────────────────────────────────────
    def _db(self) -> sqlite3.Connection:
        if self._conn is None:
            d = os.path.dirname(self.db_path)
            if d:
                os.makedirs(d, exist_ok=True)
            # check_same_thread=False: the connection is cached on the process and
            # may be used from whichever thread finalizes an observation (a tick
            # thread) or flushes on shutdown (the main thread). Our _lock already
            # serializes every access, so cross-thread use is safe here — without
            # this, sqlite raises ProgrammingError and the observation is lost.
            conn = sqlite3.connect(self.db_path, timeout=self._sqlite_timeout, check_same_thread=False)
            # M1.2 migration: add spread_bps to shadow_path_1s on pre-existing DBs
            # (CREATE IF NOT EXISTS won't add a column). SQLite ADD COLUMN backfills
            # NULL and is safe/idempotent; guarded by a table_info check.
            try:
                if self._sqlite_wal:
                    # Same evidence DB/history. WAL allows research read snapshots
                    # to coexist with committed paths; longer BUSY retries cannot
                    # fix a rollback-journal reader blocking every writer commit.
                    # False preserves the existing mode, including an existing WAL.
                    mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()
                    if mode is None or str(mode[0]).lower() != "wal":
                        raise sqlite3.OperationalError("shadow_wal_unavailable")
                    conn.execute("PRAGMA synchronous=FULL")
                conn.executescript(_SCHEMA)
                cols = [r[1] for r in conn.execute("PRAGMA table_info(shadow_path_1s)").fetchall()]
                if "spread_bps" not in cols:
                    conn.execute("ALTER TABLE shadow_path_1s ADD COLUMN spread_bps REAL")
                if "agg_buy_qty" not in cols:      # M1.3b
                    conn.execute("ALTER TABLE shadow_path_1s ADD COLUMN agg_buy_qty REAL")
                if "agg_sell_qty" not in cols:
                    conn.execute("ALTER TABLE shadow_path_1s ADD COLUMN agg_sell_qty REAL")
                conn.commit()
            except BaseException:
                conn.close()
                raise
            self._conn = conn  # never cache a partially initialized connection
        return self._conn

    def _write_transaction(self, operation: Callable[[sqlite3.Connection], _WriteResult]) -> _WriteResult:
        """Caller holds _lock. Retry only a rolled-back SQLite transaction.

        Never replay a market tick, neural decision or another external effect.
        Extended BUSY/LOCKED codes share the same low-byte primary result code.
        FULL, IOERR, corruption and errors without an explicit SQLite code fail.
        """
        deadline = time.monotonic() + self._write_retry_budget_seconds if self._write_retry_budget_seconds else None
        while True:
            try:
                conn = self._db()
                with conn:
                    return operation(conn)
            except sqlite3.OperationalError as exc:
                code = getattr(exc, "sqlite_errorcode", None)
                if (deadline is None or not isinstance(code, int)
                        or code & 255 not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)):
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise
                self.write_retries_total += 1
                time.sleep(min(0.02, remaining))
                if time.monotonic() >= deadline:
                    raise

    def record_prediction(self, signal, evaluation) -> bool:
        """Persist one bounded research decision, including HOLD, without a position.

        This shares the existing research DB, never the learning/portfolio cache.
        Its primary key is durable across restarts; retries cannot overwrite evidence.
        """
        from src.services.strategy_safety import is_research_source
        import math
        if (not is_research_source(signal.strategy_id) or not signal.shadow_only
                or evaluation.admitted or evaluation.p0_readiness_eligible
                or evaluation.p0_strict_ev or signal.learning_source != signal.strategy_id):
            raise ValueError("invalid_research_prediction")
        features = dict(signal.feature_snapshot)
        for value in features.values():
            if not isinstance(value, (str, int, float, bool)):
                raise ValueError("raw_neural_state_forbidden")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError("nonfinite_prediction_metadata")
        payload = json.dumps(features, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if len(payload.encode()) > 8192:
            raise ValueError("research_prediction_too_large")
        with self._lock:
            def write(conn):
                conn.execute("""CREATE TABLE IF NOT EXISTS shadow_strategy_predictions (
                    decision_id TEXT PRIMARY KEY, strategy_id TEXT NOT NULL,
                    symbol TEXT NOT NULL, prediction_label TEXT NOT NULL, regime TEXT NOT NULL,
                    observation_ms INTEGER NOT NULL, decision_ms INTEGER NOT NULL,
                    exit_profile TEXT NOT NULL, stale INTEGER NOT NULL,
                    readiness_eligible INTEGER NOT NULL CHECK(readiness_eligible=0),
                    metadata_json TEXT NOT NULL)""")
                row = (signal.signal_id, signal.strategy_id, signal.symbol, signal.side, signal.regime,
                       signal.generated_event_time_ms, signal.generated_processing_time_ms,
                       signal.exit_profile, int(bool(features.get("stale"))), 0, payload)
                existing = conn.execute("SELECT strategy_id,symbol,prediction_label,metadata_json "
                                        "FROM shadow_strategy_predictions WHERE decision_id=?",
                                        (signal.signal_id,)).fetchone()
                if existing is not None:
                    if existing != (signal.strategy_id, signal.symbol, signal.side, payload):
                        raise ValueError("conflicting_research_decision")
                    return False
                conn.execute("INSERT INTO shadow_strategy_predictions VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
                return True
            inserted = self._write_transaction(write)
        if inserted and os.getenv("PAPER_STONKFLY_CONTEXT_ENABLED", "false").strip().lower() in _TRUTHY:
            try:
                from src.core.event_bus import publish
                # Observers see committed evidence and may safely read it without
                # re-entering this recorder's transaction or lock.
                publish("research_prediction_committed", signal)
            except Exception as exc:
                _logger.warning("[RESEARCH_PREDICTION_NOTIFICATION_ERROR] type=%s", type(exc).__name__)
        return inserted

    def _data_quality(self, obs: _Observer, end_reason: str = "complete") -> str:
        if obs.features_json and json.loads(obs.features_json).get("market_data_dropped"):
            return "dropped"
        # "ok" if we saw at least ~1 sample/second over the horizon, else "sparse".
        want = max(1, self.horizon_ms // self.second_ms)
        # DENSITY FIRST: too few samples is 'sparse' regardless of coverage — keep
        # that signal distinct from truncation (don't conflate "few samples" with
        # "cut short at the horizon end").
        if obs.sample_count < want:
            return "sparse"
        # COVERAGE INTEGRITY (audit v6 §3.4, 2026-07-20): density can pass while the
        # path never reached the END of the horizon — many ticks in a short window,
        # then the symbol goes silent, or a shutdown flush_all() persists an observer
        # mid-window. That mislabels a TRUNCATED path "ok" and would contaminate the
        # maker-fill (M1) dataset. When density is fine, truncation is the sole
        # remaining defect: verify the last 1s bucket reaches near the horizon end.
        secs = [b["second_offset"] for b in obs.buckets]
        if obs._cur is not None:
            secs.append(obs._cur["second_offset"])
        last_sec = max(secs) if secs else -1
        want_last = self.horizon_ms // self.second_ms - 1
        covered = want_last <= 0 or last_sec >= 0.9 * want_last
        if not covered:
            return "partial_shutdown" if end_reason == "shutdown" else "sparse"
        return "ok"

    def _persist(self, obs: _Observer, now_ms: int, end_reason: str = "complete") -> None:
        rows = obs.path_rows()
        def capture_loss() -> None:
            if self._data_loss_check is not None and self._data_loss_check():
                self._mark_data_loss_locked()
        def write(conn):
            capture_loss()
            conn.execute(
                """INSERT OR REPLACE INTO shadow_excursion_observations
                   (observation_id, source, symbol, side, regime, signal_ts_ms,
                    entry_ref_price, horizon_ms, feature_schema_version, features_json,
                    completed, data_quality, sample_count, created_at_ms)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                 (obs.observation_id, obs.source or self.source, obs.symbol, obs.side, obs.regime,
                 obs.signal_ts_ms, obs.entry_ref_price, obs.horizon_ms,
                 obs.feature_schema_version, obs.features_json, 1,
                 self._data_quality(obs, end_reason), obs.sample_count, now_ms))
            conn.executemany(
                """INSERT OR REPLACE INTO shadow_path_1s
                   (observation_id, second_offset, open_bps, high_bps, low_bps,
                    close_bps, first_high_ms, first_low_ms, first_extreme, sample_count,
                    spread_bps, agg_buy_qty, agg_sell_qty)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                [(obs.observation_id, r["second_offset"], r["open_bps"], r["high_bps"],
                  r["low_bps"], r["close_bps"], r["first_high_ms"], r["first_low_ms"],
                  r["first_extreme"], r["sample_count"], r.get("spread_bps"),
                  r.get("agg_buy_qty"), r.get("agg_sell_qty")) for r in rows])
            conn.executemany(
                """INSERT OR REPLACE INTO shadow_first_crossing
                   (observation_id, direction, level_bps, first_cross_ms)
                   VALUES (?,?,?,?)""",
                [(obs.observation_id, d, lvl, ts)
                 for (d, lvl), ts in sorted(obs.first_cross.items())])
            # Queue overflow can happen while this transaction waits/writes.
            # Update its quality before commit, while the observer still exists.
            if self._data_loss_check is not None and self._data_loss_check():
                capture_loss()
                conn.execute("UPDATE shadow_excursion_observations SET features_json=?,data_quality=? "
                             "WHERE observation_id=?", (obs.features_json, self._data_quality(obs, end_reason), obs.observation_id))
        self._write_transaction(write)

    # ── hot path (in-memory only) ───────────────────────────────────────────
    def record_signal(self, observation_id: str, symbol: str, side: str, regime: str,
                       signal_ts_ms: int, entry_ref_price: float,
                       features: Optional[Dict[str, Any]] = None,
                        feature_schema_version: int = 1, *, source: Optional[str] = None) -> bool:
        """Begin observing a signal that WOULD have opened a position. Returns True
        if an observer was started (False on duplicate id or invalid entry_ref)."""
        if entry_ref_price is None or entry_ref_price <= 0:
            return False
        if source is not None and source != self.source and source not in self._research_sources:
            raise ValueError("unregistered_shadow_source")
        obs = _Observer(
            observation_id, symbol, str(side or "BUY").upper(), str(regime or "?"),
            int(signal_ts_ms), float(entry_ref_price), self.horizon_ms, self.ladder,
            json.dumps(features, sort_keys=True) if features else None,
            feature_schema_version, source=source or self.source)
        with self._lock:
            if observation_id in self._active:
                return False
            self._active[observation_id] = obs
            self._by_symbol.setdefault(symbol, []).append(observation_id)
        return True

    def mark_data_loss(self) -> None:
        """A bounded upstream queue lost ticks; exclude affected paths from inference."""
        with self._lock:
            self._mark_data_loss_locked()

    def _mark_data_loss_locked(self) -> None:
        for observer in self._active.values():
            features = json.loads(observer.features_json) if observer.features_json else {}
            features["market_data_dropped"] = True
            observer.features_json = json.dumps(features, sort_keys=True)

    def on_tick(self, symbol: str, price: float, ts_ms: int,
                bid: Optional[float] = None, ask: Optional[float] = None) -> None:
        """Feed a price tick. Updates every active observer for `symbol` and
        finalizes+persists any whose horizon has elapsed. In-memory hot path.

        bid/ask (optional, M1.2) let each 1s bucket record the executable quote
        spread in bps — the input a maker-fill model needs beyond the midpoint path.
        """
        spread_bps: Optional[float] = None
        if bid is not None and ask is not None and bid > 0 and ask >= bid:
            mid = (bid + ask) * 0.5
            if mid > 0:
                spread_bps = (ask - bid) / mid * 10000.0
        with self._lock:
            # Throttled global sweep clocked by the incoming tick ts — finalizes
            # observers whose symbol has gone silent, using ANOTHER symbol's ticks
            # as the clock. Keeps the module self-sufficient (no external scheduler).
            if ts_ms - self._last_sweep_ms >= self._sweep_interval_ms:
                self._last_sweep_ms = ts_ms
                self._sweep_locked(ts_ms)
            ids = list(self._by_symbol.get(symbol, ()))
            if not ids:
                return
            done: List[str] = []
            for oid in ids:
                obs = self._active.get(oid)
                if obs is None:
                    continue
                if ts_ms - obs.signal_ts_ms >= obs.horizon_ms:
                    self._persist(obs, ts_ms)
                    done.append(oid)
                else:
                    obs.update(float(price), int(ts_ms), self.second_ms, spread_bps)
            for oid in done:
                self._active.pop(oid, None)
                lst = self._by_symbol.get(symbol)
                if lst and oid in lst:
                    lst.remove(oid)

    def _sweep_locked(self, now_ms: int) -> int:
        """Finalize+persist expired observers. Caller MUST hold self._lock."""
        done = [oid for oid, obs in self._active.items()
                if now_ms - obs.signal_ts_ms >= obs.horizon_ms]
        for oid in done:
            obs = self._active[oid]
            self._persist(obs, now_ms)
            self._active.pop(oid)
            lst = self._by_symbol.get(obs.symbol)
            if lst and oid in lst:
                lst.remove(oid)
        return len(done)

    def on_aggtrade(self, symbol: str, price: float, qty: float,
                    is_buyer_maker: bool, ts_ms: int) -> None:
        """M1.3b: route an aggressor trade to every active observer for `symbol`.
        aggTrades don't drive the horizon clock (ticks do) — they only accumulate
        traded volume per second. In-memory hot path; no persist here."""
        with self._lock:
            for oid in list(self._by_symbol.get(symbol, ())):
                obs = self._active.get(oid)
                if obs is not None:
                    obs.record_agg(bool(is_buyer_maker), float(qty), int(ts_ms), self.second_ms)

    def sweep_expired(self, now_ms: int) -> int:
        """Finalize+persist observers whose horizon has elapsed as of now_ms, even
        if their symbol has gone silent. on_tick also runs this on a throttle, so
        an external caller is optional; still exposed for shutdown/explicit sweeps."""
        with self._lock:
            return self._sweep_locked(now_ms)

    def flush_all(self, now_ms: int) -> int:
        """Finalize+persist every still-active observer (e.g. on shutdown). Returns
        the number persisted."""
        with self._lock:
            n = 0
            for oid, obs in list(self._active.items()):
                # Shutdown path: these observers may not have run their full horizon,
                # so tag them so _data_quality can flag truncated coverage.
                self._persist(obs, now_ms, end_reason="shutdown")
                n += 1
            self._active.clear()
            self._by_symbol.clear()
            return n

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None


# ── module singleton + thin no-op-when-disabled hooks ──────────────────────────
_singleton: Optional[ShadowExcursionRecorder] = None
_singleton_lock = threading.Lock()


def get_recorder() -> Optional[ShadowExcursionRecorder]:
    """Return the process recorder, or None when data-collection is disabled."""
    global _singleton
    if not enabled():
        return None
    if _singleton is None:
        with _singleton_lock:
            if _singleton is None:
                rec = ShadowExcursionRecorder()
                # Flush any still-open observers on process exit so the tail of a
                # collection run is not lost. wall-clock is used ONLY here (exit),
                # never in the hot path. Best-effort.
                import atexit
                import time as _time
                atexit.register(lambda: rec.flush_all(int(_time.time() * 1000)))
                _singleton = rec
    return _singleton


def record_signal(*args, **kwargs) -> bool:
    """No-op (returns False) unless PAPER_DATA_COLLECTION_ONLY is enabled."""
    r = get_recorder()
    return r.record_signal(*args, **kwargs) if r is not None else False


def record_tick(symbol: str, price: float, ts_ms: int,
                bid: Optional[float] = None, ask: Optional[float] = None) -> None:
    """No-op unless PAPER_DATA_COLLECTION_ONLY is enabled. bid/ask optional (M1.2)."""
    r = get_recorder()
    if r is not None:
        r.on_tick(symbol, price, ts_ms, bid, ask)


def record_aggtrade(symbol: str, price: float, qty: float,
                    is_buyer_maker: bool, ts_ms: int) -> None:
    """No-op unless PAPER_DATA_COLLECTION_ONLY is enabled (M1.3b)."""
    r = get_recorder()
    if r is not None:
        r.on_aggtrade(symbol, price, qty, is_buyer_maker, ts_ms)
