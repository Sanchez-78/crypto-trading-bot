"""B evaluation of the decision journal (design rev. 16 §B, Codex phase-3 plan 3a).

Offline: reads only a verified export archive (pdj_export layout) and, for `evaluate`, the frozen fit
parameters. It never opens a live DB: every SQLite file is opened `mode=ro` with `PRAGMA query_only=ON`.

  python scripts/research/pdj_evaluate.py fit      --archive <train_archive> --T0 <unix> --out params.json
  python scripts/research/pdj_evaluate.py evaluate --archive <final_archive> --params params.json \
      --params-sha256 <fingerprint stored before TEST> --out result.json

Financial metrics are exact (fractions.Fraction of the reconciled floats); only the model score uses floats.
Every failed precondition raises Insufficient(reason) -> verdict INSUFFICIENT_DATA with that reason.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Dict, List, Optional, Tuple

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

SOURCES = frozenset({"trend_cost_aware_paper_probe_v2", "volatility_breakout_paper_probe_v2",
                     "sideways_mean_reversion_paper_probe_v2"})
RDE = "P0_8_PLUS_EVIDENCE_COLLECTION"
NS = 1_000_000_000
MIN_NS = 60 * NS
HOUR_NS = 3600 * NS
DAY_S = 86_400
DAY_NS = DAY_S * NS
TEST_DAYS = 28
INSUFFICIENT = "INSUFFICIENT_DATA"

CONT = ("spread_bps", "ret_side_10", "ret_side_30", "ret_side_60", "vol_60s", "vol_180s", "range_60s_bps",
        "ticks_60s", "obi_side", "drift_since_signal_bps", "gross_expected_move_bps", "uncertainty_buffer_bps")
IMPUTABLE = ("obi_side", "vol_60s", "vol_180s")
CATS = {"side": "BUY", "learning_source": "trend_cost_aware_paper_probe_v2", "regime": "BEAR_TREND"}
C_REG = 1.0
B_REPLICAS = 2000
SEED = 7


class Insufficient(Exception):
    """Any unmet precondition of §B; the message is the reported reason."""


def need(cond: bool, reason: str) -> None:
    if not cond:
        raise Insufficient(reason)


def is_int(v) -> bool:
    return type(v) is int


def finite(v) -> bool:
    return type(v) in (int, float) and not isinstance(v, bool) and math.isfinite(v)


# ── archive (pdj_export layout) ──────────────────────────────────────────────────────────────────────────
def ro_connect(path: str) -> sqlite3.Connection:
    from pathlib import Path
    for side in ("-wal", "-shm", "-journal"):
        need(not os.path.exists(path + side), "archive_db_sidecar_present:" + os.path.basename(path) + side)
    # immutable=1: SQLite reads exactly the hashed main file and never consults a WAL or rollback journal
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.execute("PRAGMA query_only=ON")
    return conn


@dataclass
class Read:
    """One read set: the JSON state copy and the close-journal copy."""
    json_pos: Dict[str, dict]
    closes: Dict[str, dict]

    def ids(self) -> set:
        return set(self.json_pos) | set(self.closes)


def load_json_state(path: str) -> Dict[str, dict]:
    with open(path, "rb") as fh:
        data = json.loads(fh.read().decode("utf-8"))
    need(isinstance(data, dict), "json_state_not_object")
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def load_closes(path: str) -> Dict[str, dict]:
    conn = ro_connect(path)
    try:
        out = {}
        for tid, ct, pos, stage, cache_done in conn.execute(
                "SELECT trade_id, closed_trade, position, stage, cache_done FROM paper_close_journal"):
            out[str(tid)] = {"closed_trade": json.loads(ct), "position": json.loads(pos), "stage": stage,
                             "cache_done": cache_done}
        return out
    finally:
        conn.close()


CACHE_COLS = ("trade_id", "entry_ts", "exit_ts", "pnl_usd", "pnl_pct", "outcome", "learning_source", "symbol")


def load_cache(path: str) -> Dict[str, dict]:
    conn = ro_connect(path)
    try:
        rows = conn.execute("SELECT %s FROM closed_trades" % ", ".join(CACHE_COLS)).fetchall()
        return {str(r[0]): dict(zip(CACHE_COLS, r)) for r in rows if r[0] is not None}
    finally:
        conn.close()


@dataclass
class Journal:
    """Decision-journal DB copy (taken after period_end for the final export)."""
    runs: Dict[int, dict] = field(default_factory=dict)
    health: List[dict] = field(default_factory=list)
    research_close: Dict[str, Tuple[dict, dict]] = field(default_factory=dict)
    snapshots: Dict[Tuple[int, str], dict] = field(default_factory=dict)
    attempts_opened: Dict[str, List[Tuple[int, dict]]] = field(default_factory=dict)
    opens: Dict[str, List[Tuple[int, dict]]] = field(default_factory=dict)
    labels: Dict[Tuple[int, str], dict] = field(default_factory=dict)


def load_journal(path: str) -> Journal:
    conn = ro_connect(path)
    j = Journal()
    try:
        for row in conn.execute("SELECT run_id, start_mono_ns, boot_id, pid, proc_nonce, end_kind FROM runs"):
            j.runs[row[0]] = dict(zip(("run_id", "start_mono_ns", "boot_id", "pid", "proc_nonce", "end_kind"), row))
        hcols = ("run_id", "wall_ns", "mono_ns", "boot_id", "fault", "stopped", "last_pipeline_tick_mono",
                 "last_pipeline_tick_thread", "paper_open_seq", "foreign_json_writes", "pid", "proc_nonce")
        j.health = sorted((dict(zip(hcols, r)) for r in conn.execute(
            "SELECT %s FROM health" % ", ".join(hcols))), key=lambda h: (h["mono_ns"] is None, h["mono_ns"] or 0))
        for tid, research, rc in conn.execute("SELECT trade_id, research, research_close FROM research_close"):
            j.research_close[str(tid)] = (json.loads(research), json.loads(rc))
        scols = ("run_id", "attempt_seq", "run_ref", "symbol", "boundary_mono_ns", "boundary_kind", "scoreable",
                 "features")
        for r in conn.execute("SELECT %s FROM snapshots" % ", ".join(scols)):
            s = dict(zip(scols, r))
            s["features"] = json.loads(s["features"]) if s["features"] else None
            j.snapshots[(s["run_id"], s["run_ref"])] = s
        for run_id, kind, tid, payload in conn.execute(
                "SELECT run_id, kind, trade_id, payload FROM events WHERE kind IN ('attempt', 'open') ORDER BY id"):
            p = json.loads(payload)
            if kind == "attempt" and p.get("status") == "opened" and tid:
                j.attempts_opened.setdefault(str(tid), []).append((run_id, p))
            elif kind == "open" and tid:
                j.opens.setdefault(str(tid), []).append((run_id, p))
        for r in conn.execute("SELECT run_id, trade_id, label, label_unknown FROM labels"):
            j.labels[(r[0], str(r[1]))] = {"label": r[2], "label_unknown": r[3]}
        return j
    finally:
        conn.close()


@dataclass
class Archive:
    meta: dict
    r1: Read
    r2: Optional[Read]
    cache: Dict[str, dict]
    journal: Journal


REQUIRED = {"train": ("meta.json", "R1/paper_open_positions.json", "R1/paper_open_positions.closes.sqlite",
                      "R1/cache.sqlite", "decision_journal.sqlite"),
            "final": ("meta.json", "R1/paper_open_positions.json", "R1/paper_open_positions.closes.sqlite",
                      "R1/cache.sqlite", "R2/paper_open_positions.json", "R2/paper_open_positions.closes.sqlite",
                      "decision_journal.sqlite")}


def load_archive(path: str, kind: str, verify_manifest: bool = True) -> Archive:
    """kind = 'train' or 'final'; every file read must be listed in the manifest with a matching hash."""
    if verify_manifest:
        verify_archive_manifest(path, REQUIRED[kind])
    with open(os.path.join(path, "meta.json"), "rb") as fh:
        meta = json.loads(fh.read().decode("utf-8"))
    r1 = Read(load_json_state(os.path.join(path, "R1", "paper_open_positions.json")),
              load_closes(os.path.join(path, "R1", "paper_open_positions.closes.sqlite")))
    need(meta.get("kind") == kind, "archive_kind_not_" + kind)
    r2 = None
    if kind == "final":
        r2 = Read(load_json_state(os.path.join(path, "R2", "paper_open_positions.json")),
                  load_closes(os.path.join(path, "R2", "paper_open_positions.closes.sqlite")))
    return Archive(meta, r1, r2, load_cache(os.path.join(path, "R1", "cache.sqlite")),
                   load_journal(os.path.join(path, "decision_journal.sqlite")))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_archive_manifest(path: str, required) -> None:
    """Every listed file must match and every file this evaluator reads must be listed."""
    man = os.path.join(path, "manifest.sha256")
    need(os.path.isfile(man), "archive_manifest_missing")
    listed = {}
    with open(man, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                digest, rel = line.rstrip("\n").split("  ", 1)
                listed[rel] = digest
    for rel in required:
        need(rel in listed, "archive_file_not_in_manifest:" + rel)
    for rel, digest in listed.items():
        need(sha256_file(os.path.join(path, rel)) == digest, "archive_hash_mismatch:" + rel)


# ── projection mapping (local_persistent_cache.save_closed_trade, design §B pnl_known) ──────────────────
def projection_of(closed_trade: dict) -> dict:
    """The values save_closed_trade writes for entry_ts, exit_ts, pnl_usd, pnl_pct and outcome."""
    from src.core.trade_metrics_contract import classify_outcome
    pnl_pct = closed_trade.get("pnl_pct") if closed_trade.get("pnl_pct") is not None \
        else closed_trade.get("net_pnl_pct")
    outcome = closed_trade.get("outcome")
    if outcome is None and pnl_pct is not None:
        outcome = classify_outcome(pnl_pct).value
    return {"entry_ts": closed_trade.get("entry_ts"), "exit_ts": closed_trade.get("exit_ts"),
            "pnl_usd": closed_trade.get("pnl_usd"), "pnl_pct": pnl_pct, "outcome": outcome}


def same_value(a, b) -> bool:
    """Exact equality including NULL vs value and type class (number vs text); no tolerance."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isfinite(a) and math.isfinite(b) and float(a) == float(b)
    return type(a) is type(b) and a == b


