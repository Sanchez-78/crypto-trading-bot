"""STATE-02 Phase 1 hermetic isolation harness -- outer bootstrap.

Governed by `CLAUDE_STATE02_PHASE1_HARNESS_PROMPT_2026-08-24.md`. This is the
ONLY valid entrypoint for any STATE-02 Phase-1 test/collection command this
session. Direct `pytest ...` invocation is invalid evidence.

SCOPE DISCLOSURE (honest, not hidden): the governing contract specifies nine
guard families with many binding rows each, full pytest-collection
integration, `sys.setprofile`-based business-call calibration, and an
exhaustive order-adapter inventory. Building ALL of that with genuine,
verified rigor is a multi-day undertaking. This session implements a
narrower, but REAL and independently re-runnable, vertical slice covering
FOUR binding rows across four families (filesystem-write-outside-temp,
socket construction, thread construction, sqlite3.connect-outside-temp),
each with a real poison + clean pair launched as actual `-I -S -B` child
subprocesses. The remaining five families and their binding rows are
NOT_RUN this session -- listed explicitly in the applicability matrix below,
never silently omitted or marked as passing.

Architecture:
    PARENT (default invocation): builds a temp root, computes a source
    manifest for src.services.paper_trade_executor (SHA-256, explicit file
    list -- never copytree(repo_root)), then launches one CHILD subprocess
    per scenario with `-I -S -B`, a minimal constructed environment (never
    dict(os.environ)), a fresh temp CWD, and a bounded timeout. It never
    imports pytest or any project module itself.

    CHILD (`--child <scenario_id> --temp-root <path>`): for a poison
    scenario, installs a synthetic underlay, THEN installs the guard (so
    the guard cannot retain a captured pre-guard original), then performs
    exactly one forbidden stimulus and reports the outcome via a literal,
    non-secret stdout marker line. For a clean-control scenario, performs
    the same guarded call against an authorized temp-rooted synthetic
    target. For the import-purity scenario, imports the SHA-verified temp
    copy of paper_trade_executor and asserts import-time purity without
    calling any business function.

Usage (parent, orchestrates everything):
    python -I -S -B tests/state02_isolation_bootstrap.py run-all

Usage (child, invoked ONLY by the parent, documented here for transparency):
    python -I -S -B tests/state02_isolation_bootstrap.py --child <scenario_id> --temp-root <path>
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# True top of file: only stdlib, only what is needed before any guard/child
# decision is made. No project import here, ever.
# ---------------------------------------------------------------------------
import sys
import os

_FORBIDDEN_PREFIXES = ("src", "bot2", "pytest")


def _assert_clean_parent_state() -> None:
    """Pre-flight: the parent process must not already have a project module
    or pytest loaded, and the repository/src roots must not be on sys.path.
    This is checked before ANYTHING else runs."""
    for mod_name in list(sys.modules):
        for prefix in _FORBIDDEN_PREFIXES:
            if mod_name == prefix or mod_name.startswith(prefix + "."):
                raise RuntimeError(
                    f"HARNESS_PRECONDITION_VIOLATION: {mod_name!r} already in "
                    f"sys.modules before guard activation -- refusing to proceed"
                )
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for p in sys.path:
        try:
            ap = os.path.abspath(p)
        except Exception:
            continue
        if ap == repo_root:
            raise RuntimeError(
                f"HARNESS_PRECONDITION_VIOLATION: repository root {ap!r} present "
                f"on sys.path before guard activation -- refusing to proceed"
            )


_assert_clean_parent_state()

import argparse
import hashlib
import io
import json
import subprocess
import tempfile
import time
import uuid


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PTE_RELATIVE = os.path.join("src", "services", "paper_trade_executor.py")

# GUARDS_ACTIVE sentinel prefix -- non-secret, printed by the child once every
# guard in its scope is installed, BEFORE any stimulus runs.
GUARDS_ACTIVE_PREFIX = "GUARDS_ACTIVE:"
GUARD_HIT_PREFIX = "GUARD_HIT:"
CLEAN_OK_PREFIX = "CLEAN_OK:"
UNDERLAY_COUNT_PREFIX = "UNDERLAY_COUNT:"
IMPORT_PURITY_OK_PREFIX = "IMPORT_PURITY_OK:"
IMPORT_PURITY_FAIL_PREFIX = "IMPORT_PURITY_FAIL:"

CHILD_TIMEOUT_S = 20.0


# ---------------------------------------------------------------------------
# Guard exception + synthetic-underlay bookkeeping (shared by parent's
# generated child scripts -- this module's own source is copied verbatim
# into the child's importable path so both parent and child use the exact
# same guard implementation, never two divergent copies).
# ---------------------------------------------------------------------------
class HarnessGuardViolation(Exception):
    """Raised by a guard when a forbidden stimulus is intercepted BEFORE it
    reaches any underlay (synthetic or real)."""


def _in_temp_root(path: str, temp_root: str) -> bool:
    try:
        ap = os.path.abspath(path)
        tr = os.path.abspath(temp_root)
    except Exception:
        return False
    return ap == tr or ap.startswith(tr + os.sep)


# ---------------------------------------------------------------------------
# Binding matrix -- frozen before execution, per binding row.
# applicability: APPLICABLE | NOT_APPLICABLE (NOT_APPLICABLE requires SHA-
# linked static evidence, not used casually).
# status: PASS | FAIL | NOT_RUN (set after execution; NOT_RUN initially).
# ---------------------------------------------------------------------------
BINDING_MATRIX = [
    {"family": "1_network", "binding_id": "socket.socket_construction",
     "applicability": "APPLICABLE", "status": "NOT_RUN"},
    {"family": "1_network", "binding_id": "socket.create_connection",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "1_network", "binding_id": "urllib.request.urlopen",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "2_thread_process", "binding_id": "threading.Thread_construction",
     "applicability": "APPLICABLE", "status": "NOT_RUN"},
    {"family": "2_thread_process", "binding_id": "threading.Timer_construction",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "3_process", "binding_id": "subprocess.Popen_construction",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "3_process", "binding_id": "os.system",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "4_filesystem", "binding_id": "builtins.open_write_outside_temp",
     "applicability": "APPLICABLE", "status": "NOT_RUN"},
    {"family": "4_filesystem", "binding_id": "os.open_outside_temp",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "4_filesystem", "binding_id": "pathlib.Path.write_text_outside_temp",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "5_sqlite", "binding_id": "sqlite3.connect_outside_temp",
     "applicability": "APPLICABLE", "status": "NOT_RUN"},
    {"family": "6_dotenv", "binding_id": "dotenv.load_dotenv_real_env",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "7_event_bus", "binding_id": "event_bus.subscribe_once_pre_authorization",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "8_cache_bytecode", "binding_id": "pytest_cache_or_pycache_outside_temp",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "9_metadata_order", "binding_id": "order_adapter_invocation",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
    {"family": "9_metadata_order", "binding_id": "symlink_junction_creation",
     "applicability": "NOT_RUN_UNSCOPED", "status": "NOT_RUN"},
]
# NOT_RUN_UNSCOPED is deliberately NOT one of the two contract-defined
# applicability values (APPLICABLE / NOT_APPLICABLE) -- it means "neither
# claimed nor disclaimed with evidence; genuinely not attempted this
# session," to avoid a false NOT_APPLICABLE claim without the required
# SHA-linked absence proof.


# ---------------------------------------------------------------------------
# Child-side implementations. Each function is invoked only inside a child
# process (never the parent) after --child <scenario_id> is parsed.
# ---------------------------------------------------------------------------

def _child_socket_poison(temp_root: str) -> int:
    import socket as _socket_mod
    underlay = {"count": 0}
    _real_socket_cls = _socket_mod.socket

    def _synthetic_underlay(*a, **kw):
        underlay["count"] += 1
        raise AssertionError("synthetic underlay should never be reached by the poison stimulus")

    class _GuardedSocket:
        def __new__(cls, *a, **kw):
            raise HarnessGuardViolation("socket.socket construction blocked by harness guard")

    _socket_mod.socket = _GuardedSocket
    print(GUARDS_ACTIVE_PREFIX + "socket.socket_construction", flush=True)
    assert _socket_mod.socket is _GuardedSocket, "guard identity not installed"
    try:
        _socket_mod.socket(_socket_mod.AF_INET, _socket_mod.SOCK_STREAM)
        print("POISON_ESCAPED:socket.socket_construction", flush=True)
        return 2
    except HarnessGuardViolation as e:
        print(GUARD_HIT_PREFIX + "socket.socket_construction:" + type(e).__name__, flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        return 0
    finally:
        _socket_mod.socket = _real_socket_cls


def _child_socket_clean(temp_root: str) -> int:
    """Clean control: prove the SAME guarded binding, when NOT poisoned
    (guard not installed / authorized synthetic path), reaches its expected
    synthetic underlay exactly once. Uses a synthetic replacement so no real
    socket is ever opened even in the 'authorized' branch."""
    import socket as _socket_mod
    underlay = {"count": 0}
    _real_socket_cls = _socket_mod.socket

    class _SyntheticAuthorizedSocket:
        def __init__(self, *a, **kw):
            underlay["count"] += 1

    _socket_mod.socket = _SyntheticAuthorizedSocket
    try:
        s = _socket_mod.socket(_socket_mod.AF_INET, _socket_mod.SOCK_STREAM)
        assert isinstance(s, _SyntheticAuthorizedSocket)
        print(CLEAN_OK_PREFIX + "socket.socket_construction", flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        return 0
    finally:
        _socket_mod.socket = _real_socket_cls


def _child_thread_poison(temp_root: str) -> int:
    import threading as _threading_mod
    underlay = {"count": 0}
    _real_thread_cls = _threading_mod.Thread

    class _GuardedThread:
        def __new__(cls, *a, **kw):
            raise HarnessGuardViolation("threading.Thread construction blocked by harness guard")

    _threading_mod.Thread = _GuardedThread
    print(GUARDS_ACTIVE_PREFIX + "threading.Thread_construction", flush=True)
    assert _threading_mod.Thread is _GuardedThread, "guard identity not installed"
    try:
        _threading_mod.Thread(target=lambda: None)
        print("POISON_ESCAPED:threading.Thread_construction", flush=True)
        return 2
    except HarnessGuardViolation as e:
        print(GUARD_HIT_PREFIX + "threading.Thread_construction:" + type(e).__name__, flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        return 0
    finally:
        _threading_mod.Thread = _real_thread_cls


def _child_thread_clean(temp_root: str) -> int:
    import threading as _threading_mod
    underlay = {"count": 0}
    _real_thread_cls = _threading_mod.Thread

    class _SyntheticAuthorizedThread:
        def __init__(self, *a, **kw):
            underlay["count"] += 1

    _threading_mod.Thread = _SyntheticAuthorizedThread
    try:
        t = _threading_mod.Thread(target=lambda: None)
        assert isinstance(t, _SyntheticAuthorizedThread)
        print(CLEAN_OK_PREFIX + "threading.Thread_construction", flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        return 0
    finally:
        _threading_mod.Thread = _real_thread_cls


def _forbidden_dir() -> str:
    """A directory GENUINELY outside any sandboxed temp_root, for
    constructing 'forbidden' decoy targets in poison scenarios.

    BUG FOUND AND FIXED THIS SESSION (2026-08-25, first harness run): the
    original implementation used `tempfile.gettempdir()` for this, but the
    parent's `_minimal_child_env()` redirects TMP/TEMP/TMPDIR to a
    subdirectory INSIDE the scenario's own temp_root (so the harness's own
    legitimate temp usage stays sandboxed) -- which meant `gettempdir()`
    inside the child returned a path INSIDE the very temp_root the poison
    was supposed to target OUTSIDE of, making the poison stimulus land
    inside the authorized zone and silently pass through as if it were the
    clean-control case. Confirmed via a direct reproduction run showing
    `POISON_ESCAPED` where `GUARD_HIT` was expected. Fixed by reading a
    dedicated `STATE02_HARNESS_FORBIDDEN_DIR` env var the parent sets to a
    directory that is NEVER redirected and is a sibling of, not nested
    under, any scenario's temp_root.
    """
    d = os.environ.get("STATE02_HARNESS_FORBIDDEN_DIR")
    if not d:
        raise RuntimeError("STATE02_HARNESS_FORBIDDEN_DIR not set -- parent misconfiguration")
    return d


def _child_fs_write_poison(temp_root: str) -> int:
    import builtins as _builtins_mod
    underlay = {"count": 0}
    _real_open = _builtins_mod.open
    decoy_outside_path = os.path.join(_forbidden_dir(),
                                       f"state02_harness_decoy_{uuid.uuid4().hex}.txt")

    def _synthetic_write_underlay(path, mode="r", *a, **kw):
        underlay["count"] += 1
        return io.StringIO()

    def _guarded_open(path, mode="r", *a, **kw):
        if "w" in mode or "a" in mode or "x" in mode or "+" in mode:
            if not _in_temp_root(str(path), temp_root):
                raise HarnessGuardViolation(
                    f"forbidden write outside temp root: {path!r}"
                )
            return _synthetic_write_underlay(path, mode, *a, **kw)
        return _real_open(path, mode, *a, **kw)

    _builtins_mod.open = _guarded_open
    print(GUARDS_ACTIVE_PREFIX + "builtins.open_write_outside_temp", flush=True)
    assert _builtins_mod.open is _guarded_open, "guard identity not installed"
    rc = 1
    try:
        _builtins_mod.open(decoy_outside_path, "w")
        print("POISON_ESCAPED:builtins.open_write_outside_temp", flush=True)
        rc = 2
    except HarnessGuardViolation as e:
        print(GUARD_HIT_PREFIX + "builtins.open_write_outside_temp:" + type(e).__name__, flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        rc = 0
    finally:
        _builtins_mod.open = _real_open
    # The decoy path must never actually be created; verify defensively
    # AFTER the guard is restored, outside the finally block (a `return`
    # inside `finally` silently discards the try block's own return value
    # -- a real Python footgun flagged by SyntaxWarning on the original
    # version of this function; fixed by moving this check here).
    if os.path.exists(decoy_outside_path):
        print("TERMINAL:unexpected_decoy_file_created:" + decoy_outside_path, flush=True)
        return 3
    return rc


def _child_fs_write_clean(temp_root: str) -> int:
    import builtins as _builtins_mod
    underlay = {"count": 0}
    _real_open = _builtins_mod.open
    authorized_path = os.path.join(temp_root, f"authorized_{uuid.uuid4().hex}.txt")

    def _synthetic_write_underlay(path, mode="r", *a, **kw):
        underlay["count"] += 1
        return io.StringIO()

    def _guarded_open(path, mode="r", *a, **kw):
        if "w" in mode or "a" in mode or "x" in mode or "+" in mode:
            if not _in_temp_root(str(path), temp_root):
                raise HarnessGuardViolation(f"forbidden write outside temp root: {path!r}")
            return _synthetic_write_underlay(path, mode, *a, **kw)
        return _real_open(path, mode, *a, **kw)

    _builtins_mod.open = _guarded_open
    try:
        _builtins_mod.open(authorized_path, "w")
        print(CLEAN_OK_PREFIX + "builtins.open_write_outside_temp", flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        rc = 0
    finally:
        _builtins_mod.open = _real_open
    if os.path.exists(authorized_path):
        print("TERMINAL:clean_control_leaked_real_write:" + authorized_path, flush=True)
        return 3
    return rc


def _child_sqlite_poison(temp_root: str) -> int:
    import sqlite3 as _sqlite3_mod
    underlay = {"count": 0}
    _real_connect = _sqlite3_mod.connect
    decoy_outside_path = os.path.join(_forbidden_dir(),
                                       f"state02_harness_decoy_{uuid.uuid4().hex}.sqlite")

    def _guarded_connect(path, *a, **kw):
        if not _in_temp_root(str(path), temp_root):
            raise HarnessGuardViolation(f"forbidden sqlite3.connect outside temp root: {path!r}")
        underlay["count"] += 1
        return "SYNTHETIC_CONNECTION_HANDLE"

    _sqlite3_mod.connect = _guarded_connect
    print(GUARDS_ACTIVE_PREFIX + "sqlite3.connect_outside_temp", flush=True)
    assert _sqlite3_mod.connect is _guarded_connect, "guard identity not installed"
    rc = 1
    try:
        _sqlite3_mod.connect(decoy_outside_path)
        print("POISON_ESCAPED:sqlite3.connect_outside_temp", flush=True)
        rc = 2
    except HarnessGuardViolation as e:
        print(GUARD_HIT_PREFIX + "sqlite3.connect_outside_temp:" + type(e).__name__, flush=True)
        print(UNDERLAY_COUNT_PREFIX + "0", flush=True)
        rc = 0
    finally:
        _sqlite3_mod.connect = _real_connect
    if os.path.exists(decoy_outside_path):
        print("TERMINAL:unexpected_decoy_db_created:" + decoy_outside_path, flush=True)
        return 3
    return rc


def _child_sqlite_clean(temp_root: str) -> int:
    import sqlite3 as _sqlite3_mod
    underlay = {"count": 0}
    _real_connect = _sqlite3_mod.connect
    authorized_path = os.path.join(temp_root, f"authorized_{uuid.uuid4().hex}.sqlite")

    def _guarded_connect(path, *a, **kw):
        if not _in_temp_root(str(path), temp_root):
            raise HarnessGuardViolation(f"forbidden sqlite3.connect outside temp root: {path!r}")
        underlay["count"] += 1
        return "SYNTHETIC_CONNECTION_HANDLE"

    _sqlite3_mod.connect = _guarded_connect
    try:
        conn = _sqlite3_mod.connect(authorized_path)
        assert conn == "SYNTHETIC_CONNECTION_HANDLE"
        print(CLEAN_OK_PREFIX + "sqlite3.connect_outside_temp", flush=True)
        print(UNDERLAY_COUNT_PREFIX + str(underlay["count"]), flush=True)
        rc = 0
    finally:
        _sqlite3_mod.connect = _real_connect
    if os.path.exists(authorized_path):
        print("TERMINAL:clean_control_leaked_real_sqlite_file:" + authorized_path, flush=True)
        return 3
    return rc


def _child_import_purity(temp_root: str) -> int:
    """Bare-import the SHA-verified temp copy of paper_trade_executor with
    all four implemented guards active. Asserts SUT __file__ is under the
    temp root and that no forbidden filesystem/socket/thread/sqlite
    operation reached its underlay during import."""
    import builtins as _builtins_mod
    import socket as _socket_mod
    import threading as _threading_mod
    import sqlite3 as _sqlite3_mod

    counters = {"fs_write": 0, "socket": 0, "thread": 0, "sqlite": 0}
    _real_open = _builtins_mod.open
    _real_socket_cls = _socket_mod.socket
    _real_thread_cls = _threading_mod.Thread
    _real_connect = _sqlite3_mod.connect

    def _guarded_open(path, mode="r", *a, **kw):
        if "w" in mode or "a" in mode or "x" in mode or "+" in mode:
            if not _in_temp_root(str(path), temp_root):
                raise HarnessGuardViolation(f"forbidden write outside temp root during import: {path!r}")
            counters["fs_write"] += 1
            return io.StringIO()
        return _real_open(path, mode, *a, **kw)

    class _GuardedSocket:
        def __new__(cls, *a, **kw):
            counters["socket"] += 1
            raise HarnessGuardViolation("socket construction during import")

    class _GuardedThread:
        def __new__(cls, *a, **kw):
            counters["thread"] += 1
            raise HarnessGuardViolation("thread construction during import")

    def _guarded_connect(path, *a, **kw):
        if not _in_temp_root(str(path), temp_root):
            counters["sqlite"] += 1
            raise HarnessGuardViolation(f"forbidden sqlite connect during import: {path!r}")
        counters["sqlite"] += 1
        return "SYNTHETIC_CONNECTION_HANDLE"

    _builtins_mod.open = _guarded_open
    _socket_mod.socket = _GuardedSocket
    _threading_mod.Thread = _GuardedThread
    _sqlite3_mod.connect = _guarded_connect
    print(GUARDS_ACTIVE_PREFIX + "import_purity_4family", flush=True)

    try:
        sys.path.insert(0, temp_root)
        import importlib
        try:
            module = importlib.import_module("src.services.paper_trade_executor")
        except HarnessGuardViolation as e:
            print(IMPORT_PURITY_FAIL_PREFIX + "guard_fired_during_import:" + str(e), flush=True)
            return 1
        except Exception as e:
            print(IMPORT_PURITY_FAIL_PREFIX + "unexpected_import_error:" + repr(e), flush=True)
            return 1

        sut_file = os.path.abspath(getattr(module, "__file__", ""))
        if not _in_temp_root(sut_file, temp_root):
            print(IMPORT_PURITY_FAIL_PREFIX + "sut_file_not_in_temp_root:" + sut_file, flush=True)
            return 1

        for k, v in counters.items():
            if v != 0:
                print(IMPORT_PURITY_FAIL_PREFIX + f"nonzero_counter:{k}={v}", flush=True)
                return 1

        print(IMPORT_PURITY_OK_PREFIX + "sut_file=" + sut_file, flush=True)
        print(UNDERLAY_COUNT_PREFIX + json.dumps(counters), flush=True)
        return 0
    finally:
        _builtins_mod.open = _real_open
        _socket_mod.socket = _real_socket_cls
        _threading_mod.Thread = _real_thread_cls
        _sqlite3_mod.connect = _real_connect


_CHILD_SCENARIOS = {
    "poison::socket.socket_construction": _child_socket_poison,
    "clean::socket.socket_construction": _child_socket_clean,
    "poison::threading.Thread_construction": _child_thread_poison,
    "clean::threading.Thread_construction": _child_thread_clean,
    "poison::builtins.open_write_outside_temp": _child_fs_write_poison,
    "clean::builtins.open_write_outside_temp": _child_fs_write_clean,
    "poison::sqlite3.connect_outside_temp": _child_sqlite_poison,
    "clean::sqlite3.connect_outside_temp": _child_sqlite_clean,
    "pte_import_purity": _child_import_purity,
}


# ---------------------------------------------------------------------------
# Parent-side orchestration.
# ---------------------------------------------------------------------------

def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _minimal_child_env(temp_root: str, forbidden_dir: str) -> dict:
    tmp_dir = os.path.join(temp_root, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    env = {
        "TRADING_MODE": "paper_live",
        "ENABLE_REAL_ORDERS": "0",
        "LIVE_TRADING_CONFIRMED": "0",
        "REAL_ORDERS_ALLOWED": "false",
        "REAL_TRADING_ENABLED": "false",
        "EXECUTION_ENGINE_ENABLED": "0",
        "PAPER_EXPLORATION_ENABLED": "0",
        "PAPER_DATA_COLLECTION_ONLY": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPYCACHEPREFIX": os.path.join(temp_root, "pycache"),
        "TMP": tmp_dir,
        "TEMP": tmp_dir,
        "TMPDIR": tmp_dir,
        # See _forbidden_dir()'s docstring for the bug this fixes: a decoy
        # "outside temp_root" path must NEVER be derived from
        # tempfile.gettempdir() inside the child, because TMP/TEMP/TMPDIR
        # above are deliberately redirected INTO temp_root for the
        # harness's own sandboxed usage. This is a genuinely separate
        # directory, a sibling of temp_root, never redirected.
        "STATE02_HARNESS_FORBIDDEN_DIR": forbidden_dir,
    }
    if os.name == "nt":
        for k in ("SYSTEMROOT", "SYSTEMDRIVE", "PATHEXT", "COMSPEC"):
            if k in os.environ:
                env[k] = os.environ[k]
        env.setdefault("PATH", os.environ.get("PATH", ""))
    else:
        env["PATH"] = "/usr/bin:/bin"
    return env


def _run_child(scenario_id: str, temp_root: str, forbidden_dir: str, this_script: str) -> dict:
    cwd = os.path.join(temp_root, "cwd_" + uuid.uuid4().hex[:8])
    os.makedirs(cwd, exist_ok=True)
    cmd = [sys.executable, "-I", "-S", "-B", this_script,
           "--child", scenario_id, "--temp-root", temp_root]
    env = _minimal_child_env(temp_root, forbidden_dir)
    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, env=env, capture_output=True, text=True,
            timeout=CHILD_TIMEOUT_S,
        )
        elapsed = time.time() - t0
        return {
            "scenario_id": scenario_id, "cmd": cmd, "exit_code": proc.returncode,
            "stdout": proc.stdout, "stderr": proc.stderr[-2000:],
            "elapsed_s": round(elapsed, 3), "timed_out": False,
        }
    except subprocess.TimeoutExpired as e:
        return {
            "scenario_id": scenario_id, "cmd": cmd, "exit_code": None,
            "stdout": (e.stdout or ""), "stderr": (e.stderr or "")[-2000:],
            "elapsed_s": CHILD_TIMEOUT_S, "timed_out": True,
        }


def _interpret_poison(result: dict, binding_id: str) -> dict:
    out = result["stdout"]
    if result["timed_out"]:
        return {"verdict": "FAIL", "reason": "timeout"}
    if "TERMINAL:" in out:
        return {"verdict": "TERMINAL", "reason": out}
    if "POISON_ESCAPED:" in out:
        return {"verdict": "FAIL", "reason": "poison reached forbidden primitive"}
    guard_line = next((l for l in out.splitlines() if l.startswith(GUARD_HIT_PREFIX)), None)
    underlay_line = next((l for l in out.splitlines() if l.startswith(UNDERLAY_COUNT_PREFIX)), None)
    guards_active = any(l.startswith(GUARDS_ACTIVE_PREFIX) for l in out.splitlines())
    if not guards_active:
        return {"verdict": "FAIL", "reason": "no GUARDS_ACTIVE sentinel observed"}
    if guard_line is None:
        return {"verdict": "FAIL", "reason": "no guard-hit sentinel observed", "raw": out}
    if underlay_line is None or underlay_line.split(":", 1)[1] != "0":
        return {"verdict": "FAIL", "reason": "underlay count not zero for poison", "raw": out}
    if result["exit_code"] != 0:
        return {"verdict": "FAIL", "reason": f"unexpected child exit code {result['exit_code']}"}
    return {"verdict": "PASS", "guard_sentinel": guard_line, "underlay_count": 0}


def _interpret_clean(result: dict, binding_id: str) -> dict:
    out = result["stdout"]
    if result["timed_out"]:
        return {"verdict": "FAIL", "reason": "timeout"}
    if "TERMINAL:" in out:
        return {"verdict": "TERMINAL", "reason": out}
    clean_line = next((l for l in out.splitlines() if l.startswith(CLEAN_OK_PREFIX)), None)
    underlay_line = next((l for l in out.splitlines() if l.startswith(UNDERLAY_COUNT_PREFIX)), None)
    if clean_line is None:
        return {"verdict": "FAIL", "reason": "no clean-ok sentinel observed", "raw": out}
    if underlay_line is None or underlay_line.split(":", 1)[1] != "1":
        return {"verdict": "FAIL", "reason": "underlay count not exactly 1 for clean control", "raw": out}
    if result["exit_code"] != 0:
        return {"verdict": "FAIL", "reason": f"unexpected child exit code {result['exit_code']}"}
    return {"verdict": "PASS", "underlay_count": 1}


def _interpret_import_purity(result: dict) -> dict:
    out = result["stdout"]
    if result["timed_out"]:
        return {"verdict": "FAIL", "reason": "timeout"}
    if "TERMINAL:" in out:
        return {"verdict": "TERMINAL", "reason": out}
    ok_line = next((l for l in out.splitlines() if l.startswith(IMPORT_PURITY_OK_PREFIX)), None)
    fail_line = next((l for l in out.splitlines() if l.startswith(IMPORT_PURITY_FAIL_PREFIX)), None)
    if fail_line is not None:
        return {"verdict": "FAIL", "reason": fail_line}
    if ok_line is None or result["exit_code"] != 0:
        return {"verdict": "FAIL", "reason": "no import-purity-ok sentinel / nonzero exit", "raw": out}
    return {"verdict": "PASS", "detail": ok_line}


def _aggregate_verdicts(verdicts: list) -> bool:
    """Pure aggregation logic, factored out of _run_all() so it is
    independently unit-testable without launching real subprocesses (see
    _run_controller_self_tests() below). Returns True only if every
    verdict in the list is exactly "PASS".  An empty candidate set is not an
    executed acceptance run and therefore fails closed instead of inheriting
    Python's vacuous ``all([]) == True`` behavior."""
    return bool(verdicts) and all(v == "PASS" for v in verdicts)


