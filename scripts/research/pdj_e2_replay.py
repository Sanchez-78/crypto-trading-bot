"""E2 replay driver, run by pdj_e2.py (step `replay`) inside the 3b isolation (own PID + mount namespace,
--net, every mount read-only except the run's own directory and /opt = its fresh empty opt_sandbox, host
/opt never visible, /run/systemd hidden) with cwd = a
private test copy of the bot code plus the approved artifact, inside the test cgroup.

  python3 -I pdj_e2_replay.py <mode> <speed> <seconds> <capture.jsonl> <out.json> <heartbeat> <manifest> <prefix>

modes: off | on (paired, same capture prefix) | fault_worker | fault_writer | overload (synthetic) | checkpoint
Exit code 0 only with a written result; any problem -> rc != 0 (the step fails at once).
"""
import hashlib
import json
import math
import os
import random
import statistics
import struct
import sys
import threading
import time

RUN_DIR = os.path.realpath(os.getcwd())
sys.path.insert(0, RUN_DIR)                           # the test code copy (cwd), never the production tree

HB_MAX = 5.0
MIB = 1024 ** 2
NS = 1_000_000_000
SYMBOLS = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT")
ATTEMPTS_PER_DAY = 20000                              # design rev. 16 §E2 estimate: <= 20 000 attempts/day
PATHS_PER_DAY = 300                                   # and 300 paths/day
MAX_LATE_NS = 1_000_000_000
OVERLOAD_MIN_TICKS = 2 * 20_000                      # 2 x TICK_CAP of the journal
HOLD_S = 300                                          # capture-time hold of a synthetic position
CLOSE_MARGIN_S = 120                                  # completion margin after the close (holdback 30 s + slack)


class Abort(Exception):
    pass


def hb_ok(hb):
    if time.time() - os.stat(hb).st_mtime > HB_MAX:
        raise SystemExit(3)


def nearest(vals, q):
    s = sorted(vals)
    return s[max(1, math.ceil(q * len(s))) - 1] if s else None


OPT_SANDBOX = "opt_sandbox"
OPT_FILES_MAX = 200


def check_mountinfo(lines, run_dir):
    """Exactly two rw mounts: the bind of the run directory and /opt, which must be a bind of
    <run dir>/opt_sandbox (same device, root = the run dir's root + /opt_sandbox). Anything else -> Abort."""
    rw, d_rec, opt_rec = [], [], []
    for line in lines:
        f = line.split()
        # id parent major:minor root mountpoint options [optional...] - fstype source super_options
        if len(f) < 10 or "-" not in f[6:] or len(f) - f.index("-", 6) != 4:
            raise Abort("isolation_mountinfo_unparsable")
        opts = f[5].split(",")
        mode = {"ro", "rw"} & set(opts)
        if len(mode) != 1:
            raise Abort("isolation_mount_mode_unclear:%s" % f[4])
        mode = mode.pop()
        mp = f[4]
        if mp == run_dir:
            d_rec.append(mode == "rw" and f)
        elif mp == "/opt":
            opt_rec.append(mode == "rw" and f)
        elif mode == "rw":
            rw.append(mp)
    if rw:
        raise Abort("isolation_rw_mounts:%s" % rw[:10])
    if len(d_rec) != 1 or len(opt_rec) != 1:
        raise Abort("isolation_mount_ambiguous:run=%d,opt=%d" % (len(d_rec), len(opt_rec)))
    d, o = d_rec[0], opt_rec[0]
    if not d or not o:
        raise Abort("isolation_sandbox_not_rw")
    if o[2] != d[2]:
        raise Abort("isolation_opt_device:%s!=%s" % (o[2], d[2]))
    if o[3] != d[3].rstrip("/") + "/" + OPT_SANDBOX:
        raise Abort("isolation_opt_root:%s" % o[3])


