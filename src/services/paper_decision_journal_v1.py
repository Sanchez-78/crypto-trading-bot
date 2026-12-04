"""PAPER decision-state journal v1 (phase 1: core, no bot hooks yet).

Design: _workspace/2026-12-01_decision_state_path_journal_design.md rev. 16 (Codex APPROVE_DESIGN 2026-12-04).
Section references (A0..A5) point to that document.

Disabled by default (PAPER_DECISION_JOURNAL_ENABLED). While disabled nothing here opens a file, starts a thread
or subscribes to anything: every public producer returns after one module-variable check.

Producers on the bot's path (ingest, mark, put_event) only take the journal lock with
acquire(timeout=0.005); a timeout or any exception sets _FAULT and stops the journal, never the bot.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import os
import queue
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

FLAG_ENV = "PAPER_DECISION_JOURNAL_ENABLED"

# ── module state read by hooks (plain variables, no I/O) ─────────────────────────────────────────────────────
_ENABLED: bool = False
_JOURNAL: Optional["DecisionJournal"] = None
_J: Optional[Callable[..., None]] = None          # pre-bound ingest for market_stream (A0 bod 1)
_FAULT: bool = False
_FAULT_COUNT: int = 0
_STOPPED: bool = True
_LAST_PIPELINE_TICK: Optional[tuple] = None        # (monotonic_ns, thread ident), set by run_live_tick (A2)

SOURCES = ("binance_ws", "binance_rest", "coingecko", "unknown")
_SRC_CODE = {s: i for i, s in enumerate(SOURCES)}
MODEL_SOURCE = "binance_ws"

NS = 1_000_000_000
LOCK_TIMEOUT_S = 0.005
TICK_CAP = 20_000
MARK_CAP = 512
EVENT_CAP = 4_096
PRIORITY_CAP = 4_096
RING_SPAN_NS = 240 * NS
RING_CAP = 6_000
GAP_CAP = 1_000
WORKER_BATCH = 1_000
WRITER_ROWS = 500
WRITER_BYTES = 2 * 1024 * 1024
ROW_OVERHEAD = 512
MAX_EVENT_BYTES = 8 * 1024
GIB = 1024 ** 3
MIB = 1024 ** 2


def flag_enabled(environ=None) -> bool:
    env = os.environ if environ is None else environ
    return str(env.get(FLAG_ENV, "false")).strip().lower() in ("1", "true", "yes", "on")


# ── configuration ───────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class JournalConfig:
    db_path: str = "local_learning_storage/paper_decision_journal.sqlite"
    status_path: str = "local_learning_storage/paper_decision_journal_status.json"
    stopped_marker: str = "local_learning_storage/paper_decision_journal.STOPPED"
    db_limit_bytes: int = 4 * GIB
    free_reserve_bytes: int = 6 * GIB
    wal_margin_bytes: int = 256 * MIB
    wal_blocked_bytes: int = 256 * MIB
    pre_t0_days: float = 7.0
    worker_age_max_s: float = 30.0
    worker_lag_max_s: float = 30.0
    writer_age_max_s: float = 60.0
    mono_ns: Callable[[], int] = time.monotonic_ns
    wall_ns: Callable[[], int] = time.time_ns
    boot_id_path: str = "/proc/sys/kernel/random/boot_id"
    statvfs: Optional[Callable[[str], Any]] = None   # injectable for tests; returns object with f_bavail, f_frsize
    log: Optional[Callable[[str], None]] = None


def _read_boot_id(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="ascii") as fh:
            return fh.read().strip() or None
    except Exception:
        return None


# ── A1 tick quality ────────────────────────────────────────────────────────────────────────────────────────
def _finite(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


def tick_valid(bid, ask) -> bool:
    return _finite(bid) and _finite(ask) and bid > 0 and ask >= bid


def tick_obi(bid, ask, bq, aq, qty_present):
    """OBI per market_stream.py:85-88; natural NULL when not computable (A1)."""
    if not qty_present or not (_finite(bq) and _finite(aq)) or bq < 0 or aq < 0:
        return None
    den = bid * bq + ask * aq
    if not den > 0:
        return None
    return (bid * bq - ask * aq) / den


# Tick tuple layout inside the stream and rings.
T_SEQ, T_SYM, T_MONO, T_WALL, T_BID, T_ASK, T_BQ, T_AQ, T_QP, T_SRC, T_DROPS = range(11)
MARK = "MARK"


# ── per-symbol worker state (A0 bod 4) ─────────────────────────────────────────────────────────────────────
class _SymState:
    __slots__ = ("ring", "gaps", "invalid_before", "last_seen_drops", "prev_mono", "seen")

    def __init__(self):
        self.ring: collections.deque = collections.deque()
        self.gaps: list = []                 # closed intervals [lo, hi] in mono ns
        self.invalid_before: int = -(1 << 62)
        self.last_seen_drops: int = 0
        self.prev_mono: Optional[int] = None
        self.seen: bool = False

    def raise_invalid(self, mono: int) -> None:
        if mono > self.invalid_before:
            self.invalid_before = mono

    def note_item(self, mono: int, drops: int) -> None:
        """Gap bookkeeping for a processed tick or mark of this symbol (A0 bod 4)."""
        if not self.seen:
            self.seen = True
            self.raise_invalid(mono if drops > 0 else mono - 1)
        elif drops > self.last_seen_drops:
            if len(self.gaps) >= GAP_CAP:
                self.raise_invalid(mono)
            else:
                self.gaps.append((self.prev_mono, mono))
        self.last_seen_drops = max(self.last_seen_drops, drops)
        self.prev_mono = mono

    def add_tick(self, t: tuple) -> None:
        self.ring.append(t)
        newest = t[T_MONO]
        while self.ring and (len(self.ring) > RING_CAP or self.ring[0][T_MONO] < newest - RING_SPAN_NS):
            old = self.ring.popleft()
            self.raise_invalid(old[T_MONO])
        if self.gaps:
            self.gaps = [g for g in self.gaps if g[1] > self.invalid_before]

    def window_complete(self, a: int, b: int) -> bool:
        if not a > self.invalid_before:
            return False
        for lo, hi in self.gaps:
            if lo <= b and hi >= a:
                return False
        return True


# ── A2 boundary features ───────────────────────────────────────────────────────────────────────────────────
def _mid(t) -> float:
    return (t[T_BID] + t[T_ASK]) / 2.0


def _fval(value, kind="none"):
    return {"v": value, "null_kind": kind if value is None else "none"}


def compute_boundary_features(st: _SymState, t_b: int, ref: dict) -> dict:
    """Freeze A2 features at a boundary mark. The ring holds only ticks with seq < the mark's seq."""
    feats: dict = {}
    side_sign = ref.get("side_sign")
    ticks = list(st.ring)

    def win(a, b):
        return [t for t in ticks if a <= t[T_MONO] <= b]

    def mixed(ws):
        return any(t[T_SRC] != MODEL_SOURCE for t in ws)

    def valid_ws(ws):
        return [t for t in ws if t[T_SRC] == MODEL_SOURCE and tick_valid(t[T_BID], t[T_ASK])]

    # boundary quote: last valid binance_ws tick, <= 5 s old, gap-free up to t_b
    quote = None
    for t in reversed(ticks):
        if t[T_SRC] == MODEL_SOURCE and tick_valid(t[T_BID], t[T_ASK]):
            quote = t
            break
    if quote is None or t_b - quote[T_MONO] > 5 * NS or not st.window_complete(quote[T_MONO], t_b):
        quote = None
    m_b = _mid(quote) if quote else None
    feats["quote"] = None if quote is None else {
        "seq": quote[T_SEQ], "mono_ns": quote[T_MONO], "bid": quote[T_BID], "ask": quote[T_ASK],
        "bq": quote[T_BQ], "aq": quote[T_AQ], "age_ns": t_b - quote[T_MONO]}

    feats["spread_bps"] = _fval(None if m_b is None else 1e4 * (quote[T_ASK] - quote[T_BID]) / m_b, "loss")

    for k in (10, 30, 60):
        name = f"ret_side_{k}"
        a = t_b - (k + 5) * NS
        val, kind = None, "loss"
        if m_b is not None and side_sign in (1, -1) and st.window_complete(a, t_b) and not mixed(win(a, t_b)):
            cand = [t for t in valid_ws(win(a, t_b - k * NS))]
            if cand:
                m_k = _mid(cand[-1])
                val = side_sign * 1e4 * (m_b / m_k - 1.0)
        feats[name] = _fval(val, kind)

    k_b = t_b // NS
    for span, min_pairs, name in ((60, 30, "vol_60s"), (180, 90, "vol_180s")):
        first_bucket = k_b - (span - 1)
        a = first_bucket * NS
        ws_all = win(a, t_b)
        if not st.window_complete(a, t_b) or mixed(ws_all):
            feats[name] = _fval(None, "loss")
            continue
        closes: dict = {}
        for t in valid_ws(ws_all):
            closes[t[T_MONO] // NS] = _mid(t)
        rets = []
        for kk in range(first_bucket + 1, k_b + 1):
            if kk in closes and (kk - 1) in closes:
                rets.append(math.log(closes[kk] / closes[kk - 1]))
        if len(rets) < min_pairs:
            feats[name] = _fval(None, "natural")
        else:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
            feats[name] = _fval(math.sqrt(var) * 1e4)

    a60 = t_b - 60 * NS
    w60 = [t for t in ticks if a60 < t[T_MONO] <= t_b]
    if m_b is None or not st.window_complete(a60, t_b) or mixed(w60):
        feats["range_60s_bps"] = _fval(None, "loss")
        feats["ticks_60s"] = _fval(None, "loss")
    else:
        mids = [_mid(t) for t in valid_ws(w60)]
        feats["range_60s_bps"] = _fval(1e4 * (max(mids) - min(mids)) / m_b if mids else None, "natural")
        feats["ticks_60s"] = _fval(len(mids))

    obi = None
    if quote is not None and side_sign in (1, -1):
        o = tick_obi(quote[T_BID], quote[T_ASK], quote[T_BQ], quote[T_AQ], quote[T_QP])
        obi = None if o is None else side_sign * o
    feats["obi_side"] = _fval(obi, "natural" if quote is not None else "loss")

    ref_px = ref.get("reference_price")
    drift = None
    if m_b is not None and side_sign in (1, -1) and _finite(ref_px) and ref_px > 0:
        drift = side_sign * 1e4 * (m_b / ref_px - 1.0)
    feats["drift_since_signal_bps"] = _fval(drift, "loss" if m_b is None else "natural")

    for key in ("gross_expected_move_bps", "uncertainty_buffer_bps"):
        v = ref.get(key)
        feats[key] = _fval(v if _finite(v) else None, "natural")
    for key in ("side_sign", "learning_source", "regime"):
        feats[key] = ref.get(key)

    feats["features_input_digest"] = features_input_digest(ticks, t_b)
    return feats


def features_input_digest(ticks, t_b: int) -> str:
    h = hashlib.sha256()
    lo = t_b - 185 * NS
    for t in sorted((t for t in ticks if lo <= t[T_MONO] <= t_b), key=lambda x: x[T_SEQ]):
        qp = "n" if t[T_QP] is None else ("1" if t[T_QP] else "0")
        h.update(f"{t[T_SEQ]},{t[T_MONO]},{t[T_SRC]},{t[T_BID]!r},{t[T_ASK]!r},{t[T_BQ]!r},{t[T_AQ]!r},{qp}\n"
                 .encode("utf-8"))
    return h.hexdigest()


# ── schema (A5) ────────────────────────────────────────────────────────────────────────────────────────────
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(run_id INTEGER PRIMARY KEY, start_wall_ns INTEGER, start_mono_ns INTEGER,
  boot_id TEXT, pid INTEGER, proc_nonce TEXT, end_kind TEXT, end_reason TEXT, fault_at INTEGER);
CREATE TABLE IF NOT EXISTS control(id INTEGER PRIMARY KEY CHECK (id = 1), phase TEXT NOT NULL,
  T0 REAL, T_end REAL, activation_deadline REAL, stopped_reason TEXT, stopped_at REAL);
CREATE TABLE IF NOT EXISTS health(id INTEGER PRIMARY KEY, run_id INTEGER, wall_ns INTEGER, mono_ns INTEGER,
  boot_id TEXT, fault INTEGER, stopped INTEGER, worker_lag_s REAL, counters TEXT,
  last_pipeline_tick_mono INTEGER, last_pipeline_tick_thread INTEGER, paper_open_seq INTEGER,
  foreign_json_writes INTEGER, research_write_errors INTEGER, pid INTEGER, proc_nonce TEXT);
CREATE TABLE IF NOT EXISTS snapshots(run_id INTEGER, attempt_seq INTEGER, run_ref TEXT, symbol TEXT,
  boundary_seq INTEGER, boundary_mono_ns INTEGER, boundary_kind TEXT, scoreable INTEGER, features TEXT,
  PRIMARY KEY(run_id, run_ref));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run_id INTEGER, kind TEXT, trade_id TEXT,
  run_ref TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS research_close(trade_id TEXT PRIMARY KEY, run_id INTEGER, research TEXT,
  research_close TEXT);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, run_id INTEGER, kind TEXT, payload TEXT);
