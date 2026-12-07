"""Writer watch over the live DBs (design rev. 16 §B Dohled rev. 14/15; Codex phase-3 plan 3b). Linux, root.

Writes research_archive/dbwatch.log (JSONL, append + fsync), the format pdj_export.dbwatch_verdict reads:
  {"type":"start","instance_nonce","mono","wall","boot_id","db_ident":{path:[dev,ino]},"service":[pid,start]}
  {"type":"heartbeat","instance_nonce","mono"}                      every 60 s
  {"type":"finding","kind",...,"mono"}                              foreign_db_write | overflow | db_replaced |
                                                                    nlink_changed | gap | mainpid_change |
                                                                    ambiguous_writer | foreign_rw_close
  {"type":"drained","instance_nonce","drain_start_mono","drain_end_mono"}   after every pass (<= 5 s)

- Both DBs are opened O_NOFOLLOW, checked with fstat against the live path, and marked through the held
  descriptor (fanotify inode marks). Only when every mark succeeded is the start record published; any
  failure ends the watcher (no start, no drained -> the exporter never accepts its log).
- The service identity is (MainPID, ExecMainStartTimestampMonotonic). A pass with events re-reads it once:
  a change is recorded as mainpid_change; MainPID 0 or any event from another PID is foreign_db_write.
- A pass reads the fanotify queue to EAGAIN, then writes and fsyncs the findings (whole buffer), and only
  after that succeeded the drained record. Identity of both DB paths is checked on every pass.

  python pdj_dbwatch.py watch --log <dbwatch.log> --db <path> --db <path>
  python pdj_dbwatch.py scan-takeover --db <path> --db <path> [--root <mount> ...]   (default: local mounts)
  python pdj_dbwatch.py check-ready --log <dbwatch.log>
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # works under python3 -I

import ctypes        # noqa: E402
import errno         # noqa: E402
import json          # noqa: E402
import stat          # noqa: E402
import struct        # noqa: E402
import time          # noqa: E402
from typing import Callable, Dict, List, Optional, Tuple   # noqa: E402

FAN_CLASS_NOTIF = 0x00000000
FAN_CLOEXEC, FAN_NONBLOCK = 0x00000001, 0x00000002
FAN_MARK_ADD = 0x00000001
FAN_MODIFY, FAN_CLOSE_WRITE, FAN_Q_OVERFLOW = 0x00000002, 0x00000008, 0x00004000
META = struct.Struct("IBBHQii")                 # event_len, vers, reserved, metadata_len, mask, fd, pid
HOT_MAGIC = bytes.fromhex("d9d505f920a163d7")
PASS_S, HEARTBEAT_S = 5.0, 60.0
NS = 1_000_000_000
LOCAL_FS = "ext4,xfs,btrfs,tmpfs"


class WatchError(Exception):
    pass


class Log:
    """Append-only log held open relative to its verified directory; every write is checked and complete."""

    def __init__(self, path: str):
        ap = os.path.abspath(path)
        d, self.name = os.path.split(ap)
        if os.path.realpath(d) != d:
            raise WatchError("log_dir_not_canonical")
        self.path, self.dir = ap, d
        self.dfd = os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        self.fd = os.open(self.name, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=self.dfd)
        self._check()

    def _check(self) -> None:
        """The held file is still the single-link regular file at the live path, in the held directory."""
        a = os.fstat(self.fd)
        b = os.stat(self.name, dir_fd=self.dfd, follow_symlinks=False)
        hd, ld = os.fstat(self.dfd), os.stat(self.dir, follow_symlinks=False)
        if not stat.S_ISREG(a.st_mode) or a.st_nlink != 1 or (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino) \
                or (hd.st_dev, hd.st_ino) != (ld.st_dev, ld.st_ino):
            raise WatchError("log_file_swapped")

    def write(self, records: List[dict]) -> None:
        if not records:
            return
        self._check()
        view = memoryview("".join(json.dumps(r, sort_keys=True) + "\n" for r in records).encode("utf-8"))
        while view:
            n = os.write(self.fd, view)
            view = view[n:]
        os.fsync(self.fd)


def comm_of(pid: int) -> Optional[str]:
    try:
        with open("/proc/%d/comm" % pid, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return None


class Fanotify:
    def __init__(self):
        self.lib = ctypes.CDLL(None, use_errno=True)
        self.lib.fanotify_init.argtypes = [ctypes.c_uint, ctypes.c_uint]
        self.lib.fanotify_mark.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p]
        self.fd = self.lib.fanotify_init(FAN_CLASS_NOTIF | FAN_CLOEXEC | FAN_NONBLOCK, os.O_RDONLY)
        if self.fd < 0:
            raise WatchError("fanotify_init:%s" % errno.errorcode.get(ctypes.get_errno(), "?"))

    def mark_fd(self, fd: int) -> None:
        """Inode mark on the object of a held descriptor (pathname NULL -> dirfd is the object)."""
        if self.lib.fanotify_mark(self.fd, FAN_MARK_ADD, FAN_MODIFY | FAN_CLOSE_WRITE, fd, None) != 0:
            raise WatchError("fanotify_mark:%s" % errno.errorcode.get(ctypes.get_errno(), "?"))

    def drain(self) -> List[Tuple[int, int]]:
        """(mask, pid) of every queued event until EAGAIN; event fds are closed."""
        out = []
        while True:
            try:
                buf = os.read(self.fd, 65536)
            except BlockingIOError:
                return out
            if not buf:
                return out
            off = 0
            while off + META.size <= len(buf):
                ln, _v, _r, _ml, mask, fd, pid = META.unpack_from(buf, off)
                if fd >= 0:
                    os.close(fd)
                out.append((mask, pid))
                off += ln if ln else META.size


class Watcher:
    """One watcher process. Every host access is injectable for tests. service() -> (MainPID, start_mono_us)."""

    def __init__(self, log: Log, dbs: List[str], service: Callable[[], Tuple[int, int]],
                 mono: Callable[[], int] = time.monotonic_ns, wall: Callable[[], float] = time.time,
                 fan=None, boot_id: Optional[str] = None):
        self.log, self.dbs, self.service_fn, self.mono, self.wall = log, dbs, service, mono, wall
        self.fan = fan if fan is not None else Fanotify()
        self.nonce = os.urandom(16).hex()
        self.service = service()
        self.ident: Dict[str, Tuple[int, int]] = {}
        self.last_beat = None
        findings = []
        for p in dbs:
            fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                st, live = os.fstat(fd), os.stat(p)
                if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != (live.st_dev, live.st_ino):
                    raise WatchError("db_identity_at_start:" + p)
                self.fan.mark_fd(fd)                  # failure raises: no start record is ever written
                self.ident[p] = (st.st_dev, st.st_ino)
                if st.st_nlink != 1:
                    findings.append(self._finding("nlink_changed", path=p, nlink=st.st_nlink, at="start"))
            finally:
                os.close(fd)
        self.log.write([{"type": "start", "instance_nonce": self.nonce, "mono": self.mono(), "wall": self.wall(),
                         "boot_id": boot_id, "db_ident": {p: list(v) for p, v in self.ident.items()},
                         "service": list(self.service)}] + findings)

    def _finding(self, kind: str, **kw) -> dict:
        rec = {"type": "finding", "kind": kind, "mono": self.mono()}
        rec.update(kw)
        return rec

    def one_pass(self) -> None:
        drain_start = self.mono()
        events = self.fan.drain()
        recs = []
        if any(m & FAN_Q_OVERFLOW for m, _pid in events):
            recs.append(self._finding("overflow"))
        # Codex rule (b): only FAN_MODIFY is a write (an uncommitted page needs write()); a merged event keeps the
        # modify bit (e.g. 0xa). A bare FAN_CLOSE_WRITE (0x8) from another PID is an rw open without a write:
        # recorded as foreign_rw_close, never blocking.
        writes = [(m, pid) for m, pid in events if not m & FAN_Q_OVERFLOW and m & FAN_MODIFY]
        rw_closes = [(m, pid) for m, pid in events if not m & FAN_Q_OVERFLOW and not m & FAN_MODIFY]
        if writes:
            fresh = self.service_fn()
            if tuple(fresh) != tuple(self.service):
                recs.append(self._finding("mainpid_change", old=list(self.service), new=list(fresh)))
                # writes queued in this batch cannot be attributed to the old or the new run: block the export
                recs.append(self._finding("ambiguous_writer", events=len(writes)))
                self.service = tuple(fresh)
        main_pid = self.service[0]
        for m, pid in writes:
            if main_pid <= 0 or pid != main_pid:
                recs.append(self._finding("foreign_db_write", pid=pid, mask=m, comm=comm_of(pid)))
        for m, pid in rw_closes:
            if main_pid <= 0 or pid != main_pid:
                recs.append(self._finding("foreign_rw_close", pid=pid, mask=m, comm=comm_of(pid)))
        for p, ident in self.ident.items():
            try:
                st = os.stat(p)
            except OSError:
                recs.append(self._finding("db_replaced", path=p, reason="missing"))
                continue
            if (st.st_dev, st.st_ino) != ident:
                recs.append(self._finding("db_replaced", path=p))
            if st.st_nlink != 1:
                recs.append(self._finding("nlink_changed", path=p, nlink=st.st_nlink))
        now = self.mono()
        if self.last_beat is None or now - self.last_beat >= HEARTBEAT_S * NS:
            self.last_beat = now
            recs.append({"type": "heartbeat", "instance_nonce": self.nonce, "mono": now})
        self.log.write(recs)                          # findings complete and fsynced (raises otherwise) ...
        self.log.write([{"type": "drained", "instance_nonce": self.nonce, "drain_start_mono": drain_start,
                         "drain_end_mono": self.mono()}])   # ... only then the drained record

    def run(self, stop: Callable[[], bool] = lambda: False, sleep: Callable[[float], None] = time.sleep) -> None:
        while not stop():
            self.one_pass()
            sleep(PASS_S)


def takeover_ready(records: List[dict], since_mono: int, boot_id: str) -> Tuple[bool, str]:
    """Takeover may be confirmed only with a live instance of this boot whose log has no finding at all and
    which wrote a drained record that started after the check began (a dead watcher cannot pass)."""
    starts = [i for i, r in enumerate(records) if r.get("type") == "start"]
    if not starts:
        return False, "no_start"
    start = records[starts[-1]]
    if start.get("boot_id") != boot_id:
        return False, "start_of_other_boot"
    tail = records[starts[-1]:]
    if [r for r in tail if r.get("type") == "finding" and r.get("kind") != "foreign_rw_close"]:
        return False, "finding_since_start"                  # an rw open without a write never blocks (rule b)
    nonce = start.get("instance_nonce")
    if not (isinstance(nonce, str) and nonce):
        return False, "start_without_nonce"
    if not [r for r in tail if r.get("type") == "drained" and r.get("instance_nonce") == nonce
            and type(r.get("drain_start_mono")) is int and r["drain_start_mono"] > since_mono]:
        return False, "no_fresh_drained"
    return True, "ready"


def _unescape(field: str) -> str:
    out, i = [], 0
    while i < len(field):
        if field[i] == "\\" and i + 3 < len(field) and field[i + 1:i + 4].isdigit():
            out.append(chr(int(field[i + 1:i + 4], 8)))
            i += 4
        else:
            out.append(field[i])
            i += 1
    return "".join(out)


def mounts(mountinfo: str = "/proc/self/mountinfo") -> Dict[int, Tuple[str, str]]:
    """mnt_id -> (mount point, root of the mounted tree within its file system)."""
    out = {}
    with open(mountinfo, encoding="utf-8") as fh:
        for line in fh:
            f = line.split()
            out[int(f[0])] = (_unescape(f[4]), _unescape(f[3]))
    return out


def mount_of(path: str) -> Tuple[str, str]:
    """The mount that actually serves path: the mnt_id of an opened descriptor (never a hidden mount)."""
    fd = os.open(path, getattr(os, "O_PATH", 0) | os.O_RDONLY)
    try:
        with open("/proc/self/fdinfo/%d" % fd, encoding="ascii") as fh:
            mnt_id = next(int(l.split(":", 1)[1]) for l in fh if l.startswith("mnt_id:"))
    finally:
        os.close(fd)
    entry = mounts().get(mnt_id)
    if entry is None:
        raise WatchError("no_mount_for:" + path)
    return entry


def mount_point(path: str) -> str:
    """Mount point of the whole file system holding path; a bind mount of a subtree is not a whole one."""
    mp, root = mount_of(path)
    if root != "/":
        raise WatchError("partial_tree_mount:" + mp)
    return mp


# ── takeover baseline: hot journals (design §B "výchozí stav při převzetí") ──────────────────────────────
def local_mounts() -> List[str]:
    import subprocess
    out = subprocess.run(["findmnt", "-rn", "-o", "TARGET", "-t", LOCAL_FS], capture_output=True, text=True,
                         timeout=30, check=True).stdout
    return [line.replace("\\x20", " ") for line in out.splitlines() if line.strip()]


def scan_hot_journals(roots: List[str], dbs: List[str]) -> List[dict]:
    """Every *-journal with size > 0 and the hot header whose base name is gone or resolves to one of the DB
    inodes under a non-canonical name. Each root is walked without crossing file systems; any walk or read
    error raises (a scan with holes must not look clean). Only a journal vanishing meanwhile is tolerated."""
    db_ident = {}
    for p in dbs:
        st = os.stat(p)
        db_ident[(st.st_dev, st.st_ino)] = os.path.abspath(p)
    roots = [os.path.realpath(r) for r in roots]
    for r in roots:
        if mount_point(r) != r:
            raise WatchError("scan_root_not_a_mount_point:" + r)        # a subdirectory would leave holes
    for p in dbs:
        if mount_point(p) not in roots:
            raise WatchError("scan_roots_miss_db_filesystem:" + p)

    def boom(err):
        raise err
    found = []
    for root in roots:
        root_dev = os.lstat(root).st_dev
        for dirpath, dirs, files in os.walk(root, followlinks=False, onerror=boom):
            dirs[:] = [d for d in dirs if os.lstat(os.path.join(dirpath, d)).st_dev == root_dev]
            for name in files:
                if not name.endswith("-journal"):
                    continue
                full = os.path.join(dirpath, name)
                try:
                    st = os.lstat(full)
                    if not stat.S_ISREG(st.st_mode) or st.st_size == 0:
                        continue
                    with open(full, "rb") as fh:
                        if fh.read(8) != HOT_MAGIC:
                            continue
                except FileNotFoundError:
                    continue
                base = full[:-len("-journal")]
                try:
                    bst = os.stat(base)
                except FileNotFoundError:
                    found.append({"journal": full, "reason": "base_missing"})
                    continue
                canon = db_ident.get((bst.st_dev, bst.st_ino))
                if canon is not None and os.path.abspath(base) != canon:
                    found.append({"journal": full, "reason": "db_alias", "db": canon})
    return found


def systemd_service(unit: str) -> Tuple[int, int]:
    import subprocess
    out = subprocess.run(["systemctl", "show", "-p", "MainPID,ExecMainStartTimestampMonotonic", unit],
                         capture_output=True, text=True, timeout=10, check=True).stdout
    vals = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return int(vals["MainPID"]), int(vals["ExecMainStartTimestampMonotonic"])


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="decision-journal DB writer watch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("watch")
    w.add_argument("--log", required=True)
    w.add_argument("--db", action="append", required=True)
    w.add_argument("--unit", default="cryptomaster")
    s = sub.add_parser("scan-takeover")
    s.add_argument("--db", action="append", required=True)
    s.add_argument("--root", action="append")
    c = sub.add_parser("check-ready")
    c.add_argument("--log", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "scan-takeover":
        try:
            found = scan_hot_journals(args.root or local_mounts(), args.db)
        except Exception as exc:                      # findmnt failure/timeout included
            print(json.dumps({"scan_error": "%s: %s" % (type(exc).__name__, exc)}))
            return 2
        print(json.dumps({"hot_journals": found}, sort_keys=True))
        return 1 if found else 0
    if args.cmd == "check-ready":
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as fh:
            boot = fh.read().strip()
        since = time.monotonic_ns()
        ok, why = False, "no_fresh_drained"
        deadline = since + 3 * int(PASS_S * NS)
        while time.monotonic_ns() < deadline:
            with open(args.log, encoding="utf-8") as fh:
                recs = [json.loads(line) for line in fh if line.strip()]
            ok, why = takeover_ready(recs, since, boot)
            if ok or why != "no_fresh_drained":
                break
            time.sleep(1.0)
        print(json.dumps({"ready": ok, "reason": why}))
        return 0 if ok else 1
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as fh:
        boot = fh.read().strip()
    Watcher(Log(args.log), args.db, lambda: systemd_service(args.unit), boot_id=boot).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
