"""Export of the B evidence archive (design rev. 16 §B Nezávislý seznam / Okno exportu / Dohled; plan 3a).

Portable orchestration only: the watched lock-free DB copy (steps 0-5, inotify, /proc holders) and the
fanotify watcher are Linux pieces of phase 3b and come in through `Env`. This module decides the order
R1 -> (R2), the windows, the retry budget, the acceptance rules and the archive layout read by
pdj_evaluate. It never opens a live DB through SQLite; only finished copies inside the archive are opened,
`mode=ro`.

Archive layout (one directory, never overwritten):
  attempt.started         O_EXCL marker: only the first automatic attempt counts
  meta.json               kind, reads (boot_id, mono/wall per step, t1_mono / start_mono, systemctl), dbwatch
  R1/paper_open_positions.json, R1/paper_open_positions.closes.sqlite, R1/cache.sqlite
  R2/paper_open_positions.json, R2/paper_open_positions.closes.sqlite      (final only)
  dbwatch.log             copy of the watcher log as read for the verdict
  decision_journal.sqlite backup-API copy (train: in the window; final: added by `finalize` after period_end)
  manifest.sha256         sha256 of every other file
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

NS = 1_000_000_000
MIN_NS = 60 * NS
DAY_S = 86_400
GIB = 1 << 30
INSUFFICIENT = "INSUFFICIENT_DATA"
COPY_ATTEMPTS = 30
DRAIN_WAIT_NS = 5 * MIN_NS
HOT_KINDS = ("foreign_db_write", "overflow", "db_replaced", "nlink_changed", "gap", "ambiguous_writer")


class Insufficient(Exception):
    pass


def need(cond: bool, reason: str) -> None:
    if not cond:
        raise Insufficient(reason)


# ── windows (§B Okno exportu, Kalendář) ─────────────────────────────────────────────────────────────────
def window(kind: str, T0: float) -> tuple:
    if kind == "train":
        start = T0 + 21 * DAY_S + 3600
        return start, start + 1800
    t_end = T0 + 50 * DAY_S
    return t_end + 2 * 3600 + 5 * 60, t_end + 2 * 3600 + 35 * 60


def period_end(T0: float) -> float:
    return T0 + 50 * DAY_S + 3 * 3600


# ── injected environment ─────────────────────────────────────────────────────────────────────────────────
@dataclass
class CopyResult:
    ok: bool
    reason: str = ""


@dataclass
class Env:
    """Everything that touches the host. Linux implementations live in pdj_linux_copy / pdj_dbwatch (3b)."""
    mono_ns: Callable[[], int]
    wall: Callable[[], float]
    boot_id: Callable[[], str]
    sleep: Callable[[float], None]
    systemctl: Callable[[], dict]                         # {"MainPID": int, "ExecMainStartTimestampMonotonic": int}
    read_json_once: Callable[[str], bytes]                # one open + read of the atomically replaced JSON
    copy_db_once: Callable[[str, int], CopyResult]       # one watched copy attempt (steps 0-5) into the open
                                                          # descriptor of the target the exporter created
                                                          # exclusively and keeps holding
    free_bytes: Callable[[str], int]
    size_of: Callable[[str], int]
    read_dbwatch_log: Callable[[], bytes]
    backup_journal: Callable[[str], None]                 # SQLite backup API into dst (created empty, exclusive;
                                                          # identity re-checked against the held fd afterwards)
    paths: Dict[str, str] = field(default_factory=dict)   # json, closes, cache, journal (canonical live paths)


# ── dbwatch log rules (§B Dohled rev. 14/15) ─────────────────────────────────────────────────────────────
RECORD_TYPES = ("start", "heartbeat", "finding", "drained")
KNOWN_FINDINGS = HOT_KINDS + ("mainpid_change", "foreign_rw_close")   # recorded only (Codex rule (b))


def parse_dbwatch(raw: bytes) -> List[dict]:
    out = []
    for line in raw.decode("utf-8").splitlines():
        if line.strip():
            try:
                rec = json.loads(line)
            except ValueError:
                raise Insufficient("dbwatch_log_malformed")
            need(isinstance(rec, dict) and rec.get("type") in RECORD_TYPES, "dbwatch_log_malformed")
            out.append(rec)
    return out


def _int(v) -> bool:
    """A monotonic reading: a plain non-negative int."""
    return type(v) is int and v >= 0


def dbwatch_verdict(records: List[dict], takeover_mono: int, t_last_read_mono: int, now_mono: int
                    ) -> Optional[dict]:
    """The accepted drained record, or None while it is still missing. Raises Insufficient on any finding.

    - one watcher instance since takeover: its start precedes takeover_mono, no later start (= gap);
    - accepted drained (first in log order): same instance_nonce, t_last < drain_start <= drain_end <= now,
      and drain_end within 5 min of the last read;
    - every finding logged before that drained record (log order, whatever its own time) from takeover on
      is judged: foreign_db_write / overflow / db_replaced / nlink_changed / gap, an unknown kind or an
      invalid time -> INSUFFICIENT; mainpid_change is recorded only (P1 decides);
    - real heartbeats of that instance are never more than 5 min apart from takeover to drain_start."""
    starts = [r for r in records if r["type"] == "start"]
    need(all(_int(r.get("mono")) for r in starts), "dbwatch_start_time_invalid")
    before = [r for r in starts if r["mono"] < takeover_mono]
    need(bool(before), "dbwatch_no_start_before_takeover")
    nonce = before[-1].get("instance_nonce")
    need(isinstance(nonce, str) and bool(nonce), "dbwatch_nonce_missing")
    need(not [r for r in starts if r["mono"] >= takeover_mono], "dbwatch_restart_after_takeover")
    idx = None
    for i, r in enumerate(records):
        if r["type"] == "drained" and r.get("instance_nonce") == nonce:
            ds, de = r.get("drain_start_mono"), r.get("drain_end_mono")
            if _int(ds) and _int(de) and t_last_read_mono < ds <= de <= now_mono:
                idx = i
                break
    if idx is None:
        return None
    drained = records[idx]
    need(drained["drain_end_mono"] <= t_last_read_mono + DRAIN_WAIT_NS, "dbwatch_drained_late")
    for r in records[:idx]:
        if r["type"] != "finding":
            continue
        need(_int(r.get("mono")), "dbwatch_finding_time_invalid")
        if r["mono"] < takeover_mono:
            continue
        need(r.get("kind") in KNOWN_FINDINGS, "dbwatch_unknown_finding")
        if r["kind"] in HOT_KINDS:
            raise Insufficient("dbwatch_" + r["kind"])
    upto = drained["drain_start_mono"]
    beats = sorted(r["mono"] for r in records[:idx] if r["type"] == "heartbeat"
                   and r.get("instance_nonce") == nonce and _int(r.get("mono"))
                   and takeover_mono <= r["mono"] <= upto)
    points = [takeover_mono] + beats + [upto]
    need(all(b - a <= 5 * MIN_NS for a, b in zip(points, points[1:])), "dbwatch_heartbeat_gap")
    return drained


# ── archive helpers ──────────────────────────────────────────────────────────────────────────────────────
def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _open_excl(path: str, mode: int = 0o600) -> int:
    """Exclusive create that never follows a symbolic link (O_EXCL fails on any existing entry)."""
    return os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), mode)


def write_json_replace(path: str, obj) -> None:
    """Write via an exclusively created temp file in the same directory, then rename over the target."""
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=".tmp.", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, sort_keys=True, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.lexists(tmp):
            os.remove(tmp)


def archive_files(root: str) -> set:
    out = set()
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            rel = os.path.relpath(os.path.join(dirpath, name), root).replace("\\", "/")
            if rel != "manifest.sha256":
                out.add(rel)
    return out


def verify_manifest(root: str, required=()) -> None:
    """The manifest lists exactly the files present (plus every required one) and every hash matches."""
    man = os.path.join(root, "manifest.sha256")
    need(os.path.isfile(man) and not os.path.islink(man), "manifest_missing")
    listed = {}
    with open(man, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                digest, rel = line.rstrip("\n").split("  ", 1)
                need(rel not in listed, "manifest_duplicate_path:" + rel)
                listed[rel] = digest
    need(set(listed) == archive_files(root), "manifest_file_set_mismatch")
    need(all(r in listed for r in required), "manifest_missing_required_file")
    for rel, digest in listed.items():
        full = os.path.join(root, rel)
        need(not os.path.islink(full) and sha256_file(full) == digest, "manifest_mismatch:" + rel)


FINAL_PENDING = ("attempt.started", "meta.json", "dbwatch.log", "R1/paper_open_positions.json",
                 "R1/paper_open_positions.closes.sqlite", "R1/cache.sqlite", "R2/paper_open_positions.json",
                 "R2/paper_open_positions.closes.sqlite")


def write_manifest(root: str) -> None:
    lines = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name == "manifest.sha256":
                continue
            full = os.path.join(dirpath, name)
            lines.append("%s  %s" % (sha256_file(full), os.path.relpath(full, root).replace("\\", "/")))
    lines.sort(key=lambda l: l.split("  ", 1)[1])
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=".tmp.", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, os.path.join(root, "manifest.sha256"))
    finally:
        if os.path.lexists(tmp):
            os.remove(tmp)


def quick_check(path: str) -> bool:
    from pathlib import Path
    try:
        conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    except sqlite3.Error:
        return False
    try:
        conn.execute("PRAGMA query_only=ON")
        return conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    except sqlite3.Error:
        return False                                   # a malformed copy is a discarded attempt
    finally:
        conn.close()


def seal_db(path: str) -> None:
    """Exporter-owned copy only: single-file DELETE journal mode, no -wal / -shm left beside it."""
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA journal_mode=DELETE")
    finally:
        conn.close()
    for side in ("-wal", "-shm", "-journal"):
        if os.path.exists(path + side):
            raise Insufficient("archive_db_sidecar_left:" + os.path.basename(path) + side)


def _same_file(fd: int, path: str) -> None:
    """The path still names the held descriptor's single-link regular file (no swap, no hard link)."""
    import stat as st_
    a, b = os.fstat(fd), os.lstat(path)
    need(st_.S_ISREG(b.st_mode) and (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino) and a.st_nlink == 1,
         "archive_target_swapped")


