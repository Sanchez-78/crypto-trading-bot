"""E4 read-only checks of the server state (design rev. 16 §E4; Codex phase-3c protocol, item 2). Linux, root.

Nothing here writes outside a private mktemp directory under /tmp (the consistent DB copies), which is
removed at the end. Every item is PASS, FAIL or NOT_VERIFIED; the overall verdict is E4_PASS only when
every item is PASS (a missing proof blocks E4 and therefore E2).

  python3 -I pdj_e4.py --root /opt/cryptomaster [--artifact <dir with the approved postimage>] [--unit cryptomaster]
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # works under python3 -I

import ast           # noqa: E402
import json          # noqa: E402
import shutil        # noqa: E402
import stat          # noqa: E402
import subprocess    # noqa: E402
import tempfile      # noqa: E402
from typing import Dict, List, Optional, Tuple   # noqa: E402

import pdj_dbwatch as dw       # noqa: E402
import pdj_linux_copy as lc    # noqa: E402

RDE = "P0_8_PLUS_EVIDENCE_COLLECTION"
SKIP_DIRS = {".git", "venv", ".venv", "__pycache__", "node_modules", "tests", "_workspace"}
ATOMIC = ("ENABLE_ATOMIC_WRITE", "ENABLE_BATCH_ATOMIC_WRITE")
DB_MARKERS = ("cache.sqlite", "closes.sqlite", "LOCAL_DB_PATH", "_paper_close_journal", "PaperCloseJournal")


class Report:
    def __init__(self):
        self.items: Dict[str, dict] = {}

    def add(self, name: str, status: str, **evidence) -> None:
        assert status in ("PASS", "FAIL", "NOT_VERIFIED")
        self.items[name] = {"status": status, **evidence}

    def verdict(self) -> str:
        return "E4_PASS" if self.items and all(v["status"] == "PASS" for v in self.items.values()) else "E4_FAIL"


LOADED_DIRS = ("src", "bot2")      # what start.py (cwd /opt/cryptomaster) can import; release copies are not


def py_files(root: str) -> List[str]:
    """Python files the running bot can load: top-level modules plus src/ and bot2/ (no hidden dirs such as
    the old .release-* copies, no tests, no virtualenvs)."""
    out = [os.path.join(root, f) for f in os.listdir(root) if f.endswith(".py")]
    for top in LOADED_DIRS:
        for dirpath, dirs, files in os.walk(os.path.join(root, top)):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            out += [os.path.join(dirpath, f) for f in files if f.endswith(".py")]
    return sorted(out)


def parse(path: str) -> Optional[ast.AST]:
    try:
        with open(path, "rb") as fh:
            return ast.parse(fh.read(), filename=path)
    except (SyntaxError, ValueError, OSError):
        return None


def enclosing_functions(tree: ast.AST) -> Dict[int, str]:
    """id(node) -> dotted chain of enclosing functions (outermost first), e.g. 'start_live_pipeline_thread._loop'."""
    owner: Dict[int, str] = {}

    def visit(node, chain):
        for child in ast.iter_child_nodes(node):
            sub = chain + [child.name] if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else chain
            owner[id(child)] = ".".join(sub) if sub else None
            visit(child, sub)
    visit(tree, [])
    return owner


# ── E4.1 / E4.2 / E4.3: code paths ──────────────────────────────────────────────────────────────────────
def check_code(rep: Report, root: str, artifact: Optional[str]) -> None:
    opens, refs, threads, starters, unparsed = [], [], [], [], []
    for path in py_files(root):
        tree = parse(path)
        rel = os.path.relpath(path, root)
        if tree is None:
            unparsed.append(rel)
            continue
        owner = enclosing_functions(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "reason" and isinstance(kw.value, ast.Constant) and kw.value.value == RDE:
                        opens.append((rel, node.lineno, owner.get(id(node))))
                fname = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
                if fname == "Thread":
                    for kw in node.keywords:
                        if kw.arg == "name" and isinstance(kw.value, ast.Constant) and \
                                "p0-8-plus-live-pipeline" in str(kw.value.value):
                            threads.append((rel, node.lineno, owner.get(id(node))))
                if fname == "start_live_pipeline_thread":
                    starters.append((rel, node.lineno, owner.get(id(node))))
            if isinstance(node, (ast.Name, ast.Attribute)):
                ident = node.id if isinstance(node, ast.Name) else node.attr
                if ident == "run_live_tick":
                    refs.append((rel, node.lineno, owner.get(id(node))))
    pipe = os.path.join("src", "services", "p0_8_plus_live_pipeline.py")
    ok_open = len(opens) == 1 and opens[0][0] == pipe and opens[0][2] == "run_live_tick"
    rep.add("E4.1_single_pipeline_open", "PASS" if ok_open else "FAIL", opens=opens, unparsed=unparsed)
    allowed = {"_run_neural_scheduler", "start_live_pipeline_thread", "start_live_pipeline_thread._loop", None}
    ok_refs = bool(refs) and all(r[0] == pipe and r[2] in allowed for r in refs)
    ok_thread = len(threads) == 1 and threads[0][0] == pipe
    ok_start = len(starters) == 1
    rep.add("E4.2_single_pipeline_thread", "PASS" if (ok_refs and ok_thread and ok_start) else "FAIL",
            run_live_tick_refs=refs, threads=threads, thread_starters=starters)
    if artifact is None:
        rep.add("E4.3_first_statement_marker_postimage", "NOT_VERIFIED", reason="no --artifact given")
    else:
        status, ev = first_statement_marker(os.path.join(artifact, "p0_8_plus_live_pipeline.py"))
        rep.add("E4.3_first_statement_marker_postimage", status, **ev)
    installed = os.path.join(root, pipe)
    with open(installed, encoding="utf-8", errors="replace") as fh:
        hooks_installed = "_pdj" in fh.read()
    if hooks_installed:
        status, ev = first_statement_marker(installed)
        rep.add("E4.3b_first_statement_marker_installed", status, **ev)
    else:
        rep.add("E4.3b_first_statement_marker_installed", "PASS", note="hooks not installed yet (phase 4 re-check)")


def first_statement_marker(path: str) -> Tuple[str, dict]:
    tree = parse(path)
    if tree is None:
        return "FAIL", {"reason": "unparsable", "path": path}
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_live_tick"), None)
    if fn is None:
        return "FAIL", {"reason": "run_live_tick missing"}
    body = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)
                                       and isinstance(s.value.value, str))]
    first = ast.unparse(body[0]) if body else ""
    ok = "note_pipeline_tick" in first and "open_paper_position" not in first
    return ("PASS" if ok else "FAIL"), {"first_statement": first[:300]}


# ── E4.4: every sqlite3.connect touching the two DBs ────────────────────────────────────────────────────
def check_connects(rep: Report, root: str) -> None:
    found, bad = [], []
    for path in py_files(root):
        with open(path, encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        if not any(m in src for m in DB_MARKERS):
            continue
        tree = parse(path)
        if tree is None:
            bad.append((os.path.relpath(path, root), 0, "unparsable"))
            continue
        rel = os.path.relpath(path, root)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "connect" \
                    and getattr(node.func.value, "id", None) == "sqlite3":
                text = ast.get_source_segment(src, node) or ""
                found.append((rel, node.lineno, text[:160]))
                if any(kw.arg == "vfs" for kw in node.keywords) or "vfs=" in text:
                    bad.append((rel, node.lineno, "vfs_switch"))
        low = src.lower()
        for token in ("mmap_size", "journal_mode"):
            i = low.find(token)
            while i >= 0:
                line = src.count("\n", 0, i) + 1
                snippet = src[i:i + 40].replace("\n", " ")
                if token == "mmap_size" and "=0" not in snippet.replace(" ", ""):
                    bad.append((rel, line, "mmap_size:" + snippet))
                if token == "journal_mode" and "delete" not in snippet.lower():
                    bad.append((rel, line, "journal_mode:" + snippet))
                i = low.find(token, i + 1)
    rep.add("E4.4_db_connections", "PASS" if found and not bad else "FAIL", connects=found, problems=bad)


# ── E4.5 / E4.6: interpreter and SQLite library of the running bot ──────────────────────────────────────
LIB_PROBE = r"""
import ctypes, json, sqlite3, sys
lib = ctypes.CDLL(sys.argv[1])
class VFS(ctypes.Structure):
    _fields_ = [("iVersion", ctypes.c_int), ("szOsFile", ctypes.c_int), ("mxPathname", ctypes.c_int),
                ("pNext", ctypes.c_void_p), ("zName", ctypes.c_char_p)]
