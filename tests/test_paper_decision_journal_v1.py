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
