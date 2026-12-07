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
def unloadable(path: str) -> Optional[str]:
    """Compile error of a file the interpreter could never import (so it cannot run at all), else None."""
    try:
        with open(path, "rb") as fh:
            compile(fh.read(), path, "exec", dont_inherit=True)
        return None
    except SyntaxError as exc:
        return "SyntaxError line %s: %s" % (exc.lineno, exc.msg)


def call_name(node: ast.Call) -> Optional[str]:
    return node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)


def check_code(rep: Report, root: str, artifact: Optional[str], artifact_sha: Optional[str]) -> None:
    opens, rde_literals, refs, threads, starters, not_loadable = [], [], [], [], [], {}
    pipe = os.path.join("src", "services", "p0_8_plus_live_pipeline.py")
    pipe_tree = None
    for path in py_files(root):
        rel = os.path.relpath(path, root)
        tree = parse(path)
        if tree is None:
            err = unloadable(path)
            not_loadable[rel] = err or "unreadable"
            continue
        if rel == pipe:
            pipe_tree = tree
        owner = enclosing_functions(tree)
        consts = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign)
                  and isinstance(n.value, ast.Constant) for t in n.targets if isinstance(t, ast.Name)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == RDE:
                rde_literals.append((rel, node.lineno, owner.get(id(node))))
            if isinstance(node, ast.Call):
                name = call_name(node)
                if name == "open_paper_position":
                    reason = next((kw.value for kw in node.keywords if kw.arg == "reason"), None)
                    if reason is None and len(node.args) >= 4:
                        reason = node.args[3]                 # open_paper_position(signal, price, ts, reason, ...)
                    opens.append((rel, node.lineno, owner.get(id(node)), resolve_reason(reason, consts)))
                if name == "Thread":
                    threads.append((rel, node.lineno, owner.get(id(node)), ast.unparse(node)[:200]))
                if name == "start_live_pipeline_thread":
                    starters.append((rel, node.lineno, owner.get(id(node))))
            if isinstance(node, (ast.Name, ast.Attribute)):
                if (node.id if isinstance(node, ast.Name) else node.attr) == "run_live_tick":
                    refs.append((rel, node.lineno, owner.get(id(node))))
    # E4.1: the only call carrying the RDE reason is open_paper_position in run_live_tick, with a literal reason;
    # every other open_paper_position call must not pass that reason
    rde_opens = [o for o in opens if o[3] == RDE]
    unresolved = [o for o in opens if o[3] == UNRESOLVED]
    ok_open = (len(rde_opens) == 1 and rde_opens[0][0] == pipe and rde_opens[0][2] == "run_live_tick"
               and not unresolved and not not_loadable_problem(not_loadable))
    rep.add("E4.1_single_pipeline_open", "PASS" if ok_open else "FAIL", rde_opens=rde_opens,
            all_open_calls=opens, unresolved_reasons=unresolved, rde_literals=rde_literals,
            unloadable_files=not_loadable,
            note="unloadable files cannot be imported by the interpreter (compile error recorded)")
    # E4.2: one start, one Thread(target=_loop) inside start_live_pipeline_thread, _loop drives run_live_tick
    ok_thread, why = thread_linkage(pipe_tree) if pipe_tree is not None else (False, "pipeline_unparsable")
    allowed = {"_run_neural_scheduler", "start_live_pipeline_thread", "start_live_pipeline_thread._loop", None}
    ok_refs = bool(refs) and all(r[0] == pipe and r[2] in allowed for r in refs)
    pipe_threads = [t for t in threads if t[0] == pipe]
    ok = ok_thread and ok_refs and len(starters) == 1 and len(pipe_threads) == 1
    rep.add("E4.2_single_pipeline_thread", "PASS" if ok else "FAIL", linkage=why, run_live_tick_refs=refs,
            pipeline_threads=pipe_threads, thread_starters=starters)
    # E4.3: approved postimage bound to its manifest hash, strict AST shape of the first operation
    if artifact is None or artifact_sha is None:
        rep.add("E4.3_first_statement_marker_postimage", "NOT_VERIFIED", reason="no --artifact/--artifact-sha256")
    else:
        post = os.path.join(artifact, "p0_8_plus_live_pipeline.py")
        import hashlib
        with open(post, "rb") as fh:
            got = hashlib.sha256(fh.read()).hexdigest()
        if got != artifact_sha:
            rep.add("E4.3_first_statement_marker_postimage", "FAIL", reason="postimage hash mismatch", sha256=got)
        else:
            status, ev = first_statement_marker(post)
            rep.add("E4.3_first_statement_marker_postimage", status, sha256=got, **ev)
    installed = os.path.join(root, pipe)
    with open(installed, encoding="utf-8", errors="replace") as fh:
        hooks_installed = "_pdj" in fh.read()
    if hooks_installed:
        status, ev = first_statement_marker(installed)
        rep.add("E4.3b_first_statement_marker_installed", status, **ev)
    else:
        rep.add("E4.3b_first_statement_marker_installed", "PASS", note="hooks not installed yet (phase 4 re-check)")


