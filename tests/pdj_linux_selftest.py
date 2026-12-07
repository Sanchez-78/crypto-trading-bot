"""Phase-3b Linux self-test (stdlib only; no pytest on the server). Runs ONLY inside the isolated namespace
started by tests/pdj_linux_run.sh: own PID + mount namespace, private /proc, /opt and /run/systemd hidden,
everything under a private mktemp directory. Prints one RESULT line (JSON) and exits 0 only when exactly the
expected set of cases ran and passed.
"""
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pdj_export as ex          # noqa: E402
import pdj_linux_copy as lc      # noqa: E402
import pdj_dbwatch as dw         # noqa: E402

RESULTS = {}
CASES = []
EXPECTED = {
    "test_entry_points_run_under_isolated_python", "test_clean_copy", "test_commit_by_other_process_discarded",
    "test_spill_then_rollback_discarded", "test_hot_journal_recovery_during_copy_discarded",
    "test_ftruncate_during_copy_discarded", "test_open_writer_transaction_refused",
    "test_foreign_holder_refused_allowed_holder_ok", "test_symlink_and_hardlink_refused",
    "test_swap_before_watch_discarded", "test_swap_during_copy_discarded", "test_inotify_overflow_discarded",
    "test_not_the_marked_inode_refused", "test_dst_must_be_empty_single_file",
    "test_dbwatch_foreign_write", "test_dbwatch_real_mainpid_change", "test_dbwatch_writer_crash_under_alias",
    "test_dbwatch_replace_and_hardlink", "test_dbwatch_overflow_recorded", "test_dbwatch_delayed_drain_verdict",
    "test_dbwatch_restart_is_refused_by_export", "test_dbwatch_takeover_ready", "test_hot_journal_scan",
    "test_wal_backup_read_only_with_concurrent_writer", "test_dbwatch_rw_close_is_not_a_write",
    "test_e4_ordered_queue_confirms_cycle",
}


def isolated() -> str:
    """'' when isolated, else the reason."""
    cwd = os.getcwd()
    if not os.path.basename(cwd).startswith("pdj_test_") or os.path.dirname(cwd) != "/tmp":
        return "cwd_not_private_tmp"
    if os.path.exists("/opt/cryptomaster") or os.path.exists("/run/systemd/private"):
        return "production_paths_visible"
    host_pid, host_mnt = os.environ.get("PDJ_HOST_PIDNS"), os.environ.get("PDJ_HOST_MNTNS")
    if not host_pid or not host_mnt:
        return "host_namespaces_unknown"
    if os.readlink("/proc/self/ns/pid") == host_pid or os.readlink("/proc/self/ns/mnt") == host_mnt:
        return "same_namespace_as_host"
    if os.readlink("/proc/1/ns/pid") != os.readlink("/proc/self/ns/pid"):
        return "proc_not_of_own_pid_namespace"
    return ""


def case(fn):
    CASES.append(fn)
    return fn


def run_cases():
    for fn in CASES:
        try:
            fn()
            RESULTS[fn.__name__] = "ok"
        except Exception:
            RESULTS[fn.__name__] = "FAIL " + traceback.format_exc(limit=4)[-700:]


def make_db(path, rows=2000, wal=False):
    c = sqlite3.connect(path)
    c.execute("PRAGMA journal_mode=%s" % ("WAL" if wal else "DELETE"))
    c.execute("CREATE TABLE IF NOT EXISTS t(id INTEGER PRIMARY KEY, v TEXT)")
    c.executemany("INSERT INTO t(v) VALUES (?)", [("x" * 200,)] * rows)
    c.commit()
    c.close()


def ident(path):
    st = os.stat(path)
    return (st.st_dev, st.st_ino)


def fresh(name):
    d = os.path.join(os.getcwd(), name)
    os.mkdir(d, 0o700)
    db = os.path.join(d, "db.sqlite")
    make_db(db)
    return d, db


def target(name):
    path = os.path.join(os.getcwd(), name + "_copy.sqlite")
    return path, os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)


def copy(db, name, allowed=(), expected="auto"):
    path, fd = target(name)
    try:
        return lc.copy_once(db, fd, set(allowed), ident(db) if expected == "auto" else expected), path
    finally:
        os.close(fd)


def hook_once(attr_owner, attr, action):
    """Run action() once right before the first call of attr_owner.attr (deterministic 'between steps')."""
    real = getattr(attr_owner, attr)
    done = []

    def hooked(*a, **k):
        if not done:
            done.append(1)
            action()
        return real(*a, **k)
    setattr(attr_owner, attr, hooked)
    return lambda: setattr(attr_owner, attr, real)