def isolation_ok():
    """Every mount read-only except this run's directory and /opt = its own empty opt_sandbox."""
    with open("/proc/self/mountinfo", encoding="utf-8") as fh:
        check_mountinfo(fh.read().splitlines(), RUN_DIR)
    if os.listdir("/opt"):
        raise Abort("isolation_opt_not_empty")


def opt_files(root="/opt"):
    """What the bot code wrote into the sandbox (relative path, size) - evidence it stayed there.
    Never raises: an inventory problem is recorded in `errors` (the replay result is still written)."""
    out, errors = [], []
    try:
        for base, _dirs, files in os.walk(root, onerror=lambda e: errors.append("walk:%s" % e)):
            for name in files:
                p = os.path.join(base, name)
                try:
                    out.append([os.path.relpath(p, root), os.lstat(p).st_size])
                except OSError as exc:
                    errors.append("%s:%s" % (os.path.relpath(p, root), type(exc).__name__))
    except Exception as exc:                          # noqa: BLE001 - inventory must not lose the result
        errors.append("inventory:%s" % type(exc).__name__)
    out.sort()
    return {"count": len(out), "files": out[:OPT_FILES_MAX], "errors": errors[:20]}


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
    return path.startswith(RUN_DIR + os.sep) and digest == posts.get(name), path, digest


def valid(r):
    try:
        b, a, bq, aq = float(r["b"]), float(r["a"]), float(r["B"]), float(r["A"])
    except (KeyError, TypeError, ValueError):
        return None
    if (r.get("sym") not in SYMBOLS or not all(math.isfinite(x) for x in (b, a, bq, aq)) or not 0 < b <= a
            or bq < 0 or aq < 0):
        return None
    return b, a, bq, aq


def load_prefix(path, span_s, expected):
    """The capture prefix [0, span_s]: contiguous seq from 1, every line valid, count = the capture's own count."""
    out, first, seq, prev = [], None, 0, None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            seq += 1
            if r.get("seq") != seq:
                raise Abort("capture_seq_gap_at_%d" % seq)
            if prev is not None and r["mono_ns"] < prev:
                raise Abort("capture_time_backwards_at_%d" % seq)
            prev = r["mono_ns"]
            first = r["mono_ns"] if first is None else first
            off = r["mono_ns"] - first
            if off > span_s * NS:
                break
            v = valid(r)
            if v is None:
                raise Abort("capture_invalid_line_%d" % seq)
            out.append((off, r["sym"]) + v)
    if len(out) != expected:
        raise Abort("capture_prefix_count_%d_expected_%s" % (len(out), expected))
    return out


class TimedLock:
    """Wraps the journal lock: records how long every acquire waited."""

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


def side_activity(pdj, stop, speed, total_s, mids, counts):
    """Pipeline-like marks: per symbol a boundary + attempt every 60 s (capture time); every 2nd round an opened
    attempt with an open copy on BTCUSDT while a 300 s hold and its completion still fit in the run."""
    seq, n, pending, t_start = 0, 0, [], time.monotonic()
    while not stop.is_set():
        n += 1
        elapsed_capture = (time.monotonic() - t_start) * speed
        for sym in list(mids):
            seq += 1
            ref = {"run_id": 1, "attempt_seq": seq, "side_sign": 1, "reference_price": mids[sym],
                   "signal_id": "e2-%d" % seq, "learning_source": "trend_cost_aware_paper_probe_v2",
                   "regime": "BULL_TREND", "gross_expected_move_bps": 12.0, "uncertainty_buffer_bps": 3.0}
            pdj.boundary(sym, ref)
            m0, wall, m1 = time.monotonic_ns(), time.time(), time.monotonic_ns()
            opened = (sym == "BTCUSDT" and n % 2 == 1
                      and total_s - elapsed_capture >= HOLD_S + CLOSE_MARGIN_S)
            tid = "E2-%d" % seq if opened else None
            pdj.put_attempt({"attempt_seq": seq, "run_id": 1, "symbol": sym, "strategy_id": "e2",
                             "status": "opened" if opened else "blocked", "trade_id": tid,
                             "anchor": {"m0": m0, "m1": m1, "entry_wall": wall}})
            counts["attempts"] += 1
            if opened:
                pdj.put_open({"trade_id": tid, "symbol": sym, "side": "BUY", "entry_price": mids[sym],
                              "entry_ts": wall, "effective_hold_s": HOLD_S})
                counts["opens"] += 1
                pending.append((time.monotonic() + HOLD_S / speed, tid))
        for due, tid in list(pending):
            if time.monotonic() >= due:
                pdj.put_close({"trade_id": tid, "close_mono_ns": time.monotonic_ns(), "exit_reason": "TIMEOUT"})
                counts["closes"] += 1
                pending.remove((due, tid))
        stop.wait(min(60.0 / speed, 5.0))
        while not stop.is_set() and time.monotonic() - t_start < n * 60.0 / speed:
            for due, tid in list(pending):            # closes on time between rounds
                if time.monotonic() >= due:
                    pdj.put_close({"trade_id": tid, "close_mono_ns": time.monotonic_ns(), "exit_reason": "TIMEOUT"})
                    counts["closes"] += 1
                    pending.remove((due, tid))
            stop.wait(1.0)


