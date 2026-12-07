"""E2 load measurements on the production host (design rev. 16 §E2; Codex protocol phase 3c, inputs and E2
design decisions of 2026-12-07; user approved a temporary cgroup `+io` on 2026-12-07). Linux, root.

One orchestrator process (`run`) does everything in order and owns every load process:
  0  preconditions: E4 accepted (caller's responsibility), free space, private work dir /tmp/pdj_e2_*;
     temporary cgroup `+io` at the root (only if absent), test cgroup /sys/fs/cgroup/pdj_e2 with
     cpu.max 50000/100000, memory.max 512 MiB, io.max 8:0 rbps=wbps=10 MiB/s, verified by reading back
  1  monitor: journalctl -f of the bot; the baseline is frozen after >= 100 consecutive complete
     `[P0_8_PLUS_LIVE] tick complete` intervals with one active service identity (p99 nearest rank)
  2  peak (read-only): watched copy of the close journal; max unique done closes in a sliding 3600 s window
     over the last 30 days
  3  capture: 40 min spot bookTicker of the bot's 7 symbols (read-only WS) into the work dir
  4  replay: tests code copy + approved artifact inside the 3b isolation plus --net; paired off/on runs
     (x1 = first 10 min, x3 = first 30 min in 10 min), protection runs, checkpoint growth
  5  export_stress: doubled test copies, a writer process at 3x the peak close rate, 100 exports
After every step and continuously: stop rules (gap > 2 x p99 since the last mark, service identity or
activity change, a new pipeline/close error line, monitor loss, a cgroup limit event). A stop kills the whole
test cgroup (cgroup.kill) and the verdict is E2_FAIL. Every load process also exits by itself when the
orchestrator's heartbeat file is older than 5 s. Teardown: cgroup.kill, rmdir, `-io` if we enabled it,
work dir removed after the report is written to stdout.

  python3 -I pdj_e2.py run --artifact <dir> --manifest <MANIFEST.sha256> [--baseline-intervals 100]
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # works under python3 -I

import json          # noqa: E402
import re            # noqa: E402
import shutil        # noqa: E402
import signal        # noqa: E402
import sqlite3       # noqa: E402
import subprocess    # noqa: E402
import tempfile      # noqa: E402
import threading     # noqa: E402
import time          # noqa: E402
from typing import Dict, List, Optional   # noqa: E402

import pdj_linux_copy as lc    # noqa: E402

CG_ROOT = "/sys/fs/cgroup"
CG = CG_ROOT + "/pdj_e2"
CPU_MAX = "50000 100000"
MEM_MAX = 512 * 1024 * 1024
IO_DEV = "8:0"
IO_BPS = 10 * 1024 * 1024
WORK_CAP = 4 * 1024 ** 3
GIB = 1024 ** 3
SYMBOLS = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT")
TICK_RE = re.compile(r"\[P0_8_PLUS_LIVE\] tick complete")
ERROR_RE = re.compile(r"\[P0_8_PLUS_LIVE\] (tick failed|evaluate_symbol failed|open_paper_position failed)|"
                      r"paper_state_save_failed|CloseDeliveryUncertain|close journal|Traceback")
HB_MAX_AGE = 5.0


class Stop(Exception):
    pass


def nearest_rank(vals: List[float], q: float) -> float:
    import math
    s = sorted(vals)
    return s[max(1, math.ceil(q * len(s))) - 1]


# ── cgroup (temporary +io approved by the user) ──────────────────────────────────────────────────────────
class TestCgroup:
    def __init__(self):
        self.enabled_io = False

    def setup(self) -> dict:
        with open(CG_ROOT + "/cgroup.subtree_control", encoding="ascii") as fh:
            before = fh.read().split()
        if "io" not in before:
            with open(CG_ROOT + "/cgroup.subtree_control", "w", encoding="ascii") as fh:
                fh.write("+io")
            self.enabled_io = True
        os.mkdir(CG)
        for name, value in (("cpu.max", CPU_MAX), ("memory.max", str(MEM_MAX)),
                            ("io.max", "%s rbps=%d wbps=%d" % (IO_DEV, IO_BPS, IO_BPS))):
            with open(os.path.join(CG, name), "w", encoding="ascii") as fh:
                fh.write(value)
        got = {n: open(os.path.join(CG, n), encoding="ascii").read().strip()
               for n in ("cpu.max", "memory.max", "io.max")}
        ok = (got["cpu.max"] == CPU_MAX and got["memory.max"] == str(MEM_MAX)
              and "rbps=%d" % IO_BPS in got["io.max"] and "wbps=%d" % IO_BPS in got["io.max"]
              and got["io.max"].startswith(IO_DEV))
        if not ok:
            raise Stop("cgroup_limits_not_verified:%s" % got)
        return {"root_subtree_before": before, "enabled_io": self.enabled_io, "limits": got}

    def events(self) -> dict:
        out = {}
        for name in ("memory.events", "cpu.stat"):
            try:
                with open(os.path.join(CG, name), encoding="ascii") as fh:
                    out[name] = dict(line.split() for line in fh if line.strip())
            except OSError:
                pass
        return out

    def kill(self) -> None:
        try:
            with open(os.path.join(CG, "cgroup.kill"), "w", encoding="ascii") as fh:
                fh.write("1")
        except OSError:
            pass

    def teardown(self) -> dict:
        self.kill()
        for _ in range(100):
            try:
                with open(os.path.join(CG, "cgroup.procs"), encoding="ascii") as fh:
                    if not fh.read().strip():
                        break
            except OSError:
                break
            time.sleep(0.1)
        removed = False
        try:
            os.rmdir(CG)
            removed = True
        except OSError:
            pass
        reverted = None
        if self.enabled_io:
            try:
                with open(CG_ROOT + "/cgroup.subtree_control", "w", encoding="ascii") as fh:
                    fh.write("-io")
                reverted = True
            except OSError as exc:
                reverted = "failed:%s" % exc
        return {"cgroup_removed": removed, "io_reverted": reverted}


def spawn(cmd: List[str], cwd: str, env: Optional[dict] = None, stdout=None) -> subprocess.Popen:
    """A load process: nice 19, idle IO class, member of the test cgroup from its first instruction."""
    def into_cgroup():
        with open(os.path.join(CG, "cgroup.procs"), "w", encoding="ascii") as fh:
            fh.write(str(os.getpid()))
        os.nice(19)
    return subprocess.Popen(["ionice", "-c3"] + cmd, cwd=cwd, env=env, preexec_fn=into_cgroup,
                            stdout=stdout or subprocess.DEVNULL, stderr=subprocess.STDOUT)


# ── monitor ──────────────────────────────────────────────────────────────────────────────────────────────
class Monitor:
    """Follows the bot's journal; freezes the baseline; enforces the stop rules. Runs in a thread of the
    orchestrator (the orchestrator is not in the test cgroup, so a limit never starves the watcher)."""

    def __init__(self, unit: str, need: int):
        self.unit, self.need = unit, need
        self.marks: List[float] = []
        self.errors: List[str] = []
        self.identity = None
        self.p99: Optional[float] = None
        self.stop_reason: Optional[str] = None
        self.alive = True
        self.proc = subprocess.Popen(["journalctl", "-u", unit, "-f", "-n", "0", "-o", "short-unix", "--no-pager"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self) -> None:
        for line in self.proc.stdout:
            ts = float(line.split(" ", 1)[0]) if line[:1].isdigit() else time.time()
            if TICK_RE.search(line):
                self.marks.append(ts)
            elif ERROR_RE.search(line) and self.p99 is not None:
                self.errors.append(line.strip()[:300])
        self.alive = False

    def service(self) -> tuple:
        out = subprocess.run(["systemctl", "show", "-p", "ActiveState,MainPID,ExecMainStartTimestampMonotonic",
                              self.unit], capture_output=True, text=True, timeout=10).stdout
        v = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        return v.get("ActiveState"), v.get("MainPID"), v.get("ExecMainStartTimestampMonotonic")

    def wait_baseline(self, timeout_s: float, heartbeat) -> dict:
        """Consecutive complete intervals under one identity; any identity change or monitor loss restarts."""
        start_marks, deadline = 0, time.monotonic() + timeout_s
        self.identity = self.service()
        while time.monotonic() < deadline:
            heartbeat()
            ident = self.service()
            if not self.alive:
                raise Stop("monitor_lost_before_baseline")
            if ident != self.identity or ident[0] != "active":
                self.identity, start_marks = ident, len(self.marks)
            marks = self.marks[start_marks:]
            if len(marks) - 1 >= self.need:
                gaps = [b - a for a, b in zip(marks, marks[1:])]
                self.p99 = nearest_rank(gaps, 0.99)
                return {"intervals": len(gaps), "p99_s": self.p99, "max_s": max(gaps), "identity": self.identity,
                        "gaps": gaps}
            time.sleep(5)
        raise Stop("baseline_not_reached")

    def check(self) -> None:
        if self.stop_reason:
            raise Stop(self.stop_reason)
        if not self.alive:
            self.stop_reason = "monitor_lost"
        elif self.service() != self.identity:
            self.stop_reason = "service_identity_or_activity_changed"
        elif self.marks and time.time() - self.marks[-1] > 2 * self.p99:
            self.stop_reason = "pipeline_gap_over_2x_p99"
        elif self.errors:
            self.stop_reason = "new_error_line:" + self.errors[0][:120]
        if self.stop_reason:
            raise Stop(self.stop_reason)

    def close(self) -> None:
        try:
            self.proc.terminate()
        except OSError:
            pass


# ── steps ────────────────────────────────────────────────────────────────────────────────────────────────
def watched_copy(path: str, dst: str, main_pid: int) -> dict:
    st = os.stat(path)
    reasons = []
    for _ in range(30):
        if os.path.lexists(dst):
            os.remove(dst)
        fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        try:
            res = lc.copy_once(path, fd, {main_pid}, (st.st_dev, st.st_ino))
        finally:
            os.close(fd)
        if res.ok:
            return {"ok": True, "attempts": len(reasons) + 1, "discarded": reasons}
        reasons.append(res.reason)
        time.sleep(1.0)
    return {"ok": False, "attempts": 30, "discarded": reasons}


def step_peak(work: str, paths: dict, main_pid: int) -> dict:
    dst = os.path.join(work, "peak_closes.sqlite")
    cp = watched_copy(paths["closes"], dst, main_pid)
    if not cp["ok"]:
        raise Stop("peak_copy_failed")
    from pathlib import Path
    conn = sqlite3.connect(Path(dst).as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        now = time.time()
        rows = sorted(r[0] for r in conn.execute(
            "SELECT created_at FROM paper_close_journal WHERE stage='done' AND created_at >= ?", (now - 30 * 86400,)))
        total = conn.execute("SELECT COUNT(*), MIN(created_at), MAX(created_at) FROM paper_close_journal").fetchone()
    finally:
        conn.close()
    os.remove(dst)
    best, best_lo, j = 0, None, 0
    for i, t in enumerate(rows):
        while rows[j] < t - 3600:
            j += 1
        if i - j + 1 > best:
            best, best_lo = i - j + 1, rows[j]
    return {"copy": cp, "window_days": 30, "done_closes_in_window": len(rows), "peak_closes_per_3600s": best,
            "peak_window_start": best_lo, "journal_rows_total": total[0], "journal_first": total[1],
            "journal_last": total[2], "coverage_starts_before_window": bool(total[1] and total[1] <= now - 30 * 86400)}


CAPTURE = r"""
import json, os, sys, time, websocket
out, hb, dur, syms = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4].split(",")
url = "wss://stream.binance.com:9443/stream?streams=" + "/".join(s.lower() + "@bookTicker" for s in syms)
ws = websocket.create_connection(url, timeout=10)
seq, end = 0, time.monotonic() + dur
with open(out, "w", encoding="utf-8") as fh:
    while time.monotonic() < end:
        if time.time() - os.stat(hb).st_mtime > 5:
            sys.exit(3)                                   # orchestrator heartbeat lost: stop by itself
        msg = json.loads(ws.recv())
        d = msg.get("data") or {}
        seq += 1
        fh.write(json.dumps({"seq": seq, "mono_ns": time.monotonic_ns(), "sym": d.get("s"), "b": d.get("b"),
                             "a": d.get("a"), "B": d.get("B"), "A": d.get("A")}) + "\n")
