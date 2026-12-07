"""E2 replay driver, run by pdj_e2.py (step `replay`) inside the 3b isolation (own PID + mount namespace,
--net, root read-only except the run's own directory, /opt and /run/systemd hidden) with cwd = a private
test copy of the bot code plus the approved artifact, inside the test cgroup.

  python3 -I pdj_e2_replay.py <mode> <speed> <seconds> <capture.jsonl> <out.json> <heartbeat> <manifest>

modes: off | on (paired, same input) | fault_worker | fault_writer | overload | checkpoint
"""
import hashlib
import json
import math
import os
import random
import sys
import threading
import time

sys.path.insert(0, os.getcwd())                      # the test code copy (cwd), never the production tree

HB_MAX = 5.0
GIB = 1024 ** 3
MIB = 1024 ** 2


def hb_ok(hb):
    if time.time() - os.stat(hb).st_mtime > HB_MAX:
        raise SystemExit(3)


def nearest(vals, q):
    s = sorted(vals)
    return s[max(1, math.ceil(q * len(s))) - 1] if s else None


def manifest_posts(path):
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.split()
            if parts:
                out[parts[0]] = parts[-1].split("=", 1)[1]
    return out


def origin_ok(module, name, posts):
    """The imported module is the approved artifact file inside this run's directory."""
    path = os.path.realpath(module.__file__)
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    return path.startswith(os.path.realpath(os.getcwd()) + os.sep) and digest == posts.get(name), path, digest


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
    """Wraps the journal lock: records how long every acquire waited (producer and consumer side)."""

    def __init__(self, inner, sink):
        self.inner, self.sink = inner, sink

    def acquire(self, blocking=True, timeout=-1):
        t0 = time.perf_counter_ns()
        ok = self.inner.acquire(blocking, timeout)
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


def side_activity(pdj, stop, speed, mids, counts):
    """Pipeline-like marks: per symbol a boundary + attempt every 60 s; every 10th round an opened attempt with
    an open copy (a path) on BTCUSDT, closed 300 s later (all scaled by speed)."""
    seq, n, pending = 0, 0, []
    while not stop.is_set():
        n += 1
        for sym in list(mids):
            seq += 1
            ref = {"run_id": 1, "attempt_seq": seq, "side_sign": 1, "reference_price": mids[sym],
                   "signal_id": "e2-%d" % seq, "learning_source": "trend_cost_aware_paper_probe_v2",
                   "regime": "BULL_TREND", "gross_expected_move_bps": 12.0, "uncertainty_buffer_bps": 3.0}
            pdj.boundary(sym, ref)
            m0, wall, m1 = time.monotonic_ns(), time.time(), time.monotonic_ns()
            opened = (n % 10 == 0 and sym == "BTCUSDT")
            tid = "E2-%d" % seq if opened else None
            pdj.put_attempt({"attempt_seq": seq, "run_id": 1, "symbol": sym, "strategy_id": "e2",
                             "status": "opened" if opened else "blocked", "trade_id": tid,
                             "anchor": {"m0": m0, "m1": m1, "entry_wall": wall}})
            counts["attempts"] += 1
            if opened:
                pdj.put_open({"trade_id": tid, "symbol": sym, "side": "BUY", "entry_price": mids[sym],
                              "entry_ts": wall, "effective_hold_s": 300})
                counts["opens"] += 1
                pending.append((time.monotonic() + 300 / speed, tid))
        for due, tid in list(pending):
            if time.monotonic() >= due:
                pdj.put_close({"trade_id": tid, "close_mono_ns": time.monotonic_ns(), "exit_reason": "TIMEOUT"})
                counts["closes"] += 1
                pending.remove((due, tid))
        stop.wait(60.0 / speed)