def table_bytes(c):
    """Bytes per table including its indexes (dbstat pages mapped to tbl_name)."""
    owner = {name: tbl for name, tbl in c.execute("SELECT name, tbl_name FROM sqlite_master")}
    out = {}
    for name, b in c.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name"):
        t = owner.get(name, name)
        out[t] = out.get(t, 0) + b
    return out


def projection(path, elapsed_s, counts):
    import sqlite3
    from pathlib import Path
    c = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        tb = table_bytes(c)
        kinds = {k: (n, b) for k, n, b in c.execute(
            "SELECT kind, COUNT(*), COALESCE(SUM(LENGTH(payload)),0) FROM events GROUP BY kind")}
        completed = c.execute("SELECT COUNT(*) FROM path_complete WHERE completed=1").fetchone()[0]
        incomplete = c.execute("SELECT COUNT(*) FROM path_complete WHERE completed=0").fetchone()[0]
        n_health = c.execute("SELECT COUNT(*) FROM health").fetchone()[0]
        n_snap = c.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
    finally:
        c.close()
    ev_payload = sum(b for _n, b in kinds.values()) or 1

    def ev_share(*ks):
        return tb.get("events", 0) * sum(kinds.get(k, (0, 0))[1] for k in ks) / ev_payload
    n_att = kinds.get("attempt", (0, 0))[0]
    per_attempt = ev_share("attempt") / max(1, n_att) + tb.get("snapshots", 0) / max(1, n_att)
    path_tables = sum(tb.get(t, 0) for t in ("paths", "path_parts", "labels", "path_complete", "research_close"))
    per_path = (path_tables + ev_share("open", "close")) / max(1, completed)
    health_per_day = tb.get("health", 0) / max(1.0, elapsed_s) * 86400
    day = ATTEMPTS_PER_DAY * per_attempt + PATHS_PER_DAY * per_path + health_per_day
    ok = (completed >= 2 and incomplete == 0 and completed == counts["opens"] == counts["closes"]
          and n_att == counts["attempts"] and n_snap == counts["attempts"])   # every attempt and boundary stored
    return {"table_bytes": tb, "event_kinds": kinds, "paths_completed": completed, "paths_incomplete": incomplete,
            "health_rows": n_health, "snapshot_rows": n_snap, "bytes_per_attempt": per_attempt,
            "bytes_per_path": per_path, "health_bytes_per_day": health_per_day,
            "projection_60d_bytes": 60 * day, "paths_complete_ok": ok}