UNRESOLVED = "<unresolved>"


def resolve_reason(node, consts: dict):
    """Literal reason, a module-level constant of the same file, None when absent; anything else unresolved."""
    if node is None:
        return None
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name) and node.id in consts:
        return consts[node.id]
    return UNRESOLVED


def not_loadable_problem(files: dict) -> bool:
    """Only files with a real compile error are acceptable as 'never loaded'; unreadable ones are not."""
    return any(v == "unreadable" for v in files.values())


def thread_linkage(tree: ast.AST) -> Tuple[bool, str]:
    start = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                  and n.name == "start_live_pipeline_thread"), None)
    if start is None:
        return False, "start_live_pipeline_thread missing"
    loops = [n for n in ast.walk(start) if isinstance(n, ast.FunctionDef) and n.name == "_loop"]
    calls = [n for n in ast.walk(start) if isinstance(n, ast.Call) and call_name(n) == "Thread"]
    if len(loops) != 1 or len(calls) != 1:
        return False, "expected one nested _loop and one Thread"
    target = next((kw.value for kw in calls[0].keywords if kw.arg == "target"), None)
    if not (isinstance(target, ast.Name) and target.id == "_loop"):
        return False, "Thread target is not _loop"
    names = {n.id for n in ast.walk(loops[0]) if isinstance(n, ast.Name)}
    if not names & {"run_live_tick", "_run_neural_scheduler"}:
        return False, "_loop does not drive run_live_tick"
    sched = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_run_neural_scheduler"),
                 None)
    if sched is not None:
        defaults = [ast.unparse(d) for d in sched.args.kw_defaults if d is not None] + \
            [ast.unparse(d) for d in sched.args.defaults]
        if "run_live_tick" not in defaults:
            return False, "scheduler does not default to run_live_tick"
    return True, "one Thread(target=_loop) in start_live_pipeline_thread; _loop drives run_live_tick (both branches)"


def first_statement_marker(path: str) -> Tuple[str, dict]:
    """First operation of run_live_tick (after the docstring) is `if _pdj is not None:` whose first body
    statement is a try whose first statement is the call `_pdj.note_pipeline_tick()`."""
    tree = parse(path)
    if tree is None:
        return "FAIL", {"reason": "unparsable", "path": path}
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_live_tick"), None)
    if fn is None:
        return "FAIL", {"reason": "run_live_tick missing"}
    body = [st for st in fn.body if not (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant)
                                         and isinstance(st.value.value, str))]
    first = body[0] if body else None
    ok = False
    if isinstance(first, ast.If) and ast.unparse(first.test) == "_pdj is not None" and first.body \
            and isinstance(first.body[0], ast.Try) and first.body[0].body:
        call = first.body[0].body[0]
        ok = (isinstance(call, ast.Expr) and isinstance(call.value, ast.Call)
              and ast.unparse(call.value.func) == "_pdj.note_pipeline_tick" and not call.value.args)
    return ("PASS" if ok else "FAIL"), {"first_statement": ast.unparse(first)[:300] if first is not None else ""}


# ── E4.4: settings of the operating connections (static over all loaded files + dynamic effect) ───────
def check_connects_static(rep: Report, root: str) -> None:
    """Every loaded file: any VFS selection, mmap_size or journal_mode statement anywhere is listed with its
    file; a file that also names one of the two DBs must not contain any of them (a non-default setting there
    could reach the DB). Unparsable files are covered by E4.1 (not loadable)."""
    connects, settings, conflicts = [], [], []
    for path in py_files(root):
        rel = os.path.relpath(path, root)
        with open(path, encoding="utf-8", errors="replace") as fh:
            src = fh.read()
        tree = parse(path)
        if tree is None:
            continue
        names_db = any(m in src for m in DB_MARKERS)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and call_name(node) in ("connect", "sqlite3_open_v2", "sqlite3_vfs_register"):
                text = ast.get_source_segment(src, node) or ""
                if call_name(node) != "connect" or "sqlite" in text or getattr(node.func, "value", None) is not None:
                    connects.append((rel, node.lineno, text[:160]))
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                low = node.value.lower()
                for token in ("vfs", "mmap_size", "journal_mode"):
                    if token in low:
                        settings.append((rel, node.lineno, token, node.value[:80]))
                        if names_db:
                            conflicts.append((rel, node.lineno, token, node.value[:80]))
            if isinstance(node, ast.keyword) and node.arg == "vfs":
                settings.append((rel, getattr(node.value, "lineno", 0), "vfs", "keyword"))
                if names_db:
                    conflicts.append((rel, getattr(node.value, "lineno", 0), "vfs", "keyword"))
    rep.add("E4.4a_settings_static", "PASS" if not conflicts else "FAIL", conflicts=conflicts,
            settings_elsewhere=settings, sqlite_calls=connects)


