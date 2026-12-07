"""Writer watch over the live DBs (design rev. 16 §B Dohled rev. 14/15; Codex phase-3 plan 3b). Linux, root.

Writes research_archive/dbwatch.log (JSONL, append + fsync), the format pdj_export.dbwatch_verdict reads:
  {"type":"start","instance_nonce","mono","wall","boot_id"}         once per process start
  {"type":"heartbeat","instance_nonce","mono"}                      every 60 s
  {"type":"finding","kind",...,"mono"}                              foreign_db_write | overflow | db_replaced |
                                                                    nlink_changed | gap | mainpid_change
  {"type":"drained","instance_nonce","drain_start_mono","drain_end_mono"}   after every pass (<= 5 s)

Rule: every FAN_MODIFY / FAN_CLOSE_WRITE on either DB inode comes from the current MainPID of the bot
service; on a mismatch MainPID is re-read once (match = mainpid_change, else foreign_db_write).
A pass reads the fanotify queue to EAGAIN first, then writes and fsyncs the pass's findings and only then
the drained record, so every write queued before drain_start_mono is in the log before that record.

  python pdj_dbwatch.py watch --log <dbwatch.log> --db <path> --db <path>
  python pdj_dbwatch.py scan-takeover --db <path> --db <path> --root / [--root ...]
"""
from __future__ import annotations

import ctypes
import errno
import json
import os
import stat
import struct
import time
from typing import Callable, Dict, List, Optional, Tuple

FAN_CLASS_NOTIF = 0x00000000
FAN_CLOEXEC, FAN_NONBLOCK = 0x00000001, 0x00000002
FAN_MARK_ADD = 0x00000001
FAN_MODIFY, FAN_CLOSE_WRITE, FAN_Q_OVERFLOW = 0x00000002, 0x00000008, 0x00004000
AT_FDCWD = -100
META = struct.Struct("IBBHQii")                 # event_len, vers, reserved, metadata_len, mask, fd, pid
HOT_MAGIC = bytes.fromhex("d9d505f920a163d7")
PASS_S, HEARTBEAT_S, IDENTITY_S = 5.0, 60.0, 10.0
NS = 1_000_000_000


class Log:
    def __init__(self, path: str):
        self.path = path

    def write(self, records: List[dict]) -> None:
        if not records:
            return
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            os.write(fd, "".join(json.dumps(r, sort_keys=True) + "\n" for r in records).encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)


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
            raise OSError(ctypes.get_errno(), "fanotify_init")

    def mark(self, path: str) -> bool:
        return self.lib.fanotify_mark(self.fd, FAN_MARK_ADD, FAN_MODIFY | FAN_CLOSE_WRITE, AT_FDCWD,
                                      path.encode()) == 0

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
    """One watcher process. Every host access is injectable for tests."""

    def __init__(self, log: Log, dbs: List[str], main_pid: Callable[[], int],
                 mono: Callable[[], int] = time.monotonic_ns, wall: Callable[[], float] = time.time,
                 fan: Optional[Fanotify] = None, boot_id: Optional[str] = None):
        self.log, self.dbs, self.main_pid_fn, self.mono, self.wall = log, dbs, main_pid, mono, wall
        self.fan = fan or Fanotify()
        self.nonce = os.urandom(16).hex()
        self.main_pid = main_pid()
        self.ident: Dict[str, Tuple[int, int]] = {}
        self.last_beat = self.last_ident = None
        recs = [{"type": "start", "instance_nonce": self.nonce, "mono": self.mono(), "wall": self.wall(),
                 "boot_id": boot_id}]
        for p in dbs:
            st = os.stat(p)
            self.ident[p] = (st.st_dev, st.st_ino)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                recs.append(self._finding("nlink_changed", path=p, nlink=st.st_nlink))
            if not self.fan.mark(p):
                recs.append(self._finding("gap", reason="fanotify_mark_failed", path=p,
                                          errno=errno.errorcode.get(ctypes.get_errno(), None)))
        self.log.write(recs)

    def _finding(self, kind: str, **kw) -> dict:
        rec = {"type": "finding", "kind": kind, "mono": self.mono()}
        rec.update(kw)
        return rec

    def one_pass(self) -> None:
        drain_start = self.mono()
        events = self.fan.drain()
        recs = []
        for mask, pid in events:
            if mask & FAN_Q_OVERFLOW:
                recs.append(self._finding("overflow"))
                continue
            if pid == self.main_pid:
                continue
            fresh = self.main_pid_fn()
            if pid == fresh:
                recs.append(self._finding("mainpid_change", old=self.main_pid, new=fresh))
                self.main_pid = fresh
            else:
                recs.append(self._finding("foreign_db_write", pid=pid, comm=comm_of(pid)))
        now = self.mono()
        if self.last_ident is None or now - self.last_ident >= IDENTITY_S * NS:
            self.last_ident = now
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
        if self.last_beat is None or now - self.last_beat >= HEARTBEAT_S * NS:
            self.last_beat = now
            recs.append({"type": "heartbeat", "instance_nonce": self.nonce, "mono": now})
        self.log.write(recs)                          # findings first, fsynced ...
        self.log.write([{"type": "drained", "instance_nonce": self.nonce, "drain_start_mono": drain_start,
                         "drain_end_mono": self.mono()}])   # ... then the drained record

    def run(self, stop: Callable[[], bool] = lambda: False, sleep: Callable[[float], None] = time.sleep) -> None:
        while not stop():
            self.one_pass()
            sleep(PASS_S)


# ── takeover baseline: hot journals (design §B "výchozí stav při převzetí") ──────────────────────────────
def scan_hot_journals(roots: List[str], dbs: List[str]) -> List[dict]:
    """Every *-journal with size > 0 and the hot header whose base name is gone or resolves to one of the DB
    inodes under a non-canonical name. Walks each root without crossing file systems (-xdev)."""
    db_ident = {}
    for p in dbs:
        st = os.stat(p)
        db_ident[(st.st_dev, st.st_ino)] = os.path.abspath(p)
    found = []
    for root in roots:
        root_dev = os.lstat(root).st_dev
        for dirpath, dirs, files in os.walk(root, followlinks=False):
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
                except OSError:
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
    s.add_argument("--root", action="append", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "scan-takeover":
        found = scan_hot_journals(args.root, args.db)
        print(json.dumps({"hot_journals": found}, sort_keys=True))
        return 1 if found else 0
    import subprocess

    def main_pid() -> int:
        out = subprocess.run(["systemctl", "show", "-p", "MainPID", args.unit], capture_output=True, text=True,
                             timeout=10, check=True).stdout
        return int(out.strip().split("=", 1)[1])
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as fh:
        boot = fh.read().strip()
    Watcher(Log(args.log), args.db, main_pid, boot_id=boot).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