def run_ticks(ms, ticks, speed, hb, on_tick):
    durs, sent, max_late = [], 0, 0
    t0 = time.monotonic_ns()
    for off_ns, sym, b, a, B, A in ticks:
        due = t0 + off_ns / speed
        now = time.monotonic_ns()
        if due > now:
            time.sleep((due - now) / 1e9)
        if sent % 200 == 0:
            hb_ok(hb)
        max_late = max(max_late, time.monotonic_ns() - due)   # lateness right before the dispatch
        s = time.perf_counter_ns()
        ms._dispatch(sym, b, a, B, A, src="binance_ws", qty_present=True)
        durs.append(time.perf_counter_ns() - s)
        sent += 1
        on_tick(sym, b, a)
    return durs, sent, max_late, (time.monotonic_ns() - t0) / 1e9


def synthetic(ms, seed_ticks, seconds, hb, on_tick):
    """Controlled overload (design: synthetic inputs for the flood test): back-to-back quotes of the 7 symbols."""
    base = {}
    for _o, sym, b, a, _B, _A in seed_ticks:
        base.setdefault(sym, (b, a))
    rnd = random.Random(7)
    durs, sent, t0 = [], 0, time.monotonic()
    end = t0 + seconds
    per_s = [0] * (int(seconds) + 1)
    while time.monotonic() < end:
        sym = SYMBOLS[sent % len(SYMBOLS)]
        b, a = base[sym]
        k = 1 + rnd.uniform(-1e-4, 1e-4)
        if sent % 2000 == 0:
            hb_ok(hb)
        s = time.perf_counter_ns()
        ms._dispatch(sym, b * k, a * k, 1.0, 1.0, src="binance_ws", qty_present=True)
        durs.append(time.perf_counter_ns() - s)
        idx = int(time.monotonic() - t0)            # one instant for the bucket and the total
        if idx < int(seconds):
            per_s[idx] += 1
        sent += 1
        on_tick(sym, b * k, a * k)
    per_s = per_s[:int(seconds)]
    return durs, sum(per_s), per_s, time.monotonic() - t0