# ── main run identity and P1 / P3 / P4 ───────────────────────────────────────────────────────────────────
@dataclass
class Window:
    T0: float
    freeze: dict             # {"boot_id", "mono_ns", "wall"}
    test_start_mono: int
    t_end_mono: int

    @staticmethod
    def from_params(p: dict) -> "Window":
        return Window(p["T0"], p["freeze"], p["test_start_mono"], p["t_end_mono"])

    @property
    def test_wall(self) -> Tuple[float, float]:
        return self.T0 + 22 * DAY_S, self.T0 + 50 * DAY_S


def test_window(T0: float, freeze: dict) -> Tuple[int, int]:
    """TEST in monotonic time from the single UTC reading at freeze (§B rev. 11)."""
    need(is_int(freeze.get("mono_ns")) and finite(freeze.get("wall")), "freeze_invalid")
    start = freeze["mono_ns"] + int(round((T0 + 22 * DAY_S - freeze["wall"]) * NS))
    need(start - freeze["mono_ns"] >= 30 * MIN_NS, "test_start_too_close_to_freeze")
    return start, start + TEST_DAYS * DAY_NS


def research_of(tid: str, a: Archive) -> Tuple[Optional[dict], Optional[dict]]:
    """(research of the open, research_close) from any copy; JSON copies win for the open fields."""
    research = None
    for rd in (a.r1, a.r2):
        if rd is not None and isinstance(rd.json_pos.get(tid, {}).get("research"), dict):
            research = rd.json_pos[tid]["research"]
            break
    rc = a.journal.research_close.get(tid)
    if research is None and rc is not None and isinstance(rc[0], dict):
        research = rc[0]
    return research, (rc[1] if rc is not None else None)


def position_of(tid: str, a: Archive) -> Optional[dict]:
    for rd in (a.r1, a.r2):
        if rd is None:
            continue
        if tid in rd.json_pos:
            return rd.json_pos[tid]
        if tid in rd.closes:
            return rd.closes[tid]["position"]
    return None


