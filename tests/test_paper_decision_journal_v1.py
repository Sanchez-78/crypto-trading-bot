"""Phase-1 tests for src/services/paper_decision_journal_v1.py (design rev. 16, §E1 subset: core only).

All paths live in tmp_path; clocks are injected; no production path is touched.
"""
import json
import os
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


def flush(j):
    while j.writer_step():
        pass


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
    assert not (tmp_path / "j.STOPPED").exists()  # producer path does no I/O
    j.writer_step()                                  # journal thread persists the stop
    assert (tmp_path / "j.STOPPED").read_text() == "lock_timeout"
    j.ingest("A", 1.0, 1.1, 1, 1, True, "binance_ws")  # returns before the lock
    assert j.n_ticks == 0


def test_mark_overflow_stops(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    monkeypatch.setattr(pdj, "MARK_CAP", 1)
    assert j.mark("flush", "A")[1] is True
    assert j.mark("flush", "A")[1] is False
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
    for mono in range(100, 107):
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
    flush(j)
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
    flush(j)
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


# ── phase-1 review fixes (Codex 2026-12-04) ──────────────────────────────────────────────────────────────
def test_boundary_with_full_marks_reports_not_collecting(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    monkeypatch.setattr(pdj, "MARK_CAP", 0)
    ref = pdj.boundary("A", REF)
    assert ref["collecting"] is False and ref["run_id"] == j.run_id


def test_ref_mutation_after_boundary_does_not_change_snapshot(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 200)
    ref = dict(REF)
    pdj.boundary("A", ref)
    ref["reference_price"] = 1.0
    _, f, _ = _snapshot(j)
    assert abs(f["drift_since_signal_bps"]["v"]) < 1000


def test_rest_tick_after_quote_invalidates_quote_but_not_tick_count(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 199)
    j.ingest("A", 100.0, 100.02, 1.0, 1.0, True, "binance_rest")
    pdj.boundary("A", REF)
    _, f, _ = _snapshot(j)
    assert f["spread_bps"]["null_kind"] == "loss" and f["quote"] is None


def test_stale_quote_keeps_ticks_60s(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 200)
    clock.adv(6)
    pdj.boundary("A", REF)
    _, f, _ = _snapshot(j)
    assert f["quote"] is None and f["ticks_60s"]["null_kind"] == "none"
    assert f["range_60s_bps"]["null_kind"] == "loss"


def test_nan_quantity_gives_natural_null_obi_and_serializes(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    _feed(j, clock, 200)
    j.ingest("A", 100.0, 100.02, float("nan"), 1.0, True, "binance_ws")
    pdj.boundary("A", REF)
    scoreable, f, _ = _snapshot(j)
    assert scoreable == 1 and f["quote"]["bq"] is None and f["obi_side"]["null_kind"] == "natural"


def test_start_refusals_for_inconsistent_state(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j._conn.execute("UPDATE control SET phase='collecting'")  # collecting without T0/T_end
    j.shutdown()
    j._conn.close()
    pdj._reset_for_tests()
    j2 = activate(tmp_path, clock)
    assert j2.stopped_reason == "control_unreadable"
    j2._conn.execute("DELETE FROM control")
    j2._conn.close()
    pdj._reset_for_tests()
    j3 = activate(tmp_path, clock)
    assert j3.stopped_reason == "control_unreadable"


def test_status_with_reason_refuses_start(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.shutdown()
    j._conn.close()
    (tmp_path / "status.json").write_text(json.dumps({"stopped_reason": "disk_skip"}))
    pdj._reset_for_tests()
    assert activate(tmp_path, clock).stopped_reason == "status_stopped"


def test_period_end_at_equality(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j._conn.execute("UPDATE control SET phase='collecting', T0=?, T_end=?", (clock.w / NS - 10, clock.w / NS))
    clock.adv(3 * 3600)
    j.worker_beat = j.writer_beat = clock.t
    j.watchdog_step()
    assert j.stopped_reason == "period_end"
    assert rows(j, "SELECT end_kind, end_reason FROM runs") == [("clean", "period_end")]


def test_shutdown_with_live_thread_leaves_run_unconfirmed(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    block = threading.Event()
    th = threading.Thread(target=block.wait, daemon=True)
    th.start()
    j._threads.append(th)
    j.shutdown(timeout_s=0.05)
    block.set()
    assert rows(j, "SELECT end_kind FROM runs") == [(None,)]


def test_writer_batches_respect_real_bytes(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    big = "é" * (700 * 1024)  # 1.4 MiB in UTF-8
    for _ in range(2):
        j.put_priority("notes", {"run_id": j.run_id, "kind": "big", "payload": big})
    assert j.writer_step() == 1
    assert j.writer_step() == 1
    assert len(rows(j, "SELECT id FROM notes")) == 2


def test_note_pipeline_tick_inert_when_disabled():
    pdj.note_pipeline_tick()
    assert pdj._LAST_PIPELINE_TICK is None


# ── phase-1 review round 2 fixes ─────────────────────────────────────────────────────────────────────────
def test_status_without_db_is_state_conflict(tmp_path):
    clock = Clock()
    (tmp_path / "status.json").write_text(json.dumps({"stopped_reason": None}))
    assert activate(tmp_path, clock).stopped_reason == "state_conflict"
    assert not (tmp_path / "j.sqlite").exists()


def test_watchdog_applies_start_validation_to_control(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j._conn.execute("UPDATE control SET stopped_reason='unclean_previous_run'")  # written by a second start
    j.worker_beat = j.writer_beat = clock.t
    j.watchdog_step()
    assert j.stopped and j.stopped_reason == "control_reason"


def test_write_failure_prevents_clean_end(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.put_priority("no_such_table", {"x": 1})
    j.shutdown()
    assert j.stopped_reason == "db_error"
    assert rows(j, "SELECT end_kind FROM runs") == [("fault",)]
    assert (tmp_path / "j.STOPPED").exists()


def test_events_accepted_before_stop_are_written_at_shutdown(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.put_event("open", {"trade_id": "t1", "run_ref": "1:1"})
    j.shutdown()
    assert rows(j, "SELECT kind, trade_id FROM events") == [("open", "t1")]
    assert rows(j, "SELECT end_kind FROM runs") == [("clean",)]


def test_oversized_row_is_loss_and_stops(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.put_priority("notes", {"run_id": j.run_id, "kind": "huge", "payload": "x" * (3 * 1024 * 1024)})
    assert j.writer_step() == 0
    assert j.stopped_reason == "row_too_large" and j.data_loss


# ── phase-1 review round 3 fixes ─────────────────────────────────────────────────────────────────────────
def test_status_null_is_not_missing(tmp_path):
    clock = Clock()
    (tmp_path / "status.json").write_text("null")
    assert activate(tmp_path, clock).stopped_reason == "state_conflict"


def test_infinite_or_unordered_control_times_refused():
    assert pdj.control_problem({"phase": "collecting", "T0": 1.0, "T_end": float("inf")}, 5.0) == "control_unreadable"
    assert pdj.control_problem({"phase": "collecting", "T0": 9.0, "T_end": 5.0}, 1.0) == "control_unreadable"
    assert pdj.control_problem({"phase": "pre_t0", "activation_deadline": float("nan")}, 1.0) == "control_unreadable"
    assert pdj.control_problem({"phase": "collecting", "T0": 1.0, "T_end": 5.0}, 2.0) is None


def test_full_queue_keeps_accepted_items_for_drain(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.priority = pdj.queue.Queue(maxsize=1)
    j.put_event("open", {"trade_id": "t1"})
    j.put_event("open", {"trade_id": "t2"})
    j.shutdown()
    assert [r[0] for r in rows(j, "SELECT trade_id FROM events ORDER BY id")] == ["t1", "t2"]
    assert not j.data_loss and j.stopped_reason == "priority_overflow"
    assert rows(j, "SELECT end_kind FROM runs") == [("fault",)]


def test_bytearray_counts_real_bytes_and_unknown_types_rejected(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    assert j._row_bytes({"a": bytearray(3 * 1024 * 1024)}) == 3 * 1024 * 1024
    assert j._row_bytes({"a": object()}) is None
    j.put_priority("notes", {"run_id": j.run_id, "kind": "b", "payload": bytearray(3 * 1024 * 1024)})
    assert j.writer_step() == 0 and j.stopped_reason == "row_too_large"


def test_shutdown_caller_bounded_by_timeout(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    block = threading.Event()
    th = threading.Thread(target=block.wait, daemon=True)
    th.start()
    j._threads.append(th)
    t0 = time.monotonic()
    j.shutdown(timeout_s=0.2)
    assert time.monotonic() - t0 < 1.0
    block.set()


# ── phase-1 review round 4 fixes ─────────────────────────────────────────────────────────────────────────
def test_overflow_keeps_fifo_across_three_events(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.priority = pdj.queue.Queue(maxsize=1)
    for t in ("t1", "t2", "t3"):
        j.put_event("ev", {"trade_id": t})
    j.worker_step()
    j.put_event("ev", {"trade_id": "late"})  # rejected: journal already stopped by the overflow
    j.shutdown()
    assert [r[0] for r in rows(j, "SELECT trade_id FROM events ORDER BY id")] == ["t1", "t2", "t3"]


class _PausingLock:
    """Lock wrapper that pauses one producer thread between its unlocked check and the lock acquisition."""

    def __init__(self, inner, producer_ident):
        self.inner, self.producer, self.at_gate, self.go = inner, producer_ident, threading.Event(), threading.Event()

    def acquire(self, blocking=True, timeout=-1):
        if threading.get_ident() == self.producer():
            self.at_gate.set()
            self.go.wait(5)
        return self.inner.acquire(blocking, timeout) if timeout != -1 else self.inner.acquire(blocking)

    def release(self):
        self.inner.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()


def test_producer_paused_before_lock_cannot_append_after_close(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    holder = {}
    gate = _PausingLock(j.lock, lambda: holder.get("id"))
    j.lock = gate

    def producer():
        holder["id"] = threading.get_ident()
        j.put_event("ev", {"trade_id": "late"})   # passes the unlocked stopped check, then pauses

    th = threading.Thread(target=producer)
    th.start()
    assert gate.at_gate.wait(5)
    j.shutdown()                                   # closes intake while the producer is paused
    gate.go.set()
    th.join(5)
    assert not j.events
    assert rows(j, "SELECT end_kind FROM runs") == [("clean",)]


def test_health_and_research_close_refused_after_close(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.shutdown()
    assert j.put_priority("health", {"run_id": j.run_id}) is False
    assert pdj.put_research_close("r", {}, {}) is False


def test_research_close_collision_is_loss_without_waiting(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    calls = []

    class SpyLock:
        def acquire(self, blocking=True, timeout=-1):
            calls.append((blocking, timeout))
            return False

        def release(self):
            raise AssertionError("not acquired")

    j.intake_lock = SpyLock()
    assert pdj.put_research_close("r", {}, {}) is False
    assert calls == [(False, -1)]
    assert j.data_loss and j.stopped_reason == "intake_collision"


def test_oversized_buffer_rejected_before_copy(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.put_priority("notes", {"run_id": j.run_id, "kind": "b", "payload": memoryview(bytearray(3 * 1024 * 1024))})
    results = []
    real = pdj.DecisionJournal._freeze_row
    monkeypatch.setattr(pdj.DecisionJournal, "_freeze_row", staticmethod(lambda r: (results.append(real(r)),
                                                                                     results[-1])[1]))
    assert j.writer_step() == 0 and j.stopped_reason == "row_too_large"
    assert results == [None]  # rejected from memoryview.nbytes, no copy was made


def test_end_not_confirmed_when_db_locked_past_deadline(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    other = pdj.sqlite3.connect(str(tmp_path / "j.sqlite"), isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    try:
        t0 = time.monotonic()
        j.shutdown(timeout_s=0.3)
        assert time.monotonic() - t0 < 1.5
    finally:
        other.execute("ROLLBACK")
        other.close()
    time.sleep(0.5)
    assert rows(j, "SELECT end_kind FROM runs") == [(None,)]


def test_bytearray_measured_and_written_as_same_copy(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    seen = []
    real = j._insert_batch
    monkeypatch.setattr(j, "_insert_batch", lambda batch: (seen.extend(batch), real(batch)))
    j.put_priority("notes", {"run_id": j.run_id, "kind": "b", "payload": bytearray(b"abc")})
    assert j.writer_step() == 1
    assert type(seen[0][1]["payload"]) is bytes  # the measured value is the immutable value written


def test_dangling_status_link_refused(tmp_path):
    clock = Clock()
    try:
        os.symlink(str(tmp_path / "missing.json"), str(tmp_path / "status.json"))
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this host")
    assert activate(tmp_path, clock).stopped_reason == "status_unreadable"


# ── phase-1 review round 6 fixes ─────────────────────────────────────────────────────────────────────────
def test_collision_settled_before_end_is_confirmed(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    in_put, go = threading.Event(), threading.Event()

    class SlowLock:
        def acquire(self, blocking=True, timeout=-1):
            if threading.current_thread().name == "producer":
                in_put.set()
                go.wait(5)          # the producer is preempted after the failed acquire, before data_loss
                return False
            return True

        def release(self):
            pass

    j.intake_lock = SlowLock()
    th = threading.Thread(target=lambda: pdj.put_research_close("r", {}, {}), name="producer")
    th.start()
    assert in_put.wait(5)
    threading.Timer(0.05, go.set).start()
    j.shutdown(timeout_s=1.0)
    th.join(5)
    assert rows(j, "SELECT end_kind FROM runs") != [("clean",)]


def test_exported_bytearray_cannot_grow_between_check_and_copy():
    buf = bytearray(1)
    row = {"payload": buf}
    frozen = pdj.DecisionJournal._freeze_row(row)
    assert frozen == {"payload": b"\x00"}
    big = bytearray(3 * 1024 * 1024)
    assert pdj.DecisionJournal._freeze_row({"payload": big}) is None


def test_freeze_row_uses_one_snapshot_of_items():
    class SwappingRow(dict):
        """items() returns the original values first, then a swapped-in bytearray on later calls."""

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.calls = 0

        def items(self):
            self.calls += 1
            if self.calls > 1:
                self["payload"] = bytearray(1)
            return super().items()

    row = SwappingRow(payload=None)
    frozen = pdj.DecisionJournal._freeze_row(row)
    assert frozen == {"payload": None} and row.calls == 1


# ── phase 1b: anchor join, fast_bad label, path segments (A3, A4, §B label) ─────────────────────────────
import struct as _struct
import zlib as _zlib

PX = 100.0


def _tick_at(j, clock, t_ns, bps=0.0, src="binance_ws", sym="A"):
    """Tick whose mid is PX * (1 + bps/1e4) at absolute mono t_ns."""
    clock.t = t_ns
    mid = PX * (1 + bps / 1e4)
    j.ingest(sym, mid - 0.005, mid + 0.005, 1.0, 1.0, True, src)


def _open_path(j, clock, t0, m1_off_ns=10_000_000, entry_ts=None, side="BUY", tid="T1", sym="A", hold_s=600):
    m0, m1 = t0, t0 + m1_off_ns
    wall = 1_800_000_000.5
    j.put_event("attempt", {"attempt_seq": 1, "run_ref": "x", "status": "opened", "trade_id": tid,
                            "anchor": {"m0": m0, "m1": m1, "entry_wall": wall}})
    j.put_event("open", {"trade_id": tid, "symbol": sym, "side": side, "entry_price": PX,
                         "entry_ts": wall if entry_ts is None else entry_ts, "effective_hold_s": hold_s})
    j.worker_step()
    return m0, m1


def _run_label(tmp_path, offsets_bps, m1_off_ns=10_000_000, **kw):
    """Ticks every second 10 s before entry .. 75 s after, overridden at given offsets (s -> bps)."""
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base, m1_off_ns=m1_off_ns, **kw)
    times = {int(base + k * NS): 0.0 for k in range(1, 76)}
    for off_s, bps in offsets_bps.items():
        times[int(base + off_s * NS)] = bps
    for t_ns in sorted(times):
        _tick_at(j, clock, t_ns, times[t_ns])
        j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()          # schedules label_end and raw0_end marks
    j.worker_step()          # processes them
    j.put_event("close", {"trade_id": kw.get("tid", "T1"), "exit_reason": "TIMEOUT", "close_mono_ns": clock.t})
    j.worker_step()
    flush(j)
    return j


def _path(j, tid="T1"):
    cur = j._conn.execute(
        "SELECT l.label, l.label_unknown, c.completed, c.expected_parts, p.start_lost, c.end_reason "
        "FROM paths p LEFT JOIN labels l USING(run_id, trade_id) LEFT JOIN path_complete c USING(run_id, trade_id) "
        "WHERE p.trade_id=?", (tid,))
    return cur.fetchone()


def test_label_fast_bad_down_touch_in_core(tmp_path):
    j = _run_label(tmp_path, {30: -11.0})
    label, why, completed, parts, start_lost, end = _path(j)
    assert (label, why, completed, start_lost, end) == (1, None, 1, 0, "TIMEOUT")
    segs = [p["segment"] for p in json.loads(parts)]
    assert "raw0" in segs


def test_label_zero_when_up_touch_in_core(tmp_path):
    j = _run_label(tmp_path, {20: 6.0, 30: -11.0})
    assert _path(j)[:2] == (0, None)


def test_label_zero_when_minus_ten_not_reached(tmp_path):
    j = _run_label(tmp_path, {30: -9.0})
    assert _path(j)[:2] == (0, None)


def test_r6_band_touches_make_label_ambiguous(tmp_path):
    # anchor [0, 40 ms]; +6 bps at 10 ms (band [m0, m1)), -11 at 30 s, +6 at 60.030 s (band (m0+60, m1+60])
    j = _run_label(tmp_path, {0.010: 6.0, 30: -11.0, 60.030: 6.0}, m1_off_ns=40_000_000)
    assert _path(j)[:2] == (None, "anchor_ambiguous")


def test_touch_exactly_at_m1_and_m0_plus_60_is_core(tmp_path):
    j = _run_label(tmp_path, {0.040: -11.0}, m1_off_ns=40_000_000)
    assert _path(j)[:2] == (1, None)
    (tmp_path / "b").mkdir()
    pdj._reset_for_tests()
    j2 = _run_label(tmp_path / "b", {60: 6.0, 30: -11.0}, m1_off_ns=40_000_000)
    assert _path(j2)[:2] == (0, None)


def test_unconfirmed_and_uncertain_anchor_unknown(tmp_path):
    j = _run_label(tmp_path, {30: -11.0}, entry_ts=1_800_000_000.25)
    assert _path(j)[:2] == (None, "anchor_unconfirmed")
    (tmp_path / "u").mkdir()
    pdj._reset_for_tests()
    j2 = _run_label(tmp_path / "u", {30: -11.0}, m1_off_ns=60_000_000)
    assert _path(j2)[:2] == (None, "anchor_uncertain")


def test_loss_inside_label_window_unknown(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base)
    for k in range(1, 76):
        if k == 20:
            monkeypatch.setattr(pdj, "TICK_CAP", 0)
            _tick_at(j, clock, base + k * NS)       # dropped -> gap
            monkeypatch.setattr(pdj, "TICK_CAP", 20_000)
            continue
        _tick_at(j, clock, base + k * NS, -11.0 if k == 30 else 0.0)
        j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    j.put_event("close", {"trade_id": "T1", "exit_reason": "SL", "close_mono_ns": clock.t})
    j.worker_step()
    flush(j)
    assert _path(j)[:2] == (None, "incomplete_window")


def _label_with(tmp_path, skip=(), rest_at=()):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base)
    for k in range(1, 76):
        if k in skip:
            continue
        _tick_at(j, clock, base + k * NS, -11.0 if k == 30 else 0.0,
                 src="binance_rest" if k in rest_at else "binance_ws")
        j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    j.put_event("close", {"trade_id": "T1", "exit_reason": "TP", "close_mono_ns": clock.t})
    j.worker_step()
    flush(j)
    return _path(j)[:2]


def test_mixed_source_unknown(tmp_path):
    assert _label_with(tmp_path, rest_at={10}) == (None, "mixed_source")


def test_coverage_gap_over_5s_unknown(tmp_path):
    assert _label_with(tmp_path, skip=set(range(40, 47))) == (None, "coverage")


def test_late_first_tick_coverage_unknown(tmp_path):
    assert _label_with(tmp_path, skip=set(range(1, 7))) == (None, "coverage")


def test_raw0_part_roundtrip(tmp_path):
    j = _run_label(tmp_path, {30: -11.0})
    seg, n, sha, data = j._conn.execute(
        "SELECT segment, n, sha256, data FROM path_parts WHERE trade_id='T1' AND segment='raw0'").fetchone()
    raw = _zlib.decompress(data)
    assert hashlib_sha(raw) == sha and len(raw) == n * _struct.calcsize("<QqddB")
    mono = [_struct.unpack_from("<QqddB", raw, i * 33)[1] for i in range(n)]
    assert mono == sorted(mono)


def hashlib_sha(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


def test_close_before_open_copy_is_joined(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.put_event("close", {"trade_id": "T1", "exit_reason": "SL", "close_mono_ns": 5})
    j.worker_step()
    _open_path(j, clock, clock.t)
    assert j.paths["T1"].close["exit_reason"] == "SL"


def test_path_capacity_refuses_beyond_64(tmp_path, monkeypatch):
    clock = Clock()
    j = activate(tmp_path, clock)
    monkeypatch.setattr(pdj, "MAX_ACTIVE_PATHS", 1)
    _open_path(j, clock, clock.t, tid="T1")
    _open_path(j, clock, clock.t, tid="T2")
    flush(j)
    assert j._conn.execute("SELECT path_refused FROM paths WHERE trade_id='T2'").fetchone() == ("capacity",)


def test_shutdown_writes_orphan_path_incomplete(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    _open_path(j, clock, clock.t)
    j.shutdown()
    assert _path(j)[1:3] == ("partial_shutdown", 0)


def test_hold_end_without_close(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base, hold_s=100)
    for k in range(1, 76):
        _tick_at(j, clock, base + k * NS)
        j.worker_step()
    clock.t = m1 + 400 * NS
    j.worker_step()
    j.worker_step()
    flush(j)
    row = _path(j)
    assert row[2] == 1 and row[5] == "no_close"


def test_path_queue_overflow_writes_drop_note(tmp_path, monkeypatch):
    monkeypatch.setattr(pdj, "PATH_QUEUE_ITEMS", 0)
    j = _run_label(tmp_path, {30: -11.0})
    notes = j._conn.execute("SELECT kind FROM notes").fetchall()
    assert ("path_item_dropped",) in notes
    assert j._conn.execute("SELECT COUNT(*) FROM path_parts").fetchone() == (0,)


# ── phase-1b review fixes ────────────────────────────────────────────────────────────────────────────────
def test_pre_window_gap_counts_for_coverage(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    _tick_at(j, clock, base - 5 * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base)
    for k in [4] + list(range(5, 76)):
        _tick_at(j, clock, base + k * NS, -11.0 if k == 30 else 0.0)
        j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    flush(j)
    row = j._conn.execute("SELECT label, label_unknown FROM labels").fetchone()
    assert row == (None, "coverage")


def test_anchor_validation():
    ok = {"m0": 10, "m1": 20, "entry_wall": 5.0}
    assert pdj.anchor_problem(ok, 5.0) is None
    assert pdj.anchor_problem({"m0": 10, "m1": 20, "entry_wall": None}, None) == "anchor_unconfirmed"
    assert pdj.anchor_problem({"m0": 20, "m1": 10, "entry_wall": 5.0}, 5.0) == "anchor_uncertain"
    assert pdj.anchor_problem({"m0": None, "m1": 10, "entry_wall": 5.0}, 5.0) == "anchor_missing"
    assert pdj.anchor_problem({"m0": 0, "m1": 60_000_001, "entry_wall": 5.0}, 5.0) == "anchor_uncertain"


def test_missing_m0_does_not_crash_and_completes_on_close(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    j.put_event("attempt", {"attempt_seq": 1, "status": "opened", "trade_id": "T1",
                            "anchor": {"m0": None, "m1": clock.t, "entry_wall": 1.0}})
    j.put_event("open", {"trade_id": "T1", "symbol": "A", "side": "BUY", "entry_price": PX, "entry_ts": 1.0,
                         "effective_hold_s": 600})
    j.worker_step()
    _tick_at(j, clock, clock.t + NS)
    j.worker_step()
    j.put_event("close", {"trade_id": "T1", "exit_reason": "SL", "close_mono_ns": clock.t})
    j.worker_step()
    flush(j)
    assert _path(j)[:3] == (None, "anchor_missing", 1)


def test_known_close_cuts_backfilled_buckets10(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-5, 312):
        _tick_at(j, clock, base + k * NS)
        if k % 50 == 0:
            j.worker_step()
    j.worker_step()
    j.put_event("close", {"trade_id": "T1", "exit_reason": "TIMEOUT", "close_mono_ns": base + 10_000_000 + 305 * NS})
    j.worker_step()
    _open_path(j, clock, base)
    p = j.paths["T1"]
    assert 31 not in p.buckets10                    # +311 s lies after the known close
    assert p.close_mono == base + 10_000_000 + 305 * NS


def test_exec_60s_independent_of_early_close(tmp_path):
    j = _run_label(tmp_path, {30: -11.0})
    exec_60s = json.loads(j._conn.execute("SELECT exec_60s FROM path_complete").fetchone()[0])
    assert exec_60s is not None and exec_60s["rel_ns"] > 60 * NS
    (tmp_path / "c").mkdir()
    pdj._reset_for_tests()
    clock = Clock()
    j2 = activate(tmp_path / "c", clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j2, clock, base + k * NS)
    j2.worker_step()
    m0, m1 = _open_path(j2, clock, base)
    j2.put_event("close", {"trade_id": "T1", "exit_reason": "SL", "close_mono_ns": base + 30 * NS})
    j2.worker_step()
    for k in range(1, 76):
        _tick_at(j2, clock, base + k * NS)
        j2.worker_step()
    clock.t = m1 + 72 * NS
    j2.worker_step()
    j2.worker_step()
    flush(j2)
    e2 = json.loads(j2._conn.execute("SELECT exec_60s FROM path_complete").fetchone()[0])
    assert e2 == exec_60s


def test_label_durable_at_label_end_before_close(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base)
    for k in range(1, 76):
        _tick_at(j, clock, base + k * NS, -11.0 if k == 30 else 0.0)
        j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    flush(j)
    assert j._conn.execute("SELECT label FROM labels").fetchone() == (1,)
    assert j._conn.execute("SELECT COUNT(*) FROM path_complete").fetchone() == (0,)   # no close yet


def test_completion_row_queued_after_parts(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 76):
        _tick_at(j, clock, base + k * NS)
        if k == -1:
            j.worker_step()
            m0, m1 = _open_path(j, clock, base)
    j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    j.put_event("close", {"trade_id": "T1", "exit_reason": "TP", "close_mono_ns": clock.t})
    j.worker_step()
    tables = [t for t, _r, _s in j.path_q]
    assert tables[-1] == "path_complete" and "path_parts" in tables[:-1]


def test_raw_buffer_is_packed_bytes(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-5, 3):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    _open_path(j, clock, base)
    p = j.paths["T1"]
    assert isinstance(p.raw, bytearray) and len(p.raw) % 33 == 0 and j.raw_total == len(p.raw)


# ── phase-1b review round 2 fixes ────────────────────────────────────────────────────────────────────────
def test_bool_times_rejected():
    assert pdj.anchor_problem({"m0": 10, "m1": 20, "entry_wall": True}, 1) == "anchor_unconfirmed"
    assert pdj.anchor_problem({"m0": True, "m1": 20, "entry_wall": 1.0}, 1.0) == "anchor_missing"


def test_unseen_symbol_window_start_not_documented(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    clock.t = base
    m0, m1 = _open_path(j, clock, base)             # no tick of the symbol before the window
    for k in range(1, 76):
        _tick_at(j, clock, base + k * NS, -11.0 if k == 30 else 0.0)
        j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    flush(j)
    assert j._conn.execute("SELECT label, label_unknown FROM labels").fetchone() == (None, "start_lost")


def test_close_without_mono_invalidates_close_dependent_data(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    _open_path(j, clock, clock.t)
    j.put_event("close", {"trade_id": "T1", "exit_reason": "SL"})
    j.worker_step()
    assert j.paths["T1"].close_late is True


def test_late_close_trims_committed_buckets_and_crossings(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base)
    for k in range(1, 200):
        _tick_at(j, clock, base + k * NS, 6.0 if k == 150 else 0.0)
        j.worker_step()
    p = j.paths["T1"]
    assert "+5" in p.cross and any(i > 100 for i in p.buckets)
    j.put_event("close", {"trade_id": "T1", "exit_reason": "SL", "close_mono_ns": m1 + 100 * NS})
    j.worker_step()
    assert p.close_late and "+5" not in p.cross and max(p.buckets) <= 100


def test_completion_requires_parts_or_drop_notes(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    row = {"run_id": j.run_id, "trade_id": "T9", "completed": 1,
           "expected_parts": json.dumps([{"segment": "raw0", "part": 0, "n": 1, "sha256": "x"}])}
    assert j._parts_accounted(j._conn, row) == 0
    j._conn.execute("INSERT INTO notes(run_id, kind, payload) VALUES (?,?,?)",
                    (j.run_id, "path_item_dropped", pdj.drop_note_payload("path_parts", "T9", "raw0", 0)))
    assert j._parts_accounted(j._conn, row) == 1


def test_failed_part_batch_prevents_completed_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(pdj, "WRITER_ROWS", 1)       # one row per batch: parts and completion in separate batches
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 76):
        _tick_at(j, clock, base + k * NS)
        if k == -1:
            j.worker_step()
            m0, m1 = _open_path(j, clock, base)
    j.worker_step()
    clock.t = m1 + 72 * NS
    j.worker_step()
    j.worker_step()
    j.put_event("close", {"trade_id": "T1", "exit_reason": "TP", "close_mono_ns": clock.t})
    j.worker_step()
    real = j._insert_batch
    def flaky(batch):
        if batch[0][0] == "path_parts":
            raise sqlite3_error()
        return real(batch)
    monkeypatch.setattr(j, "_insert_batch", flaky)
    for _ in range(50):
        j.writer_step()
    assert j._conn.execute("SELECT completed FROM path_complete").fetchone() == (0,)


def sqlite3_error():
    import sqlite3
    return sqlite3.OperationalError("injected")


def test_pending_cap_flags_overflow(tmp_path, monkeypatch):
    monkeypatch.setattr(pdj, "PENDING_MAX", 5)
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    _open_path(j, clock, base)
    for k in range(1, 20):
        _tick_at(j, clock, base + k * NS)
        j.worker_step()
    p = j.paths["T1"]
    assert p.pending_overflow and j.pending_total <= 5


def test_known_close_cut_visible_in_stored_parts(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    close_mono = base + 10_000_000 + 305 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    m0, m1 = _open_path(j, clock, base)
    for k in range(1, 330):
        _tick_at(j, clock, base + k * NS)
        j.worker_step()
        if k == 306:
            j.put_event("close", {"trade_id": "T1", "exit_reason": "TIMEOUT", "close_mono_ns": close_mono})
            j.worker_step()
    flush(j)
    data, n = j._conn.execute("SELECT data, n FROM path_parts WHERE segment='buckets10'").fetchone()
    raw = _zlib.decompress(data)
    idx = [_struct.unpack_from("<idddddd", raw, i * 52)[0] for i in range(n)]
    assert max(idx) == 30                            # bucket 31 (310-320 s) lies after the close


def test_older_schema_refused_without_migration(tmp_path):
    clock = Clock()
    db = tmp_path / "j.sqlite"
    con = pdj.sqlite3.connect(str(db))
    con.execute("CREATE TABLE path_complete(run_id INTEGER, trade_id TEXT, completed INTEGER, crossings TEXT, "
                "exec_60s TEXT, expected_parts TEXT, raw_truncated INTEGER, close_late INTEGER, end_reason TEXT, "
                "PRIMARY KEY(run_id, trade_id))")
    con.commit()
    con.close()
    before = pdj.sqlite3.connect(str(db)).execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
    header_before = db.read_bytes()[:100]
    j = activate(tmp_path, clock)
    assert j.stopped_reason == "schema_mismatch"
    j._conn.close()
    after = pdj.sqlite3.connect(str(db)).execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall()
    assert after == before                       # no table created or altered by the refused start
    assert db.read_bytes()[:100] == header_before   # journal mode untouched as well


def test_pending_overflow_only_on_early_removal(tmp_path, monkeypatch):
    monkeypatch.setattr(pdj, "PENDING_MAX", 30)   # the cap is reached exactly when the oldest tick expires
    clock = Clock()
    j = activate(tmp_path, clock)
    base = 10_000 * NS
    for k in range(-10, 0):
        _tick_at(j, clock, base + k * NS)
    j.worker_step()
    _open_path(j, clock, base)
    for k in range(1, 60):
        _tick_at(j, clock, base + k * NS)
        j.worker_step()
    assert not j.paths["T1"].pending_overflow


def test_late_boundary_is_optional_and_never_takes_open_room(tmp_path, monkeypatch):
    """Phase 2b: audit marks stop at MARK_CAP // 2 with a counter; the journal keeps collecting."""
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    monkeypatch.setattr(pdj, "MARK_CAP", 4)
    assert pdj.boundary_late("A", {"attempt_seq": 1}) is not None
    assert pdj.boundary_late("A", {"attempt_seq": 2}) is not None
    assert pdj.boundary_late("A", {"attempt_seq": 3}) is None          # half full: skipped, not stopped
    assert j.counters["late_mark_skipped"] == 1 and not j.stopped
    assert pdj.boundary("A", REF)["collecting"] is True                # open boundary still has room
    kinds = [it[-1].get("boundary_kind") for it in j.stream if it[1] == pdj.MARK]
    assert kinds == ["late", "late", None]


def test_late_boundary_never_waits_for_the_lock(tmp_path):
    clock = Clock()
    j = activate(tmp_path, clock)
    pdj._ENABLED = True
    assert j.lock.acquire(timeout=1)
    try:
        assert pdj.boundary_late("A", {"attempt_seq": 1}) is None
    finally:
        j.lock.release()
    assert j.counters["late_mark_skipped"] == 1 and not j.stopped and pdj._FAULT is False
