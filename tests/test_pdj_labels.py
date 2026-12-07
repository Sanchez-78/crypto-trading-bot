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
WALL = 1_800_000_000.25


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
        for t in tweak.get("raw_ticks", ticks):         # what raw0 kept (may differ when truncated)
            raw += pdj.RAW_STRUCT.pack(t[pdj.T_SEQ], t[pdj.T_MONO], t[pdj.T_BID], t[pdj.T_ASK],
                                       pdj._SRC_CODE[t[pdj.T_SRC]])
        label, why = lab.result(False)
        parts = pdj._pack_raw_parts(raw)
        conn.execute("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1,'attempt',?,?)",
                     (tid, json.dumps({"status": "opened", "trade_id": tid,
                                       "anchor": {"m0": M0, "m1": tweak.get("m1", M1),
                                                  "entry_wall": tweak.get("wall", WALL)}})))
        conn.execute("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1,'open',?,?)",
                     (tid, json.dumps({"trade_id": tid, "side": "BUY", "entry_price": PX,
                                       "entry_ts": tweak.get("entry_ts", tweak.get("wall", WALL))})))
        row = {"label": label, "unknown": why, "digest": None if tweak.get("no_digest") else lab.digest.hexdigest()}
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
        for part in tweak.get("notes", (0,) if tweak.get("note") else ()):
            conn.execute("INSERT INTO notes(run_id, kind, payload) VALUES (1,'drop',?)",
                         (pdj.drop_note_payload("path_parts", tid, "raw0", part),))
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



def filler(n=9000):
    """Ticks long before the label window (seq 1..n): they only make raw0 span several parts."""
    return [tick(1 + i, M0 - 200 * NS + i * 1_000_000, PX) for i in range(n)]


def shifted(ticks, k):
    out = []
    for t in ticks:
        t = list(t)
        t[pdj.T_SEQ] += k
        out.append(tuple(t))
    return out


def test_each_missing_part_needs_its_own_note(tmp_path):
    ticks = filler() + shifted(series(down_at=30), 9000)
    path = build(tmp_path, [("x", ticks, {"drop_parts": (0, 1), "notes": (0,)})])
    assert pl.check(path)[(1, "x")] == {"label": None, "status": "unexplained_absence"}
    p2 = tmp_path / "two"
    p2.mkdir()
    path2 = build(p2, [("x", ticks, {"drop_parts": (0, 1), "notes": (0, 1)})])
    assert pl.check(path2)[(1, "x")] == {"label": 1, "status": "documented_absence"}


def test_truncated_with_decisive_contradiction_is_conflict(tmp_path):
    rest = tick(10_000, M0 + 30 * NS, PX, src="binance_rest")
    path = build(tmp_path, [("x", series(down_at=30), {"truncated": 1})])
    assert pl.check(path)[(1, "x")] == {"label": 1, "status": "documented_absence"}
    p2 = tmp_path / "mixed"
    p2.mkdir()
    # the worker saw only ws ticks (label 1), the archived raw0 holds a REST tick in the window
    import sqlite3 as sq
    path2 = build(p2, [("x", series(down_at=30), {"truncated": 1})])
    conn = sq.connect(path2)
    raw = b"".join(pdj.RAW_STRUCT.pack(t[pdj.T_SEQ], t[pdj.T_MONO], t[pdj.T_BID], t[pdj.T_ASK],
                                       pdj._SRC_CODE[t[pdj.T_SRC]]) for t in series(down_at=30) + [rest])
    part = pdj._pack_raw_parts(raw)[0]
    conn.execute("UPDATE path_parts SET n=?, sha256=?, data=? WHERE trade_id='x'", (part["n"], part["sha256"],
                                                                                    part["data"]))
    conn.execute("UPDATE path_complete SET expected_parts=? WHERE trade_id='x'",
                 (json.dumps([{"segment": "raw0", "part": 0, "n": part["n"], "sha256": part["sha256"]}]),))
    conn.commit()
    conn.close()
    assert pl.check(path2)[(1, "x")] == {"label": None, "status": "conflict"}


def test_wide_anchor_is_conflict(tmp_path):
    path = build(tmp_path, [("x", series(), {"m1": M0 + 100_000_000})])
    assert pl.check(path)[(1, "x")]["label"] is None


def test_missing_digest_on_complete_data_is_conflict(tmp_path):
    path = build(tmp_path, [("x", series(down_at=30), {"no_digest": True})])
    assert pl.check(path)[(1, "x")] == {"label": None, "status": "conflict"}


def test_symlinked_journal_path_refused(tmp_path):
    import pytest
    path = build(tmp_path, [("x", series(), {})])
    link = str(tmp_path / "alias.sqlite")
    try:
        os.symlink(path, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    with pytest.raises(ValueError, match="journal_copy_path_not_a_real_file"):
        pl.check(link)



def test_part_numbering_must_start_at_zero(tmp_path):
    ticks = filler() + shifted(series(down_at=30), 9000)
    path = build(tmp_path, [("x", ticks, {"drop_parts": (0,)})])
    import sqlite3 as sq
    conn = sq.connect(path)
    exp = json.loads(conn.execute("SELECT expected_parts FROM path_complete").fetchone()[0])
    conn.execute("UPDATE path_complete SET expected_parts=?", (json.dumps([e for e in exp if e["part"] != 0]),))
    conn.commit()
    conn.close()
    assert pl.check(path)[(1, "x")] == {"label": None, "status": "unexplained_absence"}


def test_band_touch_with_coverage_gap_is_conflict_when_truncated(tmp_path):
    full = series(down_at=30)
    kept = [t for t in full if not 40 * NS < t[pdj.T_MONO] - M0 < 50 * NS]                     # 10 s gap
    path = build(tmp_path, [("x", full, {"truncated": 1, "raw_ticks": kept})])
    assert pl.check(path)[(1, "x")] == {"label": 1, "status": "documented_absence"}            # gap only
    p2 = tmp_path / "band"
    p2.mkdir()
    band = tick(9_999, M0 + 60 * NS + 10_000_000, PX * (1 + 6e-4))
    path2 = build(p2, [("x", full, {"truncated": 1, "raw_ticks": kept + [band]})])
    assert pl.check(path2)[(1, "x")] == {"label": None, "status": "conflict"}


def test_integer_entry_wall_accepted(tmp_path):
    path = build(tmp_path, [("x", series(down_at=30), {"wall": 1_800_000_000}),
                            ("big", series(down_at=30), {"wall": 10 ** 400})])
    out = pl.check(path)
    assert out[(1, "x")] == {"label": 1, "status": "ok"}
    assert out[(1, "big")] == {"label": 1, "status": "ok"}           # no OverflowError on huge ints