def all_ids(a: Archive) -> set:
    return a.r1.ids() | (a.r2.ids() if a.r2 is not None else set())


def health_since_freeze(a: Archive, w: Window, until_mono: int) -> List[dict]:
    return [h for h in a.journal.health if h["boot_id"] == w.freeze["boot_id"] and is_int(h["mono_ns"])
            and w.freeze["mono_ns"] <= h["mono_ns"] <= until_mono]


def check_p1_p3(a: Archive, w: Window) -> dict:
    """P1 (same boot and process) and the P3 confirmation; returns the main run identity and H."""
    m = a.meta
    r1, r2 = m.get("reads", {}).get("R1", {}), m.get("reads", {}).get("R2", {})
    need(bool(r2) and a.r2 is not None, "r2_missing")
    t1, r2_start = r1.get("t1_mono"), r2.get("start_mono")
    need(is_int(t1) and is_int(r2_start), "read_times_missing")
    need(t1 >= w.t_end_mono + 2 * HOUR_NS, "t1_before_T_end_plus_2h")
    t_end_wall = w.T0 + 50 * DAY_S
    win_lo, win_hi = t_end_wall + 2 * 3600 + 5 * 60, t_end_wall + 2 * 3600 + 35 * 60
    need(finite(r1.get("start_wall")) and finite(r2.get("end_wall")), "read_walls_missing")
    need(win_lo <= r1["start_wall"] <= r2["end_wall"] <= win_hi, "final_export_outside_window")
    need(is_int(r1.get("end_mono")) and t1 <= r1["end_mono"] and r2_start >= r1["end_mono"] + 3 * MIN_NS,
         "R2_less_than_3_min_after_R1")
    boot = w.freeze["boot_id"]
    need(r1.get("boot_id") == boot and r2.get("boot_id") == boot, "P1_read_boot")
    s1, s2 = r1.get("systemctl") or {}, r2.get("systemctl") or {}
    need(s1 == s2 and is_int(s1.get("MainPID")) and is_int(s1.get("ExecMainStartTimestampMonotonic")),
         "P1_systemctl_changed")
    main_pid, start_ns = s1["MainPID"], s1["ExecMainStartTimestampMonotonic"] * 1000
    need(w.freeze["mono_ns"] > start_ns, "P1_service_started_after_freeze")
    rows = health_since_freeze(a, w, r2_start)
    need(bool(rows), "P1_no_health_since_freeze")
    need(all(h["pid"] == main_pid for h in rows), "P1_health_pid")
    nonces = {h["proc_nonce"] for h in rows}
    need(len(nonces) == 1 and None not in nonces, "P1_health_proc_nonce")
    threads = {h["last_pipeline_tick_thread"] for h in rows if h["last_pipeline_tick_mono"] is not None}
    need(len(threads) == 1 and all(is_int(t) for t in threads), "P3_pipeline_thread_not_documented")
    need(all(h["foreign_json_writes"] == 0 for h in rows), "P4_foreign_json_writes")
    confirming = [h for h in rows if is_int(h["last_pipeline_tick_mono"])
                  and t1 < h["last_pipeline_tick_mono"] < r2_start]
    need(bool(confirming), "P3_no_confirming_health")
    conf = confirming[-1]                                   # latest confirmation: the largest H to cover
    need(is_int(conf["paper_open_seq"]), "P4_H_missing")
    return {"boot_id": boot, "pid": main_pid, "proc_nonce": conf["proc_nonce"], "start_ns": start_ns,
            "H": conf["paper_open_seq"], "t1": t1, "r2_start": r2_start}


def is_main(research: Optional[dict], run: dict) -> bool:
    return (isinstance(research, dict) and research.get("boot_id") == run["boot_id"]
            and research.get("pid") == run["pid"] and research.get("proc_nonce") == run["proc_nonce"])


def copies_research(a: Archive):
    """(trade_id, research, research_close) per copy, before deduplication; research_close only for IDs that
    the authoritative union (JSON or close journal of R1/R2) contains."""
    union = all_ids(a)
    for rd in (a.r1, a.r2):
        if rd is None:
            continue
        for tid, pos in rd.json_pos.items():
            yield tid, pos.get("research"), None
    for tid, (research, rc) in a.journal.research_close.items():
        if tid in union:
            yield tid, research, rc


def check_p4_series(a: Archive, run: dict) -> Dict[str, int]:
    """Every open_seq 1..H has exactly one trade_id and every main-run trade_id one open_seq, in all copies."""
    seq_of: Dict[str, set] = {}
    tid_of: Dict[int, set] = {}
    for tid, research, _rc in copies_research(a):
        if not is_main(research, run):
            continue
        om = research.get("open_mono_ns")
        if not (is_int(om) and om >= run["start_ns"]):
            continue
        s = research.get("open_seq")
        need(is_int(s) and s >= 1, "P4_open_seq_invalid")
        seq_of.setdefault(tid, set()).add(s)
        tid_of.setdefault(s, set()).add(tid)
    need(all(len(v) == 1 for v in seq_of.values()), "P4_trade_id_with_two_open_seq")
    for s in range(1, run["H"] + 1):
        need(len(tid_of.get(s, ())) == 1, "P4_open_seq_gap_or_duplicate:%d" % s)
    need(all(len(v) == 1 for v in tid_of.values()), "P4_open_seq_duplicate")
    return {tid: next(iter(v)) for tid, v in seq_of.items()}


def check_p4_owner(a: Archive, w: Window, run: dict) -> None:
    """Every copy (before dedup): opens or closes in [freeze, R2] of this boot carry the main PID."""
    lo, hi = w.freeze["mono_ns"], run["r2_start"]
    for _tid, research, rc in copies_research(a):
        if isinstance(research, dict) and research.get("boot_id") == run["boot_id"] \
                and is_int(research.get("open_mono_ns")) and lo <= research["open_mono_ns"] <= hi:
            need(research.get("pid") == run["pid"], "P4_foreign_open_pid")
        if isinstance(rc, dict) and rc.get("boot_id") == run["boot_id"] and is_int(rc.get("mono_ns")) \
                and lo <= rc["mono_ns"] <= hi:
            need(rc.get("pid") == run["pid"], "P4_foreign_close_pid")