def replay(mode, speed, seconds, capture, hb, posts, prefix):
    on = mode != "off"
    os.environ["PAPER_DECISION_JOURNAL_ENABLED"] = "true" if on else "false"
    from src.services import market_stream as ms
    from src.services import paper_decision_journal_v1 as pdj
    o_ms = origin_ok(ms, "market_stream.py", posts)
    o_pdj = origin_ok(pdj, "paper_decision_journal_v1.py", posts)
    span = seconds * speed if mode != "overload" else 60
    expected = prefix.get(str(span))
    if expected is None:
        raise Abort("no_capture_prefix_for_%s_s" % span)
    ticks = load_prefix(capture, span, expected)
    j, lock_waits, counts = None, [], {"attempts": 0, "opens": 0, "closes": 0}
    mids, stop = {}, threading.Event()
    for _t, sym, b, a, _B, _A in ticks:
        mids.setdefault(sym, (b + a) / 2)
    if set(mids) != set(SYMBOLS):
        raise Abort("prefix_missing_symbols")
    if on:
        j = pdj.activate(pdj.JournalConfig(), start_threads=True)
        if j is None or j.stopped:
            raise Abort("journal_not_started:%s" % getattr(j, "stopped_reason", None))
        j.lock = TimedLock(j.lock, lock_waits)
        ms._J_FAULT = pdj.hook_fault
        ms._J = j.ingest
        threading.Thread(target=side_activity, args=(pdj, stop, speed, span, mids, counts), daemon=True).start()
        stall_at = time.monotonic() + 30.0 / speed
        if mode == "fault_worker":
            real = j.worker_step
            j.worker_step = lambda: (time.sleep(3600), 0)[1] if time.monotonic() > stall_at else real()
        if mode == "fault_writer":
            realw = j.writer_step
            j.writer_step = lambda: (time.sleep(3600), 0)[1] if time.monotonic() > stall_at else realw()

    def upd(sym, b, a):
        mids[sym] = (b + a) / 2
    overload_input = None
    if mode == "overload":
        durs, sent, per_s, elapsed = synthetic(ms, ticks, seconds, hb, upd)
        max_late = 0
        med = statistics.median(per_s) if per_s else 0
        # sustained flood: every second busy, no second below half the median, well above the tick cap
        overload_input = {"per_second_min": min(per_s) if per_s else 0, "per_second_median": med,
                          "total": sent, "min_total": OVERLOAD_MIN_TICKS}
        rate_ok = abs(elapsed - seconds) <= 2 and bool(per_s) and min(per_s) >= 0.5 * med > 0
    else:
        durs, sent, max_late, elapsed = run_ticks(ms, ticks, speed, hb, upd)
        intended = ticks[-1][0] / speed / 1e9
        rate_ok = (abs(elapsed - intended) <= 0.02 * intended + 1 and elapsed >= 0.95 * seconds
                   and max_late <= MAX_LATE_NS)          # no tick more than 1 s behind its schedule
    out = {"mode": mode, "speed": speed, "seconds": seconds, "ticks": sent, "prefix_expected": expected,
           "input_ok": (sent >= OVERLOAD_MIN_TICKS) if mode == "overload" else sent == expected,
           "overload_input": overload_input, "elapsed_s": elapsed, "rate_ok": rate_ok,
           "rate_per_s": sent / elapsed if elapsed else None, "max_late_ms": max_late / 1e6,
           "dispatch_ns": {"p50": nearest(durs, 0.5), "p99": nearest(durs, 0.99), "max": max(durs) if durs else None},
           "origin_ok": o_ms[0] and o_pdj[0], "origin": {"market_stream": o_ms[1:], "journal": o_pdj[1:]}}
    if on:
        if mode == "on":
            deadline = time.monotonic() + 60               # let the last completions reach the DB
            while time.monotonic() < deadline and j.worker_lag_s() > 0.5:
                time.sleep(0.5)
            time.sleep(3.0)
        stop.set()
        out["lock_wait_ns"] = {"p50": nearest(lock_waits, 0.5), "p99": nearest(lock_waits, 0.99),
                               "max": max(lock_waits) if lock_waits else None, "n": len(lock_waits)}
        out["journal"] = {"stopped_reason": j.stopped_reason if j.stopped else None, "counters": dict(j.counters),
                          "drops": sum(j.drops.values()), "faults": pdj._FAULT_COUNT,
                          "worker_lag_s": j.worker_lag_s()}
        out["marks"] = dict(counts)
        if mode == "on":
            path = pdj.JournalConfig().db_path
            j.shutdown("shutdown", timeout_s=2.0)
            out["db_wal_shm_bytes"] = db_bytes(path)
            if speed == 1:
                out.update(projection(path, elapsed, counts))
    else:
        stop.set()
    return out


def wal_pages(path, offset):
    """Distinct page numbers in WAL frames from byte `offset` on (header 32 B, frame header 24 B)."""
    with open(path + "-wal", "rb") as fh:
        hdr = fh.read(32)
        page_size = struct.unpack(">I", hdr[8:12])[0]
        fh.seek(max(32, offset))
        pages = set()
        while True:
            fr = fh.read(24)
            if len(fr) < 24:
                break
            pages.add(struct.unpack(">I", fr[:4])[0])
            fh.seek(page_size, os.SEEK_CUR)
    return pages


