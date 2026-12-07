"""E2 load measurements on the production host (design rev. 16 §E2; Codex phase-3c protocol, inputs and E2
design decisions of 2026-12-07; the user approved a temporary cgroup `+io` on 2026-12-07). Linux, root.

The orchestrator (`run`) never does load work itself. It holds an exclusive run lock, owns a uniquely named
test cgroup, starts a janitor that tears everything down if the orchestrator dies, watches the bot, and runs
every step as a separate process placed in the test cgroup by a shell wrapper before exec:

  preconditions (failure = NOT_RUN): free space, pinned manifest with the exact artifact file set, cgroup
    limits verified by reading back (cpu.max 50000/100000, memory.max 512 MiB, io.max 8:0 10 MiB/s r+w),
    baseline of >= 100 consecutive complete `tick complete` intervals under one active service identity,
    close-journal coverage of the last 30 days and a non-zero peak, a contiguous 40-min capture of all 7 symbols
  load (failure = E2_FAIL): paired off/on replay x1/x3 of the same capture, protection runs, checkpoint growth,
    export stress at 3x the peak close rate
  stop rules, checked every 0.5 s by the watcher and per mark by the journal reader: a gap > 2 x p99 since the
    last mark, a new error line, a service identity/activity change, watcher loss, memory.max events, the 4 GiB
    work-dir cap, the 2 h load limit. A stop kills the cgroup (cgroup.kill) at once.
  verdict: E2_PASS only when every required measurement exists and meets its threshold.

  python3 -I pdj_e2.py run --artifact <services dir> --manifest <MANIFEST.sha256> --manifest-sha256 <hex>
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)                              # works under python3 -I

import hashlib       # noqa: E402
import json          # noqa: E402
import re            # noqa: E402
import shutil        # noqa: E402
import signal        # noqa: E402
import sqlite3       # noqa: E402
import subprocess    # noqa: E402
import tempfile      # noqa: E402
import threading     # noqa: E402
import time          # noqa: E402
from typing import List, Optional   # noqa: E402

CG_ROOT = "/sys/fs/cgroup"
CPU_MAX = "50000 100000"
MEM_MAX = 512 * 1024 * 1024
IO_DEV = "8:0"
IO_BPS = 10 * 1024 * 1024
WORK_CAP = 4 * 1024 ** 3
GIB = 1024 ** 3
LOAD_LIMIT_S = 2 * 3600
BASELINE_MIN = 100
CAPTURE_S = 2400
SYMBOLS = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT")
ARTIFACT_FILES = ("market_stream.py", "p0_8_plus_live_pipeline.py", "paper_trade_executor.py",
                  "p0_8_plus_shadow_evaluator.py", "paper_source_learning.py", "paper_decision_journal_v1.py")
LOCK = "/tmp/pdj_e2.lock"
TICK_RE = re.compile(r"\[P0_8_PLUS_LIVE\] tick complete")
ERROR_RE = re.compile(r"\[P0_8_PLUS_LIVE\] (tick failed|evaluate_symbol failed|open_paper_position failed)|"
                      r"paper_state_save_failed|CloseDeliveryUncertain|Traceback")


class NotRun(Exception):
    pass


class Fail(Exception):
    pass


def nearest_rank(vals: List[float], q: float):
    import math
    s = sorted(vals)
    return s[max(1, math.ceil(q * len(s))) - 1] if s else None


def sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


# ── cgroup with ownership, janitor for a crashed orchestrator ───────────────────────────────────────────
JANITOR = r"""
import os, sys, time
orch, cg, enabled_io, done = int(sys.argv[1]), sys.argv[2], sys.argv[3] == "1", sys.argv[4]
while True:
    try:
        os.kill(orch, 0)
    except ProcessLookupError:
        break
    if os.path.exists(done):
        sys.exit(0)
    time.sleep(1)
if os.path.isdir(cg):
    try:
        open(os.path.join(cg, "cgroup.kill"), "w").write("1")
    except OSError:
        pass
    for _ in range(100):
        try:
            if not open(os.path.join(cg, "cgroup.procs")).read().strip():
                break
        except OSError:
            break
        time.sleep(0.1)
    try:
        os.rmdir(cg)
    except OSError:
        pass