# ── population, anomalies, orphans, projection reconciliation ───────────────────────────────────────────
def in_test_mono(research: Optional[dict], w: Window) -> bool:
    om = research.get("open_mono_ns") if isinstance(research, dict) else None
    return is_int(om) and w.test_start_mono <= om < w.t_end_mono


def test_population(a: Archive, w: Window, run: dict) -> List[str]:
    """Members (§B Populace TEST) after the origin-anomaly rule (anomaly in TEST -> INSUFFICIENT_DATA)."""
    lo_wall, hi_wall = w.test_wall
    members = []
    for tid in sorted(all_ids(a)):
        pos = position_of(tid, a) or {}
        if pos.get("learning_source") not in SOURCES:
            continue
        research, _rc = research_of(tid, a)
        entry_ts = pos.get("entry_ts")
        test_by_wall = finite(entry_ts) and lo_wall <= entry_ts < hi_wall
        same_boot = isinstance(research, dict) and research.get("boot_id") == run["boot_id"]
        test_by_mono = same_boot and in_test_mono(research, w)
        if not (test_by_wall or test_by_mono):
            continue
        need(pos.get("rde_decision") == RDE, "anomaly_rde_decision:" + tid)
        need(isinstance(research, dict), "anomaly_research_missing:" + tid)
        need(same_boot and research.get("pid") == run["pid"], "anomaly_pid_or_boot:" + tid)
        need(research.get("proc_nonce") == run["proc_nonce"], "anomaly_proc_nonce:" + tid)
        if test_by_mono:
            members.append(tid)
    return members


def check_r2_coverage(a: Archive, members: List[str]) -> None:
    r1_ids, r2_ids = a.r1.ids(), a.r2.ids()
    need(not (set(members) & (r2_ids - r1_ids)), "P3_member_only_in_R2")
    need(not (r1_ids - r2_ids), "P3_R1_id_missing_in_R2")


def check_orphans(a: Archive, w: Window) -> None:
    lo_wall, hi_wall = w.test_wall
    known = all_ids(a)
    for tid, row in a.cache.items():
        if row["learning_source"] in SOURCES and finite(row["entry_ts"]) and lo_wall <= row["entry_ts"] < hi_wall:
            need(tid in known, "orphan_projection:" + tid)


def close_row(tid: str, a: Archive) -> Optional[dict]:
    for rd in (a.r1, a.r2):
        if tid in rd.closes:
            return rd.closes[tid]
    return None


def skips_projection(ct: dict) -> bool:
    return bool(ct.get("learning_skipped")) or bool(ct.get("quarantined")) \
        or ct.get("exit_reason") == "TIMEOUT_NO_PRICE"


def reconcile(tid: str, a: Archive, run: dict) -> Optional[dict]:
    """pnl_known member -> its reconciled projection row; None = no projection. Any conflict -> INSUFFICIENT."""
    row = a.cache.get(tid)
    if row is None:
        return None
    cr = close_row(tid, a)
    need(cr is not None, "projection_without_close:" + tid)
    _research, rc = research_of(tid, a)
    need(is_main(rc, run), "projection_without_main_close:" + tid)
    ct = cr["closed_trade"]
    need(not skips_projection(ct), "projection_on_skipping_close:" + tid)
    want = projection_of(ct)
    for key in ("entry_ts", "exit_ts", "pnl_usd", "pnl_pct", "outcome"):
        need(same_value(row[key], want[key]), "projection_mismatch:%s:%s" % (key, tid))
    need(finite(row["pnl_pct"]) and finite(row["pnl_usd"]), "projection_not_finite:" + tid)
    return row


def no_projection_kind(tid: str, a: Archive) -> str:
    cr = close_row(tid, a)
    if cr is not None:
        ct = cr["closed_trade"]
        if ct.get("exit_reason") == "TIMEOUT_NO_PRICE":
            return "timeout_no_price"
        if ct.get("quarantined") or ct.get("learning_skipped"):
            return "quarantine"
        return "in_flight"
    return "open"


def journal_only(a: Archive, w: Window, run: dict, known: set) -> List[str]:
    """Opens the journal saw (open copy + opened attempt with an anchor in TEST) missing from the union."""
    out = set()
    for tid, opens in a.journal.opens.items():
        if tid in known:
            continue
        for run_id, p in opens:                      # pair per run first, deduplicate by trade_id after
            if p.get("learning_source") not in SOURCES:
                continue
            if a.journal.runs.get(run_id, {}).get("boot_id") != run["boot_id"]:
                continue
            anchors = [ap.get("anchor", {}).get("m0") for r, ap in a.journal.attempts_opened.get(tid, [])
                       if r == run_id]
            if any(is_int(m0) and w.test_start_mono <= m0 < w.t_end_mono for m0 in anchors):
                out.add(tid)
    return sorted(out)


# ── unavailability (one rule, §B) ────────────────────────────────────────────────────────────────────────
def unavailable_ns(health: List[dict], lo: int, hi: int, boot: str) -> int:
    """Length of [lo, hi) ∩ unavailability intervals (§B one rule). Intervals come first from all health rows
    of the boot: before the first row; a whole gap > 5 min between rows; from a stopped/fault row to the next
    row; after the last row (beyond 5 min, or at once if it is stopped/fault). Then they are intersected."""
    rows = sorted((h for h in health if h["boot_id"] == boot and is_int(h["mono_ns"])), key=lambda h: h["mono_ns"])
    if not rows:
        return hi - lo
    inf = float("inf")
    segs = [(-inf, rows[0]["mono_ns"])]
    for prev, nxt in zip(rows, rows[1:]):
        if nxt["mono_ns"] - prev["mono_ns"] > 5 * MIN_NS or prev["stopped"] or prev["fault"]:
            segs.append((prev["mono_ns"], nxt["mono_ns"]))
    last = rows[-1]
    segs.append((last["mono_ns"] if (last["stopped"] or last["fault"]) else last["mono_ns"] + 5 * MIN_NS, inf))
    total = 0
    for a_, b_ in segs:
        x, y = max(a_, lo), min(b_, hi)
        if y > x:
            total += int(y - x)
    return min(total, hi - lo)


