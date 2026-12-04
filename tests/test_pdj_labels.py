"""Phase-3a tests: offline fast_bad check (pdj_labels) against labels produced by the journal's own _Label."""
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts", "research"))
import pdj_labels as pl  # noqa: E402
from src.services import paper_decision_journal_v1 as pdj  # noqa: E402

NS = pdj.NS
M0 = 1_000 * NS
M1 = M0 + 20_000_000
PX = 100.0


def tick(seq, mono, mid, src="binance_ws", half=0.005):
    t = [None] * 11
    t[pdj.T_SEQ], t[pdj.T_SYM], t[pdj.T_MONO], t[pdj.T_WALL] = seq, "BTCUSDT", mono, 0
    t[pdj.T_BID], t[pdj.T_ASK], t[pdj.T_BQ], t[pdj.T_AQ] = mid - half, mid + half, 1.0, 1.0
    t[pdj.T_QP], t[pdj.T_SRC], t[pdj.T_DROPS] = True, src, 0
    return tuple(t)


def series(down_at=None, up_at=None, extra=()):
    """1 tick per second over [m0 - 5 s, m1 + 66 s]; optional -11 bps / +6 bps touches at given seconds."""
    out, seq = [], 0
    for s in range(-5, 67):
        seq += 1
        mono = M0 + s * NS + 1
        mid = PX
        if down_at is not None and s == down_at:
            mid = PX * (1 - 11e-4)
        if up_at is not None and s == up_at:
            mid = PX * (1 + 6e-4)
        out.append(tick(seq, mono, mid))
    out.extend(extra)
    return sorted(out, key=lambda t: t[pdj.T_SEQ])


def build(tmp, cases):
    """cases: [(trade_id, ticks, tweak)]; worker label from pdj._Label, raw0 parts from pdj._pack_raw_parts."""
    path = os.path.join(str(tmp), "journal.sqlite")
    conn = sqlite3.connect(path)
    conn.executescript(pdj.SCHEMA)
    for tid, ticks, tweak in cases:
        lab = pdj._Label(M0, M1, 1, PX)
        raw = b""
        for t in ticks:
            lab.add(t)
            raw += pdj.RAW_STRUCT.pack(t[pdj.T_SEQ], t[pdj.T_MONO], t[pdj.T_BID], t[pdj.T_ASK],
                                       pdj._SRC_CODE[t[pdj.T_SRC]])
        label, why = lab.result(False)
        parts = pdj._pack_raw_parts(raw)
        conn.execute("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1,'attempt',?,?)",
                     (tid, json.dumps({"status": "opened", "trade_id": tid, "anchor": {"m0": M0, "m1": M1}})))
        conn.execute("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1,'open',?,?)",
                     (tid, json.dumps({"trade_id": tid, "side": "BUY", "entry_price": PX})))
        row = {"label": label, "unknown": why, "digest": lab.digest.hexdigest()}
        if tweak.get("label") is not None:
            row["label"] = tweak["label"]
        conn.execute("INSERT INTO labels(run_id, trade_id, label, label_unknown, label_digest) VALUES (1,?,?,?,?)",
                     (tid, row["label"], row["unknown"], row["digest"]))
        keep = [p for p in parts if p["part"] not in tweak.get("drop_parts", ())]
        for p in keep:
            conn.execute("INSERT INTO path_parts VALUES (1,?,?,?,?,?,?,?,?)",
                         (tid, p["segment"], p["part"], p["n"], p["seq_min"], p["seq_max"], p["sha256"], p["data"]))
        expected = [{"segment": p["segment"], "part": p["part"], "n": p["n"], "sha256": p["sha256"]} for p in parts]
        conn.execute("INSERT INTO path_complete(run_id, trade_id, completed, expected_parts, raw_truncated) "
                     "VALUES (1,?,1,?,?)", (tid, json.dumps(expected), int(tweak.get("truncated", 0))))
        if tweak.get("note"):
            conn.execute("INSERT INTO notes(run_id, kind, payload) VALUES (1,'drop',?)",
                         (pdj.drop_note_payload("path_parts", tid, "raw0", 0),))
    conn.commit()
    conn.close()
    return path


def test_independent_recompute_agrees_with_worker(tmp_path):
    path = build(tmp_path, [("bad", series(down_at=30), {}), ("good", series(up_at=30), {}),
                            ("flat", series(), {}), ("both", series(down_at=20, up_at=40), {}),
                            ("band", series(down_at=30, extra=(tick(9_999, M0 + 60 * NS + 10_000_000, PX * (1 + 6e-4)),)), {})])
    out = pl.check(path)
    assert out[(1, "bad")] == {"label": 1, "status": "ok"}
    assert out[(1, "good")] == {"label": 0, "status": "ok"}
    assert out[(1, "flat")] == {"label": 0, "status": "ok"}
    assert out[(1, "both")] == {"label": 0, "status": "ok"}
    assert out[(1, "band")] == {"label": None, "status": "stored_unknown"}     # touch in (m0+60, m1+60]


def test_conflict_turns_known_into_unknown(tmp_path):
    path = build(tmp_path, [("x", series(down_at=30), {"label": 0})])          # worker wrote 0, ticks say 1
    assert pl.check(path)[(1, "x")] == {"label": None, "status": "conflict"}


def test_missing_part_without_note_is_unexplained(tmp_path):
    path = build(tmp_path, [("x", series(down_at=30), {"drop_parts": (0,)})])
    assert pl.check(path)[(1, "x")] == {"label": None, "status": "unexplained_absence"}


def test_missing_part_with_drop_note_is_documented(tmp_path):
    path = build(tmp_path, [("x", series(down_at=30), {"drop_parts": (0,), "note": True})])
    assert pl.check(path)[(1, "x")] == {"label": 1, "status": "documented_absence"}


def test_mixed_source_in_window(tmp_path):
    rest = tick(10_000, M0 + 30 * NS, PX, src="binance_rest")
    path = build(tmp_path, [("x", series(extra=(rest,)), {})])
    assert pl.check(path)[(1, "x")]["status"] == "stored_unknown"


def test_check_opens_read_only(tmp_path):
    path = build(tmp_path, [("x", series(), {})])
    before = open(path, "rb").read()
    pl.check(path)
    assert open(path, "rb").read() == before