ws.close()
"""


def run_load(proc: subprocess.Popen, mon: Monitor, heartbeat, limit_s: float, name: str) -> int:
    deadline = time.monotonic() + limit_s
    while proc.poll() is None:
        heartbeat()
        mon.check()
        if time.monotonic() > deadline:
            raise Stop("%s_over_time_limit" % name)
        time.sleep(1.0)
    return proc.returncode


def step_capture(work: str, hb: str, mon: Monitor, heartbeat, seconds: int) -> dict:
    out = os.path.join(work, "capture.jsonl")
    script = os.path.join(work, "capture.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(CAPTURE)
    proc = spawn([sys.executable, "-I", script, out, hb, str(seconds), ",".join(SYMBOLS)], cwd=work)
    rc = run_load(proc, mon, heartbeat, seconds + 120, "capture")
    n = sum(1 for _ in open(out, encoding="utf-8")) if os.path.exists(out) else 0
    if rc != 0 or n == 0:
        raise Stop("capture_failed_rc_%s_lines_%d" % (rc, n))
    first = last = None
    with open(out, encoding="utf-8") as fh:
        for line in fh:
            m = json.loads(line)["mono_ns"]
            first = m if first is None else first
            last = m
    return {"lines": n, "span_s": (last - first) / 1e9, "bytes": os.path.getsize(out)}


def copy_code(src_root: str, dst_root: str, artifact: str, manifest: str) -> dict:
    """Plain code files of src/ only (no src/runtime, no data, no links); then the approved artifact over it,
    every artifact file checked against its manifest post-image hash."""
    import hashlib
    n = 0
    for dirpath, dirs, files in os.walk(os.path.join(src_root, "src")):
        rel = os.path.relpath(dirpath, src_root)
        dirs[:] = [d for d in dirs if d not in ("runtime", "__pycache__") and not d.startswith(".")
                   and not os.path.islink(os.path.join(dirpath, d))]
        os.makedirs(os.path.join(dst_root, rel), exist_ok=True)
        for f in files:
            p = os.path.join(dirpath, f)
            if f.endswith(".py") and not os.path.islink(p) and os.path.isfile(p):
                shutil.copyfile(p, os.path.join(dst_root, rel, f))
                n += 1
    posts = {}
    with open(manifest, encoding="utf-8") as fh:
        for line in fh:
            parts = line.split()
            if parts:
                posts[parts[0]] = parts[-1].split("=", 1)[1]
    for name, digest in posts.items():
        src = os.path.join(artifact, name)
        with open(src, "rb") as fh:
            data = fh.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise Stop("artifact_hash_mismatch:" + name)
        with open(os.path.join(dst_root, "src", "services", name), "wb") as fh:
            fh.write(data)
    return {"code_files": n, "artifact_files": sorted(posts)}


def step_replay(work: str, hb: str, mon: Monitor, heartbeat, code: str) -> dict:
    """Each run in the 3b isolation plus --net, inside the test cgroup; results come back as JSON files."""
    driver = os.path.join(os.path.dirname(os.path.realpath(__file__)), "pdj_e2_replay.py")
    shutil.copyfile(driver, os.path.join(work, "pdj_e2_replay.py"))
    runs = [("off", 1, 600), ("on", 1, 600), ("off", 3, 600), ("on", 3, 600),
            ("fault_worker", 3, 120), ("fault_writer", 3, 120), ("overload", 20, 60), ("checkpoint", 1, 0)]
    results = {}
    for mode, speed, seconds in runs:
        run_dir = os.path.join(work, "run_%s_x%d" % (mode, speed))
        shutil.copytree(code, run_dir)
        out = os.path.join(work, "result_%s_x%d.json" % (mode, speed))
        inner = ("mount -t tmpfs -o size=1m,mode=000 tmpfs /opt && "
                 "mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd && "
                 "cd '%s' && exec timeout -s KILL %d python3 -I '%s' %s %d %d '%s' '%s' '%s'"
                 % (run_dir, seconds + 600, os.path.join(work, "pdj_e2_replay.py"), mode, speed, seconds,
                    os.path.join(work, "capture.jsonl"), out, hb))
        proc = spawn(["unshare", "--pid", "--fork", "--mount", "--mount-proc", "--net", "--propagation", "private",
                      "--", "sh", "-c", inner], cwd=work)
        rc = run_load(proc, mon, heartbeat, seconds + 900, "replay_" + mode)
        results["%s_x%d" % (mode, speed)] = json.load(open(out)) if os.path.exists(out) else {"rc": rc}
        shutil.rmtree(run_dir, ignore_errors=True)
    return results


WRITER = r"""
import json, os, sqlite3, sys, time
closes, cache, js, hb, rate, dur = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), float(sys.argv[6])
failed, done, i, end = 0, 0, 0, time.monotonic() + dur
while time.monotonic() < end:
    if time.time() - os.stat(hb).st_mtime > 5:
        sys.exit(3)
    i += 1
    tid = "e2_stress_%d" % i
    try:
        c = sqlite3.connect(closes, timeout=10)
        c.execute("PRAGMA synchronous=FULL")
        with c:
            c.execute("INSERT INTO paper_close_journal(trade_id, closed_trade, position, pnl, stage, cache_done, error,"
                      " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                      (tid, json.dumps({"trade_id": tid, "x": "y" * 800}), "{}", "{}", "prepared", 0, None, time.time(), time.time()))
        k = sqlite3.connect(cache, timeout=10)
        with k:
            k.execute("INSERT OR REPLACE INTO closed_trades(trade_id, symbol, entry_ts, exit_ts, pnl_usd, pnl_pct)"
                      " VALUES (?,?,?,?,?,?)", (tid, "BTCUSDT", time.time() - 60, time.time(), 0.1, 0.01))
        k.close()
        with c:
            c.execute("UPDATE paper_close_journal SET stage='done', cache_done=1, updated_at=? WHERE trade_id=?", (time.time(), tid))
        c.close()
        tmp = js + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"n": i}, fh)
        os.replace(tmp, js)
        done += 1
    except Exception as exc:
        failed += 1
        sys.stderr.write("FAILED %r\n" % exc)
    time.sleep(rate)
