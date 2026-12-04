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
import contextvars
import hashlib
import json
import math
import os
import queue
import shutil
import sqlite3
import struct
import tempfile
import threading
import time
import zlib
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
JOIN_CAP = 1_000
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
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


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
    __slots__ = ("ring", "gaps", "invalid_before", "last_seen_drops", "prev_mono", "seen", "first_mono")

    def __init__(self):
        self.ring: collections.deque = collections.deque()
        self.gaps: list = []                 # closed intervals [lo, hi] in mono ns
        self.invalid_before: int = -(1 << 62)
        self.last_seen_drops: int = 0
        self.prev_mono: Optional[int] = None
        self.seen: bool = False
        self.first_mono: Optional[int] = None

    def raise_invalid(self, mono: int) -> None:
        if mono > self.invalid_before:
            self.invalid_before = mono

    def note_item(self, mono: int, drops: int) -> Optional[tuple]:
        """Gap bookkeeping for a processed tick or mark of this symbol (A0 bod 4). Returns a new gap."""
        gap = None
        if not self.seen:
            self.seen = True
            self.first_mono = mono
            self.raise_invalid(mono if drops > 0 else mono - 1)
        elif drops > self.last_seen_drops:
            gap = (self.prev_mono, mono)
            if len(self.gaps) >= GAP_CAP:
                self.raise_invalid(mono)
            else:
                self.gaps.append(gap)
        self.last_seen_drops = max(self.last_seen_drops, drops)
        self.prev_mono = mono
        return gap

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


# ── A3/A4: label summary and position path (phase 1b) ──────────────────────────────────────────────────────
_SRC_CODE = {"binance_ws": 0, "binance_rest": 1, "coingecko": 2, "unknown": 3}
EPS_BPS = 1e-9
LABEL_DOWN_BPS = -10.0
LABEL_UP_BPS = 5.0
ANCHOR_MAX_NS = 50_000_000
PRE_NS = 5 * NS
LABEL_SPAN_NS = 60 * NS
LABEL_END_DELAY_NS = 61 * NS
RAW0_END_NS = 70 * NS
BUCKETS_END_NS = 300 * NS
HOLDBACK_NS = 30 * NS            # = worker_lag limit: a close arriving later than this is flagged close_late
PENDING_MAX = 100_000            # held-back ticks over all paths (memory cap)
PART_MAX = 4_096
PATH_RAW_MAX = 1024 * 1024
PATHS_RAW_MAX = 64 * 1024 * 1024
PATH_QUEUE_BYTES = 64 * 1024 * 1024
PATH_QUEUE_ITEMS = 2_000
MAX_ACTIVE_PATHS = 64
CROSS_LEVELS = (5, 10, 15, 20, 30, 40)
RAW_STRUCT = struct.Struct("<QqddB")          # seq, mono_ns, bid, ask, src_code (33 B)
BUCKET_STRUCT = struct.Struct("<idddddd")     # index, O, H, L, C mid, last bid, last ask


def drop_note_payload(table, trade_id, segment, part) -> str:
    return json.dumps({"dropped": 1, "part": part, "segment": segment, "table": table, "trade_id": trade_id},
                      sort_keys=True)


def side_sign_of(side) -> Optional[int]:
    s = str(side or "").upper()
    if s in ("BUY", "LONG"):
        return 1
    if s in ("SELL", "SHORT"):
        return -1
    return None


def anchor_problem(anchor: dict, entry_ts) -> Optional[str]:
    """A3: finite monotonic pair with 0 <= m1 - m0 <= 50 ms and exact wall match; None = confirmed anchor."""
    m0, m1, wall = anchor.get("m0"), anchor.get("m1"), anchor.get("entry_wall")
    if not (isinstance(m0, int) and isinstance(m1, int)) or isinstance(m0, bool) or isinstance(m1, bool):
        return "anchor_missing"
    if not 0 <= m1 - m0 <= ANCHOR_MAX_NS:
        return "anchor_uncertain"
    if not (_finite(wall) and _finite(entry_ts)) or entry_ts != wall:
        return "anchor_unconfirmed"
    return None