# ── features and model ───────────────────────────────────────────────────────────────────────────────────
def snapshot_for(tid: str, research: dict, j: Journal) -> Tuple[str, Optional[dict]]:
    """('ok', snapshot) when the frozen open boundary is linked to trade_id through the opened attempt;
    ('absent', None) when neither a snapshot for ref nor an opened attempt for trade_id exists;
    ('conflict', None) for any partial or inconsistent link (-> disputed, never stopped_before)."""
    ref = research.get("ref") if isinstance(research, dict) else None
    attempts = j.attempts_opened.get(tid, [])
    if not isinstance(ref, dict) or not is_int(ref.get("run_id")) or not is_int(ref.get("attempt_seq")):
        return ("absent", None) if not attempts else ("conflict", None)
    s = j.snapshots.get((ref["run_id"], "%d:%d" % (ref["run_id"], ref["attempt_seq"])))
    linked = [p for run_id, p in attempts if run_id == ref["run_id"] and p.get("attempt_seq") == ref["attempt_seq"]]
    if s is None and not attempts:
        return "absent", None
    if s is None or len(linked) != 1 or len(attempts) != 1:
        return "conflict", None
    if s.get("boundary_kind") not in (None, "open") or s.get("boundary_mono_ns") != ref.get("boundary_mono_ns") \
            or s.get("attempt_seq") != ref["attempt_seq"] or s.get("run_id") != ref["run_id"]:
        return "conflict", None
    return "ok", s


def raw_features(s: dict) -> Optional[dict]:
    """Model inputs of a scoreable snapshot, else None (§B Dostupnost). The boundary quote is only ever a
    binance_ws tick (compute_boundary_features); its presence is required. Every value must agree with its
    null_kind; natural NULL is allowed only where imputable; categories must be documented values."""
    f = s.get("features")
    if s.get("scoreable") != 1 or not isinstance(f, dict):
        return None
    q = f.get("quote")
    if not isinstance(q, dict) or not all(finite(q.get(k)) for k in ("bid", "ask")):
        return None
    out = {}
    for col in CONT:
        cell = f.get(col)
        if not isinstance(cell, dict):
            return None
        v, kind = cell.get("v"), cell.get("null_kind")
        if v is None:
            if kind != "natural" or col not in IMPUTABLE:
                return None
            out[col] = None
        else:
            if kind != "none" or not finite(v):
                return None
            out[col] = float(v)
    side = {1: "BUY", -1: "SELL"}.get(f.get("side_sign"))
    regime = f.get("regime")
    if side is None or f.get("learning_source") not in SOURCES or not (isinstance(regime, str) and regime):
        return None
    out["side"], out["learning_source"], out["regime"] = side, f.get("learning_source"), regime
    return out


def label_of(tid: str, research: dict, j: Journal, verified: Optional[dict] = None) -> Optional[int]:
    """Stored label, or the offline-checked one (pdj_labels.check) when given: unknown stays unknown."""
    ref = research.get("ref") if isinstance(research, dict) else None
    if not isinstance(ref, dict):
        return None
    if verified is not None:
        v = verified.get((ref.get("run_id"), tid))
        return v["label"] if v is not None and v["label"] in (0, 1) else None
    lab = j.labels.get((ref.get("run_id"), tid))
    if lab is None or lab.get("label_unknown") or lab.get("label") not in (0, 1):
        return None
    return int(lab["label"])


@dataclass
class Model:
    cats: Dict[str, List[str]]
    impute: Dict[str, float]
    indicators: List[str]
    mean: Dict[str, float]
    sd: Dict[str, float]
    dropped: List[str]
    columns: List[str]
    intercept: float
    coef: List[float]
    threshold: float

    def to_json(self) -> dict:
        return dict(self.__dict__)

    def row(self, x: dict, counters: Optional[dict] = None) -> np.ndarray:
        vals = []
        for col in self.columns:
            if col.startswith("cat:"):
                _, name, level = col.split(":", 2)
                vals.append(1.0 if x[name] == level else 0.0)
            elif col.startswith("miss:"):
                vals.append(1.0 if x[col[5:]] is None else 0.0)
            else:
                v = x[col]
                if v is None:
                    v = self.impute[col]
                if col == "ticks_60s":
                    v = math.log1p(v)
                vals.append((v - self.mean[col]) / self.sd[col])
        if counters is not None:
            for name, levels in self.cats.items():
                if x[name] != CATS[name] and x[name] not in levels:
                    counters["new_category"] = counters.get("new_category", 0) + 1
        return np.array(vals, dtype=float)

    def score(self, x: dict, counters: Optional[dict] = None) -> float:
        z = self.intercept + float(np.dot(np.array(self.coef), self.row(x, counters)))
        return 1.0 / (1.0 + math.exp(-z)) if z >= 0 else math.exp(z) / (1.0 + math.exp(z))


def fit_model(xs: List[dict], ys: List[int]) -> Model:
    n = len(xs)
    need(n >= 300, "fit_too_few_trades")
    need(min(sum(ys), n - sum(ys)) >= 60, "fit_class_below_60")
    cats = {name: sorted({x[name] for x in xs if x[name] is not None and x[name] != ref})
            for name, ref in CATS.items()}
    impute, indicators = {}, []
    for col in IMPUTABLE:
        present = [x[col] for x in xs if x[col] is not None]
        if present and len(present) < n:              # wholly missing columns are dropped, no indicator
            indicators.append("miss:" + col)
        if present:
            impute[col] = sum(present) / len(present)
    mean, sd, dropped, cont_cols = {}, {}, [], []
    for col in CONT:
        vals = []
        for x in xs:
            v = x[col]
            if v is None:
                v = impute.get(col)
            if v is None:
                continue
            vals.append(math.log1p(v) if col == "ticks_60s" else v)
        if len(vals) < n:
            dropped.append(col)                       # wholly missing in TRAIN
            continue
        mu = sum(vals) / n
        s = math.sqrt(sum((v - mu) ** 2 for v in vals) / n)
        if s == 0.0:
            dropped.append(col)
            continue
        mean[col], sd[col] = mu, s
        cont_cols.append(col)
    columns = cont_cols + indicators + ["cat:%s:%s" % (name, lv) for name in CATS for lv in cats[name]]
    model = Model(cats, impute, indicators, mean, sd, dropped, columns, 0.0, [0.0] * len(columns), 0.0)
    X = np.vstack([model.row(x) for x in xs]) if columns else np.zeros((n, 0))
    y = np.array(ys, dtype=float)
    Xb = np.hstack([np.ones((n, 1)), X])
    w = np.zeros(Xb.shape[1])
    pen = np.ones(Xb.shape[1]) / (C_REG * n)
    pen[0] = 0.0
    converged = False
    for _ in range(100):
        z = Xb @ w
        p = 1.0 / (1.0 + np.exp(-z))
        grad = Xb.T @ (p - y) / n + pen * w
        hess = (Xb.T * (p * (1 - p))) @ Xb / n + np.diag(pen)
        step = np.linalg.solve(hess, grad)
        w = w - step
        if np.max(np.abs(step)) < 1e-8:
            converged = True
            break
    need(converged, "fit_not_converged")
    model.intercept, model.coef = float(w[0]), [float(v) for v in w[1:]]
    scores = sorted(model.score(x) for x in xs)
    model.threshold = scores[math.ceil(0.8 * n) - 1]
    return model