def py(code, *args, wait=True):
    cmd = [sys.executable, "-c", code] + list(args)
    if wait:
        subprocess.run(cmd, check=True, timeout=60)
        return None
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "ready"
    return p


COMMIT = "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);c.execute(\"insert into t(v) values('w')\");c.commit()"
SPILL_ROLLBACK = ("import sqlite3,sys;c=sqlite3.connect(sys.argv[1],isolation_level=None);c.execute('PRAGMA cache_size=1');"
                  "c.execute('BEGIN');[c.execute(\"insert into t(v) values(?)\",('s'*400,)) for _ in range(3000)];"
                  "c.execute('ROLLBACK')")
CRASH_MID_TX = ("import sqlite3,sys,os;c=sqlite3.connect(sys.argv[1],isolation_level=None);c.execute('PRAGMA cache_size=1');"
                "c.execute('BEGIN');[c.execute(\"insert into t(v) values(?)\",('h'*400,)) for _ in range(3000)];"
                "os._exit(9)")
READ = "import sqlite3,sys;sqlite3.connect(sys.argv[1]).execute('select count(*) from t').fetchone()"
HOLD_RO = ("import sqlite3,sys,time;c=sqlite3.connect(sys.argv[1]);c.execute('select count(*) from t').fetchone();"
           "sys.stdout.write('ready\\n');sys.stdout.flush();time.sleep(60)")
HOLD_TX = ("import sqlite3,sys,time;c=sqlite3.connect(sys.argv[1],isolation_level=None);c.execute('BEGIN');"
           "c.execute(\"insert into t(v) values('w')\");sys.stdout.write('ready\\n');sys.stdout.flush();time.sleep(60)")


def kill(p):
    p.kill()
    p.wait()


# ── entry points ─────────────────────────────────────────────────────────────────────────────────────────
@case
def test_entry_points_run_under_isolated_python():
    for script in ("pdj_linux_copy.py", "pdj_dbwatch.py"):
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, script), "--help"], capture_output=True,
                           text=True, timeout=60)
        assert r.returncode == 0 and "usage" in r.stdout, (script, r.stderr[-400:])


# ── copy (steps 0-5) ─────────────────────────────────────────────────────────────────────────────────────
@case
def test_clean_copy():
    _d, db = fresh("clean")
    r, path = copy(db, "clean")
    assert r.ok, r.reason
    assert open(db, "rb").read() == open(path, "rb").read() and ex.quick_check(path)


def during_copy(db, action, name):
    undo = hook_once(os, "pread", action)
    try:
        return copy(db, name)[0]
    finally:
        undo()


@case
def test_commit_by_other_process_discarded():
    _d, db = fresh("commit")
    r = during_copy(db, lambda: py(COMMIT, db), "commit")
    assert not r.ok and (r.reason.startswith("db_event") or r.reason.startswith("dir_event")), r.reason


@case
def test_spill_then_rollback_discarded():
    _d, db = fresh("spill")
    r = during_copy(db, lambda: py(SPILL_ROLLBACK, db), "spill")
    assert not r.ok and (r.reason.startswith("db_event") or r.reason.startswith("dir_event")), r.reason


@case
def test_hot_journal_recovery_during_copy_discarded():
    _d, db = fresh("recover")

    def crash_then_recover():
        subprocess.run([sys.executable, "-c", CRASH_MID_TX, db], timeout=60)      # leaves a hot journal
        assert os.path.exists(db + "-journal")
        py(READ, db)                                                              # another process recovers
    r = during_copy(db, crash_then_recover, "recover")
    assert not r.ok, r.reason


@case
def test_ftruncate_during_copy_discarded():
    _d, db = fresh("trunc")
    r = during_copy(db, lambda: os.truncate(db, os.path.getsize(db)), "trunc")
    assert not r.ok and r.reason.startswith("db_event"), r.reason


@case
def test_open_writer_transaction_refused():
    _d, db = fresh("hotjrnl")
    p = py(HOLD_TX, db, wait=False)
    try:
        r, _ = copy(db, "hotjrnl", allowed={p.pid})   # even the allowed writer: its -journal is found
    finally:
        kill(p)
    assert not r.ok and r.reason == "journal_present_before_copy", r.reason


