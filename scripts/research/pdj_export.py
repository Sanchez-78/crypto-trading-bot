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
HOT_KINDS = ("foreign_db_write", "overflow", "db_replaced", "nlink_changed", "gap")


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
    copy_db_once: Callable[[str, str], CopyResult]       # one watched copy attempt (steps 0-5) to the dst path
    free_bytes: Callable[[str], int]
    size_of: Callable[[str], int]
    read_dbwatch_log: Callable[[], bytes]
    backup_journal: Callable[[str], None]                 # SQLite backup API of the research WAL DB into dst
    paths: Dict[str, str] = field(default_factory=dict)   # json, closes, cache, journal (canonical live paths)


# ── dbwatch log rules (§B Dohled rev. 14/15) ─────────────────────────────────────────────────────────────
def parse_dbwatch(raw: bytes) -> List[dict]:
    out = []
    for line in raw.decode("utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            need(isinstance(rec, dict) and isinstance(rec.get("type"), str), "dbwatch_log_malformed")
            out.append(rec)
    return out


def dbwatch_verdict(records: List[dict], takeover_mono: int, t_last_read_mono: int) -> Optional[dict]:
    """The accepted drained record, or None while it is still missing. Raises Insufficient on any finding.

    - exactly one watcher instance runs since takeover: its start precedes takeover_mono and no later start
      exists (every later start is a gap);
    - heartbeats of that instance are never more than 5 min apart from takeover to the drained record;
    - accepted drained: same instance_nonce and drain_start_mono > t_last_read_mono;
    - any foreign_db_write / overflow / db_replaced / nlink_changed / gap from takeover to it -> INSUFFICIENT."""
    starts = [r for r in records if r["type"] == "start"]
    before = [r for r in starts if isinstance(r.get("mono"), int) and r["mono"] < takeover_mono]
    need(bool(before), "dbwatch_no_start_before_takeover")
    nonce = before[-1].get("instance_nonce")
    need(isinstance(nonce, str) and bool(nonce), "dbwatch_nonce_missing")
    need(not [r for r in starts if isinstance(r.get("mono"), int) and r["mono"] >= takeover_mono],
         "dbwatch_restart_after_takeover")
    drained = next((r for r in records if r["type"] == "drained" and r.get("instance_nonce") == nonce
                    and isinstance(r.get("drain_start_mono"), int) and r["drain_start_mono"] > t_last_read_mono),
                   None)
    if drained is None:
        return None
    upto = drained["drain_start_mono"]
    last_beat = takeover_mono
    for r in records:
        mono = r.get("mono") if r["type"] != "drained" else r.get("drain_end_mono")
        if not isinstance(mono, int) or mono < takeover_mono or mono > upto:
            continue
        if r["type"] == "finding" and r.get("kind") in HOT_KINDS:
            raise Insufficient("dbwatch_" + str(r.get("kind")))
        if r["type"] in ("heartbeat", "drained") and r.get("instance_nonce") == nonce:
            need(mono - last_beat <= 5 * MIN_NS, "dbwatch_heartbeat_gap")
            last_beat = mono
    need(upto - last_beat <= 5 * MIN_NS, "dbwatch_heartbeat_gap")
    return drained


# ── archive helpers ──────────────────────────────────────────────────────────────────────────────────────
def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_manifest(root: str) -> None:
    lines = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name == "manifest.sha256":
                continue
            full = os.path.join(dirpath, name)
            lines.append("%s  %s" % (sha256_file(full), os.path.relpath(full, root).replace("\\", "/")))
    lines.sort(key=lambda l: l.split("  ", 1)[1])
    tmp = os.path.join(root, ".manifest.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, os.path.join(root, "manifest.sha256"))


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


def write_bytes(path: str, data: bytes) -> None:
    with open(path, "xb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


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
                if os.path.exists(dst):
                    os.remove(dst)                     # a discarded attempt never stays in the archive
                res = e.copy_db_once(e.paths[key], dst)
                if res.ok and quick_check(dst):
                    read.setdefault("copy_attempts", {})[name] = attempt
                    return
                read.setdefault("discarded", []).append({"file": name, "attempt": attempt,
                                                         "reason": res.reason or "quick_check"})
                if os.path.exists(dst):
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
        os.makedirs(self.root, exist_ok=True)
        try:
            fd = os.open(os.path.join(self.root, "attempt.started"), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return {"status": "refused", "reason": "not_the_first_attempt"}
        os.close(fd)
        try:
            status = self._run()
        except Insufficient as exc:
            status = {"status": INSUFFICIENT, "reason": str(exc)}
        self.meta["status"] = status
        meta_path = os.path.join(self.root, "meta.json")
        with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.meta, fh, sort_keys=True, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(meta_path + ".tmp", meta_path)
        write_manifest(self.root)
        return status

    def _run(self) -> dict:
        e = self.env
        self._in_window()
        sizes = sum(e.size_of(e.paths[k]) for k in ("json", "closes", "cache"))
        need(e.free_bytes(self.root) >= 6 * GIB + 3 * sizes, "archive_space")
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
            need(r1["end_wall"] <= window(self.kind, self.T0)[1], "read_ended_after_window")
            dst = os.path.join(self.root, "decision_journal.sqlite")
            self.env.backup_journal(dst)
            seal_db(dst)
        self.meta["t_last_read_mono"] = t_last
        deadline = t_last + DRAIN_WAIT_NS
        while True:
            raw = e.read_dbwatch_log()
            drained = dbwatch_verdict(parse_dbwatch(raw), self.takeover_mono, t_last)
            if drained is not None:
                write_bytes(os.path.join(self.root, "dbwatch.log"), raw)
                self.meta["dbwatch"] = {"drained": drained}
                break
            need(e.mono_ns() < deadline, "dbwatch_not_drained_within_5_min")
            e.sleep(1.0)
        return {"status": "archived" if self.kind == "train" else "archived_pending_journal"}


def finalize(env: Env, root: str, T0: float, end_kind: Callable[[], Optional[str]]) -> dict:
    """Final export only: add the decision-journal copy after period_end and a set end_kind, then reseal."""
    with open(os.path.join(root, "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    if meta.get("status", {}).get("status") != "archived_pending_journal":
        return {"status": "refused", "reason": "export_not_archived"}
    if env.wall() < period_end(T0):
        return {"status": "refused", "reason": "before_period_end"}
    if not end_kind():
        return {"status": INSUFFICIENT, "reason": "journal_end_kind_missing"}
    dst = os.path.join(root, "decision_journal.sqlite")
    if os.path.exists(dst):
        return {"status": "refused", "reason": "journal_copy_exists"}
    env.backup_journal(dst)
    seal_db(dst)
    if not quick_check(dst):
        os.remove(dst)
        return {"status": INSUFFICIENT, "reason": "journal_copy_quick_check"}
    meta["status"] = {"status": "archived"}
    meta["journal_copy"] = {"wall": env.wall(), "mono": env.mono_ns()}
    with open(os.path.join(root, "meta.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, sort_keys=True, indent=1)
    os.replace(os.path.join(root, "meta.json.tmp"), os.path.join(root, "meta.json"))
    write_manifest(root)
    return meta["status"]
