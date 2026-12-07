"""Watched lock-free copy of a live SQLite DB (design rev. 16 §B steps 0-5; Codex phase-3 plan 3b). Linux only.

copy_once(path, dst, allowed_pids) makes ONE attempt and returns CopyResult(ok, reason):

  0  single canonical name: no component of the path is a symbolic link, dirname is its own realpath
  1  hold O_DIRECTORY|O_NOFOLLOW on the directory and openat(O_RDONLY|O_NOFOLLOW) on the DB; both
     (st_dev, st_ino) equal the live path, the DB is S_ISREG with st_nlink == 1
  2  inotify on exactly those objects through /proc/self/fd/<fd>
  3  <db>-journal absent (relative to the held directory)
  3a every /proc/*/fd holder of the DB inode is an allowed PID (MainPID, this process); an unreadable
     fd directory of a non-kernel process is a failure
  4  os.pread the held descriptor in 1 MiB blocks into dst (created empty by the exporter; opened
     O_WRONLY|O_NOFOLLOW without O_CREAT), fsync
  5  journal still absent, identities unchanged, st_nlink == 1, holders again, and the inotify queue read
     to EAGAIN holds no event about the DB, its -journal or the directory itself (IN_Q_OVERFLOW,
     IN_IGNORED, *_SELF included)

The exporter never opens the live DB through SQLite and holds no lock on it.
"""
from __future__ import annotations

import ctypes
import errno
import os
import stat
import struct
from typing import Iterable, Optional, Set, Tuple

try:
    from pdj_export import CopyResult
except ImportError:                                   # imported as a package module in tests
    from scripts.research.pdj_export import CopyResult

IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE = 0x002, 0x004, 0x008
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x040, 0x080, 0x100, 0x200
IN_DELETE_SELF, IN_MOVE_SELF = 0x400, 0x800
IN_Q_OVERFLOW, IN_IGNORED = 0x4000, 0x8000
IN_NONBLOCK, IN_CLOEXEC = 0o4000, 0o2000000
DB_MASK = IN_MODIFY | IN_ATTRIB | IN_CLOSE_WRITE | IN_DELETE_SELF | IN_MOVE_SELF
DIR_MASK = IN_CREATE | IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO | IN_DELETE_SELF | IN_MOVE_SELF
EVENT = struct.Struct("iIII")
BLOCK = 1 << 20
PF_KTHREAD = 0x00200000


def _libc():
    lib = ctypes.CDLL(None, use_errno=True)
    lib.inotify_init1.argtypes = [ctypes.c_int]
    lib.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
    return lib


class Fail(Exception):
    pass


def canonical(path: str) -> Tuple[str, str]:
    """Step 0: (directory, name) of a path reached without any symbolic link."""
    ap = os.path.abspath(path)
    d, name = os.path.split(ap)
    cur = os.sep
    for part in [p for p in ap.split(os.sep) if p]:
        cur = os.path.join(cur, part)
        st = os.lstat(cur)
        if stat.S_ISLNK(st.st_mode):
            raise Fail("symlink_in_path")
    if os.path.realpath(d) != d:
        raise Fail("directory_not_canonical")
    return d, name


def is_kernel_thread(pid: str) -> bool:
    try:
        with open("/proc/%s/stat" % pid, "rb") as fh:
            data = fh.read().decode("ascii", "replace")
        fields = data[data.rindex(")") + 2:].split()
        return int(fields[6]) & PF_KTHREAD != 0     # field 9 of stat = flags (index 6 after "state")
    except (OSError, ValueError, IndexError):
        return False


def holders(dev_ino: Tuple[int, int], proc: str = "/proc") -> Set[int]:
    """PIDs holding a descriptor on the inode. An unreadable fd directory of a live non-kernel process
    raises Fail (a hidden holder could keep an uncommitted page)."""
    found = set()
    for pid in os.listdir(proc):
        if not pid.isdigit():
            continue
        fd_dir = os.path.join(proc, pid, "fd")
        try:
            fds = os.listdir(fd_dir)
        except FileNotFoundError:
            continue                                  # exited meanwhile
        except PermissionError:
            if is_kernel_thread(pid):
                continue
            raise Fail("unreadable_fd_dir:%s" % pid)
        for fd in fds:
            try:
                st = os.stat(os.path.join(fd_dir, fd))
            except OSError:
                continue
            if (st.st_dev, st.st_ino) == dev_ino:
                found.add(int(pid))
    return found