class _Label:
    """Running fast_bad summary (A0 bod 4, §B). Constant work per tick; never holds the tick list.

    Coverage (count, first/last, largest gap) uses every valid binance_ws tick of the whole window
    [m0 - 5 s, m1 + 60 s]; touches are evaluated only from m0."""

    def __init__(self, m0: int, m1: int, side_sign: int, entry_price: float):
        self.m0, self.m1, self.side, self.px = m0, m1, side_sign, entry_price
        self.lo, self.hi = m0 - PRE_NS, m1 + LABEL_SPAN_NS
        self.core_down = self.core_up = self.band_touch = False
        self.mixed = self.loss = False
        self.n = 0
        self.first = self.last = None
        self.max_gap = 0
        self.seq_min = self.seq_max = None
        self.digest = hashlib.sha256()
        self.unknown: Optional[str] = None

    def add(self, t: tuple) -> None:
        mono = t[T_MONO]
        if mono < self.lo or mono > self.hi:
            return
        self.digest.update(f"{t[T_SEQ]},{mono},{t[T_SRC]},{t[T_BID]!r},{t[T_ASK]!r}\n".encode("utf-8"))
        self.seq_min = t[T_SEQ] if self.seq_min is None else min(self.seq_min, t[T_SEQ])
        self.seq_max = t[T_SEQ] if self.seq_max is None else max(self.seq_max, t[T_SEQ])
        if t[T_SRC] != MODEL_SOURCE:
            self.mixed = True
            return
        if not tick_valid(t[T_BID], t[T_ASK]):
            return
        if self.last is not None:
            self.max_gap = max(self.max_gap, mono - self.last)
        if self.first is None:
            self.first = mono
        self.last = mono
        self.n += 1
        if mono < self.m0:
            return
        r = self.side * 1e4 * (_mid(t) / self.px - 1.0)
        touch_down, touch_up = r <= LABEL_DOWN_BPS + EPS_BPS, r >= LABEL_UP_BPS - EPS_BPS
        if not (touch_down or touch_up):
            return
        if self.m1 <= mono <= self.m0 + LABEL_SPAN_NS:
            self.core_down |= touch_down
            self.core_up |= touch_up
        else:                                   # [m0, m1) or (m0 + 60 s, m1 + 60 s]
            self.band_touch = True

    def result(self, fault_or_stopped: bool) -> tuple:
        """(label or None, unknown_reason or None) per §B, evaluated at label_end.

        Completeness = verified start (checked when the summary was created) + every loss gap reported since
        (self.loss); ring trimming after creation does not matter."""
        reason = self.unknown
        if reason is None and fault_or_stopped:
            reason = "fault_or_stopped"
        if reason is None and self.loss:
            reason = "incomplete_window"
        if reason is None and self.mixed:
            reason = "mixed_source"
        if reason is None and (self.n == 0 or self.first > self.m0 + 5 * NS or self.last < self.m1 + 55 * NS
                               or self.max_gap > 5 * NS):
            reason = "coverage"
        if reason is None and self.band_touch:
            reason = "anchor_ambiguous"
        if reason is not None:
            return None, reason
        return (1 if (self.core_down and not self.core_up) else 0), None


class _Path:
    """Descriptive path of one opened position (A4)."""

    def __init__(self, trade_id: str, sym: str, attempt: dict, open_copy: dict, start_mono: int):
        anchor = attempt.get("anchor") or {}
        self.trade_id, self.sym = trade_id, sym
        self.attempt_seq = attempt.get("attempt_seq")
        self.problem = anchor_problem(anchor, open_copy.get("entry_ts"))
        self.anchor_ok = self.problem in (None, "anchor_unconfirmed")   # usable times for the description
        self.m0 = anchor.get("m0") if self.anchor_ok else None
        self.m1 = anchor.get("m1") if self.anchor_ok else None
        self.base = self.m1 if self.anchor_ok else start_mono       # schedule base when the anchor is unusable
        self.side = side_sign_of(open_copy.get("side"))
        self.px = open_copy.get("entry_price")
        hold = open_copy.get("effective_hold_s")
        self.hold_ns = int(float(hold) * NS) if _finite(hold) and hold > 0 else 0
        self.start_lost = self.problem is not None
        self.raw = bytearray()
        self.raw_truncated = False
        self.pending: collections.deque = collections.deque()   # valid ws ticks held back HOLDBACK_NS
        self.buckets: dict = {}
        self.buckets10: dict = {}
        self.cross: dict = {}
        self.exec_60s = None
        self.close_mono: Optional[int] = None
        self.close: Optional[dict] = None
        self.close_late = False
        self.pending_overflow = False
        self.last_committed = None
        self.label: Optional[_Label] = None
        self.label_done = False
        self.raw0_done = False
        self.due_marked: set = set()


def _pack_raw_parts(raw: bytes) -> list:
    parts = []
    step = PART_MAX * RAW_STRUCT.size
    for i in range(0, len(raw), step):
        chunk = bytes(raw[i:i + step])
        n = len(chunk) // RAW_STRUCT.size
        parts.append({"segment": "raw0", "part": i // step, "n": n,
                      "seq_min": RAW_STRUCT.unpack_from(chunk, 0)[0],
                      "seq_max": RAW_STRUCT.unpack_from(chunk, (n - 1) * RAW_STRUCT.size)[0],
                      "sha256": hashlib.sha256(chunk).hexdigest(), "data": zlib.compress(chunk, 6)})
    return parts