def fit(a: Archive, T0: float, freeze: dict, verified_labels: Optional[dict] = None) -> dict:
    """TRAIN fit (§B): a TRAIN archive from its window; population by entry_ts in TRAIN, scoreable and
    label_known; origin anomalies (no research, other rde, identity not a journal-documented run) excluded."""
    lo, hi = T0, T0 + 21 * DAY_S
    r1 = a.meta.get("reads", {}).get("R1", {})
    need(finite(r1.get("start_wall")) and finite(r1.get("end_wall")), "read_walls_missing")
    need(T0 + 21 * DAY_S + 3600 <= r1["start_wall"] <= r1["end_wall"] <= T0 + 21 * DAY_S + 5400,
         "train_snapshot_outside_window")
    by_run: Dict[int, set] = {}
    for h in a.journal.health:
        if h["proc_nonce"]:
            by_run.setdefault(h["run_id"], set()).add((h["boot_id"], h["pid"], h["proc_nonce"]))
    t1, r1_boot = r1.get("t1_mono"), r1.get("boot_id")
    need(is_int(t1) and isinstance(r1_boot, str), "train_read_mono_missing")
    need(r1_boot != freeze.get("boot_id") or t1 <= freeze["mono_ns"], "train_copy_after_freeze")
    xs, ys, excluded = [], [], {}
    for tid in sorted(a.r1.ids()):
        pos = position_of(tid, a) or {}
        if pos.get("learning_source") not in SOURCES or not (finite(pos.get("entry_ts")) and lo <= pos["entry_ts"] < hi):
            continue
        research, _rc = research_of(tid, a)
        ref = research.get("ref") if isinstance(research, dict) else None
        ident = (research.get("boot_id"), research.get("pid"), research.get("proc_nonce")) \
            if isinstance(research, dict) else None
        if pos.get("rde_decision") != RDE or not isinstance(ref, dict) or not is_int(ref.get("run_id")) \
                or ident not in by_run.get(ref["run_id"], set()):
            excluded[tid] = "origin_anomaly"
            continue
        status, s = snapshot_for(tid, research, a.journal)
        if status == "ok" and research.get("boot_id") == r1_boot and not s["boundary_mono_ns"] < t1:
            excluded[tid] = "snapshot_after_train_copy"        # data must physically precede the copy
            continue
        x = raw_features(s) if status == "ok" else None
        y = label_of(tid, research, a.journal, verified_labels)
        if x is None or y is None:
            continue
        xs.append(x)
        ys.append(y)
    model = fit_model(xs, ys)
    test_start, t_end = test_window(T0, freeze)
    params = {"T0": T0, "freeze": freeze, "test_start_mono": test_start, "t_end_mono": t_end,
              "model": model.to_json(), "n_fit": len(xs), "excluded": excluded}
    params["model_sha256"] = hashlib.sha256(json.dumps(params["model"], sort_keys=True).encode()).hexdigest()
    return params


def seal_params(params: dict, completed_wall: float) -> dict:
    """The completion time is part of the fingerprint; evaluate accepts only fits completed before the
    deadline, so a fit published late (even after a crash before the post-write check) is never used."""
    params = dict(params, completed_wall=completed_wall)
    params["params_sha256"] = params_fingerprint(params)
    return params


# ── TEST metrics (exact) ─────────────────────────────────────────────────────────────────────────────────
def nearest_rank(sorted_vals: list, q: Fraction) -> object:
    k = math.ceil(q * len(sorted_vals))
    return sorted_vals[max(k, 1) - 1]


def classify_keep(tid: str, research: dict, w: Window, run: dict, a: Archive, model: Model,
                  net: Fraction, counters: dict) -> Tuple[str, bool]:
    ref = research.get("ref")
    om = research.get("open_mono_ns")
    documented = (isinstance(ref, dict) and is_int(ref.get("boundary_mono_ns")) and is_int(ref.get("run_id"))
                  and a.journal.runs.get(ref["run_id"], {}).get("boot_id") == run["boot_id"]
                  and w.test_start_mono <= ref["boundary_mono_ns"] <= om < w.t_end_mono)
    if documented:
        status, s = snapshot_for(tid, research, a.journal)
        if status == "ok":
            x = raw_features(s)
            if x is None:
                return "frozen", True
            return "frozen", model.score(x, counters) <= model.threshold
        if status == "absent" and ref.get("collecting") is False:
            return "stopped_before", True
    return "disputed", net <= 0


def bootstrap_delta(days: List[Tuple[Fraction, Fraction, int]], idx: np.ndarray) -> List[Fraction]:
    """Paired day bootstrap of Δ = Σ(kept − all) / Σ N; replicas with Σ N = 0 are not valid."""
    out = []
    for row in idx:
        num, den = Fraction(0), 0
        for d in row:
            kept, alln, n = days[d]
            num += kept - alln
            den += n
        if den > 0:
            out.append(num / den)
    return out