def projection(path, counts, seconds, speed):
    """Real stored bytes per unit from dbstat (page bytes per table), projected to 60 days at the design volumes
    (20 000 attempts/day, 300 opened paths/day) plus health rows (one per 10 s)."""
    import sqlite3
    from pathlib import Path
    c = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        c.execute("PRAGMA wal_checkpoint(PASSIVE)")
        per_table = {name: b for name, b in c.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name")}
        rows = {t: c.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
                for t in ("events", "snapshots", "paths", "path_parts", "labels", "path_complete", "health")}
    finally:
        c.close()

    def tb(*names):
        return sum(v for k, v in per_table.items() if any(k == n or k.startswith("sqlite_autoindex_" + n) for n in names))
    ev_avg = tb("events") / max(1, rows["events"])
    per_attempt = ev_avg + tb("snapshots") / max(1, rows["snapshots"])
    per_path = tb("paths", "path_parts", "labels", "path_complete") / max(1, rows["paths"]) + 2 * ev_avg
    per_health = tb("health") / max(1, rows["health"])
    day = 20000 * per_attempt + 300 * per_path + 8640 * per_health
    return {"per_table": per_table, "rows": rows, "bytes_per_attempt": per_attempt, "bytes_per_path": per_path,
            "bytes_per_health": per_health, "projection_60d_bytes": 60 * day,
            "paths_recorded": rows["paths"]}


def replay(mode, speed, seconds, capture, hb, posts):
    on = mode != "off"
    os.environ["PAPER_DECISION_JOURNAL_ENABLED"] = "true" if on else "false"
    from src.services import market_stream as ms
    from src.services import paper_decision_journal_v1 as pdj
    o_ms = origin_ok(ms, "market_stream.py", posts)
    o_pdj = origin_ok(pdj, "paper_decision_journal_v1.py", posts)
    j, lock_waits, counts = None, [], {"attempts": 0, "opens": 0, "closes": 0}
    if on:
        j = pdj.activate(pdj.JournalConfig(), start_threads=True)
        if j is None or j.stopped:
            return {"error": "journal_not_started", "reason": getattr(j, "stopped_reason", None)}
        j.lock = TimedLock(j.lock, lock_waits)
        ms._J_FAULT = pdj.hook_fault
        ms._J = j.ingest
    ticks = load_capture(capture, int(seconds * speed * 1e9))
    mids, stop = {}, threading.Event()
    if on:
        for _t, sym, b, a, _B, _A in ticks[:500]:
            mids.setdefault(sym, (b + a) / 2)
        threading.Thread(target=side_activity, args=(pdj, stop, speed, mids, counts), daemon=True).start()
    stall_at = time.monotonic() + 30.0 / speed
    if mode == "fault_worker":
        real = j.worker_step
        j.worker_step = lambda: (time.sleep(3600), 0)[1] if time.monotonic() > stall_at else real()
    if mode == "fault_writer":
        realw = j.writer_step
        j.writer_step = lambda: (time.sleep(3600), 0)[1] if time.monotonic() > stall_at else realw()
    durs, sent, max_late, stopped_at = [], 0, 0, None
    t0 = time.monotonic_ns()
    for off_ns, sym, b, a, B, A in ticks:
        due = t0 + off_ns / speed
        now = time.monotonic_ns()
        if due > now:
            time.sleep((due - now) / 1e9)
        else:
            max_late = max(max_late, now - due)
        if sent % 200 == 0:
            hb_ok(hb)
        s = time.perf_counter_ns()
        ms._dispatch(sym, b, a, B, A, src="binance_ws", qty_present=True)
        durs.append(time.perf_counter_ns() - s)
        sent += 1
        if sym in mids:
            mids[sym] = (b + a) / 2
        if on and stopped_at is None and j.stopped:
            stopped_at = sent
    elapsed = (time.monotonic_ns() - t0) / 1e9
    stop.set()
    intended = seconds
    out = {"mode": mode, "speed": speed, "ticks": sent, "expected_ticks": len(ticks), "elapsed_s": elapsed,
           "rate_ok": elapsed <= intended * 1.05 + 1, "max_late_ms": max_late / 1e6,
           "dispatch_ns": {"p50": nearest(durs, 0.5), "p99": nearest(durs, 0.99), "max": max(durs) if durs else None},
           "origin_ok": o_ms[0] and o_pdj[0], "origin": {"market_stream": o_ms[1:], "journal": o_pdj[1:]}}
    if on:
        time.sleep(2.0)
        out["lock_wait_ns"] = {"p50": nearest(lock_waits, 0.5), "p99": nearest(lock_waits, 0.99),
                               "max": max(lock_waits) if lock_waits else None, "n": len(lock_waits)}
        out["journal"] = {"stopped_before_end": stopped_at is not None, "stopped_at_tick": stopped_at,
                          "stopped_reason": j.stopped_reason, "counters": dict(j.counters),
                          "drops": sum(j.drops.values()), "worker_lag_s": j.worker_lag_s()}
        out["marks"] = counts
        out["protection_triggered"] = mode in ("fault_worker", "fault_writer", "overload") and \
            (stopped_at is not None or sum(j.drops.values()) > 0)
        try:
            j.shutdown("shutdown", timeout_s=2.0)
        except Exception as exc:                      # noqa: BLE001
            out["shutdown_error"] = repr(exc)
        path = pdj.JournalConfig().db_path
        out["db_wal_shm_bytes"] = db_bytes(path)
        if mode == "on" and speed == 1:
            out.update(projection(path, counts, seconds, speed))
    return out


def checkpoint_case(name, hb):
    """Fresh journal DB; a reader pins the WAL while ~250 MiB is written; then the case's batch; then the reader
    is released and a TRUNCATE checkpoint must complete. Peak DB+WAL+SHM growth <= 4U + 256 MiB."""
    import sqlite3
    os.environ["PAPER_DECISION_JOURNAL_ENABLED"] = "true"
    from src.services import paper_decision_journal_v1 as pdj
    d = os.path.join(os.getcwd(), "cp_" + name)
    os.makedirs(d)
    cfg = pdj.JournalConfig(db_path=os.path.join(d, "j.sqlite"), status_path=os.path.join(d, "s.json"),
                            stopped_marker=os.path.join(d, "STOPPED"))
    j = pdj.activate(cfg, start_threads=False)
    if j is None or j.stopped:
        return {"error": "journal_not_started"}
    path = cfg.db_path
    w = sqlite3.connect(path, isolation_level=None)
    w.execute("PRAGMA synchronous=NORMAL")
    blob = "x" * 3900                                  # ~one row per 4 KiB page
    w.execute("BEGIN")
    w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_base', ?)", [(blob,)] * 5000)
    w.execute("COMMIT")
    w.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    reader = sqlite3.connect(path)
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM notes").fetchone()        # pins the WAL
    while os.path.getsize(path + "-wal") < 250 * MIB:
        hb_ok(hb)
        w.execute("BEGIN")
        w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_fill', ?)", [(blob,)] * 500)
        w.execute("COMMIT")
    before = db_bytes(path)
    peak = before
    if name == "batch_2MiB":
        rows, size = 512, 4096
        w.execute("BEGIN")
        w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_batch', ?)", [("y" * size,)] * rows)
        w.execute("COMMIT")
        pages = None
    else:
        rows, size = 500, 400
        ids = sorted(random.Random(7).sample(range(1, 5001), rows))      # spread over the 5000 base pages
        w.execute("BEGIN")
        w.executemany("UPDATE notes SET payload=? WHERE id=?", [("z" * size, i) for i in ids])
        w.execute("COMMIT")
        pages = len(set(ids))
    peak = max(peak, db_bytes(path))
    reader.rollback()
    reader.close()
    busy, log, done = w.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    peak = max(peak, db_bytes(path))
    w.close()
    u = rows * size + 512 * rows
    limit = 4 * u + 256 * MIB
    return {"wal_before_bytes": before, "peak_growth": peak - before, "U": u, "limit": limit, "distinct_pages": pages,
            "checkpoint": {"busy": busy, "log": log, "checkpointed": done},
            "ok": peak - before <= limit and busy == 0 and log == done}


def main():
    mode, speed, seconds, capture, out_path, hb, manifest = (sys.argv[1], int(sys.argv[2]), int(sys.argv[3]),
                                                             sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7])
    try:
        if mode == "checkpoint":
            res = {"batch_2MiB": checkpoint_case("batch_2MiB", hb), "scattered_500": checkpoint_case("scattered_500", hb)}
        else:
            res = replay(mode, speed, seconds, capture, hb, manifest_posts(manifest))
        rc = 0
    except SystemExit:
        raise
    except Exception as exc:                          # noqa: BLE001
        res, rc = {"error": "%s: %s" % (type(exc).__name__, exc)}, 2
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, sort_keys=True, default=str)
    sys.exit(rc)


if __name__ == "__main__":
    main()