print(json.dumps({"closes": done, "failed": failed}))
"""


def step_export_stress(work: str, hb: str, mon: Monitor, heartbeat, paths: dict, main_pid: int,
                       peak_per_hour: int, exports: int = 100) -> dict:
    sd = os.path.join(work, "stress")
    os.mkdir(sd, 0o700)
    files = {"closes": os.path.join(sd, "closes.sqlite"), "cache": os.path.join(sd, "cache.sqlite"),
             "json": os.path.join(sd, "positions.json")}
    for key in ("closes", "cache"):
        if not watched_copy(paths[key], files[key], main_pid)["ok"]:
            raise Stop("stress_copy_failed:" + key)
    with open(files["json"], "wb") as fh:
        fh.write(lc.read_json_once(paths["json"]))
    c = sqlite3.connect(files["closes"])                 # doubled copies (our own test files)
    c.execute("PRAGMA journal_mode=DELETE")
    c.execute("INSERT INTO paper_close_journal SELECT trade_id||'_dup', closed_trade, position, pnl, stage, cache_done,"
              " error, created_at, updated_at FROM paper_close_journal")
    c.commit()
    c.close()
    k = sqlite3.connect(files["cache"])
    k.execute("PRAGMA journal_mode=DELETE")
    cols = [r[1] for r in k.execute("PRAGMA table_info(closed_trades)") if r[1] not in ("id",)]
    sel = ", ".join("trade_id||'_dup'" if col == "trade_id" else col for col in cols)
    k.execute("INSERT INTO closed_trades(%s) SELECT %s FROM closed_trades" % (", ".join(cols), sel))
    k.commit()
    k.close()
    sizes = {kk: os.path.getsize(v) for kk, v in files.items()}
    rate_s = 3600.0 / max(1, 3 * max(1, peak_per_hour))
    script = os.path.join(work, "writer.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(WRITER)
    wout = open(os.path.join(work, "writer.out"), "w")
    writer = spawn([sys.executable, "-I", script, files["closes"], files["cache"], files["json"], hb, str(rate_s),
                    "3600"], cwd=work, stdout=wout)
    results = []
    try:
        for n in range(exports):
            heartbeat()
            mon.check()
            ok_all, rec = True, {}
            for key in ("closes", "cache"):
                st = os.stat(files[key])
                dst = os.path.join(sd, "export_%s.sqlite" % key)
                attempts, ok = 0, False
                while attempts < 5 and not ok:
                    attempts += 1
                    if os.path.lexists(dst):
                        os.remove(dst)
                    fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
                    try:
                        t0 = time.monotonic()
                        res = lc.copy_once(files[key], fd, {writer.pid}, (st.st_dev, st.st_ino))
                        dt = time.monotonic() - t0
                    finally:
                        os.close(fd)
                    ok = res.ok
                    rec.setdefault(key, []).append({"ok": res.ok, "reason": res.reason, "s": round(dt, 3)})
                    if not ok:
                        time.sleep(1.0)
                if os.path.lexists(dst):
                    os.remove(dst)
                ok_all = ok_all and ok
            results.append({"n": n, "ok": ok_all, "attempts": rec})
    finally:
        writer.send_signal(signal.SIGTERM)
        try:
            writer.wait(timeout=30)
        except subprocess.TimeoutExpired:
            writer.kill()
        wout.close()
    wtxt = open(os.path.join(work, "writer.out")).read()
    wstats = json.loads(wtxt.strip().splitlines()[-1]) if wtxt.strip().startswith("{") or "\n{" in wtxt else {
        "closes": None, "failed": wtxt.count("FAILED")}
    succeeded = sum(1 for r in results if r["ok"])
    return {"sizes_doubled": sizes, "close_interval_s": rate_s, "exports": len(results), "succeeded_within_5": succeeded,
            "writer": wstats, "writer_failed_lines": wtxt.count("FAILED"), "per_export": results}


# ── orchestration ────────────────────────────────────────────────────────────────────────────────────────
def run(args) -> dict:
    report: dict = {"started_wall": time.time()}
    work = tempfile.mkdtemp(prefix="pdj_e2_", dir="/tmp")
    os.chmod(work, 0o700)
    hb = os.path.join(work, "heartbeat")
    open(hb, "w").close()

    def heartbeat():
        os.utime(hb, None)
        used = sum(os.path.getsize(os.path.join(dp, f)) for dp, _d, fs in os.walk(work) for f in fs
                   if not os.path.islink(os.path.join(dp, f)))
        if used > WORK_CAP:
            raise Stop("work_dir_over_4GiB")
    cg = TestCgroup()
    mon = None
    try:
        free = shutil.disk_usage("/tmp").free
        if free < 6 * GIB + 4 * GIB + 256 * 1024 ** 2:
            raise Stop("free_space_below_reserve")
        report["cgroup"] = cg.setup()
        mon = Monitor(args.unit, args.baseline_intervals)
        report["baseline"] = mon.wait_baseline(args.baseline_timeout, heartbeat)
        svc = lc.systemctl_show(args.unit)
        paths = lc.live_paths(svc["MainPID"])
        report["peak"] = step_peak(work, paths, svc["MainPID"])
        mon.check()
        report["capture"] = step_capture(work, hb, mon, heartbeat, args.capture_s)
        code = os.path.join(work, "code")
        report["code"] = copy_code(args.root, code, args.artifact, args.manifest)
        report["replay"] = step_replay(work, hb, mon, heartbeat, code)
        report["export_stress"] = step_export_stress(work, hb, mon, heartbeat, paths, svc["MainPID"],
                                                     report["peak"]["peak_closes_per_3600s"])
        mon.check()
        report["status"] = "completed"
    except Stop as exc:
        report["status"] = "stopped"
        report["stop_reason"] = str(exc)
        cg.kill()
    except Exception as exc:                              # noqa: BLE001
        report["status"] = "error"
        report["stop_reason"] = "%s: %s" % (type(exc).__name__, exc)
        cg.kill()
    finally:
        report["cgroup_events"] = cg.events()
        report["teardown"] = cg.teardown()
        if mon is not None:
            report["errors_seen"] = mon.errors[:10]
            mon.close()
        report["service_end"] = lc.systemctl_show(args.unit)
        shutil.rmtree(work, ignore_errors=True)
        report["work_removed"] = not os.path.exists(work)
        report["ended_wall"] = time.time()
    return report


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="E2 load measurements (orchestrator)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--artifact", required=True)
    r.add_argument("--manifest", required=True)
    r.add_argument("--root", default="/opt/cryptomaster")
    r.add_argument("--unit", default="cryptomaster")
    r.add_argument("--baseline-intervals", type=int, default=100)
    r.add_argument("--baseline-timeout", type=float, default=4 * 3600)
    r.add_argument("--capture-s", type=int, default=2400)
    args = ap.parse_args(argv)
    report = run(args)
    print(json.dumps(report, sort_keys=True, default=str))
    return 0 if report.get("status") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
