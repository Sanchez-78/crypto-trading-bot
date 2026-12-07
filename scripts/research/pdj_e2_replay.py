"""E2 replay driver, run by pdj_e2.py inside the 3b isolation (own PID + mount namespace, --net, /opt and
/run/systemd hidden) with cwd = a private test copy of the bot code plus the approved artifact, inside the
test cgroup. It calls the real artifact `market_stream._dispatch` for every captured tick.

  python3 -I pdj_e2_replay.py <mode> <speed> <seconds> <capture.jsonl> <out.json> <heartbeat>

modes: off | on (paired, same input) | fault_worker | fault_writer | overload | checkpoint
Exits by itself when the orchestrator's heartbeat file is older than 5 s.
"""
import json
import math
import os
import sys
import threading
import time

sys.path.insert(0, os.getcwd())                      # the test code copy (cwd), not the production tree

HB_MAX = 5.0


def nearest(vals, q):
    s = sorted(vals)
    return s[max(1, math.ceil(q * len(s))) - 1] if s else None


def load_capture(path, span_ns):
    out, first = [], None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            first = r["mono_ns"] if first is None else first
            if r["mono_ns"] - first > span_ns:
                break
            try:
                out.append((r["mono_ns"] - first, r["sym"], float(r["b"]), float(r["a"]), float(r["B"]), float(r["A"])))
            except (TypeError, ValueError):
                continue
    return out


class TimedLock:
    """Wraps the journal lock: records how long every acquire waited (producer side)."""

    def __init__(self, inner, sink):
        self.inner, self.sink = inner, sink

    def acquire(self, blocking=True, timeout=-1):
        t0 = time.perf_counter_ns()
        ok = self.inner.acquire(blocking, timeout) if timeout != -1 else self.inner.acquire(blocking)
        self.sink.append(time.perf_counter_ns() - t0)
        return ok

    def release(self):
        self.inner.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()


def db_bytes(path):
    return sum(os.path.getsize(path + s) for s in ("", "-wal", "-shm") if os.path.exists(path + s))


def side_activity(pdj, stop, speed, mids):
    """Pipeline-like activity: per symbol a boundary + attempt every 60 s; every 600 s an opened attempt with
    an open copy (a path), closed after 300 s (all scaled by speed)."""
    seq, n = 0, 0
    pending = []
    while not stop.is_set():
        n += 1
        for sym in list(mids):
            seq += 1
            ref = {"run_id": 1, "attempt_seq": seq, "side_sign": 1, "reference_price": mids[sym],
                   "signal_id": "e2-%d" % seq, "learning_source": "trend_cost_aware_paper_probe_v2",
                   "regime": "BULL_TREND", "gross_expected_move_bps": 12.0, "uncertainty_buffer_bps": 3.0}
            pdj.boundary(sym, ref)
            m0 = time.monotonic_ns()
            wall = time.time()
            m1 = time.monotonic_ns()
            opened = (n % 10 == 0 and sym == "BTCUSDT")
            tid = "E2-%d" % seq if opened else None
            pdj.put_attempt({"attempt_seq": seq, "run_id": 1, "symbol": sym, "strategy_id": "e2",
                             "status": "opened" if opened else "blocked", "trade_id": tid,
                             "anchor": {"m0": m0, "m1": m1, "entry_wall": wall}})
            if opened:
                pdj.put_open({"trade_id": tid, "symbol": sym, "side": "BUY", "entry_price": mids[sym],
                              "entry_ts": wall, "effective_hold_s": 300})
                pending.append((time.monotonic() + 300 / speed, tid))
        for due, tid in list(pending):
            if time.monotonic() >= due:
                pdj.put_close({"trade_id": tid, "close_mono_ns": time.monotonic_ns(), "exit_reason": "TIMEOUT"})
                pending.remove((due, tid))
        stop.wait(60.0 / speed)