def checkpoint_case(name, hb):
    """Fresh journal DB; a reader pins the WAL while ~250 MiB is written; then the case's batch (its changed
    pages counted from the WAL frames); the reader is released; a PASSIVE checkpoint must copy every frame;
    the size is measured then (DB grown, WAL not yet truncated), then TRUNCATE. Peak growth <= 4U + 256 MiB."""
    import sqlite3
    os.environ["PAPER_DECISION_JOURNAL_ENABLED"] = "true"
    from src.services import paper_decision_journal_v1 as pdj
    d = os.path.join(RUN_DIR, "cp_" + name)
    os.makedirs(d)
    cfg = pdj.JournalConfig(db_path=os.path.join(d, "j.sqlite"), status_path=os.path.join(d, "s.json"),
                            stopped_marker=os.path.join(d, "STOPPED"))
    j = pdj.activate(cfg, start_threads=False)
    if j is None or j.stopped:
        raise Abort("journal_not_started")
    path = cfg.db_path
    w = sqlite3.connect(path, isolation_level=None)
    w.execute("PRAGMA synchronous=NORMAL")
    blob = "x" * 3900                                  # ~one row per 4 KiB page
    w.execute("BEGIN")
    w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_base', ?)", [(blob,)] * 5000)
    w.execute("COMMIT")
    w.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    ids = [r[0] for r in w.execute("SELECT id FROM notes WHERE kind='e2_base' ORDER BY id")]
    reader = sqlite3.connect(path)
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM notes").fetchone()        # pins the WAL
    while os.path.getsize(path + "-wal") < 250 * MIB:
        hb_ok(hb)
        w.execute("BEGIN")
        w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_fill', ?)", [(blob,)] * 500)
        w.execute("COMMIT")
    wal_before = os.path.getsize(path + "-wal")
    before = db_bytes(path)
    if name == "batch_2MiB":
        rows, size = 512, 4096
        w.execute("BEGIN")
        w.executemany("INSERT INTO notes(run_id, kind, payload) VALUES (1, 'e2_batch', ?)", [("y" * size,)] * rows)
        w.execute("COMMIT")
    else:
        rows, size = 500, 400
        chosen = random.Random(7).sample(ids, rows)                  # spread over the 5000 base rows/pages
        w.execute("BEGIN")
        w.executemany("UPDATE notes SET payload=? WHERE id=?", [("z" * size, i) for i in chosen])
        w.execute("COMMIT")
    changed = len(wal_pages(path, wal_before))
    peak = db_bytes(path)
    reader.rollback()
    reader.close()
    busy, log, done = w.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
    peak = max(peak, db_bytes(path))                   # DB grown by the copy, WAL still full
    t_busy, t_log, t_done = w.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    wal_after = os.path.getsize(path + "-wal") if os.path.exists(path + "-wal") else 0
    w.close()
    u = rows * size + 512 * rows
    limit = 4 * u + 256 * MIB
    pages_ok = changed >= (rows * 0.9 if name == "scattered_500" else (rows * size) // 4096)
    return {"wal_before_bytes": wal_before, "peak_growth": peak - before, "U": u, "limit": limit,
            "changed_pages": changed, "pages_ok": pages_ok,
            "passive": {"busy": busy, "log": log, "checkpointed": done},
            "truncate": {"busy": t_busy, "log": t_log, "checkpointed": t_done, "wal_after": wal_after},
            "ok": (peak - before <= limit and busy == 0 and log == done and log > 0 and pages_ok
                   and wal_before >= 250 * MIB and t_busy == 0 and wal_after == 0)}


def main():
    mode, speed, seconds, capture, out_path, hb, manifest, prefix = (
        sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7],
        json.loads(sys.argv[8]))
    try:
        isolation_ok()
        if mode == "import_probe":                    # server self-test of the isolation: real imports only
            posts = manifest_posts(manifest)
            from src.services import market_stream as ms
            from src.services import paper_decision_journal_v1 as pdj
            res = {"market_stream": origin_ok(ms, "market_stream.py", posts)[0],
                   "paper_decision_journal_v1": origin_ok(pdj, "paper_decision_journal_v1.py", posts)[0]}
        elif mode == "checkpoint":
            res = {"batch_2MiB": checkpoint_case("batch_2MiB", hb),
                   "scattered_500": checkpoint_case("scattered_500", hb)}
        else:
            res = replay(mode, speed, seconds, capture, hb, manifest_posts(manifest), prefix)
        res["opt_sandbox"] = opt_files()
    except Abort as exc:
        sys.stderr.write("ABORT %s\n" % exc)
        sys.exit(2)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, sort_keys=True, default=str)


if __name__ == "__main__":
    main()
