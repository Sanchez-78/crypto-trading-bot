"""Phase-1 tests for src/services/paper_decision_journal_v1.py (design rev. 16, §E1 subset: core only).

All paths live in tmp_path; clocks are injected; no production path is touched.
"""
import json
import os
import sqlite3
import threading
import time
from types import SimpleNamespace

import pytest

from src.services import paper_decision_journal_v1 as pdj

NS = pdj.NS
ON = {pdj.FLAG_ENV: "true"}


class Clock:
    def __init__(self, t_ns=1_000 * NS, wall_ns=1_800_000_000 * NS):
        self.t = t_ns
        self.w = wall_ns

    def mono(self):
        return self.t

    def wall(self):
        return self.w

    def adv(self, s):
        self.t += int(s * NS)
        self.w += int(s * NS)


def big_disk(_path):
    return SimpleNamespace(f_bavail=10 ** 7, f_frsize=1024 * 1024)  # ~10 TB


@pytest.fixture(autouse=True)
def _reset():
    pdj._reset_for_tests()
    yield
    j = pdj._JOURNAL
    if j is not None and j._conn is not None:
        try:
            j._conn.close()
        except Exception:
            pass
    pdj._reset_for_tests()


def cfg_for(tmp_path, clock, **kw):
    base = dict(db_path=str(tmp_path / "j.sqlite"), status_path=str(tmp_path / "status.json"),
                stopped_marker=str(tmp_path / "j.STOPPED"), mono_ns=clock.mono, wall_ns=clock.wall,
                boot_id_path=str(tmp_path / "boot_id"), statvfs=big_disk)
    base.update(kw)
    (tmp_path / "boot_id").write_text("boot-1\n")
    return pdj.JournalConfig(**base)


def activate(tmp_path, clock, **kw):
    return pdj.activate(cfg_for(tmp_path, clock, **kw), environ=ON, start_threads=False)


def rows(j, sql):
    return j._conn.execute(sql).fetchall()


# ── disabled ──────────────────────────────────────────────────────────────────────────────────────────────
def test_disabled_is_inert(tmp_path):
    clock = Clock()
    assert pdj.activate(cfg_for(tmp_path, clock), environ={}, start_threads=False) is None
    assert pdj._J is None and pdj._JOURNAL is None and pdj._STOPPED
    assert not (tmp_path / "j.sqlite").exists()
    assert pdj.boundary("BTCUSDT", {"run_id": 1}) is None
    assert pdj.put_research_close("t1", {}, {}) is False
    assert threading.active_count() >= 1  # no journal threads were started
    assert not any(t.name.startswith("pdj-") for t in threading.enumerate())