lib.sqlite3_vfs_find.restype = ctypes.POINTER(VFS)
lib.sqlite3_vfs_find.argtypes = [ctypes.c_char_p]
lib.sqlite3_libversion.restype = ctypes.c_char_p
c = sqlite3.connect(":memory:")
opts = [r[0] for r in c.execute("PRAGMA compile_options")]
out = {"python": sys.version.split()[0], "sqlite_version": sqlite3.sqlite_version,
       "lib_version": lib.sqlite3_libversion().decode(), "compile_options": opts,
       "default_vfs": lib.sqlite3_vfs_find(None).contents.zName.decode()}
if len(sys.argv) > 2:
    f = sqlite3.connect(sys.argv[2])
    out["mmap_size_new_connection"] = f.execute("PRAGMA mmap_size").fetchone()[0]
    out["journal_mode_copy"] = f.execute("PRAGMA journal_mode").fetchone()[0]
    f.close()
print(json.dumps(out))
"""


def check_runtime(rep: Report, main_pid: int, copies: Dict[str, str]) -> None:
    exe = os.readlink("/proc/%d/exe" % main_pid)
    with open("/proc/%d/maps" % main_pid, encoding="utf-8", errors="replace") as fh:
        libs = sorted({line.split()[-1] for line in fh if "libsqlite3" in line})
    ok_lib = len(libs) == 1
    rep.add("E4.5_bot_interpreter_and_library", "PASS" if ok_lib else "FAIL", exe=exe, libsqlite3=libs)
    if not ok_lib:
        rep.add("E4.6_sqlite_library", "NOT_VERIFIED", reason="library not unique")
        return
    results = {}
    for name, copy in (copies.items() or [("none", None)]):
        args = [exe, "-I", "-c", LIB_PROBE, libs[0]] + ([copy] if copy else [])
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            rep.add("E4.6_sqlite_library", "FAIL", reason="probe failed", stderr=r.stderr[-400:])
            return
        results[name] = json.loads(r.stdout)
    first = next(iter(results.values()))
    atomic = [o for o in first["compile_options"] if any(a in o for a in ATOMIC)]
    problems = []
    if atomic:
        problems.append("atomic_write_options:%s" % atomic)
    if first["default_vfs"] != "unix":
        problems.append("default_vfs:%s" % first["default_vfs"])
    if first["sqlite_version"] != first["lib_version"]:
        problems.append("python_module_and_mapped_library_differ")
    for name, res in results.items():
        if name == "none":
            continue
        if res.get("mmap_size_new_connection") != 0:
            problems.append("mmap_size:%s:%s" % (name, res.get("mmap_size_new_connection")))
        if res.get("journal_mode_copy") != "delete":
            problems.append("journal_mode:%s:%s" % (name, res.get("journal_mode_copy")))
    status = "PASS" if not problems and copies else ("NOT_VERIFIED" if not copies else "FAIL")
    rep.add("E4.6_sqlite_library", status, results=results, problems=problems)


# ── E4.7 / E4.8 / E4.9 / E4.10: files, consistent copies, /proc, fanotify ──────────────────────────────
def check_files(rep: Report, paths: Dict[str, str], cwd: str) -> None:
    problems, ev = [], {}
    if os.path.realpath(cwd) != cwd:
        problems.append("working_directory_not_canonical")
    for key in ("closes", "cache"):
        p = paths[key]
        try:
            lc.canonical(p)
        except lc.Fail as exc:
            problems.append("%s:%s" % (key, exc))
        st = os.lstat(p)
        fs = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "-T", p], capture_output=True, text=True,
                            timeout=30).stdout.strip()
        ev[key] = {"path": p, "fstype": fs, "regular": stat.S_ISREG(st.st_mode), "nlink": st.st_nlink}
        if fs != "ext4" or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            problems.append("%s:fs_or_file" % key)
    rep.add("E4.7_db_files_canonical_ext4", "PASS" if not problems else "FAIL", files=ev, problems=problems)


def consistent_copies(rep: Report, paths: Dict[str, str], main_pid: int, work: str) -> Dict[str, str]:
    copies, ev = {}, {}
    import time
    for key in ("closes", "cache"):
        p = paths[key]
        st = os.stat(p)
        dst = os.path.join(work, key + ".sqlite")
        reasons = []
        for attempt in range(1, 31):                  # the exporter's retry budget (30 x 1 s)
            if os.path.lexists(dst):
                os.remove(dst)
            fd = os.open(dst, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            try:
                res = lc.copy_once(p, fd, {main_pid}, (st.st_dev, st.st_ino))
            finally:
                os.close(fd)
            if res.ok:
                copies[key] = dst
                break
            reasons.append(res.reason)
            time.sleep(1.0)
        ev[key] = {"ok": key in copies, "attempts": len(reasons) + (1 if key in copies else 0),
                   "discarded": reasons}
        try:
            ev[key + "_holders"] = sorted(lc.holders((st.st_dev, st.st_ino)))
        except lc.Fail as exc:
            ev[key + "_holders"] = "scan_failed:%s" % exc
    status = "PASS" if len(copies) == 2 else "NOT_VERIFIED"
    rep.add("E4.8_consistent_copies", status, attempts=ev, main_pid=main_pid)
    return copies


def check_proc_and_fanotify(rep: Report) -> None:
    try:
        lc.holders((0, 0))
        rep.add("E4.9_proc_fd_access", "PASS")
    except lc.Fail as exc:
        rep.add("E4.9_proc_fd_access", "FAIL", reason=str(exc))
    rel = os.uname().release
    cfg = "/boot/config-%s" % rel
    try:
        with open(cfg, encoding="utf-8") as fh:
            enabled = any(line.strip() == "CONFIG_FANOTIFY=y" for line in fh)
    except OSError:
        enabled = None
    try:
        fan = dw.Fanotify()
        os.close(fan.fd)
        init_ok = True
    except Exception as exc:                      # noqa: BLE001
        init_ok = "%s" % exc
    ok = enabled is True and init_ok is True
    rep.add("E4.10_fanotify", "PASS" if ok else ("NOT_VERIFIED" if enabled is None else "FAIL"),
            kernel=rel, config_fanotify=enabled, fanotify_init=init_ok,
            selftest="_workspace/2026-12-07_pdj_phase3b_server_selftest.md (FAN_MODIFY with PID, same host)")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="E4 read-only checks")
    ap.add_argument("--root", default="/opt/cryptomaster")
    ap.add_argument("--artifact")
    ap.add_argument("--unit", default="cryptomaster")
    args = ap.parse_args(argv)
    rep = Report()
    svc = lc.systemctl_show(args.unit)
    main_pid = svc["MainPID"]
    cwd = os.readlink("/proc/%d/cwd" % main_pid)
    paths = lc.live_paths(main_pid)
    work = tempfile.mkdtemp(prefix="pdj_e4_", dir="/tmp")
    try:
        check_code(rep, args.root, args.artifact)
        check_connects(rep, args.root)
        check_files(rep, paths, cwd)
        copies = consistent_copies(rep, paths, main_pid, work)
        check_runtime(rep, main_pid, copies)
        check_proc_and_fanotify(rep)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    after = lc.systemctl_show(args.unit)
    rep.add("E4.0_service_unchanged", "PASS" if after == svc else "FAIL", before=svc, after=after)
    print(json.dumps({"verdict": rep.verdict(), "items": rep.items}, sort_keys=True, indent=1, default=str))
    return 0 if rep.verdict() == "E4_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