def bootstrap_mean_lower(day_docs: List[Tuple[Fraction, int, List[Fraction]]], idx: np.ndarray
                         ) -> Tuple[object, Fraction]:
    """Lower bound of the kept mean over admissible assignments of disputed trades (§B rev. 11)."""
    ms, zero = [], 0
    for row in idx:
        S, K, disputed = Fraction(0), 0, []
        for d in row:
            s, k, dis = day_docs[d]
            S += s
            K += k
            disputed.extend(dis)
        if K == 0:
            ms.append(None)                          # failure (-inf)
            zero += 1
            continue
        disputed.sort()
        best = S / K
        for v in disputed:
            S += v
            K += 1
            best = min(best, S / K)
        ms.append(best)
    ordered = sorted(ms, key=lambda m: (m is not None, m if m is not None else 0))
    return ordered[math.ceil(Fraction(25, 1000) * len(ordered)) - 1], Fraction(zero, len(ms))


FINGERPRINT_KEYS = ("T0", "freeze", "test_start_mono", "t_end_mono", "model", "completed_wall")


def params_fingerprint(params: dict) -> str:
    need(isinstance(params, dict) and all(k in params for k in FINGERPRINT_KEYS), "params_incomplete")
    core = {k: params[k] for k in FINGERPRINT_KEYS}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode("utf-8")).hexdigest()


def publication_ok(records: List[dict], fingerprint: str, completed: float, deadline: float) -> bool:
    """The fit is usable only with a publication record written after the parameters were linked and the
    directory fsynced, carrying a publication time before the deadline (a crash before it = not published)."""
    return any(r.get("params_sha256") == fingerprint and finite(r.get("published_wall"))
               and completed <= r["published_wall"] <= deadline for r in records if isinstance(r, dict))


def read_publications(path: str) -> List[dict]:
    out = []
    if not os.path.isfile(path):
        raise Insufficient("fit_publication_not_documented")
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                try:
                    out.append(json.loads(line))
                except ValueError:
                    raise Insufficient("publication_log_malformed")
    return out