# ── lifecycle (A5) ────────────────────────────────────────────────────────────────────────────────────────
def test_activation_registers_run_and_clean_shutdown(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    assert j is not None and not j.stopped and pdj._J == j.ingest
    run = rows(j, "SELECT run_id, boot_id, pid, proc_nonce, end_kind FROM runs")
    assert run == [(j.run_id, "boot-1", os.getpid(), j.proc_nonce, None)]
    assert rows(j, "SELECT phase FROM control") == [("pre_t0",)]
    j.shutdown()
    assert rows(j, "SELECT end_kind, end_reason FROM runs") == [("clean", "shutdown")]
    assert not (tmp_path / "j.STOPPED").exists()


def test_unclean_previous_run_refuses_and_marks(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j._conn.close()  # simulated crash: no end_kind
    pdj._reset_for_tests()
    j2 = activate(tmp_path, clock)
    assert j2.stopped and j2.stopped_reason == "unclean_previous_run"
    assert pdj._J is None
    assert (tmp_path / "j.STOPPED").read_text() == "unclean_previous_run"
    j2._conn.close()
    pdj._reset_for_tests()
    j3 = activate(tmp_path, clock)
    assert j3.stopped and j3.stopped_reason == "stopped_marker"


def test_pre_t0_deadline_refuses_restart(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.shutdown()
    j._conn.close()
    pdj._reset_for_tests()
    clock.adv(8 * 86400)
    j2 = activate(tmp_path, clock)
    assert j2.stopped and j2.stopped_reason == "no_takeover"
    assert (tmp_path / "j.STOPPED").exists()


def test_watchdog_period_end_and_deadline(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j._conn.execute("UPDATE control SET phase='collecting', T0=?, T_end=?",
                    (clock.w / NS, clock.w / NS + 100.0))
    clock.adv(100 + 3 * 3600 + 61)
    j.worker_beat = j.writer_beat = clock.t
    j.watchdog_step()
    assert j.stopped and j.stopped_reason == "period_end"


# ── producers ─────────────────────────────────────────────────────────────────────────────────────────────
def test_ingest_cap_counts_drops_per_symbol(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    monkeypatch.setattr(pdj, "TICK_CAP", 2)
    for _ in range(3):
        j.ingest("A", 1.0, 1.1, 1, 1, True, "binance_ws")
    assert j.drops["A"] == 1 and j.n_ticks == 2 and j.seq == 3


def test_lock_timeout_stops_journal_not_caller(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.lock.acquire()
    try:
        t0 = time.monotonic()
        j.ingest("A", 1.0, 1.1, 1, 1, True, "binance_ws")
        assert time.monotonic() - t0 < 1.0
    finally:
        j.lock.release()
    assert j.stopped and pdj._FAULT and j.stopped_reason == "lock_timeout"
    assert (tmp_path / "j.STOPPED").exists()
    j.ingest("A", 1.0, 1.1, 1, 1, True, "binance_ws")  # returns before the lock
    assert j.n_ticks == 0


def test_mark_overflow_stops(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    monkeypatch.setattr(pdj, "MARK_CAP", 1)
    j.mark("flush", "A")
    j.mark("flush", "A")
    assert j.stopped_reason == "marker_overflow"


def test_priority_overflow_stops(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.priority = pdj.queue.Queue(maxsize=1)
    assert j.put_priority("notes", {"kind": "a"})
    assert not j.put_priority("notes", {"kind": "b"})
    assert j.stopped_reason == "priority_overflow"


# ── gaps and completeness (A0) ────────────────────────────────────────────────────────────────────────────
def _gaps_for(lost):
    st = pdj._SymState()
    drops = 0
    for i, mono in enumerate(range(100, 107)):
        if mono in lost:
            drops += 1
            continue
        st.note_item(mono, drops)
    return st.gaps


def test_different_loss_patterns_give_different_gaps():
    # ticks at 100..106, the listed ones lost -> processed items are the rest
    assert _gaps_for({101, 102, 105}) != _gaps_for({101, 104, 105})


def test_first_item_with_drops_makes_window_incomplete():
    st = pdj._SymState()
    st.note_item(500, 3)
    assert not st.window_complete(500, 600)
    st2 = pdj._SymState()
    st2.note_item(500, 0)
    assert st2.window_complete(500, 600)


def test_equal_mono_gap_hits_window_at_that_time():
    st = pdj._SymState()
    st.note_item(100, 0)
    st.note_item(200, 0)
    st.note_item(200, 1)  # drop between two ticks with the same mono -> [200, 200]
    assert st.gaps == [(200, 200)]
    assert not st.window_complete(200, 300)
    assert st.window_complete(201, 300)


def test_ring_trim_raises_invalid_before_monotonically():
    st = pdj._SymState()
    for k in range(0, 300):
        t = (k, "A", k * NS, 0, 1.0, 1.1, 1, 1, True, "binance_ws", 0)
        st.note_item(t[pdj.T_MONO], 0)
        st.add_tick(t)
    inv = st.invalid_before
    assert inv >= (299 - 240) * NS - NS
    st.note_item(300 * NS, 0)
    assert st.invalid_before >= inv


# ── boundary features (A2) ────────────────────────────────────────────────────────────────────────────────
def _feed(j, clock, seconds, sym="A", src="binance_ws", start_px=100.0, step=0.01):
    px = start_px
    for i in range(seconds):
        px += step if i % 2 == 0 else -step / 2
        j.ingest(sym, px, px + 0.02, 1.0, 2.0, True, src)
        clock.adv(1.0)


REF = {"run_id": 7, "attempt_seq": 1, "run_ref": "7:1", "side_sign": 1, "reference_price": 100.0,
       "learning_source": "trend_cost_aware_paper_probe_v2", "regime": "BULL_TREND",
       "gross_expected_move_bps": 12.0, "uncertainty_buffer_bps": 3.0}


def _snapshot(j):
    j.worker_step()
    j.writer_step(force=True)
    r = rows(j, "SELECT scoreable, features, boundary_seq FROM snapshots")
    return r[-1][0], (json.loads(r[-1][1]) if r[-1][1] else None), r[-1][2]


def test_boundary_features_complete_window(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 200)
    ref = pdj.boundary("A", REF)
    assert ref["collecting"] is True and ref["boundary_mono_ns"] == clock.t
    scoreable, f, _ = _snapshot(j)
    assert scoreable == 1
    for k in ("spread_bps", "ret_side_10", "ret_side_30", "ret_side_60", "vol_60s", "vol_180s",
              "range_60s_bps", "ticks_60s", "obi_side", "drift_since_signal_bps"):
        assert f[k]["null_kind"] == "none", k
    assert f["ticks_60s"]["v"] == 59
    assert len(f["features_input_digest"]) == 64


def test_boundary_loss_inside_window_gives_loss_null(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 190)
    monkeypatch.setattr(pdj, "TICK_CAP", j.n_ticks)  # next tick is dropped
    _feed(j, clock, 1)
    monkeypatch.setattr(pdj, "TICK_CAP", 20_000)
    _feed(j, clock, 9)
    pdj.boundary("A", REF)
    _, f, _ = _snapshot(j)
    assert f["ret_side_10"]["null_kind"] == "loss"
    assert f["vol_60s"]["null_kind"] == "loss"
    assert f["range_60s_bps"]["null_kind"] == "loss"


def test_mixed_source_window_is_loss(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 195)
    _feed(j, clock, 1, src="binance_rest")
    _feed(j, clock, 4)
    pdj.boundary("A", REF)
    _, f, _ = _snapshot(j)
    assert f["ret_side_10"]["null_kind"] == "loss"
    assert f["spread_bps"]["null_kind"] == "none"


def test_no_look_ahead_after_boundary(tmp_path):
    clock_a, clock_b = Clock(), Clock()
    (tmp_path / "a").mkdir()
    ja = activate(tmp_path / "a", clock_a)
    pdj._ENABLED = True
    _feed(ja, clock_a, 200)
    pdj.boundary("A", REF)
    _feed(ja, clock_a, 30, step=5.0)  # wildly different later data
    _, fa, _ = _snapshot(ja)
    ja._conn.close()
    pdj._reset_for_tests()
    (tmp_path / "b").mkdir()
    jb = activate(tmp_path / "b", clock_b)
    pdj._ENABLED = True
    _feed(jb, clock_b, 200)
    pdj.boundary("A", REF)
    _, fb, _ = _snapshot(jb)
    assert fa == fb


def test_boundary_when_stopped_returns_ref_without_mark(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    j.stop("test")
    ref = pdj.boundary("A", REF)
    assert ref["collecting"] is False and ref["boundary_mono_ns"] == clock.t
    assert j.n_marks == 0


# ── writer / disk (A5) ────────────────────────────────────────────────────────────────────────────────────
def test_disk_reserve_stops_with_marker(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock, statvfs=lambda _p: SimpleNamespace(f_bavail=1, f_frsize=1024))
    j.put_priority("notes", {"run_id": j.run_id, "kind": "x", "payload": "y"})
    j.writer_step()
    assert j.stopped_reason == "disk_skip"
    assert (tmp_path / "j.STOPPED").read_text() == "disk_skip"
    assert rows(j, "SELECT stopped_reason FROM control") == [("disk_skip",)]


def test_research_close_written_and_refused_when_stopped(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    assert pdj.put_research_close("t1", {"open_seq": 1}, {"pid": 5, "proc_nonce": "n"})
    j.writer_step(force=True)
    r = rows(j, "SELECT trade_id, research, research_close FROM research_close")
    assert r[0][0] == "t1" and json.loads(r[0][1]) == {"open_seq": 1}
    j.stop("test")
    assert pdj.put_research_close("t2", {}, {}) is False


# ── watchdog health row (A0 bod 6, rev. 14 read order) ────────────────────────────────────────────────────
def test_health_reads_pipeline_tick_before_executor_counters(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._LAST_PIPELINE_TICK = (111, 1)
    state = {"seq": 1200}

    def reader():
        # a pipeline pass completes between the two readings: new tick + one more open
        pdj._LAST_PIPELINE_TICK = (222, 1)
        state["seq"] += 1
        return state["seq"], 0, 0, os.getpid(), j.proc_nonce

    pdj.register_executor_reader(reader)
    row = j.health_row()
    assert row["last_pipeline_tick_mono"] == 111 and row["paper_open_seq"] == 1201


def test_watchdog_stale_worker_stops(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    clock.adv(31)
    j.writer_beat = clock.t
    j.watchdog_step()
    assert j.stopped_reason == "worker_stale"
    assert json.loads((tmp_path / "status.json").read_text())["stopped_reason"] == "worker_stale"


def test_hook_fault_sets_flags(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj.hook_fault()
    assert pdj._FAULT and pdj._STOPPED and j.stopped
    j.shutdown()
    assert rows(j, "SELECT end_kind FROM runs") == [("fault",)]