"""


class _StartRefused(Exception):
    pass


# ── journal ────────────────────────────────────────────────────────────────────────────────────────────────
class DecisionJournal:
    def __init__(self, cfg: JournalConfig):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.stream: collections.deque = collections.deque()
        self.n_ticks = 0
        self.n_marks = 0
        self.events: collections.deque = collections.deque()
        self.priority: "queue.Queue" = queue.Queue(maxsize=PRIORITY_CAP)
        self.seq = 0
        self.drops: dict = collections.defaultdict(int)
        self.syms: dict = {}
        self.counters: collections.Counter = collections.Counter()
        self.stopped = False
        self.stopped_reason: Optional[str] = None
        self.run_id: Optional[int] = None
        self.boot_id: Optional[str] = None
        self.proc_nonce = os.urandom(16).hex()
        self.pid = os.getpid()
        self.executor_reader: Optional[Callable[[], tuple]] = None
        self.worker_beat = cfg.mono_ns()
        self.writer_beat = cfg.mono_ns()
        self.control: dict = {}
        self._threads: list = []
        self._halt = threading.Event()
        self._conn: Optional[sqlite3.Connection] = None
        self._last_control_read = 0
        self._last_health = 0

    # ── lifecycle ──────────────────────────────────────────────────────────────────────────────────────────
    def open(self) -> None:
        """Startup checks and run registration (A5). Raises _StartRefused to keep the journal stopped."""
        cfg = self.cfg
        if os.path.lexists(cfg.stopped_marker):
            raise _StartRefused("stopped_marker")
        os.makedirs(os.path.dirname(os.path.abspath(cfg.db_path)), exist_ok=True)
        conn = sqlite3.connect(cfg.db_path, isolation_level=None, check_same_thread=False, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA journal_size_limit=%d" % (64 * MIB))
        conn.execute("PRAGMA wal_autocheckpoint=1000")
        conn.executescript(SCHEMA)
        self._conn = conn
        now_wall = cfg.wall_ns() / NS
        row = conn.execute("SELECT phase, T0, T_end, activation_deadline, stopped_reason FROM control WHERE id=1"
                           ).fetchone()
        if row is None:
            conn.execute("INSERT INTO control(id, phase, activation_deadline) VALUES (1, 'pre_t0', ?)",
                         (now_wall + cfg.pre_t0_days * 86400.0,))
        else:
            phase, t0, t_end, deadline, reason = row
            if reason:
                raise _StartRefused("control_reason")
            if phase not in ("pre_t0", "collecting"):
                raise _StartRefused("control_unreadable")
            if phase == "pre_t0" and deadline is not None and now_wall > deadline:
                self._stop_persist("no_takeover")
                raise _StartRefused("no_takeover")
            if t_end is not None and now_wall > t_end + 3 * 3600:
                self._stop_persist("period_end")
                raise _StartRefused("period_end")
        prev = conn.execute("SELECT run_id FROM runs WHERE end_kind IS NULL ORDER BY run_id DESC LIMIT 1").fetchone()
        if prev is not None:
            self._stop_persist("unclean_previous_run")
            raise _StartRefused("unclean_previous_run")
        self._read_control()
        self.boot_id = _read_boot_id(cfg.boot_id_path)
        conn.execute("PRAGMA synchronous=FULL")
        cur = conn.execute("INSERT INTO runs(start_wall_ns, start_mono_ns, boot_id, pid, proc_nonce) "
                           "VALUES (?,?,?,?,?)", (cfg.wall_ns(), cfg.mono_ns(), self.boot_id, self.pid,
                                                  self.proc_nonce))
        conn.execute("PRAGMA synchronous=NORMAL")
        self.run_id = cur.lastrowid
        self.worker_beat = self.writer_beat = cfg.mono_ns()

    def start_threads(self) -> None:
        for name, fn in (("pdj-worker", self._worker_loop), ("pdj-writer", self._writer_loop),
                         ("pdj-watchdog", self._watchdog_loop)):
            th = threading.Thread(target=fn, name=name, daemon=True)
            th.start()
            self._threads.append(th)

    def shutdown(self, reason: str = "shutdown", timeout_s: float = 2.0) -> None:
        """Ordered stop (A5): stopped -> worker drains without finalisation -> writer flushes -> end_kind."""
        global _STOPPED
        clean = reason in ("shutdown", "period_end") and not _FAULT
        if reason != "shutdown":
            self.stop(reason)
        self.stopped = True
        _STOPPED = True
        self._halt.set()
        deadline = time.monotonic() + timeout_s
        for th in self._threads:
            th.join(max(0.0, deadline - time.monotonic()))
        if not any(th.is_alive() for th in self._threads):
            self.worker_step()
            self.writer_step(force=True)
        try:
            if self._conn is not None and self.run_id is not None:
                self._conn.execute("UPDATE runs SET end_kind=?, end_reason=?, fault_at=COALESCE(fault_at, ?) "
                                   "WHERE run_id=?", ("clean" if clean else "fault", reason,
                                                      self.cfg.wall_ns() if _FAULT else None, self.run_id))
        except Exception:
            self.counters["end_write_error"] += 1

    def stop(self, reason: str) -> None:
        """Enter stopped (A0/A5). Marker first, then status, control, log; each step independent."""
        global _STOPPED
        first = not self.stopped
        self.stopped = True
        _STOPPED = True
        if not first:
            return
        self.stopped_reason = reason
        self._stop_persist(reason)
        try:
            self._write_status()
        except Exception:
            self.counters["status_error"] += 1
        try:
            if self.cfg.log:
                self.cfg.log(f"[DECISION_JOURNAL] stopped reason={reason}")
        except Exception:
            pass

    def _stop_persist(self, reason: str) -> None:
        cfg = self.cfg
        try:
            fd = os.open(cfg.stopped_marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            try:
                try:
                    os.write(fd, reason.encode("utf-8")[:200])
                except OSError:
                    pass
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                dfd = os.open(os.path.dirname(os.path.abspath(cfg.stopped_marker)), os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except (OSError, AttributeError):
                pass
        except FileExistsError:
            pass
        except Exception:
            self.counters["marker_error"] += 1
        try:
            if self._conn is not None:
                self._conn.execute("UPDATE control SET stopped_reason=COALESCE(stopped_reason, ?), "
                                   "stopped_at=COALESCE(stopped_at, ?) WHERE id=1",
                                   (reason, cfg.wall_ns() / NS))
        except Exception:
            self.counters["control_error"] += 1

    def _fault(self, reason: str) -> None:
        global _FAULT, _FAULT_COUNT
        _FAULT = True
        _FAULT_COUNT += 1
        self.stop(reason)

    # ── producers (bot threads) ───────────────────────────────────────────────────────────────────────────
    def ingest(self, sym, bid, ask, bq, aq, qty_present, src) -> None:
        if self.stopped:
            return
        if not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return
        try:
            mono = self.cfg.mono_ns()
            wall = self.cfg.wall_ns()
            self.seq += 1
            if self.n_ticks >= TICK_CAP:
                self.drops[sym] += 1
                return
            self.stream.append((self.seq, sym, mono, wall, bid, ask, bq, aq, qty_present, src, self.drops[sym]))
            self.n_ticks += 1
        finally:
            self.lock.release()

    def mark(self, kind: str, sym, ref: Optional[dict] = None) -> Optional[int]:
        """Insert a mark in the tick stream; returns its mono_ns (also when stopped, without inserting)."""
        mono = self.cfg.mono_ns()
        if self.stopped:
            return mono
        if not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return mono
        overflow = False
        try:
            mono = self.cfg.mono_ns()
            if self.n_marks >= MARK_CAP:
                overflow = True
            else:
                self.seq += 1
                self.stream.append((self.seq, MARK, kind, sym, mono, self.cfg.wall_ns(), self.drops[sym], ref))
                self.n_marks += 1
        finally:
            self.lock.release()
        if overflow:
            self.stop("marker_overflow")
        return mono

    def put_event(self, kind: str, payload: dict) -> None:
        if self.stopped:
            return
        if not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return
        overflow = False
        try:
            if len(self.events) >= EVENT_CAP:
                overflow = True
            else:
                self.events.append((self.cfg.mono_ns(), kind, payload))
        finally:
            self.lock.release()
        if overflow:
            self.stop("event_overflow")

    def put_priority(self, table: str, row: dict) -> bool:
        """Non-blocking priority-queue insert (A0 bod 5); loss = stopped. After stop only health rows."""
        if self.stopped and table != "health":
            return False
        try:
            self.priority.put_nowait((table, row))
            return True
        except queue.Full:
            self.stop("priority_overflow")
            return False

    # ── worker (A0 bod 4) ─────────────────────────────────────────────────────────────────────────────────
    def worker_step(self) -> int:
        with self.lock:
            items = []
            while self.stream and len(items) < WORKER_BATCH:
                it = self.stream.popleft()
                if it[1] == MARK:
                    self.n_marks -= 1
                else:
                    self.n_ticks -= 1
                items.append(it)
            evs = []
            while self.events and len(evs) < WORKER_BATCH:
                evs.append(self.events.popleft())
        for it in items:
            if it[1] == MARK:
                self._process_mark(it)
            else:
                self._process_tick(it)
        for ev in evs:
            self._process_event(ev)
        self.worker_beat = self.cfg.mono_ns()
        return len(items) + len(evs)

    def _sym(self, sym) -> _SymState:
        st = self.syms.get(sym)
        if st is None:
            st = self.syms[sym] = _SymState()
        return st

    def _process_tick(self, t: tuple) -> None:
        st = self._sym(t[T_SYM])
        st.note_item(t[T_MONO], t[T_DROPS])
        if not tick_valid(t[T_BID], t[T_ASK]):
            self.counters["invalid_tick"] += 1
        st.add_tick(t)

    def _process_mark(self, m: tuple) -> None:
        _, _, kind, sym, mono, wall, drops, ref = m
        st = self._sym(sym)
        st.note_item(mono, drops)
        if kind == "boundary":
            ref = ref or {}
            frozen_ok = not (self.stopped or _FAULT)
            feats = compute_boundary_features(st, mono, ref) if frozen_ok else None
            self.put_priority("snapshots", {
                "run_id": self.run_id, "attempt_seq": ref.get("attempt_seq"),
                "run_ref": str(ref.get("run_ref")), "symbol": sym, "boundary_seq": m[0],
                "boundary_mono_ns": mono, "boundary_kind": ref.get("boundary_kind", "open"),
                "scoreable": 1 if frozen_ok else 0,
                "features": json.dumps(feats, sort_keys=True, allow_nan=False, default=str) if feats else None})

    def _process_event(self, ev: tuple) -> None:
        mono, kind, payload = ev
        try:
            text = json.dumps(payload, sort_keys=True, allow_nan=False, default=str)
        except ValueError:
            text = json.dumps({"unserializable": True})
        if len(text.encode("utf-8")) > MAX_EVENT_BYTES:
            self.counters["event_truncated"] += 1
            text = json.dumps({"truncated": True, "trade_id": payload.get("trade_id")})
        self.put_priority("events", {"run_id": self.run_id, "kind": kind, "trade_id": payload.get("trade_id"),
                                     "run_ref": str(payload.get("run_ref")) if payload.get("run_ref") else None,
                                     "payload": text})

    def worker_lag_s(self) -> float:
        now = self.cfg.mono_ns()
        oldest = None
        with self.lock:
            if self.stream:
                h = self.stream[0]
                oldest = h[4] if h[1] == MARK else h[T_MONO]
            if self.events:
                e = self.events[0][0]
                oldest = e if oldest is None else min(oldest, e)
        return 0.0 if oldest is None else max(0.0, (now - oldest) / NS)

    # ── writer (A0 bod 5, A5) ─────────────────────────────────────────────────────────────────────────────
    def _disk_ok(self, batch_bytes: int, n_rows: int) -> Optional[str]:
        cfg = self.cfg
        u = batch_bytes + ROW_OVERHEAD * n_rows
        size = 0
        wal = 0
        for suffix in ("", "-wal", "-shm"):
            try:
                s = os.path.getsize(cfg.db_path + suffix)
            except OSError:
                s = 0
            size += s
            if suffix == "-wal":
                wal = s
        if wal > cfg.wal_blocked_bytes:
            return "wal_blocked"
        try:
            if cfg.statvfs is not None:
                sv = cfg.statvfs(cfg.db_path)
            else:
                sv = os.statvfs(os.path.dirname(os.path.abspath(cfg.db_path)))
            free = sv.f_bavail * sv.f_frsize
        except Exception:
            return "disk_skip"
        if size + 4 * u + cfg.wal_margin_bytes > cfg.db_limit_bytes:
            return "disk_skip"
        if free < cfg.free_reserve_bytes + 4 * u + cfg.wal_margin_bytes:
            return "disk_skip"
        return None

    def writer_step(self, force: bool = False) -> int:
        written = 0
        while True:
            batch, nbytes = [], 0
            while len(batch) < WRITER_ROWS and nbytes < WRITER_BYTES:
                try:
                    item = self.priority.get_nowait()
                except queue.Empty:
                    break
                batch.append(item)
                nbytes += sum(len(v) if isinstance(v, (str, bytes)) else 8 for v in item[1].values())
            if not batch:
                break
            bad = self._disk_ok(nbytes, len(batch))
            if bad:
                self.counters[bad] += 1
                self.stop(bad)
                break
            try:
                self._insert_batch(batch)
                written += len(batch)
            except Exception:
                self.counters["db_error"] += 1
                self.stop("db_error")
                break
            if not force:
                break
        self.writer_beat = self.cfg.mono_ns()
        return written

    def _insert_batch(self, batch) -> None:
        conn = self._conn
        conn.execute("BEGIN")
        try:
            for table, row in batch:
                cols = list(row.keys())
                verb = "INSERT OR IGNORE" if table == "research_close" else "INSERT"
                if table == "snapshots":
                    verb = "INSERT OR IGNORE"
                conn.execute(f"{verb} INTO {table}({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                             [row[c] for c in cols])
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    # ── watchdog (A0 bod 6) ───────────────────────────────────────────────────────────────────────────────
    def _read_control(self) -> None:
        row = self._conn.execute("SELECT phase, T0, T_end, activation_deadline, stopped_reason FROM control "
                                 "WHERE id=1").fetchone()
        if row is not None:
            self.control = dict(zip(("phase", "T0", "T_end", "activation_deadline", "stopped_reason"), row))

    def health_row(self) -> dict:
        # (rev. 14) read the pipeline tick BEFORE the executor counters.
        tick = _LAST_PIPELINE_TICK
        seq = fjw = rwe = pid = nonce = None
        reader = self.executor_reader
        if reader is not None:
            try:
                seq, fjw, rwe, pid, nonce = reader()
            except Exception:
                self.counters["reader_error"] += 1
        return {
            "run_id": self.run_id, "wall_ns": self.cfg.wall_ns(), "mono_ns": self.cfg.mono_ns(),
            "boot_id": self.boot_id, "fault": int(_FAULT), "stopped": int(self.stopped),
            "worker_lag_s": self.worker_lag_s(),
            "counters": json.dumps(dict(self.counters, drops=sum(self.drops.values())), sort_keys=True),
            "last_pipeline_tick_mono": tick[0] if tick else None,
            "last_pipeline_tick_thread": tick[1] if tick else None,
            "paper_open_seq": seq, "foreign_json_writes": fjw, "research_write_errors": rwe,
            "pid": pid, "proc_nonce": nonce,
        }

    def watchdog_step(self) -> None:
        cfg = self.cfg
        now = cfg.mono_ns()
        if not self.stopped:
            if (now - self.worker_beat) / NS > cfg.worker_age_max_s:
                self.stop("worker_stale")
            elif (now - self.writer_beat) / NS > cfg.writer_age_max_s:
                self.stop("writer_stale")
            elif self.worker_lag_s() > cfg.worker_lag_max_s:
                self.stop("worker_lag")
        if now - self._last_control_read >= 60 * NS:
            self._last_control_read = now
            try:
                self._read_control()
            except Exception:
                self.counters["control_read_error"] += 1
            wall = cfg.wall_ns() / NS
            c = self.control
            if c.get("phase") == "pre_t0" and c.get("activation_deadline") and wall > c["activation_deadline"]:
                self.stop("no_takeover")
            if c.get("T_end") is not None and wall > c["T_end"] + 3 * 3600:
                self.stop("period_end")
        if now - self._last_health >= 60 * NS:
            self._last_health = now
            self.put_priority("health", self.health_row())
            try:
                self._write_status()
            except Exception:
                self.counters["status_error"] += 1

    def _write_status(self) -> None:
        path = self.cfg.status_path
        tmp = path + ".tmp"
        data = {"pid": self.pid, "run_id": self.run_id, "stopped": self.stopped,
                "stopped_reason": self.stopped_reason, "fault": _FAULT, "counters": dict(self.counters)}
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, sort_keys=True)
        os.replace(tmp, path)

    # ── thread loops ──────────────────────────────────────────────────────────────────────────────────────
    def _worker_loop(self) -> None:
        while not self._halt.is_set():
            try:
                if self.worker_step() == 0:
                    self._halt.wait(0.05)
            except Exception:
                self._fault("worker_error")
                return

    def _writer_loop(self) -> None:
        while not self._halt.wait(1.0):
            try:
                self.writer_step()
            except Exception:
                self._fault("writer_error")
                return
        try:
            self.writer_step(force=True)
        except Exception:
            pass

    def _watchdog_loop(self) -> None:
        while not self._halt.wait(10.0):
            try:
                self.watchdog_step()
            except Exception:
                self.counters["watchdog_error"] += 1


# ── module facade ──────────────────────────────────────────────────────────────────────────────────────────
def activate(cfg: Optional[JournalConfig] = None, environ=None, start_threads: bool = True
             ) -> Optional[DecisionJournal]:
    """Start the journal when the flag is on and the A5 startup checks pass; otherwise stay inert."""
    global _ENABLED, _JOURNAL, _J, _STOPPED
    if not flag_enabled(environ):
        _ENABLED = False
        return None
    _ENABLED = True
    j = DecisionJournal(cfg or JournalConfig())
    try:
        j.open()
    except _StartRefused as exc:
        j.stopped = True
        j.stopped_reason = str(exc)
        _JOURNAL, _J, _STOPPED = j, None, True
        return j
    except Exception:
        j.stopped = True
        j.stopped_reason = "open_error"
        _JOURNAL, _J, _STOPPED = j, None, True
        return j
    _JOURNAL = j
    _STOPPED = False
    j.stopped = False
    _J = j.ingest
    if start_threads:
        j.start_threads()
    return j


def note_pipeline_tick() -> None:
    """First statement of run_live_tick (A2); one tuple assignment, no lock, no I/O."""
    global _LAST_PIPELINE_TICK
    _LAST_PIPELINE_TICK = (time.monotonic_ns(), threading.get_ident())


def boundary(sym, ref: dict) -> Optional[dict]:
    """Boundary mark right before the entry anchor (A2). Returns research_ref for executor extra.

    collecting and boundary_mono_ns are read within the mark creation; the mark is inserted only while
    collecting, the mono reading happens either way (rev. 11/12). Exceptions are the caller's wrapper's job.
    """
    j = _JOURNAL
    if not _ENABLED or j is None:
        return None
    collecting = not _STOPPED and not _FAULT and not j.stopped
    mono = j.mark("boundary", sym, ref) if collecting else j.cfg.mono_ns()
    return {"run_id": ref.get("run_id"), "attempt_seq": ref.get("attempt_seq"),
            "collecting": collecting, "boundary_mono_ns": mono}


def put_research_close(trade_id: str, research, research_close: dict) -> bool:
    """Executor-side research_close insert (A3 rev. 16): put_nowait only; False = caller counts an error."""
    j = _JOURNAL
    if j is None or j.stopped:
        return False
    return j.put_priority("research_close", {
        "trade_id": str(trade_id), "run_id": j.run_id,
        "research": json.dumps(research, sort_keys=True, allow_nan=False, default=str),
        "research_close": json.dumps(research_close, sort_keys=True, allow_nan=False, default=str)})


def hook_fault() -> None:
    """Hook wrapper error path (A): assignments only, no log, no I/O beyond the journal's own stop."""
    global _FAULT, _FAULT_COUNT, _STOPPED
    _FAULT = True
    _FAULT_COUNT += 1
    _STOPPED = True
    j = _JOURNAL
    if j is not None:
        j.stopped = True


def register_executor_reader(fn: Callable[[], tuple]) -> None:
    j = _JOURNAL
    if j is not None:
        j.executor_reader = fn


def _reset_for_tests() -> None:
    global _ENABLED, _JOURNAL, _J, _FAULT, _FAULT_COUNT, _STOPPED, _LAST_PIPELINE_TICK
    _ENABLED, _JOURNAL, _J, _FAULT, _FAULT_COUNT, _STOPPED, _LAST_PIPELINE_TICK = (
        False, None, None, False, 0, True, None)