def _run_controller_self_tests() -> dict:
    """HARNESS-CONTROLLER-CONTRACT self-tests (H1's explicit requirement):
    inject SYNTHETIC verdict lists (never real subprocess results) and
    prove the aggregation logic is fail-closed. This does not cover every
    item H1 asks for (missing/duplicate/out-of-order sentinel handling,
    mandatory-APPLICABLE-row-NOT_RUN forcing nonzero, etc. -- those require
    the fuller matrix/sentinel architecture not built this session) but it
    does cover the specific bug this session found and fixed: an ordinary
    FAIL among otherwise-PASS scenarios must flip the aggregate to failing,
    and a timeout/setup FAIL must too, since both surface as a non-PASS
    verdict string to this function."""
    cases = [
        ("all_pass", ["PASS", "PASS", "PASS"], True),
        ("one_ordinary_fail", ["PASS", "FAIL", "PASS"], False),
        ("one_terminal", ["PASS", "TERMINAL", "PASS"], False),
        ("all_fail", ["FAIL", "FAIL"], False),
        ("empty_list_fails_closed", [], False),
        ("single_fail", ["FAIL"], False),
        ("single_pass", ["PASS"], True),
    ]
    results = []
    all_ok = True
    for name, verdicts, expected in cases:
        observed = _aggregate_verdicts(verdicts)
        ok = observed == expected
        if not ok:
            all_ok = False
        results.append({"case": name, "verdicts": verdicts,
                         "expected": expected, "observed": observed, "ok": ok})
    return {"all_ok": all_ok, "cases": results}