def read_events(in_fd: int) -> Iterable[Tuple[int, int, str]]:
    """(wd, mask, name) until EAGAIN; any other read error raises Fail."""
    while True:
        try:
            buf = os.read(in_fd, 65536)
        except BlockingIOError:
            return
        except OSError as exc:
            raise Fail("inotify_read:%s" % errno.errorcode.get(exc.errno, exc.errno))
        if not buf:
            return
        off = 0
        while off + EVENT.size <= len(buf):
            wd, mask, _cookie, ln = EVENT.unpack_from(buf, off)
            name = buf[off + EVENT.size: off + EVENT.size + ln].split(b"\0", 1)[0].decode("utf-8", "replace")
            off += EVENT.size + ln
            yield wd, mask, name


def copy_once(path: str, dst: str, allowed_pids: Iterable[int], proc: str = "/proc") -> CopyResult:
    allowed = set(allowed_pids) | {os.getpid()}
    dfd = fd = in_fd = out = -1
    try:
        d, name = canonical(path)                                                         # 0
        dfd = os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)                     # 1
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dfd)
        except OSError as exc:
            raise Fail("open_db:%s" % errno.errorcode.get(exc.errno, exc.errno))
        st_d, st_f = os.fstat(dfd), os.fstat(fd)
        if not stat.S_ISREG(st_f.st_mode) or st_f.st_nlink != 1:
            raise Fail("db_not_single_regular_file")
        live_d, live_f = os.stat(d), os.stat(path)
        ident = (st_f.st_dev, st_f.st_ino)
        if (st_d.st_dev, st_d.st_ino) != (live_d.st_dev, live_d.st_ino) or ident != (live_f.st_dev, live_f.st_ino):
            raise Fail("identity_mismatch_at_open")
        lib = _libc()                                                                     # 2
        in_fd = lib.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
        if in_fd < 0:
            raise Fail("inotify_init")
        wd_db = lib.inotify_add_watch(in_fd, ("/proc/self/fd/%d" % fd).encode(), DB_MASK)
        wd_dir = lib.inotify_add_watch(in_fd, ("/proc/self/fd/%d" % dfd).encode(), DIR_MASK)
        if wd_db < 0 or wd_dir < 0:
            raise Fail("inotify_add_watch")

        def journal_absent() -> bool:
            try:
                os.stat(name + "-journal", dir_fd=dfd, follow_symlinks=False)
                return False
            except FileNotFoundError:
                return True
        if not journal_absent():                                                          # 3
            raise Fail("journal_present_before_copy")
        if not holders(ident, proc) <= allowed:                                           # 3a
            raise Fail("foreign_holder_before_copy")
        out = os.open(dst, os.O_WRONLY | os.O_NOFOLLOW | os.O_TRUNC)                      # 4
        if not stat.S_ISREG(os.fstat(out).st_mode):
            raise Fail("dst_not_regular")
        off = 0
        while True:
            block = os.pread(fd, BLOCK, off)
            if not block:
                break
            view = memoryview(block)
            while view:
                n = os.write(out, view)
                view = view[n:]
            off += len(block)
        os.fsync(out)
        if not journal_absent():                                                          # 5
            raise Fail("journal_present_after_copy")
        live_d, live_f = os.stat(d), os.stat(path)
        if (st_d.st_dev, st_d.st_ino) != (live_d.st_dev, live_d.st_ino) or ident != (live_f.st_dev, live_f.st_ino) \
                or live_f.st_nlink != 1 or os.fstat(fd).st_nlink != 1:
            raise Fail("identity_changed_during_copy")
        if not holders(ident, proc) <= allowed:
            raise Fail("foreign_holder_after_copy")
        relevant = {name, name + "-journal"}
        for wd, mask, ev_name in read_events(in_fd):
            if mask & IN_Q_OVERFLOW:
                raise Fail("inotify_overflow")
            if wd == wd_db:
                raise Fail("db_event:%#x" % mask)
            if wd == wd_dir and (mask & (IN_DELETE_SELF | IN_MOVE_SELF | IN_IGNORED) or ev_name in relevant):
                raise Fail("dir_event:%s:%#x" % (ev_name, mask))
        return CopyResult(True, "")
    except Fail as exc:
        return CopyResult(False, str(exc))
    except OSError as exc:
        return CopyResult(False, "os_error:%s" % errno.errorcode.get(exc.errno, exc.errno))
    finally:
        for f in (out, in_fd, fd, dfd):
            if f >= 0:
                os.close(f)


