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
import tempfile
import threading
import time
from dataclasses import dataclass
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


def _num(x):
    """Finite number or None (stored values only; digests keep the raw input)."""
    return x if _finite(x) else None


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

    # boundary quote: last valid binance_ws tick, <= 5 s old, gap-free and source-pure up to t_b
    quote = None
    for t in reversed(ticks):
        if t[T_SRC] == MODEL_SOURCE and tick_valid(t[T_BID], t[T_ASK]):
            quote = t
            break
    if quote is not None and (t_b - quote[T_MONO] > 5 * NS or not st.window_complete(quote[T_MONO], t_b)
                              or mixed(t for t in ticks if t[T_MONO] >= quote[T_MONO] and t[T_SEQ] > quote[T_SEQ])):
        quote = None
    m_b = _mid(quote) if quote else None
    feats["quote"] = None if quote is None else {
        "seq": quote[T_SEQ], "mono_ns": quote[T_MONO], "bid": _num(quote[T_BID]), "ask": _num(quote[T_ASK]),
        "bq": _num(quote[T_BQ]), "aq": _num(quote[T_AQ]), "age_ns": t_b - quote[T_MONO]}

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
    if not st.window_complete(a60, t_b) or mixed(w60):
        feats["range_60s_bps"] = _fval(None, "loss")
        feats["ticks_60s"] = _fval(None, "loss")
    else:
        mids = [_mid(t) for t in valid_ws(w60)]
        feats["ticks_60s"] = _fval(len(mids))
        if m_b is None:
            feats["range_60s_bps"] = _fval(None, "loss")
        else:
            feats["range_60s_bps"] = _fval(1e4 * (max(mids) - min(mids)) / m_b if mids else None, "natural")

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


def control_problem(c: dict, now_wall: float) -> Optional[str]:
    """Validation shared by start and every watchdog re-read (A5). None = collecting may continue."""
    if c.get("stopped_reason"):
        return "control_reason"
    phase = c.get("phase")
    if phase == "pre_t0":
        if not _finite(c.get("activation_deadline")):
            return "control_unreadable"
        return "no_takeover" if now_wall > c["activation_deadline"] else None
    if phase == "collecting":
        t0, t_end = c.get("T0"), c.get("T_end")
        if not (_finite(t0) and _finite(t_end)) or not t0 < t_end:
            return "control_unreadable"
        return "period_end" if now_wall >= t_end + 3 * 3600 else None
    return "control_unreadable"


_MISSING = object()


def _fsync_dir(path: str) -> bool:
    """fsync the directory of path. Linux (production) must succeed; Windows has no directory fsync."""
    if os.name == "nt":
        return True
    try:
        dfd = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        return True
    except OSError:
        return False


class _StartRefused(Exception):
    pass