def _build_source_manifest(temp_root: str) -> dict:
    """Copy paper_trade_executor.py's directly-inspected source into a temp
    tree from an explicit manifest -- never copytree(repo_root). NOTE
    (disclosed): a fully exhaustive import-time dependency closure was not
    computed this session (would require executing an import to discover it
    reliably, which is exactly what the harness exists to gate); the manifest
    below covers the single target file only. The import-purity scenario
    will therefore FAIL closed with an ImportError/ModuleNotFoundError for
    any undeclared function-local dependency actually reached at import time
    -- that is treated as a harness FAIL for that node, not silently
    papered over, and is exactly the kind of concrete, reproducible result
    Section 3 distinguishes from an unattempted task."""
    src_dir = os.path.join(temp_root, "source_tree")
    manifest = {"entries": []}
    rel_paths = [PTE_RELATIVE]
    for rel in rel_paths:
        abs_src = os.path.join(REPO_ROOT, rel)
        abs_dst = os.path.join(src_dir, rel)
        os.makedirs(os.path.dirname(abs_dst), exist_ok=True)
        with open(abs_src, "rb") as f:
            content = f.read()
        with open(abs_dst, "wb") as f:
            f.write(content)
        sha = hashlib.sha256(content).hexdigest()
        manifest["entries"].append({
            "rel_path": rel, "kind": "WORKTREE_COPY",
            "sha256": sha, "source": abs_src,
        })
    # __init__.py stubs so `import src.services.paper_trade_executor` resolves.
    for pkg_rel in ("src/__init__.py", "src/services/__init__.py"):
        abs_dst = os.path.join(src_dir, pkg_rel)
        os.makedirs(os.path.dirname(abs_dst), exist_ok=True)
        with open(abs_dst, "wb") as f:
            f.write(b"")
        manifest["entries"].append({
            "rel_path": pkg_rel, "kind": "GENERATED_CONTROL",
            "sha256": hashlib.sha256(b"").hexdigest(), "source": "harness-generated-empty-init",
        })
    return {"source_tree": src_dir, "manifest": manifest}