def check_connects_dynamic(rep: Report, main_pid: int, paths: Dict[str, str], window_s: int) -> None:
    """Effective settings of every connection of the running bot, observed on the live process:
    - no mapping of either DB in /proc/<MainPID>/maps (mmap_size 0 for all its connections);
    - no -wal / -shm beside either DB;
    - at least one complete '<db>-journal' create -> delete cycle per DB from MainPID's writes (rollback
      journal in DELETE mode; PERSIST would leave it, TRUNCATE would only shrink it)."""
    import time
    problems, ev = [], {}
    with open("/proc/%d/maps" % main_pid, encoding="utf-8", errors="replace") as fh:
        maps = fh.read()
    for key in ("closes", "cache"):
        p = paths[key]
        if p in maps:
            problems.append("%s_mapped" % key)
        for side in ("-wal", "-shm"):
            if os.path.exists(p + side):
                problems.append("%s%s_present" % (key, side))
    lib = lc._libc()
    fd = lib.inotify_init1(lc.IN_NONBLOCK | lc.IN_CLOEXEC)
    if fd < 0:
        rep.add("E4.4b_settings_effective", "NOT_VERIFIED", reason="inotify_init")
        return
    wds = {}
    try:
        for key in ("closes", "cache"):
            d, name = os.path.split(paths[key])
            wd = lib.inotify_add_watch(fd, d.encode(), lc.IN_CREATE | lc.IN_DELETE | lc.IN_CLOSE_WRITE)
            wds.setdefault(wd, []).append((key, name))
        seen = {k: {"created": 0, "deleted": 0, "close_write_left": 0} for k in ("closes", "cache")}
        deadline = time.monotonic() + window_s
        while time.monotonic() < deadline and not all(v["created"] and v["deleted"] for v in seen.values()):
            for wd, mask, ev_name in lc.read_events(fd):
                for key, name in wds.get(wd, []):
                    if ev_name == name + "-journal":
                        if mask & lc.IN_CREATE:
                            seen[key]["created"] += 1
                        if mask & lc.IN_DELETE:
                            seen[key]["deleted"] += 1
                    if ev_name in (name + "-wal", name + "-shm"):
                        problems.append("%s_wal_activity" % key)
            time.sleep(0.2)
        ev["journal_cycles"] = seen
        ev["window_s"] = window_s
        missing = [k for k, v in seen.items() if not (v["created"] and v["deleted"])]
    finally:
        os.close(fd)
    if problems:
        rep.add("E4.4b_settings_effective", "FAIL", problems=problems, **ev)
    elif missing:
        rep.add("E4.4b_settings_effective", "NOT_VERIFIED", reason="no complete journal cycle observed",
                missing=missing, **ev)
    else:
        rep.add("E4.4b_settings_effective", "PASS", **ev)


# ── E4.5 / E4.6: interpreter and SQLite library of the running bot ──────────────────────────────────────
LIB_PROBE = r"""
import ctypes, json, sqlite3, sys
lib = ctypes.CDLL(sys.argv[1])
lib.sqlite3_open_v2.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_int, ctypes.c_char_p]
lib.sqlite3_file_control.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]
lib.sqlite3_close.argtypes = [ctypes.c_void_p]
def vfsname(path):
    db = ctypes.c_void_p()
    if lib.sqlite3_open_v2(path.encode(), ctypes.byref(db), 1, None) != 0:   # SQLITE_OPEN_READONLY
        return None
    out = ctypes.c_char_p()
    rc = lib.sqlite3_file_control(db, b"main", 12, ctypes.byref(out))         # SQLITE_FCNTL_VFSNAME
    name = out.value.decode() if rc == 0 and out.value else None
    lib.sqlite3_close(db)
    return name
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
    out["vfsname_main"] = vfsname(sys.argv[2])
print(json.dumps(out))
"""


EXE_RE = r"^/usr/bin/python3\.[0-9]+$"
LIB_RE = r"^/usr/lib/x86_64-linux-gnu/libsqlite3\.so\.0(\.[0-9]+)*$"


