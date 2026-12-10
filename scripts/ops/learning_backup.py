"""Verified off-server backup of the PAPER learning stores (Codex decision 2026-12-10,
_workspace/firebase_fixes_20261210/codex_decision_trades_paper_backup.md, bod 2).

  snapshot --root /opt/cryptomaster --out <empty private dir>   (on the server, read-only on the sources)
  verify   --dir <copied set>                                   (anywhere: sha256 vs manifest, restore into an
                                                                  empty temp dir, integrity_check, counts, outcome hash)

Sources are opened only as `file:...?mode=ro` with `PRAGMA query_only=ON`; the copy is made with
sqlite3.Connection.backup() inside one read transaction, so counts and the outcome projection are taken from
the same snapshot as the copy. A set is retried when any source file changes while it is being taken.
read_outcomes() (paper_source_learning) is a pure function of the closed_trades rows it selects plus the
context, so equal OUTCOME_SQL hashes mean equal read_outcomes() results for every context.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

SQLITE_FILES = (                     # (relative path, required)
    ("local_learning_storage/cache.sqlite", True),
    ("data/paper_open_positions.closes.sqlite", True),
    ("runtime/learning.db", False),
)
PLAIN_FILES = (
    ("local_learning_storage/performance_epoch.json", True),
    ("server_local_backups/learning_state_phase1.json", False),
    ("server_local_backups/paper_adaptive_learning_state.json", False),
)
OUTCOME_DB = "local_learning_storage/cache.sqlite"
OUTCOME_SQL = ("SELECT trade_id,symbol,side,regime,tp_sl_profile,entry_ts,exit_ts,pnl_pct,tags_json,learning_source "
               "FROM closed_trades WHERE paper_source='p0_8_plus_evidence_collection' "
               "ORDER BY exit_ts DESC,trade_id DESC")
ATTEMPTS = 5
# Both stores run in rollback-journal mode: our read lock makes a bot writer wait (its timeout is 5 s) and,
# once that writer holds PENDING, new bot readers wait too. Every read transaction is therefore cut at
# LOCK_BUDGET_S: the progress handler interrupts a running query and the stepwise backup stops itself; the
# transaction is released and the whole set is taken again later.
LOCK_BUDGET_S = 2.0
BACKUP_PAGES_PER_STEP = 256


class LockBudgetExceeded(Exception):
    pass


def entry_name(rel: str) -> str:
    return rel.replace("/", "__")


NAME_TO_SOURCE = {entry_name(r): r for r, _req in SQLITE_FILES + PLAIN_FILES}
REQUIRED_NAMES = {entry_name(r) for r, req in SQLITE_FILES + PLAIN_FILES if req}
SQLITE_NAMES = {entry_name(r) for r, _req in SQLITE_FILES}
ALLOWED_NAMES = {entry_name(r) for r, _req in SQLITE_FILES + PLAIN_FILES}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ro_connect(path: Path, timeout: float = 5.0) -> sqlite3.Connection:
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout, isolation_level=None)
    conn.execute("PRAGMA query_only=ON")
    return conn


def table_counts(conn: sqlite3.Connection, deadline: float | None = None) -> dict:
    """Row counts with a VM loop per row (SUM(1)), so the progress handler can interrupt them; a bare
    COUNT(*) runs as one opcode and would never reach the handler."""
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    out = {}
    for n in names:
        if deadline is not None and time.monotonic() > deadline:
            raise LockBudgetExceeded("between_counts")
        out[n] = conn.execute('SELECT COALESCE(SUM(1), 0) FROM "%s"' % n.replace('"', '""')).fetchone()[0]
    return out


def outcome_digest(conn: sqlite3.Connection) -> dict:
    h, n = hashlib.sha256(), 0
    for row in conn.execute(OUTCOME_SQL):
        h.update(json.dumps(row, separators=(",", ":"), allow_nan=True).encode())
        h.update(b"\n")
        n += 1
    return {"rows": n, "sha256": h.hexdigest()}


def file_state(root: Path) -> dict:
    """mtime/size of every source and its journal files; any change during a set means retry."""
    out = {}
    for rel, _req in SQLITE_FILES + PLAIN_FILES:
        for suffix in ("", "-journal", "-wal"):
            try:
                st = (root / (rel + suffix)).stat()      # one stat: a journal may vanish at any moment
            except FileNotFoundError:
                continue
            out[rel + suffix] = (st.st_mtime_ns, st.st_size)
    return out


def copy_sqlite(src: Path, dst: Path, want_outcomes: bool, budget_s: float = LOCK_BUDGET_S) -> dict:
    deadline = time.monotonic() + budget_s
    conn = ro_connect(src, timeout=max(0.0, budget_s))  # waiting for a busy source is part of the budget
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)

    def step_progress(_status, _remaining, _total):
        if time.monotonic() > deadline:
            raise LockBudgetExceeded("backup")
    try:
        conn.execute("BEGIN")                           # one read snapshot for counts, digest and copy
        counts = table_counts(conn, deadline)
        if time.monotonic() > deadline:
            raise LockBudgetExceeded("after_counts")
        digest = outcome_digest(conn) if want_outcomes else None
        if time.monotonic() > deadline:
            raise LockBudgetExceeded("after_digest")
        out = sqlite3.connect(dst)
        try:
            conn.backup(out, pages=BACKUP_PAGES_PER_STEP, progress=step_progress)
        finally:
            out.close()
        if time.monotonic() > deadline:
            raise LockBudgetExceeded("after_copy")
        conn.execute("COMMIT")
    except sqlite3.OperationalError as exc:
        text = str(exc).lower()
        if "interrupt" in text:
            raise LockBudgetExceeded("query") from exc
        if "locked" in text or "busy" in text:            # a writer held the source: retry the set later
            raise LockBudgetExceeded("busy") from exc
        raise
    finally:
        conn.close()                                    # always releases the read lock
    return {"counts": counts, "outcomes": digest}


def check_copy(path: Path, expect: dict) -> None:
    conn = ro_connect(path)
    try:
        ok = conn.execute("PRAGMA integrity_check").fetchall()
        if ok != [("ok",)]:
            raise SystemExit("integrity_check_failed:%s:%s" % (path.name, ok[:3]))
        if table_counts(conn) != expect["counts"]:
            raise SystemExit("count_mismatch:%s" % path.name)
        if expect.get("outcomes") is not None and outcome_digest(conn) != expect["outcomes"]:
            raise SystemExit("outcome_mismatch:%s" % path.name)
    finally:
        conn.close()


def snapshot(root: Path, out: Path) -> dict:
    if any(out.iterdir()):
        raise SystemExit("out_dir_not_empty")
    for attempt in range(1, ATTEMPTS + 1):
        for p in out.iterdir():
            p.unlink()
        before = file_state(root)
        files = {}
        try:
            files = _take_set(root, out)
        except LockBudgetExceeded as exc:
            print("lock budget exceeded (%s), attempt %d" % (exc, attempt), file=sys.stderr)
            time.sleep(5.0)
            continue
        if file_state(root) == before:
            if files[entry_name(OUTCOME_DB)]["outcomes"]["rows"] == 0:
                raise SystemExit("outcome_projection_empty")
            manifest = {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "attempt": attempt,
                        "root": str(root), "outcome_sql": OUTCOME_SQL, "files": files}
            (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
            return manifest
        time.sleep(2.0)                                 # a close or delivery change happened: take the set again
    raise SystemExit("sources_kept_changing_or_lock_budget")


def _take_set(root: Path, out: Path) -> dict:
    files = {}
    for rel, required in SQLITE_FILES + PLAIN_FILES:
        src = root / rel
        if not src.exists():
            if required:
                raise SystemExit("required_source_missing:%s" % rel)
            continue
        dst = out / entry_name(rel)
        if (rel, required) in SQLITE_FILES:
            meta = copy_sqlite(src, dst, rel == OUTCOME_DB)
            check_copy(dst, meta)
        else:
            shutil.copyfile(src, dst)
            meta = {}
        files[dst.name] = {"source": rel, "sha256": sha256(dst), "bytes": dst.stat().st_size, **meta}
    return files


def verify(directory: Path) -> dict:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise SystemExit("manifest_without_files")
    missing, extra = REQUIRED_NAMES - set(files), set(files) - ALLOWED_NAMES
    if missing or extra:
        raise SystemExit("manifest_file_set:missing=%s extra=%s" % (sorted(missing), sorted(extra)))
    for name, meta in files.items():
        if meta.get("source") != NAME_TO_SOURCE[name]:
            raise SystemExit("manifest_bad_source:%s" % name)
        if name in SQLITE_NAMES and not isinstance(meta.get("counts"), dict):
            raise SystemExit("manifest_missing_counts:%s" % name)
        if name == entry_name(OUTCOME_DB) and not (meta.get("outcomes") or {}).get("rows"):
            raise SystemExit("manifest_missing_outcomes")
        if sha256(directory / name) != meta["sha256"]:
            raise SystemExit("sha256_mismatch:%s" % name)
    with tempfile.TemporaryDirectory(prefix="learning_restore_") as tmp:
        for name, meta in files.items():
            target = Path(tmp) / name
            shutil.copyfile(directory / name, target)            # restore into an empty directory
            if sha256(target) != meta["sha256"]:
                raise SystemExit("restored_sha256_mismatch:%s" % name)
            if name in SQLITE_NAMES:
                check_copy(target, meta)
    return {"verified": len(files), "outcome_rows": files[entry_name(OUTCOME_DB)]["outcomes"]["rows"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--root", required=True)
    s.add_argument("--out", required=True)
    v = sub.add_parser("verify")
    v.add_argument("--dir", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "snapshot":
        m = snapshot(Path(a.root), Path(a.out))
        print(json.dumps({"ok": True, "attempt": m["attempt"],
                          "files": {k: (v["bytes"], v["sha256"][:12]) for k, v in m["files"].items()}}))
    else:
        print(json.dumps({"ok": True, **verify(Path(a.dir))}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