# ── Linux environment for pdj_export (the export service entry point) ──────────────────────────────────
def systemctl_show(unit: str = "cryptomaster") -> dict:
    import subprocess
    out = subprocess.run(["systemctl", "show", "-p", "MainPID,ExecMainStartTimestampMonotonic", unit],
                         capture_output=True, text=True, timeout=10, check=True).stdout
    vals = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return {"MainPID": int(vals["MainPID"]), "ExecMainStartTimestampMonotonic": int(vals["ExecMainStartTimestampMonotonic"])}


def live_paths(main_pid: int) -> dict:
    """Live paths from the hashed constants, resolved against /proc/<MainPID>/cwd (design §B step 0)."""
    cwd = os.readlink("/proc/%d/cwd" % main_pid)
    return {"json": os.path.join(cwd, "data", "paper_open_positions.json"),
            "closes": os.path.join(cwd, "data", "paper_open_positions.closes.sqlite"),
            "cache": os.path.join(cwd, "local_learning_storage", "cache.sqlite"),
            "journal": os.path.join(cwd, "local_learning_storage", "paper_decision_journal.sqlite")}


def read_json_once(path: str) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        chunks = []
        while True:
            b = os.read(fd, BLOCK)
            if not b:
                return b"".join(chunks)
            chunks.append(b)
    finally:
        os.close(fd)


def backup_journal(src: str, dst: str) -> None:
    """SQLite backup API of the research WAL DB (readers never block its writer) into the exclusive dst."""
    import sqlite3
    from pathlib import Path
    s = sqlite3.connect(Path(src).as_uri() + "?mode=ro", uri=True)
    try:
        d = sqlite3.connect(dst)
        try:
            s.backup(d)
        finally:
            d.close()
    finally:
        s.close()


def build_env(dbwatch_log: str, unit: str = "cryptomaster"):
    import shutil
    import time
    try:
        from pdj_export import Env
    except ImportError:
        from scripts.research.pdj_export import Env
    first = systemctl_show(unit)
    paths = live_paths(first["MainPID"])

    def boot():
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as fh:
            return fh.read().strip()
    return Env(mono_ns=time.monotonic_ns, wall=time.time, boot_id=boot, sleep=time.sleep,
               systemctl=lambda: systemctl_show(unit), read_json_once=read_json_once,
               copy_db_once=lambda src, dst: copy_once(src, dst, {systemctl_show(unit)["MainPID"]}),
               free_bytes=lambda p: shutil.disk_usage(p).free, size_of=os.path.getsize,
               read_dbwatch_log=lambda: open(dbwatch_log, "rb").read(),
               backup_journal=lambda dst: backup_journal(paths["journal"], dst), paths=paths)


def main(argv=None) -> int:
    import argparse
    import json
    try:
        import pdj_export as ex
    except ImportError:
        from scripts.research import pdj_export as ex
    ap = argparse.ArgumentParser(description="decision-journal export (first automatic attempt)")
    ap.add_argument("kind", choices=("train", "final", "finalize"))
    ap.add_argument("--T0", type=float, required=True)
    ap.add_argument("--takeover-mono", type=int, required=True)
    ap.add_argument("--archive-root", required=True)
    ap.add_argument("--dbwatch-log", required=True)
    args = ap.parse_args(argv)
    env = build_env(args.dbwatch_log)
    name = "%s_%d" % ("final" if args.kind == "finalize" else args.kind, int(args.T0))
    root = os.path.join(args.archive_root, name)
    if args.kind == "finalize":
        status = ex.finalize(env, root, args.T0)
    else:
        status = ex.Exporter(env, args.kind, args.T0, root, args.takeover_mono).run()
    print(json.dumps(status, sort_keys=True))
    return 0 if status.get("status", "").startswith("archived") else 1


if __name__ == "__main__":
    raise SystemExit(main())