def trusted_system_file(path: str, pattern: str) -> Tuple[bool, str]:
    """Allowlisted path, root-owned regular file, not writable by group or others (also its directory)."""
    import re
    real = os.path.realpath(path)
    if not re.match(pattern, real):
        return False, "not_allowlisted:" + real
    for p in (real, os.path.dirname(real)):
        st = os.lstat(p)
        if st.st_uid != 0 or st.st_mode & 0o022:
            return False, "not_root_only:" + p
    if not stat.S_ISREG(os.lstat(real).st_mode):
        return False, "not_regular:" + real
    return True, real


def check_runtime(rep: Report, main_pid: int, copies: Dict[str, str]) -> None:
    exe = os.readlink("/proc/%d/exe" % main_pid)
    with open("/proc/%d/maps" % main_pid, encoding="utf-8", errors="replace") as fh:
        libs = sorted({line.split()[-1] for line in fh if "libsqlite3" in line})
    ok_exe, exe_real = trusted_system_file(exe, EXE_RE)
    ok_lib, lib_real = trusted_system_file(libs[0], LIB_RE) if len(libs) == 1 else (False, "library not unique")
    rep.add("E4.5_bot_interpreter_and_library", "PASS" if ok_exe and ok_lib else "FAIL", exe=exe_real,
            libsqlite3=lib_real, mapped=libs)
    if not (ok_exe and ok_lib):
        rep.add("E4.6_sqlite_library", "NOT_VERIFIED", reason="interpreter or library not trusted; not executed")
        return
    exe, libs = exe_real, [lib_real]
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
        if res.get("vfsname_main") != "unix":
            problems.append("vfsname:%s:%s" % (name, res.get("vfsname_main")))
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


def check_proc_and_fanotify(rep: Report, db_dir: str, selftest_wall: float) -> None:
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
    same_fs = os.stat("/tmp").st_dev == os.stat(db_dir).st_dev       # the 3b self-test ran under /tmp
    with open("/proc/uptime", encoding="ascii") as fh:
        uptime = float(fh.read().split()[0])
    import time
    same_boot = time.time() - uptime < selftest_wall
    ok = enabled is True and init_ok is True and same_fs and same_boot
    rep.add("E4.10_fanotify", "PASS" if ok else ("NOT_VERIFIED" if enabled is None else "FAIL"),
            kernel=rel, config_fanotify=enabled, fanotify_init=init_ok, db_fs_equals_selftest_fs=same_fs,
            booted_before_selftest=same_boot,
            selftest_cases=["test_dbwatch_foreign_write (FAN_MODIFY pid = writer, not watcher)",
                            "test_dbwatch_real_mainpid_change (FAN_MODIFY pid = declared MainPID)",
                            "test_dbwatch_writer_crash_under_alias (inode mark, alias name)"],
            selftest="_workspace/2026-12-07_pdj_phase3b_server_selftest.md")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="E4 read-only checks")
    ap.add_argument("--root", default="/opt/cryptomaster")
    ap.add_argument("--artifact")
    ap.add_argument("--artifact-sha256", help="postimage hash from artifact/MANIFEST.sha256")
    ap.add_argument("--journal-window", type=int, default=2700, help="seconds to observe journal cycles")
    ap.add_argument("--selftest-wall", type=float, required=True, help="unix time of the 3b self-test run")
    ap.add_argument("--unit", default="cryptomaster")
    args = ap.parse_args(argv)
    rep = Report()
    svc = lc.systemctl_show(args.unit)
    main_pid = svc["MainPID"]
    cwd = os.readlink("/proc/%d/cwd" % main_pid)
    paths = lc.live_paths(main_pid)
    work = tempfile.mkdtemp(prefix="pdj_e4_", dir="/tmp")
    try:
        check_code(rep, args.root, args.artifact, args.artifact_sha256)
        check_connects_static(rep, args.root)
        check_files(rep, paths, cwd)
        copies = consistent_copies(rep, paths, main_pid, work)
        check_runtime(rep, main_pid, copies)
        check_proc_and_fanotify(rep, os.path.dirname(paths["closes"]), args.selftest_wall)
        check_connects_dynamic(rep, main_pid, paths, args.journal_window)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    after = lc.systemctl_show(args.unit)
    rep.add("E4.0_service_unchanged", "PASS" if after == svc else "FAIL", before=svc, after=after)
    print(json.dumps({"verdict": rep.verdict(), "items": rep.items}, sort_keys=True, indent=1, default=str))
    return 0 if rep.verdict() == "E4_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