if enabled_io:
    try:
        open("/sys/fs/cgroup/cgroup.subtree_control", "w").write("-io")
    except OSError:
        pass
"""


class TestCgroup:
    def __init__(self, work: str):
        self.path = "%s/pdj_e2_%s" % (CG_ROOT, os.urandom(6).hex())
        self.owned = False
        self.enabled_io = False
        self.done_flag = os.path.join(work, "janitor.done")
        self.janitor: Optional[subprocess.Popen] = None

    def setup(self) -> dict:
        with open(CG_ROOT + "/cgroup.subtree_control", encoding="ascii") as fh:
            before = fh.read().split()
        if "io" not in before:
            with open(CG_ROOT + "/cgroup.subtree_control", "w", encoding="ascii") as fh:
                fh.write("+io")
            self.enabled_io = True
        os.mkdir(self.path)                            # unique name: never someone else's group
        self.owned = True
        self.janitor = subprocess.Popen([sys.executable, "-I", "-c", JANITOR, str(os.getpid()), self.path,
                                         "1" if self.enabled_io else "0", self.done_flag],
                                        start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for name, value in (("cpu.max", CPU_MAX), ("memory.max", str(MEM_MAX)),
                            ("io.max", "%s rbps=%d wbps=%d" % (IO_DEV, IO_BPS, IO_BPS))):
            with open(os.path.join(self.path, name), "w", encoding="ascii") as fh:
                fh.write(value)
        got = {n: open(os.path.join(self.path, n), encoding="ascii").read().strip()
               for n in ("cpu.max", "memory.max", "io.max")}
        ok = (got["cpu.max"] == CPU_MAX and got["memory.max"] == str(MEM_MAX) and got["io.max"].startswith(IO_DEV)
              and "rbps=%d" % IO_BPS in got["io.max"] and "wbps=%d" % IO_BPS in got["io.max"])
        if not ok:
            raise NotRun("cgroup_limits_not_verified:%s" % got)
        return {"cgroup": self.path, "root_subtree_before": before, "enabled_io": self.enabled_io, "limits": got}

    def memory_events(self) -> dict:
        try:
            with open(os.path.join(self.path, "memory.events"), encoding="ascii") as fh:
                return {k: int(v) for k, v in (line.split() for line in fh if line.strip())}
        except OSError:
            return {}

    def stats(self) -> dict:
        out = {"memory.events": self.memory_events()}
        for name in ("cpu.stat", "io.stat", "memory.peak"):
            try:
                with open(os.path.join(self.path, name), encoding="ascii") as fh:
                    out[name] = fh.read().strip()[:600]
            except OSError:
                pass
        return out

    def kill(self) -> None:
        if not self.owned:
            return
        try:
            with open(os.path.join(self.path, "cgroup.kill"), "w", encoding="ascii") as fh:
                fh.write("1")
        except OSError:
            pass

    def teardown(self) -> dict:
        out = {"cgroup_removed": None, "io_reverted": None}
        if self.owned:
            self.kill()
            for _ in range(100):
                try:
                    with open(os.path.join(self.path, "cgroup.procs"), encoding="ascii") as fh:
                        if not fh.read().strip():
                            break
                except OSError:
                    break
                time.sleep(0.1)
            try:
                os.rmdir(self.path)
            except OSError:
                pass
            out["cgroup_removed"] = not os.path.exists(self.path)
        if self.enabled_io:
            try:
                with open(CG_ROOT + "/cgroup.subtree_control", "w", encoding="ascii") as fh:
                    fh.write("-io")
            except OSError:
                pass
            with open(CG_ROOT + "/cgroup.subtree_control", encoding="ascii") as fh:
                out["io_reverted"] = "io" not in fh.read().split()
        open(self.done_flag, "w").close()              # the janitor ends; nothing left for it
        return out

    def spawn(self, cmd: List[str], cwd: str, stdout_path: str) -> subprocess.Popen:
        """The shell writes its own PID into the group, then execs: no Python code runs between fork and exec."""
        wrapper = 'echo $$ > "%s/cgroup.procs" && exec nice -n 19 ionice -c3 "$@"' % self.path
        out = open(stdout_path, "w")
        return subprocess.Popen(["sh", "-c", wrapper, "sh"] + cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT)


# ── watcher ──────────────────────────────────────────────────────────────────────────────────────────────
class Watcher:
    """Journal reader thread + checks. A gap is judged when each mark arrives (so a later mark can never hide
    an exceeded gap) and continuously against the last mark."""

    def __init__(self, unit: str):
        self.unit = unit
        self.marks: List[float] = []
        self.errors: List[str] = []
        self.p99: Optional[float] = None
        self.identity = None
        self.stop: Optional[str] = None
        self.alive = True
        self.proc = subprocess.Popen(["journalctl", "-u", unit, "-f", "-n", "0", "-o", "short-unix", "--no-pager"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            for line in self.proc.stdout:
                ts = float(line.split(" ", 1)[0]) if line[:1].isdigit() else time.time()
                if TICK_RE.search(line):
                    if self.p99 is not None and self.marks and ts - self.marks[-1] > 2 * self.p99:
                        self.stop = self.stop or "pipeline_gap_over_2x_p99"
                    self.marks.append(ts)
                elif self.p99 is not None and ERROR_RE.search(line):
                    self.errors.append(line.strip()[:300])
                    self.stop = self.stop or "new_error_line"
        finally:
            self.alive = False

    def service(self) -> tuple:
        try:
            out = subprocess.run(["systemctl", "show", "-p", "ActiveState,MainPID,ExecMainStartTimestampMonotonic",
                                  self.unit], capture_output=True, text=True, timeout=10).stdout
        except Exception:                             # noqa: BLE001
            return ("unreadable",)
        v = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
        return v.get("ActiveState"), v.get("MainPID"), v.get("ExecMainStartTimestampMonotonic")

    def baseline(self, timeout_s: float) -> dict:
        deadline, start = time.monotonic() + timeout_s, 0
        self.identity = self.service()
        while time.monotonic() < deadline:
            if not self.alive:
                raise NotRun("watcher_lost_before_baseline")
            ident = self.service()
            if ident != self.identity or ident[0] != "active":
                self.identity, start = ident, len(self.marks)
            marks = self.marks[start:]
            if len(marks) - 1 >= BASELINE_MIN and self.identity[0] == "active":
                gaps = [b - a for a, b in zip(marks, marks[1:])]
                self.p99 = nearest_rank(gaps, 0.99)
                return {"intervals": len(gaps), "p99_s": self.p99, "max_s": max(gaps), "identity": self.identity,
                        "gaps": gaps}
            time.sleep(5)
        raise NotRun("baseline_not_reached")

    def check(self) -> None:
        if not self.alive:
            self.stop = self.stop or "watcher_lost"
        elif self.marks and time.time() - self.marks[-1] > 2 * self.p99:
            self.stop = self.stop or "pipeline_gap_over_2x_p99"
        elif self.service() != self.identity:
            self.stop = self.stop or "service_identity_or_activity_changed"
        if self.stop:
            raise Fail(self.stop)


class Orchestrator:
    def __init__(self, args, work: str):
        self.args, self.work = args, work
        self.hb = os.path.join(work, "heartbeat")
        open(self.hb, "w").close()
        self.cg = TestCgroup(work)
        self.watch: Optional[Watcher] = None
        self.load_deadline: Optional[float] = None
        self.mem0: dict = {}
        self.last_size_check = 0.0

    def tick(self) -> None:
        os.utime(self.hb, None)
        self.watch.check()
        ev = self.cg.memory_events()
        for k in ("max", "oom", "oom_kill"):
            if ev.get(k, 0) > self.mem0.get(k, 0):
                raise Fail("memory_limit_event:%s" % k)
        if self.load_deadline is not None and time.monotonic() > self.load_deadline:
            raise Fail("load_over_2h")
        if time.monotonic() - self.last_size_check > 5:
            self.last_size_check = time.monotonic()
            used = sum(os.lstat(os.path.join(dp, f)).st_size for dp, _d, fs in os.walk(self.work) for f in fs)
            if used > WORK_CAP:
                raise Fail("work_dir_over_4GiB")

    def step(self, name: str, argv: List[str], limit_s: float, cwd: Optional[str] = None) -> dict:
        """Run one step process in the cgroup; the watcher keeps checking every 0.5 s while it runs."""
        out = os.path.join(self.work, "step_%s.json" % name)
        log = os.path.join(self.work, "step_%s.log" % name)
        proc = self.cg.spawn([sys.executable, "-I", os.path.join(self.work, "pdj_e2.py"), "step", name, out, self.hb]
                             + argv, cwd=cwd or self.work, stdout_path=log)
        deadline = time.monotonic() + limit_s
        try:
            while proc.poll() is None:
                self.tick()
                if time.monotonic() > deadline:
                    raise Fail("%s_over_time_limit" % name)
                time.sleep(0.5)
        except BaseException:
            self.cg.kill()
            raise
        if proc.returncode != 0 or not os.path.exists(out):
            tail = open(log, encoding="utf-8", errors="replace").read()[-600:] if os.path.exists(log) else ""
            raise Fail("%s_failed_rc_%s:%s" % (name, proc.returncode, tail))
        with open(out, encoding="utf-8") as fh:
            return json.load(fh)


# ── step implementations (run inside the test cgroup) ───────────────────────────────────────────────────
def hb_ok(hb: str) -> None:
    if time.time() - os.stat(hb).st_mtime > 5:
        sys.exit(3)                                    # orchestrator heartbeat lost: stop by itself


def watched_copy(path: str, dst: str, main_pid: int, attempts: int, hb: str) -> dict:
    import pdj_linux_copy as lc
    st = os.stat(path)
    reasons = []
    for _ in range(attempts):
        hb_ok(hb)
        if os.path.lexists(dst):
            os.remove(dst)
        fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            res = lc.copy_once(path, fd, {main_pid}, (st.st_dev, st.st_ino))
        finally:
            os.close(fd)
        if res.ok:
            return {"ok": True, "attempts": len(reasons) + 1, "discarded": reasons}
        reasons.append(res.reason)
        time.sleep(1.0)
    return {"ok": False, "attempts": attempts, "discarded": reasons}


def s_peak(out: str, hb: str, unit: str) -> dict:
    import pdj_linux_copy as lc
    svc = lc.systemctl_show(unit)
    paths = lc.live_paths(svc["MainPID"])
    dst = os.path.join(os.path.dirname(out), "peak_closes.sqlite")
    cp = watched_copy(paths["closes"], dst, svc["MainPID"], 30, hb)
    if not cp["ok"]:
        return {"ok": False, "copy": cp}
    from pathlib import Path
    conn = sqlite3.connect(Path(dst).as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        now = time.time()
        rows = sorted(r[0] for r in conn.execute(
            "SELECT created_at FROM paper_close_journal WHERE stage='done' AND created_at >= ?", (now - 30 * 86400,)))
        first, last, total = conn.execute(
            "SELECT MIN(created_at), MAX(created_at), COUNT(*) FROM paper_close_journal").fetchone()
    finally:
        conn.close()
    os.remove(dst)
    best, best_lo, j = 0, None, 0
    for i, t in enumerate(rows):
        while rows[j] < t - 3600:
            j += 1
        if i - j + 1 > best:
            best, best_lo = i - j + 1, rows[j]
    return {"ok": True, "copy": cp, "done_closes_30d": len(rows), "peak_per_3600s": best, "peak_window_start": best_lo,
            "journal_first": first, "journal_last": last, "journal_rows": total,
            "covers_30d": bool(first is not None and first <= now - 30 * 86400)}


def s_capture(out: str, hb: str, seconds: str) -> dict:
    import websocket
    path = os.path.join(os.path.dirname(out), "capture.jsonl")
    url = "wss://stream.binance.com:9443/stream?streams=" + "/".join(s.lower() + "@bookTicker" for s in SYMBOLS)
    ws = websocket.create_connection(url, timeout=10)
    seq, end, per, last, max_gap = 0, time.monotonic() + float(seconds), {}, None, 0
    with open(path, "w", encoding="utf-8") as fh:
        while time.monotonic() < end:
            hb_ok(hb)
            d = json.loads(ws.recv()).get("data") or {}
            now = time.monotonic_ns()
            seq += 1
            if last is not None:
                max_gap = max(max_gap, now - last)
            last = now
            per[d.get("s")] = per.get(d.get("s"), 0) + 1
            fh.write(json.dumps({"seq": seq, "mono_ns": now, "sym": d.get("s"), "b": d.get("b"), "a": d.get("a"),
                                 "B": d.get("B"), "A": d.get("A")}) + "\n")
    ws.close()
    return {"lines": seq, "per_symbol": per, "max_gap_s": max_gap / 1e9, "seconds": float(seconds),
            "bytes": os.path.getsize(path), "sha256": sha256(path)}


def s_code(out: str, hb: str, root: str, artifact: str, manifest: str) -> dict:
    """Plain .py files of src/ (no src/runtime, no links, no data), then the approved artifact files."""
    dst = os.path.join(os.path.dirname(out), "code")
    n = 0
    for dirpath, dirs, files in os.walk(os.path.join(root, "src")):
        hb_ok(hb)
        rel = os.path.relpath(dirpath, root)
        dirs[:] = [d for d in dirs if d not in ("runtime", "__pycache__") and not d.startswith(".")
                   and not os.path.islink(os.path.join(dirpath, d))]
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in files:
            p = os.path.join(dirpath, f)
            if f.endswith(".py") and not os.path.islink(p) and os.path.isfile(p):
                shutil.copyfile(p, os.path.join(dst, rel, f))
                n += 1
    posts = read_manifest(manifest)
    services = os.path.join(dst, "src", "services")
    for name, digest in posts.items():
        src = os.path.join(artifact, name)
        if os.path.islink(src) or sha256(src) != digest:
            raise SystemExit("artifact_hash_mismatch:" + name)
        target = os.path.join(services, name)
        if os.path.islink(target):
            raise SystemExit("artifact_target_is_link:" + name)
        shutil.copyfile(src, target)
    return {"code_files": n, "artifact": posts}


def read_manifest(manifest: str) -> dict:
    posts = {}
    with open(manifest, encoding="utf-8") as fh:
        for line in fh:
            parts = line.split()
            if not parts:
                continue
            name = parts[0]
            if name != os.path.basename(name) or name in (".", ".."):
                raise SystemExit("manifest_bad_name:" + name)
            posts[name] = parts[-1].split("=", 1)[1]
    if tuple(sorted(posts)) != tuple(sorted(ARTIFACT_FILES)):
        raise SystemExit("manifest_file_set:%s" % sorted(posts))
    return posts


def s_replay(out: str, hb: str, mode: str, speed: str, seconds: str, code: str, capture: str, manifest: str) -> dict:
    """One replay run in the 3b isolation + --net: everything read-only except the run's own directory."""
    run_dir = os.path.join(os.path.dirname(out), "run_%s_x%s" % (mode, speed))
    shutil.copytree(code, run_dir)
    inner_out = os.path.join(run_dir, "result.json")
    inner = ("mount --bind '{d}' '{d}' && mount -o remount,bind,ro / && "
             "mount -t tmpfs -o size=1m,mode=000 tmpfs /opt && mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd && "
             "cd '{d}' && exec timeout -s KILL {t} python3 -I '{drv}' {m} {s} {sec} '{cap}' '{o}' '{hb}' '{man}'").format(
        d=run_dir, t=int(seconds) + 900, drv=os.path.join(os.path.dirname(out), "pdj_e2_replay.py"), m=mode, s=speed,
        sec=seconds, cap=capture, o=inner_out, hb=hb, man=manifest)
    rc = subprocess.run(["unshare", "--pid", "--fork", "--mount", "--mount-proc", "--net", "--propagation", "private",
                         "--", "sh", "-c", inner]).returncode
    res = json.load(open(inner_out)) if os.path.exists(inner_out) else {"error": "no_result"}
    res["rc"] = rc
    shutil.rmtree(run_dir, ignore_errors=True)
    return res


