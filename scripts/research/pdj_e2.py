"""E2 load measurements on the production host (design rev. 16 §E2; Codex phase-3c protocol, inputs and E2
design decisions of 2026-12-07; the user approved a temporary cgroup `+io` on 2026-12-07). Linux, root.

The orchestrator (`run`) never does load work itself. Order:
  lock /tmp/pdj_e2.lock -> private work dir -> janitor (own session, inherits the lock fd, cleans up if the
  orchestrator dies before it says `done`) -> pinned manifest (private copy hashed, then read) -> intent record
  -> `+io` (only if absent) -> uniquely named test cgroup with verified limits -> watcher + baseline -> steps.
Every step is a separate process placed into the test cgroup by a shell wrapper before exec.

  preconditions (failure = NOT_RUN): free space, pinned manifest with the exact artifact file set, cgroup limits
    read back (cpu.max 50000/100000, memory.max 512 MiB, io.max 8:0 10 MiB/s r+w) and readable memory.events,
    >= 100 consecutive complete `tick complete` intervals under one active service identity, close-journal
    coverage of 30 days and a non-zero peak, a contiguous 2400 s capture of all 7 symbols (a capture outage
    without a stop rule is NOT_RUN too)
  load (failure = E2_FAIL): paired off/on replay x1/x3 of the same capture prefix, protection runs (worker
    stall, writer stall, synthetic overload), checkpoint growth, export stress at 3x the peak close rate
  stop rules (watcher every 0.5 s, and before/after every step): a gap > 2 x p99 (judged per mark and against
    the last mark), a new error line, a service identity/activity change, watcher loss, memory.events
    oom/oom_kill growth, memory.stat anon+kernel+shmem+file_dirty+file_writeback > 448 MiB, either file
    unreadable (`max` growth is only recorded: page-cache reclaim, run 4), 4 GiB work dir, 2 h load. A stop
    kills the cgroup at once.
  verdict after teardown: E2_PASS only when every measurement exists and meets its threshold AND the cgroup is
    gone, the root controllers equal the state before and the work dir is removed.

  python3 -I pdj_e2.py run --artifact <artifact>/src/services --manifest <MANIFEST.sha256> --manifest-sha256 <hex>
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)                              # works under python3 -I

import hashlib       # noqa: E402
import json          # noqa: E402
import math          # noqa: E402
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
LOAD_LIMIT_S = 2 * 3600                               # counted from replay entry (Codex time-budget decision)
FREE_RESERVE = 6 * GIB + 4 * GIB + 256 * 1024 ** 2    # checked before start and on every watcher tick
BASELINE_MIN = 100
CAPTURE_S = 2400
MAX_CAPTURE_GAP_S = 5.0
SYMBOLS = ("BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT")
ARTIFACT_FILES = ("market_stream.py", "p0_8_plus_live_pipeline.py", "paper_trade_executor.py",
                  "p0_8_plus_shadow_evaluator.py", "paper_source_learning.py", "paper_decision_journal_v1.py")
MEM_KEYS = ("max", "oom", "oom_kill")
# 2026-12-10 (Codex decision after run 4): `max` also grows when the kernel reclaims page cache at
# memory.max (a 0.5 GB capture file did that with oom 0). Only OOM counters stop; `max` is recorded.
# Pressure is judged by memory that cannot simply be dropped: S > 448 MiB stops the run.
MEM_STOP_KEYS = ("oom", "oom_kill")
MEM_STAT_KEYS = ("anon", "kernel", "shmem", "file_dirty", "file_writeback")
MEM_UNRECLAIMABLE_MAX = 448 * 1024 * 1024
DISPATCH_MARGIN_NS = 5_000_000
# (mode, speed, seconds of real time); x1 = first 600 s of the capture, x3 = first 1800 s in 600 s
REPLAY_RUNS = (("off", 1, 600), ("on", 1, 600), ("off", 3, 600), ("on", 3, 600),
               ("fault_worker", 3, 120), ("fault_writer", 3, 120), ("overload", 1, 60), ("checkpoint", 1, 0))
EXPECTED_STOP = {"fault_worker": ("worker_stale", "worker_lag"), "fault_writer": ("writer_stale",)}
# Codex decision 2026-12-08 (pre-existing bot errors): signatures without time, PID and symbol; the only
# rate-tolerated signature is the open failure with exactly OperationalError('interrupted'), and only when it
# occurred during the baseline; any other new/unrecognised signature (and every close error) stops at once.
SYM_RE = re.compile(r"\b(?:%s)\b" % "|".join(SYMBOLS))
LINE_RE = re.compile(r"^(?P<ts>[0-9]+(?:\.[0-9]+)?) \S+ [^\[\s]+\[(?P<pid>[0-9]+)\]: (?P<msg>.*)$")
TOLERATED_RE = re.compile(r"^\[P0_8_PLUS_LIVE\] open_paper_position failed for <SYM>/[A-Za-z0-9_]+: "
                          r"OperationalError\('interrupted'\)$")


def error_signature(msg: str) -> str:
    return SYM_RE.sub("<SYM>", msg.strip())


def tolerated_limit(rate_per_h: float, window_h: float) -> float:
    """Stop when N > 2 x r x t + 3 within the trailing window (t <= 1 h, from the baseline freeze)."""
    return 2.0 * rate_per_h * window_h + 3


LOCK = "/tmp"          # an existing, stable directory: flock on it creates nothing on the host
TICK_RE = re.compile(r"\[P0_8_PLUS_LIVE\] tick complete")
ERROR_RE = re.compile(r"\[P0_8_PLUS_LIVE\] (tick failed|evaluate_symbol failed|open_paper_position failed)|"
                      r"paper_state_save_failed|CloseDeliveryUncertain|Traceback")


class NotRun(Exception):
    pass


class Fail(Exception):
    pass


class StepFailed(Fail):
    pass


def nearest_rank(vals: List[float], q: float):
    s = sorted(vals)
    return s[max(1, math.ceil(q * len(s))) - 1] if s else None


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def tail(path: str, n: int = 600) -> str:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - n))
            return fh.read(n).decode("utf-8", "replace")
    except OSError:
        return ""


def gone(path: str) -> bool:
    """Absence confirmed only by FileNotFoundError; any other lstat error = not confirmed."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def root_controllers() -> List[str]:
    with open(CG_ROOT + "/cgroup.subtree_control", encoding="ascii") as fh:
        return fh.read().split()