@case
def test_foreign_holder_refused_allowed_holder_ok():
    _d, db = fresh("holder")
    p = py(HOLD_RO, db, wait=False)
    try:
        r1, _ = copy(db, "holder1")
        r2, _ = copy(db, "holder2", allowed={p.pid})
    finally:
        kill(p)
    assert not r1.ok and r1.reason == "foreign_holder_before_copy", r1.reason
    assert r2.ok, r2.reason


@case
def test_symlink_and_hardlink_refused():
    d, db = fresh("links")
    alias = os.path.join(d, "alias.sqlite")
    os.symlink(db, alias)
    assert copy(alias, "links1", expected=ident(db))[0].reason == "symlink_in_path"
    ddir = os.path.join(os.getcwd(), "dirlink")
    os.symlink(d, ddir)
    assert copy(os.path.join(ddir, "db.sqlite"), "links2", expected=ident(db))[0].reason == "symlink_in_path"
    os.link(db, os.path.join(d, "hard.sqlite"))
    assert copy(db, "links3")[0].reason == "db_not_single_regular_file"


def swap_dir(d):
    other = d + "_old_%d" % time.monotonic_ns()
    os.rename(d, other)
    os.mkdir(d)
    shutil.copyfile(os.path.join(other, "db.sqlite"), os.path.join(d, "db.sqlite"))


@case
def test_swap_before_watch_discarded():
    d, db = fresh("swap1")
    undo = hook_once(lc, "_libc", lambda: swap_dir(d))       # after the descriptors, before the watches
    try:
        r, _ = copy(db, "swap1")
    finally:
        undo()
    assert not r.ok and (r.reason.startswith("identity") or r.reason.startswith("dir_event")), r.reason


@case
def test_swap_during_copy_discarded():
    d, db = fresh("swap2")
    r = during_copy(db, lambda: swap_dir(d), "swap2")
    assert not r.ok and (r.reason.startswith("identity") or r.reason.startswith("dir_event")), r.reason


@case
def test_inotify_overflow_discarded():
    d, db = fresh("overflow")

    def flood():
        for i in range(17000):
            p = os.path.join(d, "f%d" % i)
            open(p, "wb").close()
            os.remove(p)
    r = during_copy(db, flood, "overflow")
    assert not r.ok and r.reason == "inotify_overflow", r.reason


@case
def test_not_the_marked_inode_refused():
    _d, db = fresh("marked")
    r, _ = copy(db, "marked", expected=(1, 1))
    assert not r.ok and r.reason == "not_the_inode_marked_at_takeover", r.reason
    r2, _ = copy(db, "marked2", expected=None)
    assert not r2.ok and r2.reason == "not_the_inode_marked_at_takeover", r2.reason


@case
def test_dst_must_be_empty_single_file():
    _d, db = fresh("dst")
    path, fd = target("dst")
    os.write(fd, b"x")
    try:
        r = lc.copy_once(db, fd, set(), ident(db))
    finally:
        os.close(fd)
    assert not r.ok and r.reason == "dst_not_an_empty_single_file", r.reason