WRITER = r"""
import json, os, signal, sqlite3, sys, time
closes, cache, js, hb, interval, status = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), sys.argv[6]
state = {"done": 0, "failed": 0, "started": time.time(), "stop": False}
signal.signal(signal.SIGTERM, lambda *a: state.update(stop=True))
def publish():
    tmp = status + ".tmp"
    with open(tmp, "w") as fh:
        json.dump({k: v for k, v in state.items() if k != "stop"} | {"t": time.time()}, fh)
    os.replace(tmp, status)
i = 0
while not state["stop"]:
    if time.time() - os.stat(hb).st_mtime > 5:
        break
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
        state["done"] += 1
    except Exception as exc:
        state["failed"] += 1
        sys.stderr.write("FAILED %r\n" % exc)
    publish()
    end = time.monotonic() + interval
    while time.monotonic() < end and not state["stop"]:
        time.sleep(0.1)
publish()
"""


def s_stress(out: str, hb: str, unit: str, peak: str, exports: str) -> dict:
    import pdj_linux_copy as lc
    svc = lc.systemctl_show(unit)
    paths = lc.live_paths(svc["MainPID"])
    sd = os.path.join(os.path.dirname(out), "stress")
    os.mkdir(sd, 0o700)
    f = {"closes": os.path.join(sd, "closes.sqlite"), "cache": os.path.join(sd, "cache.sqlite"),
         "json": os.path.join(sd, "positions.json")}
    for key in ("closes", "cache"):
        if not watched_copy(paths[key], f[key], svc["MainPID"], 30, hb)["ok"]:
            return {"ok": False, "reason": "copy_failed:" + key}
    with open(f["json"], "wb") as fh:
        fh.write(lc.read_json_once(paths["json"]))
    for key, table in (("closes", "paper_close_journal"), ("cache", "closed_trades")):     # doubled test copies
        c = sqlite3.connect(f[key])
        c.execute("PRAGMA journal_mode=DELETE")
        cols = [r[1] for r in c.execute("PRAGMA table_info(%s)" % table) if r[1] != "id"]
        sel = ", ".join("trade_id||'_dup'" if col == "trade_id" else col for col in cols)
        c.execute("INSERT INTO %s(%s) SELECT %s FROM %s" % (table, ", ".join(cols), sel, table))
        c.commit()
        c.close()
    sizes = {k: os.path.getsize(v) for k, v in f.items()}
    target_per_h = 3 * int(peak)
    interval = 3600.0 / target_per_h
    status = os.path.join(sd, "writer.status")
    script = os.path.join(sd, "writer.py")
    with open(script, "w", encoding="utf-8") as fh:
        fh.write(WRITER)
    err = open(os.path.join(sd, "writer.err"), "w")
    writer = subprocess.Popen([sys.executable, "-I", script, f["closes"], f["cache"], f["json"], hb, str(interval),
                               status], stderr=err)
    t_wait = time.monotonic() + 60
    while not os.path.exists(status):                 # readiness: the first confirmed close
        hb_ok(hb)
        if writer.poll() is not None or time.monotonic() > t_wait:
            return {"ok": False, "reason": "writer_not_ready"}
        time.sleep(0.2)
    first = json.load(open(status))
    results = []
    t0 = time.monotonic()
    for n in range(int(exports)):
        hb_ok(hb)
        if writer.poll() is not None:
            return {"ok": False, "reason": "writer_died_during_exports", "exports_done": n}
        rec, ok = [], False
        for attempt in range(1, 6):                    # five attempts for the whole export, JSON included
            item = {}
            try:
                item["json"] = len(lc.read_json_once(f["json"]))
            except OSError as exc:
                item["json_error"] = repr(exc)
            good = "json" in item
            for key in ("closes", "cache"):
                st = os.stat(f[key])
                dst = os.path.join(sd, "export_%s.sqlite" % key)
                if os.path.lexists(dst):
                    os.remove(dst)
                fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                try:
                    a = time.monotonic()
                    res = lc.copy_once(f[key], fd, {writer.pid}, (st.st_dev, st.st_ino))
                    item[key] = {"ok": res.ok, "reason": res.reason, "s": round(time.monotonic() - a, 3)}
                finally:
                    os.close(fd)
                os.remove(dst)
                good = good and res.ok
            rec.append(item)
            if good:
                ok = True
                break
            time.sleep(1.0)
        results.append({"n": n, "ok": ok, "attempts": rec})
    elapsed = time.monotonic() - t0
    writer.send_signal(signal.SIGTERM)
    writer.wait(timeout=60)
    err.close()
    final = json.load(open(status))
    closes_during = final["done"] - first["done"]
    return {"ok": True, "sizes_doubled": sizes, "target_closes_per_h": target_per_h,
            "achieved_closes_per_h": closes_during * 3600.0 / elapsed if elapsed else None,
            "closes_during_exports": closes_during, "writer_failed": final["failed"],
            "writer_failed_lines": open(os.path.join(sd, "writer.err")).read().count("FAILED"),
            "exports": len(results), "succeeded_within_5": sum(1 for r in results if r["ok"]),
            "elapsed_s": elapsed, "per_export": results}