# ── journal ────────────────────────────────────────────────────────────────────────────────────────────────
class DecisionJournal:
    """Stop is two-phase: request_stop() (any thread, flags only) and _persist_stop() (journal threads / shutdown:
    marker -> control -> status -> log, each step independent). end_kind is written only after the stop is
    durably confirmed (marker present) or the end is clean, and only after the queues are drained (A5)."""

    def __init__(self, cfg: JournalConfig):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.stream: collections.deque = collections.deque()
        self.n_ticks = 0
        self.n_marks = 0
        self.events: collections.deque = collections.deque()
        self.priority: "queue.Queue" = queue.Queue(maxsize=PRIORITY_CAP)
        self._carry: Optional[tuple] = None
        self._overflow: collections.deque = collections.deque()   # internal items kept when queue full
        self.seq = 0
        self.drops: dict = collections.defaultdict(int)
        self.syms: dict = {}
        self.counters: collections.Counter = collections.Counter()
        self.stopped = False
        self.stopped_reason: Optional[str] = None
        self.stop_persisted = False
        self.intake_closed = False
        self.closed = False
        self.intake_lock = threading.Lock()
        self._ext_inflight: list = []
        self.data_loss = False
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
        self._finished = False
        self._finish_lock = threading.Lock()
        self._conn: Optional[sqlite3.Connection] = None
        self._last_control_read = 0
        self._last_health = 0

    # ── lifecycle ──────────────────────────────────────────────────────────────────────────────────────────
    def open(self) -> None:
        """Startup checks and run registration (A5). Raises _StartRefused to keep the journal stopped."""
        cfg = self.cfg
        if os.path.lexists(cfg.stopped_marker):
            raise _StartRefused("stopped_marker")
        first_activation = not os.path.lexists(cfg.db_path)
        try:
            with open(cfg.status_path, "r", encoding="utf-8") as fh:
                status = json.load(fh)
        except FileNotFoundError:
            if os.path.lexists(cfg.status_path):
                raise _StartRefused("status_unreadable")   # dangling link
            status = _MISSING
        except Exception:
            raise _StartRefused("status_unreadable")
        if status is not _MISSING:
            if first_activation:
                raise _StartRefused("state_conflict")      # status without its DB
            if not isinstance(status, dict):
                raise _StartRefused("status_unreadable")
            if status.get("stopped_reason"):
                raise _StartRefused("status_stopped")
        os.makedirs(os.path.dirname(os.path.abspath(cfg.db_path)), exist_ok=True)
        conn = sqlite3.connect(cfg.db_path, isolation_level=None, check_same_thread=False, timeout=5.0)
        self._conn = conn
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA journal_size_limit=%d" % (64 * MIB))
        conn.execute("PRAGMA wal_autocheckpoint=1000")
        conn.executescript(SCHEMA)
        now_wall = cfg.wall_ns() / NS
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")
        refuse = None
        try:
            row = conn.execute("SELECT phase, T0, T_end, activation_deadline, stopped_reason FROM control "
                               "WHERE id=1").fetchone()
            if row is None:
                if first_activation:
                    conn.execute("INSERT INTO control(id, phase, activation_deadline) VALUES (1, 'pre_t0', ?)",
                                 (now_wall + cfg.pre_t0_days * 86400.0,))
                else:
                    refuse = "control_unreadable"
            else:
                refuse = control_problem(dict(zip(("phase", "T0", "T_end", "activation_deadline",
                                                   "stopped_reason"), row)), now_wall)
            if refuse is None and conn.execute("SELECT 1 FROM runs WHERE end_kind IS NULL LIMIT 1").fetchone():
                refuse = "unclean_previous_run"
            if refuse is None:
                self.boot_id = _read_boot_id(cfg.boot_id_path)
                cur = conn.execute("INSERT INTO runs(start_wall_ns, start_mono_ns, boot_id, pid, proc_nonce) "
                                   "VALUES (?,?,?,?,?)", (cfg.wall_ns(), cfg.mono_ns(), self.boot_id, self.pid,
                                                          self.proc_nonce))
                self.run_id = cur.lastrowid
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA synchronous=NORMAL")
        if refuse is not None:
            if refuse in ("no_takeover", "period_end", "unclean_previous_run"):
                self.stopped_reason = refuse
                self._persist_stop()
            raise _StartRefused(refuse)
        self._read_control()
        self.worker_beat = self.writer_beat = cfg.mono_ns()

    def start_threads(self) -> None:
        for name, fn in (("pdj-worker", self._worker_loop), ("pdj-writer", self._writer_loop),
                         ("pdj-watchdog", self._watchdog_loop)):
            th = threading.Thread(target=fn, name=name, daemon=True)
            th.start()
            self._threads.append(th)

    def shutdown(self, reason: str = "shutdown", timeout_s: float = 2.0) -> None:
        """Ordered end within timeout_s (A5): stop intake -> drain worker -> flush writer -> confirm -> end_kind.

        Callable from any journal thread or the bot's shutdown path; the calling thread is not joined."""
        global _STOPPED
        with self._finish_lock:
            if self._finished:
                return
            self._finished = True
        deadline = time.monotonic() + timeout_s
        if reason != "shutdown":
            self.request_stop(reason)
        # Close intake under the producers' lock: a producer that already passed its check finishes its
        # append before this returns, and none can append afterwards (producers re-check under the lock).
        got = self.lock.acquire(timeout=max(0.0, deadline - time.monotonic()))
        got_ext = self.intake_lock.acquire(timeout=max(0.0, deadline - time.monotonic()))
        self.stopped = True
        _STOPPED = True
        self.closed = True
        if got_ext:
            self.intake_lock.release()
        if got:
            self.lock.release()
        if not (got and got_ext):
            self.counters["intake_close_timeout"] += 1
        self.intake_closed = got and got_ext
        self._halt.set()
        caller = threading.current_thread()
        fin = threading.Thread(target=self._finalize, args=(reason, deadline, caller), name="pdj-finalize",
                               daemon=True)
        fin.start()
        fin.join(max(0.0, deadline - time.monotonic()))  # the caller never waits longer than timeout_s

    def _drained(self) -> bool:
        return (not self.stream and not self.events and self.priority.empty() and self._carry is None
                and not self._overflow)

    def _finalize(self, reason: str, deadline: float, caller) -> None:
        """Drain and confirm the end. Runs on its own thread; end_kind stays NULL unless everything held."""
        for th in self._threads:
            if th is not caller:
                th.join(max(0.0, deadline - time.monotonic()))
        if any(th.is_alive() and th is not caller for th in self._threads):
            self.counters["end_unconfirmed"] += 1
            return
        while self._ext_inflight and time.monotonic() < deadline:
            time.sleep(0.001)                      # settle external puts that started before the close
        while time.monotonic() < deadline:
            moved = self.worker_step()
            wrote = self.writer_step()
            if not moved and not wrote:
                break
        drained = self._drained() and not self._ext_inflight
        if self.stopped_reason is not None:
            self._persist_stop()
        clean = (reason in ("shutdown", "period_end") and not _FAULT and not self.data_loss
                 and self.stopped_reason in (None, "period_end"))
        confirmed = clean or self.stop_persisted
        if not (drained and confirmed and self.intake_closed) or time.monotonic() > deadline:
            self.counters["end_unconfirmed"] += 1
            return  # leave end_kind NULL: the next start refuses (unclean_previous_run)
        conn = self._conn
        try:
            conn.execute("PRAGMA busy_timeout=%d" % max(0, int((deadline - time.monotonic()) * 1000)))
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute("UPDATE runs SET end_kind=?, end_reason=?, fault_at=COALESCE(fault_at, ?) "
                             "WHERE run_id=?", ("clean" if clean else "fault", self.stopped_reason or reason,
                                                self.cfg.wall_ns() if _FAULT else None, self.run_id))
                if time.monotonic() > deadline:
                    raise TimeoutError("end confirmation past deadline")
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            if time.monotonic() > deadline:
                # COMMIT itself returned late: withdraw the confirmation (best effort; a crash in between
                # leaves a truthful end_kind because drained and confirmed were already established).
                conn.execute("UPDATE runs SET end_kind=NULL, end_reason='late_commit' WHERE run_id=?",
                             (self.run_id,))
                self.counters["end_unconfirmed"] += 1
        except Exception:
            self.counters["end_write_error"] += 1

    def request_stop(self, reason: str) -> None:
        """Flags only: safe on bot threads (no I/O, no SQL, no log). Persistence runs on journal threads."""
        global _STOPPED
        self.stopped = True
        _STOPPED = True
        if self.stopped_reason is None:
            self.stopped_reason = reason

    def stop(self, reason: str) -> None:
        """Journal-thread stop: request + persist."""
        self.request_stop(reason)
        self._persist_stop()

    def _persist_stop(self) -> None:
        if self.stop_persisted or self.stopped_reason is None:
            return
        cfg, reason = self.cfg, self.stopped_reason
        marker_ok = False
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
            marker_ok = _fsync_dir(cfg.stopped_marker)
        except FileExistsError:
            try:
                fd = os.open(cfg.stopped_marker, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                marker_ok = _fsync_dir(cfg.stopped_marker)
            except Exception:
                self.counters["marker_error"] += 1
        except Exception:
            self.counters["marker_error"] += 1
        if not marker_ok:
            self.counters["marker_unconfirmed"] += 1
        try:
            if self._conn is not None:
                self._conn.execute("UPDATE control SET stopped_reason=COALESCE(stopped_reason, ?), "
                                   "stopped_at=COALESCE(stopped_at, ?) WHERE id=1", (reason, cfg.wall_ns() / NS))
        except Exception:
            self.counters["control_error"] += 1
        try:
            self._write_status()
        except Exception:
            self.counters["status_error"] += 1
        try:
            if cfg.log:
                cfg.log(f"[DECISION_JOURNAL] stopped reason={reason}")
        except Exception:
            pass
        self.stop_persisted = marker_ok

    def _fault(self, reason: str) -> None:
        global _FAULT, _FAULT_COUNT
        _FAULT = True
        _FAULT_COUNT += 1
        self.request_stop(reason)

    # ── producers (bot threads: flags only on failure) ────────────────────────────────────────────────────
    def ingest(self, sym, bid, ask, bq, aq, qty_present, src) -> None:
        if self.stopped:
            return
        if not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return
        try:
            if self.stopped:
                return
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

    def mark(self, kind: str, sym, ref: Optional[dict] = None) -> tuple:
        """Insert a mark into the tick stream. Returns (mono_ns, inserted); scalars of ref are copied under
        the lock so later caller mutations cannot change the frozen snapshot."""
        if self.stopped:
            return self.cfg.mono_ns(), False
        if not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return self.cfg.mono_ns(), False
        try:
            mono = self.cfg.mono_ns()
            if self.stopped or self.n_marks >= MARK_CAP:
                inserted = False
            else:
                self.seq += 1
                self.stream.append((self.seq, MARK, kind, sym, mono, self.cfg.wall_ns(), self.drops[sym],
                                    dict(ref) if ref else None))
                self.n_marks += 1
                inserted = True
        finally:
            self.lock.release()
        if not inserted and not self.stopped:
            self.request_stop("marker_overflow")
        return mono, inserted

    def put_event(self, kind: str, payload: dict) -> None:
        if self.stopped:
            return
        if not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return
        overflow = False
        try:
            if self.stopped:
                return
            if len(self.events) >= EVENT_CAP:
                overflow = True
            else:
                self.events.append((self.cfg.mono_ns(), kind, payload))
        finally:
            self.lock.release()
        if overflow:
            self.request_stop("event_overflow")

    def put_priority(self, table: str, row: dict, internal: bool = False) -> bool:
        """Non-blocking priority-queue insert (A0 bod 5); loss = stopped.

        After stop, external producers may only add health rows; the worker (internal=True) still hands over
        items it accepted before the stop so the writer can finish them (A5)."""
        if internal:
            if self._overflow:                        # keep FIFO once overflow started
                self._overflow.append((table, row))
                return True
        else:
            # External producers (executor research_close, watchdog health) use a separate intake lock that only
            # shutdown also takes, never blocking: a collision while intake is open is a recorded loss.
            # Register the in-flight put BEFORE checking `closed`; the finalizer waits for this list to empty
            # after setting `closed`, so every outcome (insert or recorded loss) is settled before end_kind.
            self._ext_inflight.append(1)
            try:
                if self.closed or (self.stopped and table != "health"):
                    return False
                if not self.intake_lock.acquire(blocking=False):
                    # the put began while intake was open, so a failed acquire is a loss even if close won
                    self.data_loss = True
                    self.request_stop("intake_collision")
                    return False
                try:
                    if self.closed or (self.stopped and table != "health"):
                        return False
                    self.priority.put_nowait((table, row))
                    return True
                except queue.Full:
                    self.data_loss = True
                    self.request_stop("priority_overflow")
                    return False
                finally:
                    self.intake_lock.release()
            finally:
                self._ext_inflight.pop()
        try:
            self.priority.put_nowait((table, row))
            return True
        except queue.Full:
            self.request_stop("priority_overflow")
            if internal:
                self._overflow.append((table, row))   # kept for the writer, nothing accepted is dropped
                return True
            self.data_loss = True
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
        seq, _, kind, sym, mono, _wall, drops, ref = m
        st = self._sym(sym)
        st.note_item(mono, drops)
        if kind == "boundary":
            ref = ref or {}
            frozen_ok = not (self.stopped or _FAULT)
            feats = compute_boundary_features(st, mono, ref) if frozen_ok else None
            self.put_priority("snapshots", internal=True, row={
                "run_id": self.run_id, "attempt_seq": ref.get("attempt_seq"),
                "run_ref": f"{self.run_id}:{ref.get('attempt_seq')}", "symbol": sym, "boundary_seq": seq,
                "boundary_mono_ns": mono, "boundary_kind": ref.get("boundary_kind", "open"),
                "scoreable": 1 if frozen_ok else 0,
                "features": json.dumps(feats, sort_keys=True, allow_nan=False, default=str) if feats else None})

    def _process_event(self, ev: tuple) -> None:
        _mono, kind, payload = ev
        try:
            text = json.dumps(payload, sort_keys=True, allow_nan=False, default=str)
        except ValueError:
            text = json.dumps({"unserializable": True})
        if len(text.encode("utf-8")) > MAX_EVENT_BYTES:
            self.counters["event_truncated"] += 1
            text = json.dumps({"truncated": True, "trade_id": payload.get("trade_id")})
        self.put_priority("events", internal=True, row={"run_id": self.run_id, "kind": kind, "trade_id": payload.get("trade_id"),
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
        size = wal = 0
        for suffix in ("", "-wal", "-shm"):
            try:
                s = os.path.getsize(cfg.db_path + suffix)
            except FileNotFoundError:
                if suffix == "":
                    return "disk_measure_error"
                s = 0
            except OSError:
                return "disk_measure_error"
            size += s
            if suffix == "-wal":
                wal = s
        if wal > cfg.wal_blocked_bytes:
            return "wal_blocked"
        try:
            sv = (cfg.statvfs or (lambda p: os.statvfs(os.path.dirname(os.path.abspath(p)))))(cfg.db_path)
            free = sv.f_bavail * sv.f_frsize
        except Exception:
            return "disk_skip"
        if size + 4 * u + cfg.wal_margin_bytes > cfg.db_limit_bytes:
            return "disk_skip"
        if free < cfg.free_reserve_bytes + 4 * u + cfg.wal_margin_bytes:
            return "disk_skip"
        return None

    @staticmethod
    def _freeze_row(row: dict) -> Optional[dict]:
        """Immutable copy of a row, or None when a buffer exceeds the batch limit.

        Buffers are exported through memoryview first; an exported bytearray cannot be resized, so the size
        checked is the size copied. No copy is made for an oversized buffer."""
        views = {}
        items = list(row.items())           # one snapshot: the checked values are the copied values
        try:
            total = 0
            for k, v in items:
                if isinstance(v, (bytearray, memoryview)):
                    mv = memoryview(v)
                    views[k] = mv
                    total += mv.nbytes
                    if total > WRITER_BYTES:
                        return None
            return {k: views[k].tobytes() if k in views else v for k, v in items}
        finally:
            for mv in views.values():
                mv.release()

    @staticmethod
    def _row_bytes(row: dict) -> Optional[int]:
        """Real stored bytes; None for a value type the journal does not write."""
        n = 0
        for v in row.values():
            if isinstance(v, str):
                n += len(v.encode("utf-8"))
            elif isinstance(v, (bytes, bytearray, memoryview)):
                n += memoryview(v).nbytes
            elif v is None or isinstance(v, (int, float)):
                n += 8
            else:
                return None
        return n

    def writer_step(self) -> int:
        """One batch (<= 500 rows, <= 2 MiB of real bytes) after the A5 disk check. Returns rows written."""
        self._persist_stop()
        batch, nbytes = [], 0
        while len(batch) < WRITER_ROWS:
            if self._carry is not None:
                item, self._carry = self._carry, None
            else:
                try:
                    item = self.priority.get_nowait()   # older than anything in _overflow
                except queue.Empty:
                    if not self._overflow:
                        break
                    item = self._overflow.popleft()
            frozen = self._freeze_row(item[1])
            b = None if frozen is None else self._row_bytes(frozen)
            if frozen is not None:
                item = (item[0], frozen)
            if b is None or b > WRITER_BYTES:
                self.data_loss = True
                self.counters["row_too_large"] += 1
                self.stop("row_too_large")
                continue
            if batch and nbytes + b > WRITER_BYTES:
                self._carry = item
                break
            batch.append(item)
            nbytes += b
        self.writer_beat = self.cfg.mono_ns()
        if not batch:
            return 0
        bad = self._disk_ok(nbytes, len(batch))
        if bad:
            self.data_loss = True
            self.counters[bad] += 1
            self.stop(bad)
            return 0
        try:
            self._insert_batch(batch)
        except Exception:
            self.data_loss = True
            self.counters["db_error"] += 1
            self.stop("db_error")
            return 0
        return len(batch)

    def _insert_batch(self, batch) -> None:
        conn = self._conn
        conn.execute("BEGIN")
        try:
            for table, row in batch:
                cols = list(row.keys())
                verb = "INSERT OR IGNORE" if table in ("research_close", "snapshots") else "INSERT"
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
        if row is None:
            raise ValueError("control row missing")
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
        self._persist_stop()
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
                problem = control_problem(self.control, cfg.wall_ns() / NS)
            except Exception:
                self.counters["control_read_error"] += 1
                problem = "control_read_error"
            if problem == "period_end":
                self.shutdown("period_end")
                return
            if problem is not None and not self.stopped:
                self.stop(problem)
        if now - self._last_health >= 60 * NS:
            self._last_health = now
            self.put_priority("health", self.health_row())
            try:
                self._write_status()
                if cfg.log:
                    cfg.log(f"[DECISION_JOURNAL] run_id={self.run_id} stopped={self.stopped} "
                            f"reason={self.stopped_reason} fault={_FAULT} ticks_q={self.n_ticks} "
                            f"lag_s={self.worker_lag_s():.1f} drops={sum(self.drops.values())}")
            except Exception:
                self.counters["status_error"] += 1

    def _write_status(self) -> None:
        path = self.cfg.status_path
        data = {"pid": self.pid, "run_id": self.run_id, "stopped": self.stopped,
                "stopped_reason": self.stopped_reason, "fault": _FAULT, "counters": dict(self.counters)}
        fd, tmp = tempfile.mkstemp(prefix=".pdj_status.", dir=os.path.dirname(os.path.abspath(path)))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, sort_keys=True)
            os.replace(tmp, path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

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
    if _ENABLED:
        _LAST_PIPELINE_TICK = (time.monotonic_ns(), threading.get_ident())


def boundary(sym, ref: dict) -> Optional[dict]:
    """Boundary mark right before the entry anchor (A2). Returns research_ref for executor extra.

    collecting and boundary_mono_ns are read within the mark creation; the mark is inserted only while
    collecting, the mono reading happens either way (rev. 11/12). Exceptions are the caller's wrapper's job.
    """
    j = _JOURNAL
    if not _ENABLED or j is None:
        return None
    if _STOPPED or _FAULT or j.stopped:
        mono, inserted = j.cfg.mono_ns(), False
    else:
        mono, inserted = j.mark("boundary", sym, ref)
    return {"run_id": j.run_id, "attempt_seq": ref.get("attempt_seq"),
            "collecting": inserted, "boundary_mono_ns": mono}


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
        j.request_stop("hook_fault")


def register_executor_reader(fn: Callable[[], tuple]) -> None:
    j = _JOURNAL
    if j is not None:
        j.executor_reader = fn


def _reset_for_tests() -> None:
    global _ENABLED, _JOURNAL, _J, _FAULT, _FAULT_COUNT, _STOPPED, _LAST_PIPELINE_TICK
    _ENABLED, _JOURNAL, _J, _FAULT, _FAULT_COUNT, _STOPPED, _LAST_PIPELINE_TICK = (
        False, None, None, False, 0, True, None)