def evaluate(a: Archive, params: dict, expected_params_sha256: str, publications: List[dict]) -> dict:
    """expected_params_sha256 = the fingerprint stored in _workspace after the fit and before TEST."""
    need(params_fingerprint(params) == expected_params_sha256, "params_fingerprint_mismatch")
    need(hashlib.sha256(json.dumps(params["model"], sort_keys=True).encode()).hexdigest()
         == params.get("model_sha256"), "model_sha256_mismatch")
    need(test_window(params["T0"], params["freeze"]) == (params["test_start_mono"], params["t_end_mono"]),
         "test_window_mismatch")
    need(finite(params.get("completed_wall")) and params["completed_wall"] <= params["T0"] + 22 * DAY_S - 3600,
         "fit_completed_after_deadline")
    need(finite(params.get("completed_wall")) and publication_ok(
        publications, expected_params_sha256, params["completed_wall"], params["T0"] + 22 * DAY_S - 3600),
        "fit_publication_not_documented")
    w = Window.from_params(params)
    model = Model(**params["model"])
    run = check_p1_p3(a, w)
    check_p4_series(a, run)
    check_p4_owner(a, w, run)
    members = test_population(a, w, run)
    check_r2_coverage(a, members)
    check_orphans(a, w)
    known = all_ids(a)
    jo = journal_only(a, w, run, known)
    unavail = unavailable_ns(a.journal.health, w.test_start_mono, w.t_end_mono, run["boot_id"])
    need(unavail <= 2 * DAY_NS, "unavailability_over_2_days")

    rows, nop = {}, {}
    for tid in members:
        if close_row(tid, a) is not None:
            need(is_main(research_of(tid, a)[1], run), "member_close_without_main_research_close:" + tid)
        row = reconcile(tid, a, run)
        if row is None:
            nop[tid] = no_projection_kind(tid, a)
        else:
            rows[tid] = row
    for tid in jo:
        nop[tid] = "journal_only"
    total = len(members) + len(jo)
    need(total > 0, "no_test_opens")
    need(Fraction(len(nop), total) <= Fraction(2, 100), "no_projection_over_2_percent")

    counters: dict = {}
    day_classes = [{"frozen": 0, "stopped_before": 0, "disputed": 0} for _ in range(TEST_DAYS)]
    days = [[Fraction(0), Fraction(0), 0] for _ in range(TEST_DAYS)]
    docs = [[Fraction(0), 0, []] for _ in range(TEST_DAYS)]
    classes = {"frozen": 0, "stopped_before": 0, "disputed": 0}
    kept_usd, kept_n, kept_win, excl_win = Fraction(0), 0, 0, 0
    doc_kept = doc_excl = 0
    kept_nets, scoreable_n = [], 0
    for tid, row in rows.items():
        research, _rc = research_of(tid, a)
        net = 100 * Fraction(row["pnl_pct"])
        cls, keep = classify_keep(tid, research, w, run, a, model, net, counters)
        classes[cls] += 1
        d = (research["open_mono_ns"] - w.test_start_mono) // DAY_NS
        days[d][1] += net
        days[d][2] += 1
        if keep:
            days[d][0] += net
            kept_usd += Fraction(row["pnl_usd"])
            kept_n += 1
            kept_win += row["outcome"] == "WIN"
            kept_nets.append(net)
        else:
            excl_win += row["outcome"] == "WIN"
        if cls == "disputed":
            docs[d][2].append(net)
        elif keep:
            docs[d][0] += net
            docs[d][1] += 1
            doc_kept += 1
        else:
            doc_excl += 1
        status, s = snapshot_for(tid, research, a.journal)
        scoreable_n += status == "ok" and raw_features(s) is not None
        day_classes[d][cls] += 1

    n_known = len(rows)
    n_documented = n_known - classes["disputed"]
    days_with_trades = sum(1 for dc in day_classes if dc["frozen"] + dc["stopped_before"] > 0)
    need(n_documented >= 1000, "minimum_pnl_known_1000")
    need(doc_kept >= 200, "minimum_documented_kept_200")
    need(doc_excl >= 100, "minimum_documented_excluded_100")
    need(days_with_trades >= 20, "minimum_days_with_trades_20")

    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, TEST_DAYS, size=(B_REPLICAS, TEST_DAYS))
    day_t = [tuple(d) for d in days]
    reps = sorted(bootstrap_delta(day_t, idx))
    need(bool(reps), "no_valid_bootstrap_replica")
    delta_lower = nearest_rank(reps, Fraction(25, 1000))
    delta_upper = nearest_rank(reps, Fraction(975, 1000))
    delta = Fraction(sum((d[0] - d[1] for d in days), Fraction(0)), n_known)
    mean_lower, k0_share = bootstrap_mean_lower([(d[0], d[1], d[2]) for d in docs], idx)

    blocks = np.random.default_rng(SEED).integers(0, TEST_DAYS // 2, size=(B_REPLICAS, TEST_DAYS // 2))
    block_days = [tuple(day_t[2 * b][i] + day_t[2 * b + 1][i] for i in range(3)) for b in range(TEST_DAYS // 2)]
    block_reps = sorted(bootstrap_delta(block_days, blocks))

    filter_helps = delta_lower > 0
    positive_status = INSUFFICIENT if k0_share > Fraction(1, 100) else "evaluated"
    positive = (filter_helps and positive_status == "evaluated" and mean_lower is not None and mean_lower > 0
                and kept_usd > 0)
    verdict = "POSITIVE_PL" if positive else ("FILTER_HELPS" if filter_helps else "IMPROVEMENT_NOT_DOCUMENTED")
    kept_sorted = sorted(kept_nets)
    return {
        "verdict": verdict, "delta": str(delta), "delta_lower": str(delta_lower), "delta_upper": str(delta_upper),
        "valid_replicas": len(reps), "mean_kept_lower": None if mean_lower is None else str(mean_lower),
        "k0_share": str(k0_share), "positive_pl_status": positive_status, "kept_usd": str(kept_usd), "kept_n": kept_n,
        "kept_wr": str(Fraction(kept_win, kept_n)) if kept_n else None, "excluded_wins": excl_win,
        "kept_worst_5pct": str(nearest_rank(kept_sorted, Fraction(5, 100))) if kept_sorted else None,
        "classes": classes, "documented_kept": doc_kept, "documented_excluded": doc_excl,
        "n_pnl_known": n_known, "no_projection": nop, "journal_only": jo, "days_with_trades": days_with_trades,
        "daily": [{"day": i, "n": d[2], "all": str(d[1]), "kept": str(d[0])} for i, d in enumerate(days)],
        "scoreable_share": str(Fraction(scoreable_n, n_known)), "unavailable_ns": unavail,
        "block_bootstrap_lower": str(nearest_rank(block_reps, Fraction(25, 1000))) if block_reps else None,
        "counters": counters, "daily_classes": day_classes,
        "stage_counts": stage_counts(a, members), "in_json_r1": sum(1 for t in members if t in a.r1.json_pos),
        "utc_mono_mismatch": utc_mono_mismatch(a, w, members),
    }


def stage_counts(a: Archive, members: List[str]) -> dict:
    out: dict = {}
    for tid in members:
        cr = close_row(tid, a)
        k = cr["stage"] if cr is not None else "no_close_row"
        out[k] = out.get(k, 0) + 1
    return out


def utc_mono_mismatch(a: Archive, w: Window, members: List[str]) -> int:
    """Members whose entry_ts falls outside TEST by UTC although monotonic time put them in (reported only)."""
    lo, hi = w.test_wall
    return sum(1 for tid in members if not (finite((position_of(tid, a) or {}).get("entry_ts"))
                                            and lo <= position_of(tid, a)["entry_ts"] < hi))


def run_safely(fn, *args) -> dict:
    try:
        return fn(*args)
    except Insufficient as exc:
        return {"verdict": INSUFFICIENT, "reason": str(exc)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--archive", required=True)
    f.add_argument("--T0", type=float, required=True)
    f.add_argument("--out", required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--archive", required=True)
    e.add_argument("--params", required=True)
    e.add_argument("--params-sha256", required=True, help="fingerprint stored in _workspace before TEST")
    e.add_argument("--published-log", required=True, help="research_archive/params_published.log")
    f.add_argument("--published-log", required=True, help="append-only publication log")
    e.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    import time
    if args.cmd == "fit":
        with open("/proc/sys/kernel/random/boot_id", "r", encoding="ascii") as fh:
            boot = fh.read().strip()
        freeze = {"boot_id": boot, "mono_ns": time.monotonic_ns(), "wall": time.time()}
        deadline = args.T0 + 22 * DAY_S - 3600
        if freeze["wall"] > deadline:
            result = {"verdict": INSUFFICIENT, "reason": "fit_deadline_missed"}
        else:
            def _fit():
                import pdj_labels
                arc = load_archive(args.archive, "train")         # manifest verified before any other read
                verified = pdj_labels.check(os.path.join(args.archive, "decision_journal.sqlite"))
                return fit(arc, args.T0, freeze, verified)
            result = run_safely(_fit)
            done = time.time()
            if done > deadline:                         # parameters must be complete before the deadline
                result = {"verdict": INSUFFICIENT, "reason": "fit_deadline_missed_at_completion"}
            elif "model" in result:
                result = seal_params(result, done)
    else:
        with open(args.params, "r", encoding="utf-8") as fh:
            params = json.load(fh)
        result = run_safely(lambda: evaluate(load_archive(args.archive, "final"), params, args.params_sha256,
                                             read_publications(args.published_log)))
    if os.path.exists(args.out):
        print("refusing to overwrite " + args.out, file=sys.stderr)
        return 2
    write_result(args.out, result)
    if args.cmd == "fit" and "params_sha256" in result:
        fsync_dir(os.path.dirname(os.path.abspath(args.out)))
        published = time.time()
        if published > args.T0 + 22 * DAY_S - 3600:
            result = {"verdict": INSUFFICIENT, "reason": "fit_deadline_missed_after_write"}
            write_result(args.out, result, replace=True)   # and no publication record
        else:
            append_publication(args.published_log, {"params_sha256": result["params_sha256"],
                                                    "published_wall": published})
    print(result.get("verdict", "FIT_DONE"))
    return 0


def fsync_dir(path: str) -> None:
    if os.name == "nt":
        return                                         # no directory fsync on Windows (tests only)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def append_publication(path: str, rec: dict) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    fsync_dir(os.path.dirname(os.path.abspath(path)))   # a newly created log survives a system crash


def write_result(path: str, result: dict, replace: bool = False) -> None:
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=".pdj_result.", dir=os.path.dirname(os.path.abspath(path)))  # exclusive
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(result, fh, sort_keys=True, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)                         # fails if path appeared meanwhile: never overwrite
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    sys.exit(main())