def _backup_into(env: "Env", dst: str) -> None:
    """SQLite reopens its target by name, so the backup goes into a fresh private 0700 directory created
    here; the sealed result is published with os.link (never replaces anything) and the directory removed."""
    import shutil
    import tempfile
    tmpd = tempfile.mkdtemp(prefix=".backup.", dir=os.path.dirname(os.path.abspath(dst)))
    try:
        work = os.path.join(tmpd, "backup.sqlite")
        os.close(_open_excl(work))
        env.backup_journal(work)
        seal_db(work)
        os.link(work, dst)                             # FileExistsError if anything took the name
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


def remove_copy(path: str) -> None:
    """Remove an own DB copy together with any sidecar SQLite may have left beside it."""
    for p in (path, path + "-wal", path + "-shm", path + "-journal"):
        if os.path.lexists(p):
            os.remove(p)


def write_bytes(path: str, data: bytes) -> None:
    with os.fdopen(_open_excl(path), "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def real_dir(path: str) -> bool:
    """An existing directory reached without any symbolic link in its path."""
    ap = os.path.abspath(path)
    return os.path.isdir(ap) and os.path.realpath(ap) == ap


# ── export ───────────────────────────────────────────────────────────────────────────────────────────────
class Exporter:
    def __init__(self, env: Env, kind: str, T0: float, root: str, takeover_mono: int):
        assert kind in ("train", "final")
        self.env, self.kind, self.T0, self.root, self.takeover_mono = env, kind, T0, root, takeover_mono
        self.meta: dict = {"kind": kind, "T0": T0, "reads": {}, "steps": []}

    def _step(self, read: dict, name: str, fn) -> None:
        e = self.env
        rec = {"name": name, "boot_id": e.boot_id(), "start_mono": e.mono_ns(), "start_wall": e.wall()}
        try:
            fn()
        finally:
            rec.update(end_mono=e.mono_ns(), end_wall=e.wall())
            self.meta["steps"].append(rec)
        read.setdefault("start_wall", rec["start_wall"])
        read.setdefault("start_mono", rec["start_mono"])
        read["end_wall"], read["end_mono"] = rec["end_wall"], rec["end_mono"]

    def _json(self, sub: str, read: dict, mono_key: str) -> None:
        e = self.env

        def go():
            read[mono_key] = e.mono_ns()               # right before opening the file
            data = e.read_json_once(e.paths["json"])
            try:
                parsed = json.loads(data.decode("utf-8"))
            except ValueError:
                raise Insufficient("json_unparseable")
            need(isinstance(parsed, dict), "json_not_object")
            write_bytes(os.path.join(self.root, sub, "paper_open_positions.json"), data)
        self._step(read, sub + ":json", go)

    def _db(self, sub: str, read: dict, key: str, name: str) -> None:
        e = self.env

        def go():
            dst = os.path.join(self.root, sub, name)
            for attempt in range(1, COPY_ATTEMPTS + 1):
                out = _open_excl(dst)                  # exclusive empty target, held through the whole copy
                try:
                    res = e.copy_db_once(e.paths[key], out)
                    if res.ok:
                        _same_file(out, dst)
                finally:
                    os.close(out)
                if res.ok and quick_check(dst):
                    read.setdefault("copy_attempts", {})[name] = attempt
                    return
                read.setdefault("discarded", []).append({"file": name, "attempt": attempt,
                                                         "reason": res.reason or "quick_check"})
                if os.path.lexists(dst):
                    os.remove(dst)
                if attempt < COPY_ATTEMPTS:
                    e.sleep(1.0)
            raise Insufficient("copy_failed_30_attempts:" + name)
        self._step(read, sub + ":" + name, go)

    def _in_window(self) -> None:
        lo, hi = window(self.kind, self.T0)
        w = self.env.wall()
        need(lo <= w <= hi, "outside_export_window")

    def run(self) -> dict:
        """First automatic attempt only. Returns the status dict also written into meta.json."""
        parent = os.path.dirname(os.path.abspath(self.root))
        if not real_dir(parent):
            return {"status": "refused", "reason": "archive_parent_not_a_real_directory"}
        e = self.env
        reads = 2 if self.kind == "final" else 1
        sizes = (reads * (e.size_of(e.paths["json"]) + e.size_of(e.paths["closes"])) + e.size_of(e.paths["cache"])
                 + e.size_of(e.paths["journal"]))      # every copy this export and its finalize will take
        if e.free_bytes(parent) < 6 * GIB + 3 * sizes:
            return {"status": INSUFFICIENT, "reason": "archive_space"}      # E1: without any write
        try:
            os.mkdir(self.root, 0o700)                 # private and new: an existing root = not the first attempt
        except FileExistsError:
            return {"status": "refused", "reason": "not_the_first_attempt"}
        os.close(_open_excl(os.path.join(self.root, "attempt.started")))
        try:
            status = self._run()
        except Insufficient as exc:
            status = {"status": INSUFFICIENT, "reason": str(exc)}
        self.meta["status"] = status
        write_json_replace(os.path.join(self.root, "meta.json"), self.meta)
        write_manifest(self.root)
        return status

    def _run(self) -> dict:
        e = self.env
        self._in_window()
        for sub in (("R1", "R2") if self.kind == "final" else ("R1",)):
            os.makedirs(os.path.join(self.root, sub))
        r1: dict = {"boot_id": e.boot_id(), "systemctl": e.systemctl()}
        self.meta["reads"]["R1"] = r1
        self._json("R1", r1, "t1_mono")
        self._db("R1", r1, "closes", "paper_open_positions.closes.sqlite")
        self._db("R1", r1, "cache", "cache.sqlite")
        t_last = r1["end_mono"]
        if self.kind == "final":
            earliest = r1["end_mono"] + 3 * MIN_NS
            while e.mono_ns() < earliest:
                e.sleep(min(5.0, (earliest - e.mono_ns()) / NS))
            r2: dict = {"boot_id": e.boot_id(), "systemctl": e.systemctl()}
            self.meta["reads"]["R2"] = r2
            self._json("R2", r2, "start_mono")
            self._db("R2", r2, "closes", "paper_open_positions.closes.sqlite")
            t_last = r2["end_mono"]
            need(r2["end_wall"] <= window(self.kind, self.T0)[1], "read_ended_after_window")
        else:
            dst = os.path.join(self.root, "decision_journal.sqlite")
            jb: dict = {}

            def backup():
                _backup_into(self.env, dst)
            self._step(jb, "journal_backup", backup)
            self.meta["journal_copy"] = jb
            lo, hi = window(self.kind, self.T0)
            need(lo <= r1["start_wall"] and r1["end_wall"] <= hi and lo <= jb["start_wall"]
                 and jb["end_wall"] <= hi, "read_ended_after_window")
        self.meta["t_last_read_mono"] = t_last
        deadline = t_last + DRAIN_WAIT_NS
        while True:
            raw = e.read_dbwatch_log()
            drained = dbwatch_verdict(parse_dbwatch(raw), self.takeover_mono, t_last, e.mono_ns())
            if drained is not None:
                write_bytes(os.path.join(self.root, "dbwatch.log"), raw)
                self.meta["dbwatch"] = {"drained": drained}
                break
            need(e.mono_ns() < deadline, "dbwatch_not_drained_within_5_min")
            e.sleep(1.0)
        return {"status": "archived" if self.kind == "train" else "archived_pending_journal"}


def finalize(env: Env, root: str, T0: float) -> dict:
    """Final export only: verify the sealed archive, then add the decision-journal copy after period_end
    (taken from the archive's own T0) when the journal run of the export boot has an end_kind, and reseal.
    A sibling lock file held with a kernel lock (flock / msvcrt) makes concurrent finalizations deterministic;
    the kernel drops the lock when the holder dies, so a killed finalize never blocks the next one."""
    lock_path = os.path.abspath(root) + ".finalize.lock"
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
                     | getattr(os, "O_NONBLOCK", 0), 0o600)    # non-blocking open: a FIFO never waits
    except OSError:
        return {"status": "refused", "reason": "finalize_lock_unusable"}
    try:
        import stat
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return {"status": "refused", "reason": "finalize_lock_not_a_regular_file"}
        if not _try_lock(fd):
            return {"status": "refused", "reason": "finalize_in_progress"}
        return _finalize(env, root, T0)
    finally:
        os.close(fd)                                   # closing releases the lock; the file itself stays