STEPS = {"peak": s_peak, "capture": s_capture, "code": s_code, "replay": s_replay, "stress": s_stress}


# ── verdict ──────────────────────────────────────────────────────────────────────────────────────────────
def verdict(r: dict) -> List[str]:
    """Every required measurement present and within its threshold; returns the failed checks."""
    bad = []
    rp = r.get("replay", {})
    for x in ("1", "3"):
        off, on = rp.get("off_x" + x, {}), rp.get("on_x" + x, {})
        if "error" in off or "error" in on or not off.get("dispatch_ns") or not on.get("dispatch_ns"):
            bad.append("replay_x%s_missing" % x)
            continue
        if off.get("ticks") != on.get("ticks") or on.get("ticks") != on.get("expected_ticks"):
            bad.append("replay_x%s_inputs_differ" % x)
        if on["dispatch_ns"]["p99"] > off["dispatch_ns"]["p99"] + 5_000_000:
            bad.append("replay_x%s_p99_over_base_plus_5ms" % x)
        if not on.get("rate_ok") or not off.get("rate_ok"):
            bad.append("replay_x%s_rate_not_reached" % x)
        j = on.get("journal", {})
        if j.get("stopped_before_end") or j.get("drops"):
            bad.append("replay_x%s_journal_not_clean" % x)
        if not on.get("origin_ok"):
            bad.append("replay_x%s_dispatch_origin" % x)
    for mode in ("fault_worker_x3", "fault_writer_x3", "overload_x20"):
        res = rp.get(mode, {})
        if "error" in res or not res.get("protection_triggered") or not res.get("dispatch_bounded"):
            bad.append(mode + "_protection")
    cp = rp.get("checkpoint_x1", {})
    for name in ("batch_2MiB", "scattered_500"):
        if not cp.get(name, {}).get("ok"):
            bad.append("checkpoint_" + name)
    proj = rp.get("on_x1", {}).get("projection_60d_bytes")
    if proj is None or proj > 3 * GIB:
        bad.append("projection_over_3GiB_or_missing")
    st = r.get("export_stress", {})
    if not st.get("ok") or st.get("succeeded_within_5", 0) < 95 or st.get("exports") != 100:
        bad.append("exports_below_95_of_100")
    if st.get("writer_failed") or st.get("writer_failed_lines") or not st.get("closes_during_exports"):
        bad.append("writer_failed_or_idle")
    if st.get("achieved_closes_per_h") is None or st["achieved_closes_per_h"] < 0.9 * st.get("target_closes_per_h", 1):
        bad.append("writer_rate_below_3x_peak")
    return bad