# ── dbwatch (fanotify) ───────────────────────────────────────────────────────────────────────────────────
def read_log(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def findings(path):
    return [r for r in read_log(path) if r["type"] == "finding"]


def watcher(d, db, service=None, fan=None):
    log = os.path.join(d, "dbwatch.log")
    svc = service or (lambda: (os.getpid(), 1))
    return dw.Watcher(dw.Log(log), [db], svc, boot_id="b", fan=fan), log


@case
def test_dbwatch_foreign_write():
    d, db = fresh("watch1")
    w, log = watcher(d, db)
    c = sqlite3.connect(db)
    c.execute("insert into t(v) values('main')")
    c.commit()
    c.close()
    w.one_pass()
    assert not findings(log), read_log(log)
    py(COMMIT, db)
    w.one_pass()
    f = findings(log)
    assert f and f[0]["kind"] == "foreign_db_write" and f[0]["pid"] != os.getpid(), f
    recs = read_log(log)
    assert max(i for i, r in enumerate(recs) if r["type"] == "finding") < \
        max(i for i, r in enumerate(recs) if r["type"] == "drained")


@case
def test_dbwatch_real_mainpid_change():
    """The service restarts as a new process (new MainPID and start time); its write is no foreign write."""
    d, db = fresh("watch2")
    svc = {"v": (os.getpid(), 1)}
    w, log = watcher(d, db, service=lambda: svc["v"])
    takeover = time.monotonic_ns()                     # real takeover: after the watcher's start record
    writer = subprocess.Popen(
        [sys.executable, "-c", "import sqlite3,sys;sys.stdout.write('ready\\n');sys.stdout.flush();"
         "sys.stdin.readline();c=sqlite3.connect(sys.argv[1]);c.execute(\"insert into t(v) values('m')\");"
         "c.commit()", db], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert writer.stdout.readline().strip() == "ready"
    svc["v"] = (writer.pid, 2)                         # systemd now reports the writer as MainPID
    writer.stdin.write("go\n")
    writer.stdin.flush()
    writer.wait(timeout=60)
    w.one_pass()
    kinds = [f["kind"] for f in findings(log)]
    assert kinds == ["mainpid_change", "ambiguous_writer"], kinds
    t_last = time.monotonic_ns()
    time.sleep(0.01)
    w.one_pass()
    try:
        ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last, time.monotonic_ns())
        raise AssertionError("ambiguous batch accepted")
    except ex.Insufficient as exc:
        assert str(exc) == "dbwatch_ambiguous_writer", str(exc)


@case
def test_dbwatch_writer_crash_under_alias():
    d, db = fresh("watch3")
    w, log = watcher(d, db)
    alias = os.path.join(d, "tmp_alias.sqlite")
    os.link(db, alias)
    subprocess.run([sys.executable, "-c", CRASH_MID_TX, alias], timeout=60)
    os.remove(alias)
    w.one_pass()
    kinds = [f["kind"] for f in findings(log)]
    assert "foreign_db_write" in kinds, kinds


@case
def test_dbwatch_replace_and_hardlink():
    d, db = fresh("watch4")
    w, log = watcher(d, db)
    w.one_pass()
    os.link(db, os.path.join(d, "hard.sqlite"))
    w.one_pass()
    tmp = os.path.join(d, "new.sqlite")
    make_db(tmp, rows=1)
    os.replace(tmp, db)
    w.one_pass()
    kinds = [f["kind"] for f in findings(log)]
    assert "nlink_changed" in kinds and "db_replaced" in kinds, kinds


class FakeFan:
    def __init__(self, events):
        self.events = events

    def mark_fd(self, fd):
        return None

    def drain(self):
        out, self.events = self.events, []
        return out


@case
def test_dbwatch_overflow_recorded():
    """fanotify merges same-object events, so a real overflow is not provokable here; the queue-overflow
    flag is injected through the event source."""
    d, db = fresh("watch5")
    w, log = watcher(d, db, fan=FakeFan([(dw.FAN_Q_OVERFLOW, -1)]))
    w.one_pass()
    assert [f["kind"] for f in findings(log)] == ["overflow"]


@case
def test_dbwatch_delayed_drain_verdict():
    d, db = fresh("watch6")
    w, log = watcher(d, db)
    takeover = time.monotonic_ns()
    w.one_pass()
    py(COMMIT, db)                                    # queued before the last read ...
    t_last = time.monotonic_ns()
    time.sleep(0.05)                                  # ... the pass is delayed past it
    w.one_pass()
    try:
        ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last, time.monotonic_ns())
        raise AssertionError("foreign write accepted")
    except ex.Insufficient as exc:
        assert str(exc) == "dbwatch_foreign_db_write", str(exc)


@case
def test_dbwatch_restart_is_refused_by_export():
    d, db = fresh("watch7")
    log = os.path.join(d, "dbwatch.log")
    code = ("import sys,os;sys.path.insert(0,%r);import pdj_dbwatch as dw;"
            "w=dw.Watcher(dw.Log(sys.argv[1]),[sys.argv[2]],lambda:(os.getpid(),1),boot_id='b');w.run()") % HERE
    p = subprocess.Popen([sys.executable, "-c", code, log, db])
    time.sleep(1.0)
    takeover = time.monotonic_ns()
    p.send_signal(signal.SIGKILL)
    p.wait()
    p2 = subprocess.Popen([sys.executable, "-c", code, log, db])
    time.sleep(1.0)
    t_last = time.monotonic_ns()
    time.sleep(6.0)
    kill(p2)
    try:
        ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last, time.monotonic_ns())
        raise AssertionError("restart accepted")
    except ex.Insufficient as exc:
        assert str(exc) == "dbwatch_restart_after_takeover", str(exc)