def _pack_bucket_parts(kind: str, store: dict) -> list:
    elems = [(idx, *store[idx]) for idx in sorted(store)]
    parts = []
    for i in range(0, len(elems), PART_MAX):
        chunk = elems[i:i + PART_MAX]
        raw = b"".join(BUCKET_STRUCT.pack(e[0], e[1], e[2], e[3], e[4], e[5], e[6]) for e in chunk)
        parts.append({"segment": kind, "part": i // PART_MAX, "n": len(chunk),
                      "seq_min": min(e[7] for e in chunk), "seq_max": max(e[8] for e in chunk),
                      "sha256": hashlib.sha256(raw).hexdigest(), "data": zlib.compress(raw, 6)})
    return parts


def _bucket_add(store: dict, idx: int, t: tuple) -> None:
    """Bucket = [O, H, L, C mid, last bid, last ask, seq_first, seq_last]."""
    m = _mid(t)
    b = store.get(idx)
    if b is None:
        store[idx] = [m, m, m, m, t[T_BID], t[T_ASK], t[T_SEQ], t[T_SEQ]]
    else:
        b[1] = max(b[1], m)
        b[2] = min(b[2], m)
        b[3], b[4], b[5], b[7] = m, t[T_BID], t[T_ASK], t[T_SEQ]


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
CREATE TABLE IF NOT EXISTS paths(run_id INTEGER, trade_id TEXT, symbol TEXT, attempt_seq INTEGER,
  path_refused TEXT, start_lost INTEGER, anchor_problem TEXT, PRIMARY KEY(run_id, trade_id));
CREATE TABLE IF NOT EXISTS labels(run_id INTEGER, trade_id TEXT, label INTEGER, label_unknown TEXT,
  label_ticks_n INTEGER, seq_min INTEGER, seq_max INTEGER, label_digest TEXT, PRIMARY KEY(run_id, trade_id));
CREATE TABLE IF NOT EXISTS path_complete(run_id INTEGER, trade_id TEXT, completed INTEGER, crossings TEXT,
  exec_60s TEXT, expected_parts TEXT, raw_truncated INTEGER, close_late INTEGER, pending_overflow INTEGER,
  end_reason TEXT,
  PRIMARY KEY(run_id, trade_id));
CREATE TABLE IF NOT EXISTS path_parts(run_id INTEGER, trade_id TEXT, segment TEXT, part INTEGER, n INTEGER,
  seq_min INTEGER, seq_max INTEGER, sha256 TEXT, data BLOB, PRIMARY KEY(run_id, trade_id, segment, part));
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