def run(args) -> dict:
    report: dict = {"started_wall": time.time()}
    lock_fd = os.open(LOCK, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    import fcntl
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return {"verdict": "NOT_RUN", "reason": "another_e2_run_holds_the_lock"}
    work = tempfile.mkdtemp(prefix="pdj_e2_", dir="/tmp")
    os.chmod(work, 0o700)
    o = Orchestrator(args, work)
    try:
        if sha256(args.manifest) != args.manifest_sha256:
            raise NotRun("manifest_not_pinned")
        read_manifest(args.manifest)
        for f in ("pdj_e2.py", "pdj_e2_replay.py", "pdj_linux_copy.py", "pdj_export.py"):
            shutil.copyfile(os.path.join(HERE, f), os.path.join(work, f))
        shutil.copyfile(args.manifest, os.path.join(work, "MANIFEST.sha256"))
        if shutil.disk_usage("/tmp").free < 6 * GIB + 4 * GIB + 256 * 1024 ** 2:
            raise NotRun("free_space_below_reserve")
        report["cgroup"] = o.cg.setup()
        o.mem0 = o.cg.memory_events()
        o.watch = Watcher(args.unit)
        report["baseline"] = o.watch.baseline(args.baseline_timeout)
        o.load_deadline = time.monotonic() + LOAD_LIMIT_S
        report["peak"] = o.step("peak", [args.unit], 1800)
        if not report["peak"].get("ok") or not report["peak"].get("covers_30d") or not report["peak"]["peak_per_3600s"]:
            raise NotRun("peak_precondition:%s" % {k: report["peak"].get(k) for k in ("ok", "covers_30d", "peak_per_3600s")})
        report["capture"] = o.step("capture", [str(CAPTURE_S)], CAPTURE_S + 300)
        cap = report["capture"]
        if set(cap["per_symbol"]) != set(SYMBOLS) or cap["max_gap_s"] > 5 or cap["lines"] == 0:
            raise NotRun("capture_not_contiguous_or_incomplete")
        report["code"] = o.step("code", [args.root, args.artifact, os.path.join(work, "MANIFEST.sha256")], 1200)
        code = os.path.join(work, "code")
        capture = os.path.join(work, "capture.jsonl")
        report["replay"] = {}
        for mode, speed, seconds in (("off", 1, 600), ("on", 1, 600), ("off", 3, 600), ("on", 3, 600),
                                     ("fault_worker", 3, 120), ("fault_writer", 3, 120), ("overload", 20, 60),
                                     ("checkpoint", 1, 0)):
            report["replay"]["%s_x%d" % (mode, speed)] = o.step(
                "replay", [mode, str(speed), str(seconds), code, capture, os.path.join(work, "MANIFEST.sha256")],
                seconds + 1800)
        report["export_stress"] = o.step("stress", [args.unit, str(report["peak"]["peak_per_3600s"]), "100"], 3600)
        o.watch.check()
        failed = verdict(report)
        report["failed_checks"] = failed
        report["verdict"] = "E2_PASS" if not failed else "E2_FAIL"
    except NotRun as exc:
        report["verdict"], report["reason"] = "NOT_RUN", str(exc)
        o.cg.kill()
    except Fail as exc:
        report["verdict"], report["reason"] = "E2_FAIL", str(exc)
        o.cg.kill()
    except Exception as exc:                              # noqa: BLE001
        report["verdict"], report["reason"] = "E2_FAIL", "%s: %s" % (type(exc).__name__, exc)
        o.cg.kill()
    finally:
        report["cgroup_stats"] = o.cg.stats() if o.cg.owned else None
        report["teardown"] = o.cg.teardown()
        if o.watch is not None:
            report["errors_seen"] = o.watch.errors[:10]
            try:
                o.watch.proc.terminate()
            except OSError:
                pass
        shutil.rmtree(work, ignore_errors=True)
        report["work_removed"] = not os.path.exists(work)
        report["ended_wall"] = time.time()
        os.close(lock_fd)
    return report


def main(argv=None) -> int:
    import argparse
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "step":                    # a step process inside the test cgroup
        name, out, hb = argv[1], argv[2], argv[3]
        res = STEPS[name](out, hb, *argv[4:])
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, sort_keys=True, default=str)
        return 0
    ap = argparse.ArgumentParser(description="E2 load measurements (orchestrator)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--artifact", required=True)
    r.add_argument("--manifest", required=True)
    r.add_argument("--manifest-sha256", required=True)
    r.add_argument("--root", default="/opt/cryptomaster")
    r.add_argument("--unit", default="cryptomaster")
    r.add_argument("--baseline-timeout", type=float, default=4 * 3600)
    args = ap.parse_args(argv)
    report = run(args)
    print(json.dumps(report, sort_keys=True, default=str))
    return 0 if report.get("verdict") == "E2_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