@case
def test_dbwatch_takeover_ready():
    d, db = fresh("watch8")
    w, log = watcher(d, db)
    w.one_pass()                                      # an old drained exists ...
    since = time.monotonic_ns()
    assert dw.takeover_ready(read_log(log), since, "b") == (False, "no_fresh_drained")   # ... but is not fresh
    time.sleep(0.01)
    w.one_pass()
    assert dw.takeover_ready(read_log(log), since, "b") == (True, "ready")
    assert dw.takeover_ready(read_log(log), since, "other") == (False, "start_of_other_boot")
    assert dw.takeover_ready([{"type": "start", "boot_id": "b"}, {"type": "drained", "drain_start_mono": since + 1}],
                             since, "b") == (False, "start_without_nonce")
    os.link(db, os.path.join(d, "hard.sqlite"))
    d2 = os.path.join(os.getcwd(), "watch8b")
    os.mkdir(d2)
    w2, log2 = watcher(d2, db)                         # start sees nlink 2 -> finding at start
    w2.one_pass()
    assert dw.takeover_ready(read_log(log2), since, "b") == (False, "finding_since_start")


@case
def test_hot_journal_scan():
    d, db = fresh("scan")
    hidden = os.path.join(os.getcwd(), "hidden")      # a whole fs at hidden/db, then a subtree bind over hidden
    os.makedirs(os.path.join(hidden, "db"))
    subprocess.run(["mount", "-t", "tmpfs", "-o", "size=16m", "tmpfs", os.path.join(hidden, "db")], check=True)
    src_tree = os.path.join(os.getcwd(), "bindsrc")
    os.makedirs(os.path.join(src_tree, "db"))
    subprocess.run(["mount", "--bind", src_tree, hidden], check=True)
    try:
        try:
            dw.mount_point(os.path.join(hidden, "db"))    # visible: a plain dir of the bind, not the old tmpfs
            raise AssertionError("hidden mount accepted")
        except dw.WatchError as exc:
            assert str(exc).startswith("partial_tree_mount"), str(exc)
    finally:
        subprocess.run(["umount", hidden], check=True)
        subprocess.run(["umount", os.path.join(hidden, "db")], check=True)
    try:
        dw.scan_hot_journals([d], [db])                # a subdirectory is not a whole file system
        raise AssertionError("subdirectory root accepted")
    except dw.WatchError as exc:
        assert str(exc).startswith("scan_root_not_a_mount_point"), str(exc)
    mnt = os.path.join(os.getcwd(), "scanfs")
    os.mkdir(mnt)
    subprocess.run(["mount", "-t", "tmpfs", "-o", "size=64m", "tmpfs", mnt], check=True)
    try:
        sub = os.path.join(mnt, "a", "b")
        os.makedirs(sub)
        db2 = os.path.join(sub, "db.sqlite")
        make_db(db2, rows=10)
        open(os.path.join(mnt, "gone.sqlite-journal"), "wb").write(dw.HOT_MAGIC + b"x" * 100)   # sibling dir
        alias = os.path.join(mnt, "alias.sqlite")
        os.link(db2, alias)
        open(alias + "-journal", "wb").write(dw.HOT_MAGIC + b"y" * 100)
        open(os.path.join(sub, "empty.sqlite-journal"), "wb").close()
        make_db(os.path.join(sub, "zero.sqlite"), rows=1)
        open(os.path.join(sub, "zero.sqlite-journal"), "wb").write(b"\0" * 512)
        found = dw.scan_hot_journals([mnt], [db2])
        reasons = sorted((os.path.basename(f["journal"]), f["reason"]) for f in found)
        assert reasons == [("alias.sqlite-journal", "db_alias"), ("gone.sqlite-journal", "base_missing")], reasons
    finally:
        subprocess.run(["umount", mnt], check=True)
    blocked = os.path.join(d, "blocked")
    os.mkdir(blocked)
    os.chmod(blocked, 0)
    try:
        # root reads mode-0 directories; a walk error is simulated by a vanished root instead
        try:
            dw.scan_hot_journals([os.path.join(d, "missing_root")], [db])
            raise AssertionError("missing root accepted")
        except (OSError, dw.WatchError):
            pass
    finally:
        os.chmod(blocked, 0o700)