# ── janitor: started before the first mutation; holds the run lock until cleanup is confirmed ───────────
JANITOR = r"""
import json, os, shutil, sys, tempfile, time


def gone(p):
    # absence confirmed only by FileNotFoundError; any other error = not confirmed
    try:
        os.lstat(p)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


# The janitor creates the private control dir itself, so no orchestrator death can leave it behind unowned.
priv = tempfile.mkdtemp(prefix="pdj_e2_", dir="/tmp")
try:
    os.chmod(priv, 0o700)
    work = os.path.join(priv, "work")
    os.mkdir(work, 0o700)
    intent_path = os.path.join(priv, "intent.json")
    expected_cg = "/sys/fs/cgroup/pdj_e2_" + os.urandom(6).hex()
    sys.stdout.write(json.dumps({"priv": priv, "work": work, "intent": intent_path, "cgroup": expected_cg}) + "\n")
    sys.stdout.flush()
except BaseException:                      # nothing else exists yet: remove the control dir and stop
    shutil.rmtree(priv, ignore_errors=True)
    os._exit(3 if gone(priv) else 7)       # os._exit: no second flush of a broken stdout
data = sys.stdin.buffer.read()             # EOF without b"done" = the orchestrator died or asked for cleanup
if data.strip() == b"done":
    os._exit(0)
ROOT = "/sys/fs/cgroup/cgroup.subtree_control"
try:
    with open(intent_path, encoding="utf-8") as fh:
        intent = json.load(fh)
except FileNotFoundError:
    intent = None                          # only a missing record means nothing was changed on the host
except Exception:
    os._exit(4)                            # unreadable record: keep everything for a manual check
else:                                      # whatever was read (null included) must be a complete record
    if (not isinstance(intent, dict) or not isinstance(intent.get("cgroup"), str)
            or not isinstance(intent.get("io_before"), bool)):
        os._exit(4)                        # invalid record: keep it, touch nothing
ok = True
if intent is not None:
    if intent["cgroup"] != expected_cg:
        os._exit(5)                        # mismatch: touch nothing, keep the record
    cg = expected_cg
    if os.path.isdir(cg):
        try:
            open(os.path.join(cg, "cgroup.kill"), "w").write("1")
        except OSError:
            pass
        for _ in range(200):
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
    ok = ok and gone(cg)
    if intent["io_before"] is False:
        try:
            open(ROOT, "w").write("-io")
        except OSError:
            pass
        try:
            ok = ok and "io" not in open(ROOT).read().split()
        except OSError:
            os._exit(6)
shutil.rmtree(work, ignore_errors=True)
ok = ok and gone(work)
if not ok:
    os._exit(6)                            # cleanup not verified: the intent record stays
for p in (intent_path + ".tmp", intent_path):
    try:
        os.remove(p)
    except FileNotFoundError:
        pass
try:
    os.rmdir(priv)
except OSError:
    pass
os._exit(0 if gone(priv) else 7)
"""