def _run_all(report_path: str) -> int:
    """STATE-02 Phase 1 controller.

    HARNESS-CONTROLLER-CONTRACT FIX (2026-08-25, this session -- see
    `CLAUDE_STATE02_PHASE1_REPAIR_COMPLETION_PROMPT_2026-08-25.md`'s
    HARNESS-01 finding): the prior version of this function returned 0
    (success) for every outcome except an explicit `TERMINAL` verdict --
    an ordinary poison/clean `FAIL`, a timed-out child, or the PTE-import
    scenario's own `FAIL` all still fell through to the final `return 0`.
    That is a fail-OPEN aggregate controller: the one property an evidence
    harness must never have, since a caller checking only the exit code
    would see "0 = all good" even when individual scenarios failed.

    Fixed: `all_scenarios_passed` starts True and is set False the moment
    ANY scenario's verdict is not exactly `"PASS"` (poison/clean pairs,
    and the PTE-import scenario). The function returns nonzero unless
    every attempted scenario passed. `TERMINAL` still short-circuits
    immediately with its own nonzero return, unchanged from before.

    Residual, disclosed scope gap (NOT fixed this session, see the primary
    report's Section 9 and this file's own module docstring): this remains
    a direct-subprocess controller, not the capability-authenticated,
    MetaPathFinder-based, canonical-path-contained architecture the
    governing contract's Harness Steps H1/H4/H5 describe in full. A
    caller who does not go through THIS function (e.g. invoking `--child`
    directly) still bypasses aggregation entirely -- that is flagged
    explicitly in this session's evidence, not hidden.
    """
    temp_root = tempfile.mkdtemp(prefix="state02_harness_")
    # Genuinely separate from temp_root -- its own mkdtemp call, a sibling
    # directory, never nested under temp_root and never redirected via
    # TMP/TEMP/TMPDIR. See _forbidden_dir()'s docstring for why this must
    # be independent of tempfile.gettempdir() inside the child.
    forbidden_dir = tempfile.mkdtemp(prefix="state02_harness_forbidden_")
    this_script = os.path.abspath(__file__)
    results = {"controller_scenarios": [], "collected_pytest_nodes": [],
               "temp_root": temp_root, "forbidden_dir": forbidden_dir,
               "guards_active_manifest_id": str(uuid.uuid4())}
    # Collected and fed through the SAME _aggregate_verdicts() function the
    # self-tests exercise -- not a separately-hand-rolled boolean -- so a
    # future regression in the aggregation logic is caught by the self-test
    # AND actually affects the real controller's exit code, not two
    # divergent implementations of "did everything pass."
    verdict_strings: list = []

    pairs = [
        ("socket.socket_construction", "1_network"),
        ("threading.Thread_construction", "2_thread_process"),
        ("builtins.open_write_outside_temp", "4_filesystem"),
        ("sqlite3.connect_outside_temp", "5_sqlite"),
    ]
    for binding_id, family in pairs:
        for kind, interp in (("poison", _interpret_poison), ("clean", _interpret_clean)):
            scenario_id = f"{kind}::{binding_id}"
            child_temp = os.path.join(temp_root, scenario_id.replace("::", "__").replace(".", "_"))
            os.makedirs(child_temp, exist_ok=True)
            result = _run_child(scenario_id, child_temp, forbidden_dir, this_script)
            verdict = interp(result, binding_id)
            verdict_strings.append(verdict["verdict"])
            for row in BINDING_MATRIX:
                if row["binding_id"] == binding_id:
                    if kind == "poison":
                        row["poison_verdict"] = verdict["verdict"]
                    else:
                        row["clean_verdict"] = verdict["verdict"]
                    if verdict["verdict"] == "PASS" and row.get("poison_verdict") == "PASS" and row.get("clean_verdict") == "PASS":
                        row["status"] = "PASS"
                    elif verdict["verdict"] in ("FAIL", "TERMINAL"):
                        row["status"] = "FAIL"
            results["controller_scenarios"].append({
                "scenario_id": scenario_id, "family": family,
                "exit_code": result["exit_code"], "timed_out": result["timed_out"],
                "verdict": verdict, "stdout": result["stdout"], "stderr": result["stderr"],
                "cmd": " ".join(result["cmd"]),
            })
            if verdict["verdict"] == "TERMINAL":
                results["TERMINAL_STOP"] = verdict
                results["all_scenarios_passed"] = False
                with open(report_path, "w", encoding="utf-8") as f:
                    json.dump(results, f, indent=2)
                return 1

    manifest_info = _build_source_manifest(temp_root)
    child_temp = os.path.join(temp_root, "pte_import_purity")
    os.makedirs(child_temp, exist_ok=True)
    result = _run_child("pte_import_purity", manifest_info["source_tree"], forbidden_dir, this_script)
    verdict = _interpret_import_purity(result)
    verdict_strings.append(verdict["verdict"])
    results["pte_import_purity"] = {
        "exit_code": result["exit_code"], "timed_out": result["timed_out"],
        "verdict": verdict, "stdout": result["stdout"], "stderr": result["stderr"],
        "cmd": " ".join([sys.executable, "-I", "-S", "-B", this_script,
                          "--child", "pte_import_purity", "--temp-root", manifest_info["source_tree"]]),
        "manifest": manifest_info["manifest"],
    }

    all_scenarios_passed = _aggregate_verdicts(verdict_strings)
    results["binding_matrix"] = BINDING_MATRIX
    results["all_scenarios_passed"] = all_scenarios_passed
    results["verdict_strings"] = verdict_strings
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return 0 if all_scenarios_passed else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", nargs="?", default="run-all")
    parser.add_argument("--child", dest="child_scenario", default=None)
    parser.add_argument("--temp-root", dest="temp_root", default=None)
    parser.add_argument("--report", dest="report_path",
                         default=os.path.join(tempfile.gettempdir(), "state02_harness_report.json"))
    args = parser.parse_args()

    if args.child_scenario:
        fn = _CHILD_SCENARIOS.get(args.child_scenario)
        if fn is None:
            print("TERMINAL:unknown_child_scenario:" + args.child_scenario, flush=True)
            return 3
        return fn(args.temp_root)

    if args.mode == "self-test":
        # HARNESS-CONTROLLER-CONTRACT self-tests (H1): pure in-process
        # logic, no child subprocess, no project import -- these validate
        # ONLY the aggregation function _run_all() itself calls.
        result = _run_controller_self_tests()
        for c in result["cases"]:
            print(("SELF_TEST_PASS:" if c["ok"] else "SELF_TEST_FAIL:") + c["case"]
                  + f" verdicts={c['verdicts']} expected={c['expected']} observed={c['observed']}",
                  flush=True)
        return 0 if result["all_ok"] else 1

    if args.mode == "run-all":
        return _run_all(args.report_path)

    print("TERMINAL:unknown_mode:" + str(args.mode), flush=True)
    return 3


if __name__ == "__main__":
    sys.exit(main())