@case
def test_wal_backup_read_only_with_concurrent_writer():
    d = os.path.join(os.getcwd(), "wal")
    os.mkdir(d, 0o700)
    db = os.path.join(d, "journal.sqlite")
    make_db(db, rows=500, wal=True)
    view = os.path.join(os.getcwd(), "wal_ro")
    os.mkdir(view)
    subprocess.run(["mount", "--bind", d, view], check=True)
    subprocess.run(["mount", "-o", "remount,bind,ro", view], check=True)
    writer = subprocess.Popen([sys.executable, "-c", "import sqlite3,sys,time;c=sqlite3.connect(sys.argv[1]);"
                               "c.execute('PRAGMA journal_mode=WAL');c.execute(\"insert into t(v) values('w')\");"
                               "c.commit();sys.stdout.write('ready\\n');sys.stdout.flush();"
                               "[ (c.execute(\"insert into t(v) values('w')\"), c.commit(), time.sleep(0.01)) "
                               "for _ in range(300)]", db], stdout=subprocess.PIPE, text=True)
    assert writer.stdout.readline().strip() == "ready"
    dst = os.path.join(os.getcwd(), "wal_copy.sqlite")
    outcome = None
    try:
        lc.backup_journal(os.path.join(view, "journal.sqlite"), dst)
        outcome = "copied"
    except ex.Insufficient as exc:
        outcome = "refused:" + str(exc)
    finally:
        rc = writer.wait(timeout=120)
        subprocess.run(["umount", view], check=True)
    assert rc == 0, "writer failed"
    if outcome == "copied":
        ex.seal_db(dst)
        assert ex.quick_check(dst), "backup copy not ok"
        c = sqlite3.connect(dst)
        n_x = c.execute("select count(*) from t where v=?", ("x" * 200,)).fetchone()[0]
        n_w = c.execute("select count(*) from t where v='w'").fetchone()[0]
        c.close()
        assert n_x == 500 and n_w >= 1, (n_x, n_w)    # the commit confirmed before the backup is in it
    else:
        assert outcome.startswith("refused:journal_backup_refused"), outcome
    RESULTS["wal_backup_outcome"] = outcome


@case
def test_dbwatch_rw_close_is_not_a_write():
    """Codex rule (b): a foreign rw open + close without write() is foreign_rw_close, never blocking."""
    d, db = fresh("watch9")
    w, log = watcher(d, db)
    takeover = time.monotonic_ns()
    py("import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);c.execute('select count(*) from t').fetchone();c.close()",
       db)
    t_last = time.monotonic_ns()
    time.sleep(0.01)
    w.one_pass()
    kinds = [f["kind"] for f in findings(log)]
    assert kinds == ["foreign_rw_close"], kinds
    assert ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last,
                              time.monotonic_ns()) is not None
    assert dw.takeover_ready(read_log(log), takeover, "b")[1] in ("ready", "no_fresh_drained")
    py(COMMIT, db)                                    # a real foreign write still blocks
    t2 = time.monotonic_ns()
    time.sleep(0.01)
    w.one_pass()
    try:
        ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t2, time.monotonic_ns())
        raise AssertionError("foreign write accepted")
    except ex.Insufficient as exc:
        assert str(exc) == "dbwatch_foreign_db_write", str(exc)


@case
def test_e4_ordered_queue_confirms_cycle():
    """E4.4b queue: the kernel merges same-name events of one PID, so a commit arrives as one journal event with
    CREATE and DELETE (plus MODIFY) and a DB MODIFY, all from the writer's PID."""
    import pdj_e4 as e4
    d, db = fresh("ordered")
    fan = e4.OrderedFan([d])
    try:
        py(COMMIT, db)
        events = fan.drain()
    finally:
        os.close(fan.fd)
    journal = [(m, pid) for m, pid, dd, n in events if dd == d and n == "db.sqlite-journal"]
    dbw = [(m, pid) for m, pid, dd, n in events if dd == d and n == "db.sqlite" and m & dw.FAN_MODIFY]
    assert journal and dbw, events
    created = any(m & e4.FAN_CREATE for m, _p in journal)
    deleted = any(m & e4.FAN_DELETE for m, _p in journal)
    pids = {p for _m, p in journal} | {p for _m, p in dbw}
    assert created and deleted and len(pids) == 1 and os.getpid() not in pids, (journal, dbw)
    RESULTS["e4_queue_sample"] = [(hex(m), n) for m, _pid, dd, n in events if dd == d]


if __name__ == "__main__":
    why = isolated()
    if why:
        print("RESULT " + json.dumps({"refused": why}))
        sys.exit(2)
    run_cases()
    names = {n for n in RESULTS if n.startswith("test_")}
    ok = names == EXPECTED and all(RESULTS[n] == "ok" for n in names)
    print("RESULT " + json.dumps({"ok": ok, "missing": sorted(EXPECTED - names), "extra": sorted(names - EXPECTED),
                                  "cases": RESULTS}, sort_keys=True))
    sys.exit(0 if ok else 1)