class TestCgroup:
    def __init__(self, intent_path: str, path: str):
        if not re.fullmatch(r"/sys/fs/cgroup/pdj_e2_[0-9a-f]{12}", path):
            raise ValueError("bad cgroup path")
        self.path = path
        self.intent_path = intent_path
        self.owned = False
        self.enabled_io = False
        self.before: Optional[List[str]] = None

    def _intent(self) -> None:
        tmp = self.intent_path + ".tmp"              # inside the private 0700 control dir
        if os.path.lexists(tmp):
            os.remove(tmp)
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"cgroup": self.path, "io_before": "io" in (self.before or [])}, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.intent_path)

    def setup(self) -> dict:
        self.before = root_controllers()
        self._intent()                                 # the janitor knows what to undo before anything changes
        if "io" not in self.before:
            with open(CG_ROOT + "/cgroup.subtree_control", "w", encoding="ascii") as fh:
                fh.write("+io")
            self.enabled_io = True
        os.mkdir(self.path)                            # unique name: never someone else's group
        self.owned = True
        for name, value in (("cpu.max", CPU_MAX), ("memory.max", str(MEM_MAX)),
                            ("io.max", "%s rbps=%d wbps=%d" % (IO_DEV, IO_BPS, IO_BPS))):
            with open(os.path.join(self.path, name), "w", encoding="ascii") as fh:
                fh.write(value)
        got = {}
        for n in ("cpu.max", "memory.max", "io.max"):
            with open(os.path.join(self.path, n), encoding="ascii") as fh:
                got[n] = fh.read().strip()
        ok = (got["cpu.max"] == CPU_MAX and got["memory.max"] == str(MEM_MAX) and got["io.max"].startswith(IO_DEV)
              and "rbps=%d" % IO_BPS in got["io.max"] and "wbps=%d" % IO_BPS in got["io.max"])
        if not ok:
            raise NotRun("cgroup_limits_not_verified:%s" % got)
        return {"cgroup": self.path, "root_subtree_before": self.before, "enabled_io": self.enabled_io, "limits": got}

    def memory_events(self) -> dict:
        """All three counters or an exception: an unreadable file is never read as zero."""
        with open(os.path.join(self.path, "memory.events"), encoding="ascii") as fh:
            ev = {k: int(v) for k, v in (line.split() for line in fh if line.strip())}
        missing = [k for k in MEM_KEYS if k not in ev]
        if missing:
            raise OSError("memory.events missing %s" % missing)
        bad = [k for k in MEM_KEYS if ev[k] < 0]
        if bad:
            raise ValueError("memory.events negative %s" % bad)
        return ev

    def memory_stat(self) -> dict:
        """The five pressure parts in bytes or an exception: missing, negative or non-integer is never zero."""
        with open(os.path.join(self.path, "memory.stat"), encoding="ascii") as fh:
            st = dict(line.split(None, 1) for line in fh if line.strip())
        out = {}
        for k in MEM_STAT_KEYS:
            if k not in st:
                raise OSError("memory.stat missing %s" % k)
            v = st[k].strip()
            if not v.isdigit():                        # rejects '-1', '1.5', '' (isdigit: ASCII digits only here)
                raise ValueError("memory.stat bad %s=%r" % (k, v))
            out[k] = int(v)
        return out

    def stats(self) -> dict:
        out = {}
        for name in ("memory.events", "cpu.stat", "io.stat", "memory.peak"):
            try:
                with open(os.path.join(self.path, name), encoding="ascii") as fh:
                    out[name] = fh.read(2000).strip()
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
        out = {"cgroup_removed": True, "controllers_restored": True}
        if self.owned:
            self.kill()
            for _ in range(200):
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
            out["cgroup_removed"] = gone(self.path)
        if self.enabled_io:
            try:
                with open(CG_ROOT + "/cgroup.subtree_control", "w", encoding="ascii") as fh:
                    fh.write("-io")
            except OSError:
                pass
        if self.before is not None:
            out["controllers_after"] = root_controllers()
            out["controllers_restored"] = sorted(out["controllers_after"]) == sorted(self.before)
        return out

    def spawn(self, cmd: List[str], cwd: str, stdout_path: str) -> subprocess.Popen:
        """The shell writes its own PID into the group, then execs: no Python code runs between fork and exec."""
        wrapper = 'echo $$ > "%s/cgroup.procs" && exec nice -n 19 ionice -c3 "$@"' % self.path
        with open(stdout_path, "w") as out:
            return subprocess.Popen(["sh", "-c", wrapper, "sh"] + cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT)


