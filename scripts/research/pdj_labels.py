"""Offline fast_bad check (design rev. 16 §B Štítek, A4; Codex phase-3 plan 3a).

Independent re-implementation: recomputes each stored label from the archived raw0 parts of the decision
journal copy and the anchor/side/entry price of the opened attempt and open copy. The check can only turn
a known label into unknown, never the other way:

  ok                  stored label confirmed by the raw ticks
  documented_absence  raw0 incomplete for a documented reason (writer drop note, raw_truncated): label stands
  unexplained_absence raw0 parts missing without a note -> unknown
  conflict            recomputed label or digest differs -> unknown
  stored_unknown      the worker already wrote unknown -> stays unknown

Reads only a copy (`mode=ro`, `query_only`).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import struct
import zlib
from typing import Dict, List, Optional, Tuple

NS = 1_000_000_000
PRE_NS = 5 * NS
SPAN_NS = 60 * NS
DOWN, UP, EPS = -10.0, 5.0, 1e-9
RAW = struct.Struct("<QqddB")
SRC = {0: "binance_ws", 1: "binance_rest", 2: "coingecko", 3: "unknown"}
MODEL_SRC = "binance_ws"


def ro_connect(path: str) -> sqlite3.Connection:
    from pathlib import Path
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.execute("PRAGMA query_only=ON")
    return conn


def valid(bid: float, ask: float) -> bool:
    return math.isfinite(bid) and math.isfinite(ask) and bid > 0 and ask >= bid


def side_sign(side) -> Optional[int]:
    s = str(side or "").upper()
    return 1 if s in ("BUY", "LONG") else -1 if s in ("SELL", "SHORT") else None


def recompute(ticks: List[tuple], m0: int, m1: int, sign: int, px: float) -> Tuple[Optional[int], Optional[str], str]:
    """(label, unknown_reason, digest) from raw ticks (seq, mono, bid, ask, src) per §B."""
    lo, hi = m0 - PRE_NS, m1 + SPAN_NS
    h = hashlib.sha256()
    n, first, last, max_gap = 0, None, None, 0
    mixed = core_down = core_up = band = False
    for seq, mono, bid, ask, src in sorted(ticks, key=lambda t: t[0]):
        if mono < lo or mono > hi:
            continue
        h.update(f"{seq},{mono},{src},{bid!r},{ask!r}\n".encode("utf-8"))
        if src != MODEL_SRC:
            mixed = True
            continue
        if not valid(bid, ask):
            continue
        if last is not None:
            max_gap = max(max_gap, mono - last)
        first = mono if first is None else first
        last = mono
        n += 1
        if mono < m0:
            continue
        r = sign * 1e4 * (((bid + ask) / 2.0) / px - 1.0)
        down, up = r <= DOWN + EPS, r >= UP - EPS
        if not (down or up):
            continue
        if m1 <= mono <= m0 + SPAN_NS:
            core_down |= down
            core_up |= up
        else:
            band = True
    digest = h.hexdigest()
    if mixed:
        return None, "mixed_source", digest
    if n == 0 or first > m0 + 5 * NS or last < m1 + 55 * NS or max_gap > 5 * NS:
        return None, "coverage", digest
    if band:
        return None, "anchor_ambiguous", digest
    return (1 if core_down and not core_up else 0), None, digest


def load_raw(conn, run_id: int, tid: str) -> Tuple[Optional[List[tuple]], str]:
    """Raw0 ticks of one path, or (None, why) when parts are missing / corrupt."""
    rows = conn.execute("SELECT part, n, sha256, data FROM path_parts WHERE run_id=? AND trade_id=? AND "
                        "segment='raw0' ORDER BY part", (run_id, tid)).fetchall()
    comp = conn.execute("SELECT completed, expected_parts, raw_truncated FROM path_complete WHERE run_id=? AND "
                        "trade_id=?", (run_id, tid)).fetchone()
    if comp is None:
        return None, "path_incomplete"
    try:
        exp = json.loads(comp[1]) if comp[1] else None
    except ValueError:
        exp = None
    if not isinstance(exp, list):
        return None, "expected_parts_unreadable"
    expected = {e.get("part"): e for e in exp if isinstance(e, dict) and e.get("segment") == "raw0"}
    if len(rows) != len(expected):
        return None, "part_count"
    ticks = []
    for i, (part, n, sha, data) in enumerate(rows):
        e = expected.get(part)
        if part != i or e is None or e.get("sha256") != sha or e.get("n") != n:
            return None, "part_mismatch"
        raw = zlib.decompress(data)
        if hashlib.sha256(raw).hexdigest() != sha or len(raw) != n * RAW.size:
            return None, "part_corrupt"
        for k in range(n):
            seq, mono, bid, ask, code = RAW.unpack_from(raw, k * RAW.size)
            ticks.append((seq, mono, bid, ask, SRC.get(code, "unknown")))
    return ticks, "truncated" if comp[2] else "ok"


def documented_drop(conn, run_id: int, tid: str) -> bool:
    for (payload,) in conn.execute("SELECT payload FROM notes WHERE run_id=?", (run_id,)):
        try:
            p = json.loads(payload)
        except ValueError:
            continue
        if p.get("dropped") and p.get("trade_id") == tid and p.get("segment") == "raw0":
            return True
    return False


def check(journal_db: str) -> Dict[Tuple[int, str], dict]:
    """{(run_id, trade_id): {"label": 0/1/None, "status": ...}} for every stored label."""
    conn = ro_connect(journal_db)
    try:
        anchors, opens = {}, {}
        for run_id, kind, tid, payload in conn.execute(
                "SELECT run_id, kind, trade_id, payload FROM events WHERE kind IN ('attempt','open') ORDER BY id"):
            p = json.loads(payload)
            if kind == "attempt" and p.get("status") == "opened" and tid:
                anchors.setdefault((run_id, tid), p.get("anchor") or {})
            elif kind == "open" and tid:
                opens.setdefault((run_id, tid), p)
        out = {}
        for run_id, tid, label, unknown, digest in conn.execute(
                "SELECT run_id, trade_id, label, label_unknown, label_digest FROM labels"):
            key = (run_id, tid)
            if unknown or label not in (0, 1):
                out[key] = {"label": None, "status": "stored_unknown"}
                continue
            a, o = anchors.get(key, {}), opens.get(key, {})
            m0, m1, sign, px = a.get("m0"), a.get("m1"), side_sign(o.get("side")), o.get("entry_price")
            if not (type(m0) is int and type(m1) is int and sign and isinstance(px, (int, float)) and px > 0):
                out[key] = {"label": None, "status": "conflict"}       # a known label needs these inputs
                continue
            ticks, why = load_raw(conn, run_id, tid)
            if ticks is None:
                status = "documented_absence" if documented_drop(conn, run_id, tid) else "unexplained_absence"
                out[key] = {"label": label if status == "documented_absence" else None, "status": status}
                continue
            got, got_why, got_digest = recompute(ticks, m0, m1, sign, float(px))
            if why == "truncated":
                agree = got == label or got is None
                out[key] = {"label": label if agree else None, "status": "documented_absence" if agree else "conflict"}
                continue
            if got != label or got_why is not None or (digest and digest != got_digest):
                out[key] = {"label": None, "status": "conflict"}
            else:
                out[key] = {"label": label, "status": "ok"}
        return out
    finally:
        conn.close()