def _expected_columns() -> dict:
    mem = sqlite3.connect(":memory:")
    try:
        mem.executescript(SCHEMA)
        return {t: [r[1] for r in mem.execute(f"PRAGMA table_info({t})")]
                for (t,) in mem.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        mem.close()


def schema_mismatch(conn) -> bool:
    """True when an existing DB has a table whose columns differ from SCHEMA (A5: no in-place migration)."""
    for table, cols in _expected_columns().items():
        if [r[1] for r in conn.execute(f"PRAGMA table_info({table})")] != cols:
            return True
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
        self.attempt_by_tid: dict = {}
        self.open_by_tid: dict = {}
        self.pending_close: dict = {}
        self.paths: dict = {}
        self.done_tids: set = set()
        self.raw_total = 0
        self.pending_total = 0
        self.path_q: collections.deque = collections.deque()
        self.path_q_bytes = 0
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
        if not first_activation and schema_mismatch(conn):
            raise _StartRefused("schema_mismatch")    # checked before any PRAGMA/DDL: an older file stays untouched
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA journal_size_limit=%d" % (64 * MIB))
        conn.execute("PRAGMA wal_autocheckpoint=1000")
        if first_activation:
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
                and not self._overflow and not self.path_q)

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
        while time.monotonic() < deadline and self.worker_step():
            pass
        self.flush_orphan_paths("partial_shutdown")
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

    def mark(self, kind: str, sym, ref: Optional[dict] = None, cap: Optional[int] = None) -> tuple:
        """Insert a mark into the tick stream. Returns (mono_ns, inserted); scalars of ref are copied under
        the lock so later caller mutations cannot change the frozen snapshot. A cap below MARK_CAP marks an
        optional (audit) mark: when the queue is that full it is skipped and counted, the journal keeps going."""
        optional = cap is not None and cap < MARK_CAP
        cap = MARK_CAP if cap is None else cap
        if self.stopped:
            return self.cfg.mono_ns(), False
        if optional:
            if not self.lock.acquire(blocking=False):   # an audit mark never waits and never faults
                self.counters["late_mark_skipped"] += 1
                return self.cfg.mono_ns(), False
        elif not self.lock.acquire(timeout=LOCK_TIMEOUT_S):
            self._fault("lock_timeout")
            return self.cfg.mono_ns(), False
        try:
            mono = self.cfg.mono_ns()
            if self.stopped or self.n_marks >= cap:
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
            if optional:
                self.counters["late_mark_skipped"] += 1
            else:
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
        if self.paths and not self.stopped:
            self._schedule_due_marks()
        self.worker_beat = self.cfg.mono_ns()
        return len(items) + len(evs)

    def _sym(self, sym) -> _SymState:
        st = self.syms.get(sym)
        if st is None:
            st = self.syms[sym] = _SymState()
        return st

    def _process_tick(self, t: tuple) -> None:
        st = self._sym(t[T_SYM])
        gap = st.note_item(t[T_MONO], t[T_DROPS])
        if gap is not None:
            self._paths_on_gap(t[T_SYM], *gap)
        if not tick_valid(t[T_BID], t[T_ASK]):
            self.counters["invalid_tick"] += 1
        st.add_tick(t)
        if self.paths:
            self._paths_on_tick(t)

    def _process_mark(self, m: tuple) -> None:
        seq, _, kind, sym, mono, _wall, drops, ref = m
        st = self._sym(sym)
        gap = st.note_item(mono, drops)
        if gap is not None:
            self._paths_on_gap(sym, *gap)
        if kind in ("label_end", "path_due"):
            self._on_path_mark(kind, ref)
        elif kind == "boundary":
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
        self.put_priority("events", internal=True, row={
            "run_id": self.run_id, "kind": kind, "trade_id": payload.get("trade_id"),
            "run_ref": str(payload.get("run_ref")) if payload.get("run_ref") else None, "payload": text})
        if not (self.stopped or _FAULT):
            self._on_event(kind, payload)
            for d in (self.attempt_by_tid, self.open_by_tid, self.pending_close):
                while len(d) > JOIN_CAP:
                    d.pop(next(iter(d)))
                    self.counters["join_evicted"] += 1

    # ── A3/A4 joins, label, path (phase 1b) ───────────────────────────────────────────────────────────────
    def _on_event(self, kind: str, payload: dict) -> None:
        """Join attempt result (anchor, trade_id) with the executor's open copy by trade_id (A3)."""
        tid = payload.get("trade_id")
        if kind == "attempt":
            if payload.get("status") == "opened" and tid:
                if tid in self.attempt_by_tid or tid in self.paths or tid in self.done_tids:
                    self.counters["duplicate_opened"] += 1
                    return
                self.attempt_by_tid[tid] = payload
                self._maybe_start_path(tid)
        elif kind == "open" and tid:
            if tid in self.open_by_tid or tid in self.paths or tid in self.done_tids:
                self.counters["duplicate_open_copy"] += 1
                return
            self.open_by_tid[tid] = payload
            self._maybe_start_path(tid)
        elif kind == "close" and tid:
            p = self.paths.get(tid)
            if p is None:
                self.pending_close[tid] = payload
            elif p.close is None:
                self._apply_close(p, payload)
                self._maybe_finish_path(p)

    def _apply_close(self, p: _Path, payload: dict) -> None:
        p.close = payload
        cm = payload.get("close_mono_ns")
        p.close_mono = cm if isinstance(cm, int) and not isinstance(cm, bool) else None
        if p.close_mono is None:
            p.close_late = True                      # close time unknown: close-dependent data is invalid
            return
        before = len(p.pending)
        p.pending = collections.deque(t for t in p.pending if t[T_MONO] <= p.close_mono)
        self.pending_total -= before - len(p.pending)
        if p.last_committed is not None and p.last_committed > p.close_mono and p.m1 is not None:
            # observations past the close were already committed: drop what lies wholly after it and flag the
            # bucket that straddles the close (close_late invalidates it for any reader)
            p.close_late = True
            rel = p.close_mono - p.m1
            p.cross = {k: v for k, v in p.cross.items() if v["rel_ns"] <= rel}
            p.buckets = {i: b for i, b in p.buckets.items() if i * NS <= rel}
            p.buckets10 = {i: b for i, b in p.buckets10.items() if i * 10 * NS <= rel}

    def _maybe_start_path(self, tid: str) -> None:
        att, opn = self.attempt_by_tid.get(tid), self.open_by_tid.get(tid)
        if att is None or opn is None:
            return
        del self.attempt_by_tid[tid], self.open_by_tid[tid]
        sym = opn.get("symbol")
        if len(self.paths) >= MAX_ACTIVE_PATHS:
            self.counters["path_refused_capacity"] += 1
            self.done_tids.add(tid)
            self.put_priority("paths", {"run_id": self.run_id, "trade_id": tid, "symbol": sym,
                                        "attempt_seq": att.get("attempt_seq"), "path_refused": "capacity"},
                              internal=True)
            return
        p = _Path(tid, sym, att, opn, self.cfg.mono_ns())
        st = self._sym(sym)
        close = self.pending_close.pop(tid, None)
        if close is not None:
            self._apply_close(p, close)              # known close applies before the ring backfill
        label_ok = p.anchor_ok and p.side is not None and _finite(p.px) and p.px > 0
        if label_ok:
            w0 = p.m0 - PRE_NS
            if (st.first_mono is None or st.first_mono > w0          # no observation documents the window start
                    or not w0 > st.invalid_before or not st.window_complete(w0, self._now_stream(sym))):
                p.start_lost = True
            p.label = _Label(p.m0, p.m1, p.side, p.px)
            p.label.unknown = p.problem or ("start_lost" if p.start_lost else None)
            for t in st.ring:                      # backfill from entry_m0 - 5 s (A4 zpětný start)
                if t[T_MONO] >= p.m0 - PRE_NS:
                    self._path_tick(p, t)
        else:
            p.start_lost = True
            p.label_done = p.raw0_done = True        # nothing to wait for; only close or hold_end remain
            self._put_label_row(p, None, p.problem or "label_inputs_missing", None)
        self.paths[tid] = p
        self.put_priority("paths", {"run_id": self.run_id, "trade_id": tid, "symbol": sym,
                                    "attempt_seq": p.attempt_seq, "start_lost": int(p.start_lost),
                                    "anchor_problem": p.problem}, internal=True)

    def _now_stream(self, sym) -> int:
        st = self.syms.get(sym)
        return st.prev_mono if st is not None and st.prev_mono is not None else self.cfg.mono_ns()

    def _path_tick(self, p: _Path, t: tuple) -> None:
        if p.label is not None and not p.label_done:
            p.label.add(t)
        if p.m1 is None:
            return
        if not p.raw0_done and p.m0 - PRE_NS <= t[T_MONO] <= p.m1 + RAW0_END_NS and not p.raw_truncated:
            if len(p.raw) + RAW_STRUCT.size > PATH_RAW_MAX or self.raw_total + RAW_STRUCT.size > PATHS_RAW_MAX:
                p.raw_truncated = True
                self.counters["raw_truncated"] += 1
            else:
                bid = float(t[T_BID]) if _finite(t[T_BID]) else math.nan
                ask = float(t[T_ASK]) if _finite(t[T_ASK]) else math.nan
                p.raw += RAW_STRUCT.pack(t[T_SEQ], t[T_MONO], bid, ask, _SRC_CODE.get(t[T_SRC], 3))
                self.raw_total += RAW_STRUCT.size
        if t[T_SRC] != MODEL_SOURCE or not tick_valid(t[T_BID], t[T_ASK]):
            return
        rel = t[T_MONO] - p.m1
        if p.exec_60s is None and LABEL_SPAN_NS < rel <= LABEL_SPAN_NS + 5 * NS:
            p.exec_60s = {"seq": t[T_SEQ], "rel_ns": rel, "mid": _mid(t)}   # independent of the close
        if p.close_mono is not None and t[T_MONO] > p.close_mono:
            return
        p.pending.append(t)
        self.pending_total += 1
        while p.pending:
            due = p.pending[0][T_MONO] <= t[T_MONO] - HOLDBACK_NS
            if not due and self.pending_total <= PENDING_MAX:
                break
            if not due:                              # removed before its holdback expired
                p.pending_overflow = True
                self.counters["pending_overflow"] += 1
            self.pending_total -= 1
            self._commit_tick(p, p.pending.popleft())

    def _commit_tick(self, p: _Path, t: tuple) -> None:
        """Buckets and first crossings, applied only HOLDBACK_NS after the tick (so a close can still cut it)."""
        p.last_committed = t[T_MONO]
        rel = t[T_MONO] - p.m1
        if RAW0_END_NS <= rel < BUCKETS_END_NS:
            _bucket_add(p.buckets, rel // NS, t)
        elif rel >= BUCKETS_END_NS and (p.hold_ns <= 0 or rel <= p.hold_ns):
            _bucket_add(p.buckets10, rel // (10 * NS), t)
        if rel >= 0 and p.side is not None and _finite(p.px) and p.px > 0:
            r = p.side * 1e4 * (_mid(t) / p.px - 1.0)
            for lvl in CROSS_LEVELS:
                for sgn, key in ((1, f"+{lvl}"), (-1, f"-{lvl}")):
                    if key not in p.cross and sgn * r >= lvl - EPS_BPS:
                        p.cross[key] = {"seq": t[T_SEQ], "rel_ns": rel}

    def _paths_on_tick(self, t: tuple) -> None:
        for p in self.paths.values():
            if p.sym == t[T_SYM]:
                self._path_tick(p, t)

    def _paths_on_gap(self, sym, lo: int, hi: int) -> None:
        for p in self.paths.values():
            if p.sym == sym and p.label is not None and not p.label_done and lo <= p.label.hi and hi >= p.label.lo:
                p.label.loss = True

    def _schedule_due_marks(self) -> None:
        """Insert label_end / segment-end marks once monotonic time passes them (A0 bod 2)."""
        now = self.cfg.mono_ns()
        for p in list(self.paths.values()):
            stages = [("hold_end", p.base + max(p.hold_ns, BUCKETS_END_NS) + 60 * NS)]
            if p.m1 is not None:
                stages += [("label_end", p.m1 + LABEL_END_DELAY_NS), ("raw0_end", p.m1 + RAW0_END_NS + NS)]
            for stage, due in stages:
                if stage not in p.due_marked and now >= due:
                    _mono, inserted = self.mark("label_end" if stage == "label_end" else "path_due", p.sym,
                                                {"trade_id": p.trade_id, "stage": stage})
                    if inserted:
                        p.due_marked.add(stage)

    def _on_path_mark(self, kind: str, ref: dict) -> None:
        p = self.paths.get((ref or {}).get("trade_id"))
        if p is None:
            return
        stage = ref.get("stage")
        if kind == "label_end" and not p.label_done:
            p.label_done = True
            label, why = p.label.result(self.stopped or _FAULT) if p.label else (None, "label_inputs_missing")
            self._put_label_row(p, label, why, p.label)   # the label is durable at label_end, not at close
        elif stage == "raw0_end":
            p.raw0_done = True
        elif stage == "hold_end" and p.close is None:
            p.close = {"end_reason": "no_close"}
        self._maybe_finish_path(p)

    def _put_label_row(self, p: _Path, label, why, lab: Optional[_Label]) -> None:
        self.put_priority("labels", {
            "run_id": self.run_id, "trade_id": p.trade_id, "label": label, "label_unknown": why,
            "label_ticks_n": lab.n if lab else None, "seq_min": lab.seq_min if lab else None,
            "seq_max": lab.seq_max if lab else None, "label_digest": lab.digest.hexdigest() if lab else None},
            internal=True)

    def _maybe_finish_path(self, p: _Path, forced: Optional[str] = None) -> None:
        if forced is None and not (p.label_done and p.raw0_done and p.close is not None):
            return
        self.paths.pop(p.trade_id, None)
        self.done_tids.add(p.trade_id)
        self.raw_total -= len(p.raw)
        if forced is not None and not p.label_done:
            self._put_label_row(p, None, forced, p.label)
        while p.pending:
            self.pending_total -= 1
            self._commit_tick(p, p.pending.popleft())
        parts = []
        if p.raw:
            parts += _pack_raw_parts(p.raw)
        if p.buckets:
            parts += _pack_bucket_parts("buckets", p.buckets)
        if p.buckets10:
            parts += _pack_bucket_parts("buckets10", p.buckets10)
        expected = [{"segment": x["segment"], "part": x["part"], "n": x["n"], "sha256": x["sha256"]} for x in parts]
        for x in parts:
            self._put_path_item("path_parts", {"run_id": self.run_id, "trade_id": p.trade_id, **x})
        # completion row goes last through the same FIFO path queue: it can only be committed after every part
        # (or its drop note, which travels on the priority queue) and is itself the atomic "completed" marker.
        self._put_path_item("path_complete", {
            "run_id": self.run_id, "trade_id": p.trade_id, "completed": 0 if forced else 1,
            "crossings": json.dumps(p.cross, sort_keys=True), "exec_60s": json.dumps(p.exec_60s),
            "expected_parts": json.dumps(expected), "raw_truncated": int(p.raw_truncated),
            "close_late": int(p.close_late), "pending_overflow": int(p.pending_overflow),
            "end_reason": forced or (p.close or {}).get("end_reason") or (p.close or {}).get("exit_reason")})

    def _put_path_item(self, table: str, row: dict) -> None:
        """Path queue (A0 bod 5): bounded by 64 MiB / 2000 items, dropped before the priority queue."""
        size = self._row_bytes(row) or 0
        if len(self.path_q) >= PATH_QUEUE_ITEMS or self.path_q_bytes + size > PATH_QUEUE_BYTES:
            self.counters["path_item_dropped"] += 1
            self.put_priority("notes", {"run_id": self.run_id, "kind": "path_item_dropped",
                                        "payload": drop_note_payload(table, row.get("trade_id"), row.get("segment"),
                                                                     row.get("part"))}, internal=True)
            return
        self.path_q.append((table, row, size))
        self.path_q_bytes += size

    def flush_orphan_paths(self, reason: str) -> None:
        """Clean restart / shutdown: orphan paths are written as completed=0 with unknown labels (A5)."""
        for p in list(self.paths.values()):
            self._maybe_finish_path(p, forced=reason)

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
            if cfg.statvfs is not None:
                sv = cfg.statvfs(cfg.db_path)
                free = sv.f_bavail * sv.f_frsize
            else:   # shutil.disk_usage().free == f_bavail * f_frsize on POSIX; also works on Windows
                free = shutil.disk_usage(os.path.dirname(os.path.abspath(cfg.db_path))).free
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
                    if self._overflow:
                        item = self._overflow.popleft()
                    elif self.path_q:                   # path items only after all priority rows (A0 bod 5)
                        table, row, size = self.path_q.popleft()
                        self.path_q_bytes -= size
                        item = (table, row)
                    else:
                        break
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

    def _parts_accounted(self, conn, row: dict) -> int:
        """1 only if every expected part is stored or has a durable drop note (checked in the same transaction)."""
        for e in json.loads(row["expected_parts"]):
            if conn.execute("SELECT 1 FROM path_parts WHERE run_id=? AND trade_id=? AND segment=? AND part=?",
                            (row["run_id"], row["trade_id"], e["segment"], e["part"])).fetchone():
                continue
            if conn.execute("SELECT 1 FROM notes WHERE run_id=? AND kind='path_item_dropped' AND payload=?",
                            (row["run_id"], drop_note_payload("path_parts", row["trade_id"], e["segment"],
                                                              e["part"]))).fetchone():
                continue
            self.counters["completion_unaccounted"] += 1
            return 0
        return 1

    def _insert_batch(self, batch) -> None:
        conn = self._conn
        conn.execute("BEGIN")
        try:
            for table, row in batch:
                if table == "path_complete" and row.get("completed") == 1:
                    row = dict(row, completed=self._parts_accounted(conn, row))
                cols = list(row.keys())
                verb = "INSERT OR IGNORE" if table in ("research_close", "snapshots", "paths", "labels", "path_parts", "path_complete") else "INSERT"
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


# ── phase 2a: runtime activation and hook entry points (called only from wrapped hooks in bot files) ────
def put_attempt(payload: dict) -> None:
    j = _JOURNAL
    if _ENABLED and j is not None and not j.stopped:
        j.put_event("attempt", payload)


def put_open(copy: dict) -> None:
    j = _JOURNAL
    if _ENABLED and j is not None and not j.stopped:
        j.put_event("open", copy)


def put_close(payload: dict) -> None:
    j = _JOURNAL
    if _ENABLED and j is not None and not j.stopped:
        j.put_event("close", payload)


def _install_sigterm(j: "DecisionJournal") -> bool:
    """A5 end on SIGTERM (<= 2 s), then the previous disposition runs as before. Main thread only (False
    elsewhere: the caller stops collecting). A repeated SIGTERM during the end starts no second shutdown;
    the first handler still chains the previous disposition once."""
    import signal
    if threading.current_thread() is not threading.main_thread():
        return False
    try:
        prev = signal.getsignal(signal.SIGTERM)
        fired = []

        def _on_sigterm(signum, frame):
            if fired:
                return
            fired.append(1)
            try:
                j.shutdown("shutdown", timeout_s=2.0)
            except Exception:
                pass
            try:
                signal.signal(signal.SIGTERM, prev if prev is not None else signal.SIG_DFL)
            except Exception:
                pass
            if callable(prev):
                prev(signum, frame)
            else:
                os.kill(os.getpid(), signal.SIGTERM)

        signal.signal(signal.SIGTERM, _on_sigterm)
        return True
    except Exception:
        return False


def activate_runtime() -> Optional["DecisionJournal"]:
    """Activation from p0_8_plus_live_pipeline.start_live_pipeline_thread (once per process, flag on only):
    start the journal, install the SIGTERM end, then register the executor counter reader and pre-bind the
    market_stream ingest hook. Without the SIGTERM handler (not the main thread) collection stops before the
    first tick is taken."""
    import logging
    j = activate(JournalConfig(log=logging.getLogger("paper_decision_journal").warning))
    if j is None or j.stopped:
        return j
    try:  # the executor's research fields must be live (import, identity and nonce succeeded at its import)
        from src.services import paper_trade_executor as _ex
        ready = _ex._PDJ_ON is True and _ex._PDJ_NONCE is not None
    except Exception:
        ready = False
    if not ready:
        j.shutdown("executor_not_ready")
        return j
    if not _install_sigterm(j):
        j.counters["sigterm_handler_missing"] += 1
        j.shutdown("sigterm_handler_missing")
        return j
    try:
        register_executor_reader(_ex._pdj_counters)
        from src.services import market_stream as _ms
        _ms._J_FAULT = hook_fault
        _ms._J = j.ingest
    except Exception:
        hook_fault()
    return j


# ── phase 2b: audit hooks (rejected attempts, evaluator counters, learning reason, stop move) ────────────
# Everything here is passive: scalars into per-call collectors or the event queue, no lock held by the bot,
# no I/O, no return value the bot uses. B needs none of it (design A2: audit only).
EVAL_CTX: "contextvars.ContextVar[Optional[dict]]" = contextvars.ContextVar("paper_decision_journal_eval",
                                                                           default=None)
EVAL_COUNTERS = ("insufficient_candles", "generator_error", "router_error")
LEARNING_CAP = 256


def scalar(v):
    """JSON-safe scalar or None (finite numbers, bool, str up to 200 chars)."""
    if v is None or type(v) is bool:
        return v
    if type(v) is int:
        return v if -2 ** 63 <= v < 2 ** 63 else None
    if type(v) is float:
        return v if math.isfinite(v) else None
    if type(v) is str:
        return v[:200]
    return None


def eval_begin() -> tuple:
    """run_live_tick around evaluate_symbol (A2): fresh collector for this one call. Returns (coll, token)."""
    if not _ENABLED:
        return None, None
    coll = {"counters": dict.fromkeys(EVAL_COUNTERS, 0), "learning": {}, "learning_dropped": 0}
    return coll, EVAL_CTX.set(coll)


def eval_reset(token) -> None:
    if token is not None:
        EVAL_CTX.reset(token)


def eval_count(name: str) -> None:
    """Passive evaluator counter; only the active run_live_tick collector counts (shadow loop: no-op)."""
    coll = EVAL_CTX.get()
    if coll is not None:
        c = coll["counters"]
        c[name] = c.get(name, 0) + 1


def note_learning(signal_id, action_before_budget, budget_reason, allowed) -> None:
    """paper_source_learning.evaluate, right before its return (A2): scalars into the active collector."""
    coll = EVAL_CTX.get()
    if coll is None:
        return
    lr = coll["learning"]
    if type(signal_id) is not str or signal_id in lr or len(lr) >= LEARNING_CAP:
        coll["learning_dropped"] += 1
        return
    lr[signal_id] = {"action_before_budget": scalar(action_before_budget), "budget_reason": scalar(budget_reason),
                     "allowed": allowed if type(allowed) is bool else None}


def take_learning(coll, signal_id) -> Optional[dict]:
    """The attempt takes the record with its own signal_id from its own call, once."""
    if coll is None:
        return None
    rec = coll["learning"].pop(signal_id, None) if type(signal_id) is str else None
    return rec if rec is not None else {"status": "learning_not_recorded"}


def put_eval(symbol, coll, error) -> None:
    """One event per evaluate_symbol call, only when something happened before any candidate returned."""
    j = _JOURNAL
    if coll is None or not _ENABLED or j is None or j.stopped:
        return
    if error is None and not any(coll["counters"].values()) and not coll["learning_dropped"]:
        return
    j.put_event("eval", {"symbol": scalar(symbol), "counters": dict(coll["counters"]), "error": scalar(error),
                         "learning_dropped": coll["learning_dropped"]})


def boundary_late(sym, ref: dict) -> Optional[int]:
    """Late boundary of a rejected attempt (A2, boundary_kind=late): optional mark, features audit only."""
    j = _JOURNAL
    if not _ENABLED or j is None or _STOPPED or _FAULT or j.stopped:
        return None
    r = dict(ref)
    r["boundary_kind"] = "late"
    mono, inserted = j.mark("boundary", sym, r, cap=MARK_CAP // 2)   # never the open boundary's room
    return mono if inserted else None


def put_stop_move(payload: dict) -> None:
    j = _JOURNAL
    if _ENABLED and j is not None and not j.stopped:
        j.put_event("stop_move", payload)