# ── watcher ──────────────────────────────────────────────────────────────────────────────────────────────
class Watcher:
    """Journal reader thread + checks (Codex decisions 2026-12-07/08).

    Every journal line gets a read-order number. Marks count only when the line parses and comes from the
    current service MainPID. Marks, errors, gap checks and the freeze all run under one lock, so no mark or error
    can fall between the baseline and the watch. Errors are recorded from the start; at the freeze the baseline
    counts cover errors between the first and the last baseline mark in read order, every later error is judged
    at once (same timestamp included)."""

    def __init__(self, unit: str):
        self.unit = unit
        self.lock = threading.Lock()
        self.seq = 0
        self.marks: List[float] = []
        self.mark_seq: List[int] = []
        self.errors: List[str] = []
        self.err_log: List[tuple] = []                # (seq, ts, pid, signature) of every error line
        self.p99: Optional[float] = None
        self.freeze_ts: Optional[float] = None
        self.last_err_ts = float("-inf")
        self.base_counts: dict = {}
        self.base_hours = 0.0
        self.tolerated_ts: dict = {}                  # signature -> occurrence times after the freeze
        self.identity = self.service()
        self.stop: Optional[str] = None
        self.alive = True
        self.proc = subprocess.Popen(["journalctl", "-u", unit, "-f", "-n", "0", "-o", "short-unix", "--no-pager"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()

    def _judge_error(self, ts: float, pid: Optional[str], sig: str) -> None:
        """After the freeze (lock held): stop unless the tolerated signature, seen in the baseline, under its limit."""
        if pid is None or pid != self.identity[1]:
            self.stop = self.stop or "error_line_unrecognised"
            return
        if not TOLERATED_RE.match(sig) or self.base_counts.get(sig, 0) == 0:
            self.stop = self.stop or "new_error_line"
            return
        if ts < self.last_err_ts:                     # shared over signatures, starts at the freeze time
            self.stop = self.stop or "error_time_went_back"   # the rate measurement is no longer valid
            return
        self.last_err_ts = ts
        times = self.tolerated_ts.setdefault(sig, [])
        times.append(ts)
        lo = max(self.freeze_ts, ts - 3600.0)
        n = sum(1 for t in times if lo <= t <= ts)
        window_h = (ts - lo) / 3600.0
        rate = self.base_counts[sig] / self.base_hours if self.base_hours > 0 else float("inf")
        if n > tolerated_limit(rate, window_h):
            self.stop = self.stop or "tolerated_error_rate_exceeded"

    def _read(self) -> None:
        try:
            for line in self.proc.stdout:
                m = LINE_RE.match(line.rstrip("\n"))
                is_err = bool(ERROR_RE.search(line))
                is_mark = bool(TICK_RE.search(line)) and not is_err   # a line matching both is an error
                if not (is_mark or is_err):
                    continue
                with self.lock:
                    self.seq += 1
                    if is_mark:
                        if m is None or m.group("pid") != self.identity[1]:
                            continue                  # not a mark of the current bot process
                        ts = float(m.group("ts"))
                        if self.p99 is not None:
                            if ts < self.marks[-1]:
                                self.stop = self.stop or "mark_time_went_back"
                            elif ts - self.marks[-1] > 2 * self.p99:
                                self.stop = self.stop or "pipeline_gap_over_2x_p99"
                        self.marks.append(ts)
                        self.mark_seq.append(self.seq)
                    else:
                        ts = float(m.group("ts")) if m else time.time()
                        pid = m.group("pid") if m else None
                        sig = error_signature(m.group("msg")) if m else "<unparsed>"
                        self.err_log.append((self.seq, ts, pid, sig))
                        if self.p99 is not None:
                            self.errors.append(line.strip()[:300])
                            self._judge_error(ts, pid, sig)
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
        while time.monotonic() < deadline:
            if not self.alive:
                raise NotRun("watcher_lost_before_baseline")
            ident = self.service()
            with self.lock:
                if ident != self.identity or ident[0] != "active":
                    self.identity, start = ident, len(self.marks)    # a new series under the new identity
                marks, seqs = self.marks[start:], self.mark_seq[start:]
                if len(marks) - 1 >= BASELINE_MIN and self.identity[0] == "active":
                    gaps = [b - a for a, b in zip(marks, marks[1:])]
                    if min(gaps) < 0:
                        raise NotRun("baseline_mark_time_went_back")
                    s_lo, s_hi = seqs[0], seqs[-1]
                    counts: dict = {}
                    for seq, ts, pid, sig in self.err_log:
                        if s_lo <= seq <= s_hi and pid == self.identity[1]:
                            counts[sig] = counts.get(sig, 0) + 1
                    self.base_counts, self.base_hours = counts, (marks[-1] - marks[0]) / 3600.0
                    self.freeze_ts = marks[-1]
                    self.last_err_ts = marks[-1]
                    self.p99 = nearest_rank(gaps, 0.99)
                    for seq, ts, pid, sig in self.err_log:       # read after the last baseline mark: judged now
                        if seq > s_hi:
                            self._judge_error(ts, pid, sig)
                    return {"intervals": len(gaps), "p99_s": self.p99, "max_s": max(gaps),
                            "identity": self.identity, "gaps": gaps,
                            "error_baseline": {"hours": self.base_hours, "counts": counts}}
            time.sleep(5)
        raise NotRun("baseline_not_reached")

    def check(self) -> None:
        with self.lock:                               # last mark, gap decision and stop reason in one step
            if not self.alive:
                self.stop = self.stop or "watcher_lost"
            elif self.marks and time.time() - self.marks[-1] > 2 * self.p99:
                self.stop = self.stop or "pipeline_gap_over_2x_p99"
        if not self.stop and self.service() != self.identity:
            self.stop = self.stop or "service_identity_or_activity_changed"
        if self.stop:
            raise Fail(self.stop)


class Orchestrator:
    def __init__(self, work: str, intent_path: str, cg_path: str):
        self.work = work
        self.hb = os.path.join(work, "heartbeat")
        open(self.hb, "w").close()
        self.cg = TestCgroup(intent_path, cg_path)
        self.watch: Optional[Watcher] = None
        self.load_deadline: Optional[float] = None
        self.mem0: dict = {}
        self.mem_last: dict = {}
        self.mem_max_s: Optional[dict] = None          # {"S", "parts", "step"} of the highest S seen
        self.current_step = "pre"
        self.last_size_check = 0.0

    def memory_report(self) -> dict:
        last = self.mem_last or self.mem0
        return {"memory_max": MEM_MAX, "unreclaimable_max": MEM_UNRECLAIMABLE_MAX, "events_start": self.mem0,
                "events_last": last, "events_delta": {k: last.get(k, 0) - self.mem0.get(k, 0) for k in MEM_KEYS},
                "highest_unreclaimable": self.mem_max_s}

    def check_memory(self, unreadable=None) -> None:
        """oom/oom_kill growth or S > 448 MiB always stops with Fail; `max` growth is only recorded.
        `unreadable` = exception type for missing/invalid data (NotRun in the pre-load check, Fail later)."""
        unreadable = unreadable or Fail
        try:
            ev = self.cg.memory_events()
        except (OSError, ValueError) as exc:
            raise unreadable("memory_events_unreadable:%s" % exc)
        self.mem_last = {k: ev[k] for k in MEM_KEYS}  # stored at once: a later memory.stat error keeps it
        grown = [k for k in MEM_STOP_KEYS if ev[k] > self.mem0[k]]
        try:
            parts = self.cg.memory_stat()
        except (OSError, ValueError) as exc:
            if grown:                                  # the OOM stop wins; the stat error is kept in the reason
                raise Fail("memory_limit_event:%s;memory_stat_unreadable:%s" % (grown[0], exc))
            raise unreadable("memory_stat_unreadable:%s" % exc)
        s = sum(parts.values())
        if self.mem_max_s is None or s > self.mem_max_s["S"]:
            self.mem_max_s = {"S": s, "parts": parts, "step": self.current_step}
        if grown:
            raise Fail("memory_limit_event:%s" % grown[0])
        if s > MEM_UNRECLAIMABLE_MAX:
            raise Fail("memory_unreclaimable_over_448MiB:%d" % s)

    def tick(self, full: bool = False) -> None:
        os.utime(self.hb, None)
        self.watch.check()
        self.check_memory()
        if self.load_deadline is not None and time.monotonic() > self.load_deadline:
            raise Fail("load_over_2h")
        if shutil.disk_usage("/tmp").free < FREE_RESERVE:
            raise Fail("free_space_below_reserve")
        if full or time.monotonic() - self.last_size_check > 5:
            self.last_size_check = time.monotonic()
            used = 0
            for dp, _d, fs in os.walk(self.work):
                for f in fs:
                    try:
                        used += os.lstat(os.path.join(dp, f)).st_size
                    except FileNotFoundError:     # renamed/removed by a step between listing and lstat
                        pass
            if used > WORK_CAP:
                raise Fail("work_dir_over_4GiB")

    def step(self, name: str, argv: List[str], limit_s: float) -> dict:
        """Run one step process in the cgroup; full checks before and after, the watcher every 0.5 s."""
        out = os.path.join(self.work, "step_%s.json" % name)
        log = os.path.join(self.work, "step_%s.log" % name)
        for p in (out, log):
            if os.path.lexists(p):
                os.remove(p)
        self.current_step = name
        self.tick(full=True)
        proc = self.cg.spawn([sys.executable, "-I", os.path.join(self.work, "pdj_e2.py"), "step", name, out, self.hb]
                             + argv, cwd=self.work, stdout_path=log)
        deadline = time.monotonic() + limit_s
        try:
            while proc.poll() is None:
                self.tick()
                if time.monotonic() > deadline:
                    raise Fail("%s_over_time_limit" % name)
                time.sleep(0.5)
            self.tick(full=True)
        except BaseException:
            self.cg.kill()
            raise
        if proc.returncode != 0 or not os.path.exists(out):
            raise StepFailed("%s_failed_rc_%s:%s" % (name, proc.returncode, tail(log)))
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


def valid_quote(d: dict) -> bool:
    try:
        b, a, bq, aq = float(d["b"]), float(d["a"]), float(d["B"]), float(d["A"])
    except (KeyError, TypeError, ValueError):
        return False
    return d.get("s") in SYMBOLS and all(math.isfinite(x) for x in (b, a, bq, aq)) and 0 < b <= a and bq >= 0 <= aq


def s_capture(out: str, hb: str, seconds: str) -> dict:
    """Contiguous capture: any invalid message, reconnect need or gap > 5 s ends the step with rc != 0."""
    import websocket
    path = os.path.join(os.path.dirname(out), "capture.jsonl")
    url = "wss://stream.binance.com:9443/stream?streams=" + "/".join(s.lower() + "@bookTicker" for s in SYMBOLS)
    ws = websocket.create_connection(url, timeout=MAX_CAPTURE_GAP_S)
    seq, per, first, last, max_gap = 0, {}, None, None, 0
    marks = {60: None, 360: None, 600: None, 1800: None}   # overload seed, x3 faults, x1, x3
    end = time.monotonic() + float(seconds)
    with open(path, "w", encoding="utf-8") as fh:
        while time.monotonic() < end:
            hb_ok(hb)
            d = json.loads(ws.recv()).get("data") or {}  # a timeout (gap > 5 s) raises: rc != 0
            now = time.monotonic_ns()
            if not valid_quote(d):
                raise SystemExit("capture_invalid_message")
            first = now if first is None else first
            if last is not None:
                max_gap = max(max_gap, now - last)
            last = now
            seq += 1
            per[d["s"]] = per.get(d["s"], 0) + 1
            for span in marks:                        # count of lines within each replay prefix
                if now - first <= span * 1_000_000_000:
                    marks[span] = seq
            fh.write(json.dumps({"seq": seq, "mono_ns": now, "sym": d["s"], "b": d["b"], "a": d["a"],
                                 "B": d["B"], "A": d["A"]}) + "\n")
    ws.close()
    return {"lines": seq, "per_symbol": per, "max_gap_s": max_gap / 1e9, "span_s": (last - first) / 1e9,
            "prefix_lines": {str(k): v for k, v in marks.items()}, "bytes": os.path.getsize(path),
            "sha256": sha256(path)}


def read_manifest(manifest: str) -> dict:
    posts = {}
    with open(manifest, encoding="utf-8") as fh:
        for line in fh:
            parts = line.split()
            if not parts:
                continue
            name = parts[0]
            if name != os.path.basename(name) or name in (".", "..") or name in posts:
                raise SystemExit("manifest_bad_name:" + name)
            if not parts[-1].startswith("post="):
                raise SystemExit("manifest_no_post:" + name)
            posts[name] = parts[-1].split("=", 1)[1]
    if tuple(sorted(posts)) != tuple(sorted(ARTIFACT_FILES)):
        raise SystemExit("manifest_file_set:%s" % sorted(posts))
    return posts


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
        if sha256(target) != digest:
            raise SystemExit("artifact_copy_mismatch:" + name)
    return {"code_files": n, "artifact": posts}


ISOLATE = r"""
set -e
D="$1"; shift
# 2026-12-09 (run 3): --mount-proc stacked a new /proc over the host one, leaving the hidden host /proc and
# binfmt_misc rw in mountinfo (isolation_rw_mounts). Detach the host /proc subtree, mount a read-only one.
umount -l /proc
mount -t proc -o ro,nosuid,nodev,noexec proc /proc
# 2026-12-10 (run 5): bot modules create /opt/cryptomaster/... at import (learning_storage_local mkdir ->
# EROFS on the old hidden tmpfs). /opt is now this run's own fresh, empty $D/opt_sandbox (never the host
# /opt); the driver checks device, root and emptiness before importing and lists what was written there.
mkdir "$D/opt_sandbox"
mount -t tmpfs -o size=1m,mode=000 tmpfs /run/systemd
mount --bind "$D" "$D"
mount --bind "$D/opt_sandbox" /opt
for m in $(awk '{print $5}' /proc/self/mountinfo | sort -r -u); do
  [ "$m" = "$D" ] || [ "$m" = "/opt" ] || mount -o remount,bind,ro "$m" 2>/dev/null || true
done
cd "$D"
export TMPDIR="$D" SQLITE_TMPDIR="$D"   # /tmp is read-only inside; temp files only in the run dir
exec "$@"
"""


def s_replay(out: str, hb: str, mode: str, speed: str, seconds: str, code: str, capture: str, manifest: str,
             prefix_lines: str) -> dict:
    """One replay run in the 3b isolation + --net. Every mount is remounted read-only except the run's own
    directory; the driver verifies that from mountinfo before importing any bot code."""
    run_dir = os.path.join(os.path.dirname(out), "run_%s_x%s" % (mode, speed))
    shutil.copytree(code, run_dir)
    inner_out = os.path.join(run_dir, "result.json")
    drv = os.path.join(os.path.dirname(out), "pdj_e2_replay.py")
    cmd = ["unshare", "--pid", "--fork", "--mount", "--net", "--propagation", "private", "--",
           "sh", "-c", ISOLATE, "sh", run_dir,
           "timeout", "-s", "KILL", str(int(seconds) + 900),
           "python3", "-I", drv, mode, speed, seconds, capture, inner_out, hb, manifest, prefix_lines]
    rc = subprocess.run(cmd).returncode
    if rc != 0 or not os.path.exists(inner_out):
        raise SystemExit("replay_%s_x%s_rc_%s_result_%s" % (mode, speed, rc, os.path.exists(inner_out)))
    with open(inner_out, encoding="utf-8") as fh:
        res = json.load(fh)
    shutil.rmtree(run_dir, ignore_errors=True)
    return res


WRITER = r"""
import json, os, signal, sqlite3, sys, time
closes, cache, js, hb, interval, status = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), sys.argv[6]
state = {"done": 0, "failed": 0, "times": [], "stop": False}
orig = open(js, "rb").read()
signal.signal(signal.SIGTERM, lambda *a: state.update(stop=True))
def publish(final=False):
    tmp = status + ".tmp"
    with open(tmp, "w") as fh:
        json.dump({"done": state["done"], "failed": state["failed"], "times": state["times"], "final": final}, fh)
    os.replace(tmp, status)
start, i = time.monotonic(), 0
while not state["stop"]:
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
        with open(tmp, "wb") as fh:                # the original bytes: same structure, size and formatting
            fh.write(orig)
        os.replace(tmp, js)
        state["done"] += 1
        state["times"].append(time.monotonic())
        publish()
    except Exception as exc:
        state["failed"] += 1
        sys.stderr.write("FAILED %r\n" % exc)
        publish()
    nxt = start + i * interval                 # absolute schedule: no drift
    while time.monotonic() < nxt and not state["stop"]:
        time.sleep(0.1)
publish(final=True)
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
            raise SystemExit("stress_copy_failed:" + key)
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
    err_path = os.path.join(sd, "writer.err")
    with open(err_path, "w") as err:
        writer = subprocess.Popen([sys.executable, "-I", script, f["closes"], f["cache"], f["json"], hb,
                                   str(interval), status], stderr=err)
    t_wait = time.monotonic() + 60

    def wstat():
        with open(status, encoding="utf-8") as fh:
            return json.load(fh)
    while True:                                       # readiness: the first confirmed close, no failure
        hb_ok(hb)
        if os.path.exists(status):
            st0 = wstat()
            if st0["failed"]:
                writer.kill()
                raise SystemExit("writer_failed_before_exports")
            if st0["done"] >= 1:
                break
        if writer.poll() is not None or time.monotonic() > t_wait:
            writer.kill()
            raise SystemExit("writer_not_ready")
        time.sleep(0.2)
    results = []
    t0 = time.monotonic()
    for n in range(int(exports)):
        hb_ok(hb)
        if writer.poll() is not None:
            raise SystemExit("writer_died_during_exports_at_%d" % n)
        rec, ok = [], False
        for _attempt in range(5):                      # five attempts for the whole export, JSON included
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
    t1 = time.monotonic()
    writer.send_signal(signal.SIGTERM)
    try:
        rc = writer.wait(timeout=60)
    except subprocess.TimeoutExpired:
        writer.kill()
        rc = "timeout"
    final = wstat()
    in_window = [t for t in final["times"] if t0 <= t <= t1]
    window = t1 - t0
    required = max(1, int(window // interval) - 1)
    with open(err_path, encoding="utf-8", errors="replace") as fh:
        failed_lines = fh.read().count("FAILED")
    return {"sizes_doubled": sizes, "target_closes_per_h": target_per_h, "interval_s": interval,
            "window_s": window, "closes_in_window": len(in_window), "closes_required": required,
            "writer_rc": rc, "writer_final": final["final"], "writer_failed": final["failed"],
            "writer_failed_lines": failed_lines, "exports": len(results),
            "succeeded_within_5": sum(1 for r in results if r["ok"]), "per_export": results}


STEPS = {"peak": s_peak, "capture": s_capture, "code": s_code, "replay": s_replay, "stress": s_stress}


# ── verdict ──────────────────────────────────────────────────────────────────────────────────────────────
def verdict(r: dict) -> List[str]:
    """Every required measurement present and within its threshold; returns the failed checks."""
    bad = []
    rp = r.get("replay", {})
    prefix = r.get("capture", {}).get("prefix_lines", {})
    for x, span in (("1", "600"), ("3", "1800")):
        off, on = rp.get("off_x" + x, {}), rp.get("on_x" + x, {})
        if not off.get("dispatch_ns") or not on.get("dispatch_ns"):
            bad.append("replay_x%s_missing" % x)
            continue
        if not (off.get("ticks") == on.get("ticks") == prefix.get(span)) or not off.get("input_ok") \
                or not on.get("input_ok"):
            bad.append("replay_x%s_input_not_the_capture_prefix" % x)
        if on["dispatch_ns"]["p99"] > off["dispatch_ns"]["p99"] + DISPATCH_MARGIN_NS:
            bad.append("replay_x%s_p99_over_base_plus_5ms" % x)
        if not on.get("rate_ok") or not off.get("rate_ok"):
            bad.append("replay_x%s_rate" % x)
        j = on.get("journal", {})
        if j.get("stopped_reason") or j.get("drops") or j.get("faults"):
            bad.append("replay_x%s_journal_not_clean" % x)
        if not on.get("origin_ok") or not off.get("origin_ok"):
            bad.append("replay_x%s_dispatch_origin" % x)
    base3 = (rp.get("off_x3", {}).get("dispatch_ns") or {}).get("p99")
    for key, mode in (("fault_worker_x3", "fault_worker"), ("fault_writer_x3", "fault_writer"),
                      ("overload_x1", "overload")):
        res = rp.get(key, {})
        j = res.get("journal", {})
        if mode in EXPECTED_STOP:
            reacted = j.get("stopped_reason") in EXPECTED_STOP[mode]
        else:
            reacted = (bool(j.get("drops")) and j.get("stopped_reason") in (None, "worker_lag")
                       and j.get("faults") == 0)
        if not reacted:
            bad.append(mode + "_expected_reaction_missing")
        p99 = (res.get("dispatch_ns") or {}).get("p99")
        if base3 is None or p99 is None or p99 > base3 + DISPATCH_MARGIN_NS:
            bad.append(mode + "_dispatch_not_bounded")
        if not res.get("origin_ok"):
            bad.append(mode + "_dispatch_origin")
        if not res.get("input_ok") or not res.get("rate_ok"):
            bad.append(mode + "_input_or_rate")
    cp = rp.get("checkpoint_x1", {})
    for name in ("batch_2MiB", "scattered_500"):
        if not cp.get(name, {}).get("ok"):
            bad.append("checkpoint_" + name)
    on1 = rp.get("on_x1", {})
    if not on1.get("paths_complete_ok"):
        bad.append("projection_paths_not_complete")
    proj = on1.get("projection_60d_bytes")
    if proj is None or proj > 3 * GIB:
        bad.append("projection_over_3GiB_or_missing")
    st = r.get("export_stress", {})
    if st.get("exports") != 100 or st.get("succeeded_within_5", 0) < 95:
        bad.append("exports_below_95_of_100")
    if st.get("writer_failed") != 0 or st.get("writer_failed_lines") != 0 or st.get("writer_rc") != 0 \
            or not st.get("writer_final"):
        bad.append("writer_failed_or_unclean_end")
    if st.get("closes_in_window", 0) < st.get("closes_required", 1):
        bad.append("writer_rate_below_3x_peak")
    return bad


def run(args) -> dict:
    import fcntl
    report: dict = {"started_wall": time.time()}
    try:
        lock_fd = os.open(LOCK, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        return {"verdict": "NOT_RUN", "reason": "lock_unavailable:%s" % exc}
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(lock_fd)
        return {"verdict": "NOT_RUN", "reason": "another_e2_run_holds_the_lock"}
    janitor, ctl = None, {}
    try:                                               # nothing on the host is changed before the janitor runs
        janitor = subprocess.Popen([sys.executable, "-I", "-c", JANITOR], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, pass_fds=(lock_fd,), start_new_session=True,
                                   stderr=subprocess.DEVNULL)
        ctl = json.loads(janitor.stdout.readline().decode() or "null")
        priv, work, intent = ctl["priv"], ctl["work"], ctl["intent"]
        o = Orchestrator(work, intent, ctl["cgroup"])
    except Exception as exc:                           # noqa: BLE001
        rc = None
        if janitor is not None:
            try:                                       # EOF: the janitor removes the control dir it made
                janitor.stdin.close()
            except OSError:
                pass
            try:
                rc = janitor.wait(timeout=300)
            except subprocess.TimeoutExpired:
                rc = "still_running_pid_%d" % janitor.pid
        os.close(lock_fd)
        priv = ctl.get("priv") if isinstance(ctl, dict) else None
        return {"verdict": "NOT_RUN", "reason": "init_failed:%s: %s" % (type(exc).__name__, exc), "janitor_rc": rc,
                "control_dir": priv, "control_dir_removed": None if priv is None else gone(priv)}
    try:
        man = os.path.join(work, "MANIFEST.sha256")
        shutil.copyfile(args.manifest, man)            # the private copy is what gets hashed and read
        if sha256(man) != args.manifest_sha256:
            raise NotRun("manifest_not_pinned")
        try:
            read_manifest(man)
        except SystemExit as exc:
            raise NotRun(str(exc))
        for f in ("pdj_e2.py", "pdj_e2_replay.py", "pdj_linux_copy.py", "pdj_export.py"):
            shutil.copyfile(os.path.join(HERE, f), os.path.join(work, f))
        if shutil.disk_usage("/tmp").free < FREE_RESERVE:
            raise NotRun("free_space_below_reserve")
        report["cgroup"] = o.cg.setup()
        try:
            o.mem0 = {k: v for k, v in o.cg.memory_events().items() if k in MEM_KEYS}
        except (OSError, ValueError) as exc:
            raise NotRun("memory_events_unreadable:%s" % exc)
        o.check_memory(NotRun)                        # bad data = NOT_RUN; a valid sample over a stop rule = E2_FAIL
        o.watch = Watcher(args.unit)
        report["baseline"] = o.watch.baseline(args.baseline_timeout)
        report["peak"] = o.step("peak", [args.unit], 1800)
        pk = report["peak"]
        if not pk.get("ok") or not pk.get("covers_30d") or not pk.get("peak_per_3600s"):
            raise NotRun("peak_precondition:%s" % {k: pk.get(k) for k in ("ok", "covers_30d", "peak_per_3600s")})
        try:
            report["capture"] = o.step("capture", [str(CAPTURE_S)], CAPTURE_S + 300)
        except StepFailed as exc:
            raise NotRun("capture_outage:%s" % exc)
        cap = report["capture"]
        if (set(cap["per_symbol"]) != set(SYMBOLS) or cap["max_gap_s"] > MAX_CAPTURE_GAP_S
                or cap["span_s"] < CAPTURE_S - 2 * MAX_CAPTURE_GAP_S
                or not all(cap["prefix_lines"].get(k) for k in ("60", "360", "600", "1800"))):
            raise NotRun("capture_not_contiguous_or_incomplete")
        report["code"] = o.step("code", [args.root, args.artifact, man], 1200)
        code = os.path.join(work, "code")
        capture = os.path.join(work, "capture.jsonl")
        prefix = json.dumps(cap["prefix_lines"])
        report["replay"] = {}
        o.load_deadline = time.monotonic() + LOAD_LIMIT_S  # Codex time-budget decision: 2 h from replay entry
        for mode, speed, seconds in REPLAY_RUNS:
            report["replay"]["%s_x%d" % (mode, speed)] = o.step(
                "replay", [mode, str(speed), str(seconds), code, capture, man, prefix], seconds + 1800)
        report["export_stress"] = o.step("stress", [args.unit, str(pk["peak_per_3600s"]), "100"], 3600)
        o.watch.check()
        report["failed_checks"] = verdict(report)
        report["verdict"] = "E2_PASS" if not report["failed_checks"] else "E2_FAIL"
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
        if o.mem0:
            report["memory"] = o.memory_report()      # last valid values, taken before teardown
        report["cgroup_stats"] = o.cg.stats() if o.cg.owned else None
        report["teardown"] = td = o.cg.teardown()
        if o.watch is not None:
            report["errors_seen"] = o.watch.errors[:10]
            try:
                o.watch.proc.terminate()
            except OSError:
                pass
        shutil.rmtree(work, ignore_errors=True)

        def host_clean() -> dict:
            st = {"cgroup_removed": gone(o.cg.path), "work_removed": gone(work)}
            if o.cg.before is not None:
                try:
                    st["controllers_restored"] = sorted(root_controllers()) == sorted(o.cg.before)
                except OSError:                            # unreadable = not confirmed
                    st["controllers_restored"] = False
            else:
                st["controllers_restored"] = True
            return st
        first = host_clean()
        td["own_cleanup"] = first
        released = False
        if all(first.values()):                            # confirmed: drop the intent and the control dir
            for pth in (intent + ".tmp", intent):
                try:
                    os.remove(pth)
                except OSError:
                    pass
            try:
                os.rmdir(priv)
            except OSError:
                pass
            if gone(priv):                                 # only then the janitor has nothing left to do
                try:
                    janitor.communicate(b"done", timeout=30)
                except Exception:                          # noqa: BLE001
                    janitor.kill()
                    janitor.wait()
                released = True
        if not released:                                   # not confirmed: the janitor cleans up (intent or not)
            try:
                janitor.stdin.close()
            except OSError:
                pass
            try:
                janitor.wait(timeout=300)
            except subprocess.TimeoutExpired:
                td["janitor_still_running_pid"] = janitor.pid
            td["janitor_rc"] = janitor.returncode
        final = host_clean()
        final["intent_removed"] = gone(intent)
        final["control_dir_removed"] = gone(priv)
        td["control_dir"] = priv
        td["final"] = final
        if not all(final.values()):
            if report.get("verdict") == "E2_PASS":
                report["verdict"] = "E2_FAIL"
            report.setdefault("failed_checks", []).append("teardown_not_confirmed")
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