def replay(mode, speed, seconds, capture, hb):
    on = mode != "off"
    os.environ["PAPER_DECISION_JOURNAL_ENABLED"] = "true" if on else "false"
    from src.services import market_stream as ms
    from src.services import paper_decision_journal_v1 as pdj
    origin = os.path.realpath(ms.__file__)
    j, lock_waits = None, []
    if on:
        j = pdj.activate(pdj.JournalConfig(), start_threads=True)
        if j is None or j.stopped:
            return {"error": "journal_not_started", "reason": getattr(j, "stopped_reason", None)}
        j.lock = TimedLock(j.lock, lock_waits)
        ms._J_FAULT = pdj.hook_fault
        ms._J = j.ingest
    ticks = load_capture(capture, int(seconds * speed * 1e9)) if seconds else []
    mids = {}
    stop = threading.Event()
    side = None
    if on:
        for _t, sym, b, a, _B, _A in ticks[:200]:
            mids.setdefault(sym, (b + a) / 2)
        side = threading.Thread(target=side_activity, args=(pdj, stop, speed, mids), daemon=True)
        side.start()
    if mode == "fault_worker":                         # worker stalls after 30 s (scaled)
        real = j.worker_step
        t_stall = time.monotonic() + 30.0 / speed
        j.worker_step = lambda: (time.sleep(3600) if time.monotonic() > t_stall else real())
    if mode == "fault_writer":
        realw = j.writer_step
        t_stall = time.monotonic() + 30.0 / speed
        j.writer_step = lambda: (time.sleep(3600) if time.monotonic() > t_stall else realw())
    durs, t0, sent, max_late = [], time.monotonic_ns(), 0, 0
    for off_ns, sym, b, a, B, A in ticks:
        due = t0 + off_ns / speed
        now = time.monotonic_ns()
        if due > now:
            time.sleep((due - now) / 1e9)
        else:
            max_late = max(max_late, now - due)
        if sent % 200 == 0 and time.time() - os.stat(hb).st_mtime > HB_MAX:
            return {"error": "heartbeat_lost"}
        s = time.perf_counter_ns()
        ms._dispatch(sym, b, a, B, A, src="binance_ws", qty_present=True)
        durs.append(time.perf_counter_ns() - s)
        sent += 1
        if sym in mids:
            mids[sym] = (b + a) / 2
    elapsed = (time.monotonic_ns() - t0) / 1e9
    stop.set()
    out = {"mode": mode, "speed": speed, "dispatch_origin": origin, "ticks": sent, "elapsed_s": elapsed,
           "rate_per_s": sent / elapsed if elapsed else None, "max_late_ms": max_late / 1e6,
           "dispatch_ns": {"p50": nearest(durs, 0.5), "p99": nearest(durs, 0.99), "max": max(durs) if durs else None}}
    if on:
        time.sleep(2.0)
        out["lock_wait_ns"] = {"p50": nearest(lock_waits, 0.5), "p99": nearest(lock_waits, 0.99),
                               "max": max(lock_waits) if lock_waits else None, "n": len(lock_waits)}
        out["journal"] = {"stopped": j.stopped, "stopped_reason": j.stopped_reason, "counters": dict(j.counters),
                          "drops": sum(j.drops.values()), "worker_lag_s": j.worker_lag_s()}
        if mode in ("on", "fault_worker", "fault_writer", "overload"):
            try:
                j.shutdown("shutdown", timeout_s=2.0)
            except Exception as exc:                  # noqa: BLE001
                out["shutdown_error"] = repr(exc)
        out["db"] = db_volume(pdj.JournalConfig().db_path)
    return out


def db_volume(path):
    """Bytes per attempt, per open copy and per path (rows + stored payloads), and the DB+WAL+SHM size."""
    import sqlite3
    from pathlib import Path
    res = {"db_wal_shm_bytes": db_bytes(path)}
    if not os.path.exists(path):
        return res
    c = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for kind in ("attempt", "open", "close"):
            n, b = c.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(payload)),0) FROM events WHERE kind=?",
                             (kind,)).fetchone()
            res[kind] = {"n": n, "payload_bytes": b}
        n, b = c.execute("SELECT COUNT(DISTINCT trade_id), COALESCE(SUM(LENGTH(data)),0) FROM path_parts").fetchone()
        res["paths"] = {"n": n, "part_bytes": b}
        n, b = c.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(features)),0) FROM snapshots").fetchone()
        res["snapshots"] = {"n": n, "feature_bytes": b}
    finally:
        c.close()
    return res


def checkpoint():
    """WAL growth through a checkpoint: a reader pins the WAL while ~250 MiB is written, then one 2 MiB batch
    and one batch of 500 scattered rows; DB+WAL+SHM growth must stay <= 4U + 256 MiB (U = data + 512 B/row)."""
    import sqlite3
    os.environ["PAPER_DECISION_JOURNAL_ENABLED"] = "true"
    from src.services import paper_decision_journal_v1 as pdj
    j = pdj.activate(pdj.JournalConfig(), start_threads=False)
    if j is None or j.stopped:
        return {"error": "journal_not_started"}
    path = pdj.JournalConfig().db_path
    reader = sqlite3.connect(path)
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM events").fetchone()      # pins the WAL: no checkpoint can reset it
    w = sqlite3.connect(path, isolation_level=None)
    w.execute("PRAGMA synchronous=NORMAL")
    blob = "x" * 4000
    while os.path.exists(path + "-wal") and os.path.getsize(path + "-wal") < 250 * 1024 * 1024:
        w.execute("BEGIN")
        w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_fill', ?)", [(blob,)] * 500)
        w.execute("COMMIT")
    wal_before = os.path.getsize(path + "-wal")
    reader.rollback()
    reader.close()
    out = {"wal_filled_bytes": wal_before}
    for name, rows, size in (("batch_2MiB", 1, 2 * 1024 * 1024), ("scattered_500", 500, 400)):
        before = db_bytes(path)
        w.execute("BEGIN")
        w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_batch', ?)", [("y" * size,)] * rows)
        w.execute("COMMIT")
        w.execute("PRAGMA wal_checkpoint(PASSIVE)")
        after = db_bytes(path)
        u = rows * size + 512 * rows
        out[name] = {"growth": after - before, "U": u, "limit": 4 * u + 256 * 1024 * 1024,
                     "ok": after - before <= 4 * u + 256 * 1024 * 1024}
    w.close()
    return out


def main():
    mode, speed, seconds, capture, out_path, hb = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], \
        sys.argv[5], sys.argv[6]
    try:
        res = checkpoint() if mode == "checkpoint" else replay(mode, speed, seconds, capture, hb)
    except Exception as exc:                          # noqa: BLE001
        res = {"error": "%s: %s" % (type(exc).__name__, exc)}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, sort_keys=True, default=str)


if __name__ == "__main__":
    main()