def _try_lock(fd: int) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _finalize(env: Env, root: str, T0: float) -> dict:
    try:
        verify_manifest(root, FINAL_PENDING)
    except Insufficient as exc:
        return {"status": INSUFFICIENT, "reason": str(exc)}
    with open(os.path.join(root, "meta.json"), "rb") as fh:
        old_meta = fh.read()                           # kept for a rollback, read before any copy exists
    meta = json.loads(old_meta.decode("utf-8"))
    if meta.get("kind") != "final" or meta.get("status", {}).get("status") != "archived_pending_journal":
        return {"status": "refused", "reason": "export_not_archived"}
    if meta.get("T0") != T0:
        return {"status": "refused", "reason": "T0_mismatch"}
    if env.wall() < period_end(meta["T0"]):
        return {"status": "refused", "reason": "before_period_end"}
    dst = os.path.join(root, "decision_journal.sqlite")
    if env.free_bytes(root) < 6 * GIB + 3 * env.size_of(env.paths["journal"]):
        return {"status": INSUFFICIENT, "reason": "archive_space"}
    if os.path.lexists(dst):
        return {"status": "refused", "reason": "journal_copy_exists"}
    try:
        _backup_into(env, dst)                         # cleans only its private dir; publishes last, by link
    except FileExistsError:
        return {"status": "refused", "reason": "journal_copy_exists"}
    except Exception:
        return {"status": INSUFFICIENT, "reason": "journal_copy_failed"}   # nothing of ours under dst
    if not quick_check(dst):
        remove_copy(dst)
        return {"status": INSUFFICIENT, "reason": "journal_copy_quick_check"}
    boot = meta.get("reads", {}).get("R1", {}).get("boot_id")
    from pathlib import Path
    try:
        conn = sqlite3.connect(Path(dst).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            row = conn.execute("SELECT end_kind FROM runs WHERE boot_id=? ORDER BY run_id DESC LIMIT 1",
                               (boot,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        remove_copy(dst)
        return {"status": INSUFFICIENT, "reason": "journal_copy_schema"}
    if row is None or not row[0]:
        remove_copy(dst)
        return {"status": INSUFFICIENT, "reason": "journal_end_kind_missing"}
    meta_path = os.path.join(root, "meta.json")
    meta["status"] = {"status": "archived"}
    meta["journal_copy"] = {"wall": env.wall(), "mono": env.mono_ns(), "end_kind": row[0]}
    meta_written = False
    try:
        write_json_replace(meta_path, meta)            # replaces only at its very end
        meta_written = True
        write_manifest(root)                           # likewise: the old manifest stays until the last step
    except Exception:
        # back to the consistent pending archive: first drop the copy (old manifest matches again), then,
        # only if the new metadata already landed, put the old bytes back
        copy_removed = True
        try:
            remove_copy(dst)
        except Exception:
            copy_removed = False
        if meta_written:
            try:
                import tempfile
                fd, tmp = tempfile.mkstemp(prefix=".tmp.", dir=root)
                with os.fdopen(fd, "wb") as fh:
                    fh.write(old_meta)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, meta_path)
            except Exception:
                return {"status": INSUFFICIENT, "reason": "finalize_rollback_incomplete"}
        if not copy_removed:
            return {"status": INSUFFICIENT, "reason": "finalize_rollback_incomplete"}
        return {"status": INSUFFICIENT, "reason": "finalize_write_failed"}
    return meta["status"]
