"""Phase-3b Linux self-test (stdlib only; no pytest on the server). Runs ONLY inside the isolated namespace
started by tests/pdj_linux_run.sh: own PID + mount namespace, private /proc, /opt and /run/systemd hidden,
everything under a private mktemp directory. Prints one RESULT line (JSON) and exits 0 when all pass.

Refuses to run unless the cwd is /tmp/pdj_test_* and PID 1 of its namespace is the runner (isolation check).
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


def isolated() -> bool:
    cwd = os.getcwd()
    if not os.path.basename(cwd).startswith("pdj_test_") or os.path.dirname(cwd) != "/tmp":
        return False
    if os.path.exists("/opt/cryptomaster") or os.path.exists("/run/systemd/private"):
        return False                                  # production paths must be hidden in this namespace
    pids = [p for p in os.listdir("/proc") if p.isdigit()]
    return "1" in pids and len(pids) < 50             # private PID namespace: only our own processes


def case(fn):
    """Register only; cases run after the isolation check in __main__."""
    CASES.append(fn)
    return fn


def run_cases():
    for fn in CASES:
        try:
            fn()
            RESULTS[fn.__name__] = "ok"
        except Exception:
            RESULTS[fn.__name__] = "FAIL " + traceback.format_exc(limit=4)[-600:]


def make_db(path, rows=2000):
    c = sqlite3.connect(path)
    c.execute("PRAGMA journal_mode=DELETE")
    c.execute("CREATE TABLE IF NOT EXISTS t(id INTEGER PRIMARY KEY, v TEXT)")
    c.executemany("INSERT INTO t(v) VALUES (?)", [("x" * 200,)] * rows)
    c.commit()
    c.close()


def fresh(name):
    d = os.path.join(os.getcwd(), name)
    os.mkdir(d, 0o700)
    db = os.path.join(d, "db.sqlite")
    make_db(db)
    dst = os.path.join(os.getcwd(), name + "_copy.sqlite")
    os.close(os.open(dst, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    return d, db, dst


def with_pread_hook(action):
    """Run action() once at the first pread of a copy (deterministic 'during the copy')."""
    real = os.pread
    done = []

    def hooked(fd, n, off):
        if not done:
            done.append(1)
            action()
        return real(fd, n, off)
    os.pread = hooked
    return lambda: setattr(os, "pread", real)


def holder(path, mode="ro"):
    code = ("import sqlite3,sys,time;c=sqlite3.connect(sys.argv[1]);c.execute('select count(*) from t').fetchone();"
            "sys.stdout.write('ready\\n');sys.stdout.flush();time.sleep(60)") if mode == "ro" else (
            "import sqlite3,sys,time;c=sqlite3.connect(sys.argv[1],isolation_level=None);c.execute('BEGIN');"
            "c.execute(\"insert into t(v) values('w')\");sys.stdout.write('ready\\n');sys.stdout.flush();time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", code, path], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "ready"
    return p


# ── copy (steps 0-5) ─────────────────────────────────────────────────────────────────────────────────────
@case
def test_clean_copy():
    _d, db, dst = fresh("clean")
    r = lc.copy_once(db, dst, set())
    assert r.ok, r.reason
    assert open(db, "rb").read() == open(dst, "rb").read() and ex.quick_check(dst)


@case
def test_commit_during_copy_discarded():
    _d, db, dst = fresh("commit")

    def commit():
        c = sqlite3.connect(db)
        c.execute("insert into t(v) values('late')")
        c.commit()
        c.close()
    undo = with_pread_hook(commit)
    try:
        r = lc.copy_once(db, dst, set())
    finally:
        undo()
    assert not r.ok and (r.reason.startswith("db_event") or r.reason.startswith("dir_event")), r.reason


@case
def test_ftruncate_during_copy_discarded():
    _d, db, dst = fresh("trunc")
    undo = with_pread_hook(lambda: os.truncate(db, os.path.getsize(db)))
    try:
        r = lc.copy_once(db, dst, set())
    finally:
        undo()
    assert not r.ok and r.reason.startswith("db_event"), r.reason


@case
def test_journal_created_during_copy_discarded():
    d, db, dst = fresh("jcreate")
    undo = with_pread_hook(lambda: open(db + "-journal", "wb").close())
    try:
        r = lc.copy_once(db, dst, set())
    finally:
        undo()
    assert not r.ok and ("journal" in r.reason or r.reason.startswith("dir_event")), r.reason


@case
def test_open_writer_transaction_refused():
    _d, db, dst = fresh("hotjrnl")
    p = holder(db, "rw")
    try:
        r = lc.copy_once(db, dst, {p.pid})            # even an allowed writer: its -journal is found
    finally:
        p.kill()
        p.wait()
    assert not r.ok and r.reason == "journal_present_before_copy", r.reason


@case
def test_foreign_holder_refused_allowed_holder_ok():
    _d, db, dst = fresh("holder")
    p = holder(db, "ro")
    try:
        r1 = lc.copy_once(db, dst, set())
        r2 = lc.copy_once(db, dst, {p.pid})
    finally:
        p.kill()
        p.wait()
    assert not r1.ok and r1.reason == "foreign_holder_before_copy", r1.reason
    assert r2.ok, r2.reason


@case
def test_symlink_and_hardlink_refused():
    d, db, dst = fresh("links")
    alias = os.path.join(d, "alias.sqlite")
    os.symlink(db, alias)
    assert lc.copy_once(alias, dst, set()).reason == "symlink_in_path"
    os.link(db, os.path.join(d, "hard.sqlite"))
    assert lc.copy_once(db, dst, set()).reason == "db_not_single_regular_file"
    ddir = os.path.join(os.getcwd(), "dirlink")
    os.symlink(d, ddir)
    assert lc.copy_once(os.path.join(ddir, "db.sqlite"), dst, set()).reason == "symlink_in_path"


@case
def test_directory_swap_discarded():
    d, db, dst = fresh("swap")
    other = d + "_other"

    def swap():
        os.rename(d, other)
        os.mkdir(d)
        shutil.copyfile(os.path.join(other, "db.sqlite"), os.path.join(d, "db.sqlite"))
    undo = with_pread_hook(swap)
    try:
        r = lc.copy_once(db, dst, set())
    finally:
        undo()
    assert not r.ok and (r.reason.startswith("identity") or r.reason.startswith("dir_event")
                         or r.reason.startswith("journal")), r.reason


@case
def test_inotify_overflow_discarded():
    d, db, dst = fresh("overflow")

    def flood():
        for i in range(17000):
            p = os.path.join(d, "f%d" % i)
            open(p, "wb").close()
            os.remove(p)
    undo = with_pread_hook(flood)
    try:
        r = lc.copy_once(db, dst, set())
    finally:
        undo()
    assert not r.ok and r.reason == "inotify_overflow", r.reason


@case
def test_dst_symlink_refused():
    d, db, _dst = fresh("dstlink")
    target = os.path.join(os.getcwd(), "elsewhere")
    open(target, "wb").close()
    link = os.path.join(os.getcwd(), "dstlink_link")
    os.symlink(target, link)
    r = lc.copy_once(db, link, set())
    assert not r.ok and r.reason.startswith("os_error:ELOOP") and os.path.getsize(target) == 0, r.reason


# ── dbwatch (fanotify) ───────────────────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self):
        self.t = time.monotonic_ns()

    def __call__(self):
        self.t = max(self.t + 1, time.monotonic_ns())
        return self.t


def read_log(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def write_from_child(db):
    subprocess.run([sys.executable, "-c", "import sqlite3,sys;c=sqlite3.connect(sys.argv[1]);"
                    "c.execute(\"insert into t(v) values('child')\");c.commit()", db], check=True)


@case
def test_dbwatch_foreign_write_and_mainpid_change():
    d, db, _ = fresh("watch1")
    log = os.path.join(d, "dbwatch.log")
    main = {"pid": os.getpid()}
    w = dw.Watcher(dw.Log(log), [db], lambda: main["pid"], boot_id="b")
    c = sqlite3.connect(db)
    c.execute("insert into t(v) values('main')")
    c.commit()
    c.close()
    w.one_pass()
    assert not [r for r in read_log(log) if r["type"] == "finding"], read_log(log)
    write_from_child(db)
    w.one_pass()
    f = [r for r in read_log(log) if r["type"] == "finding"]
    assert f and f[0]["kind"] == "foreign_db_write" and f[0]["pid"] != os.getpid(), f
    recs = read_log(log)
    i_f = max(i for i, r in enumerate(recs) if r["type"] == "finding")
    i_d = max(i for i, r in enumerate(recs) if r["type"] == "drained")
    assert i_f < i_d                                   # findings fsynced before the drained record


@case
def test_dbwatch_replace_and_hardlink():
    d, db, _ = fresh("watch2")
    log = os.path.join(d, "dbwatch.log")
    w = dw.Watcher(dw.Log(log), [db], os.getpid, boot_id="b")
    w.one_pass()
    os.link(db, os.path.join(d, "hard.sqlite"))
    w.last_ident = None
    w.one_pass()
    tmp = os.path.join(d, "new.sqlite")
    make_db(tmp, rows=1)
    os.replace(tmp, db)
    w.last_ident = None
    w.one_pass()
    kinds = [r["kind"] for r in read_log(log) if r["type"] == "finding"]
    assert "nlink_changed" in kinds and "db_replaced" in kinds, kinds


@case
def test_dbwatch_log_drives_export_verdict():
    d, db, _ = fresh("watch3")
    log = os.path.join(d, "dbwatch.log")
    w = dw.Watcher(dw.Log(log), [db], os.getpid, boot_id="b")
    takeover = time.monotonic_ns()
    w.one_pass()
    t_last = time.monotonic_ns()
    time.sleep(0.01)
    w.one_pass()
    assert ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last,
                              time.monotonic_ns()) is not None
    write_from_child(db)
    t_last2 = time.monotonic_ns()
    time.sleep(0.01)
    w.one_pass()
    try:
        ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last2, time.monotonic_ns())
        raise AssertionError("foreign write accepted")
    except ex.Insufficient as exc:
        assert str(exc) == "dbwatch_foreign_db_write"


@case
def test_dbwatch_restart_is_refused_by_export():
    d, db, _ = fresh("watch4")
    log = os.path.join(d, "dbwatch.log")
    code = ("import sys,os;sys.path.insert(0,%r);import pdj_dbwatch as dw;"
            "w=dw.Watcher(dw.Log(sys.argv[1]),[sys.argv[2]],os.getpid,boot_id='b');w.run()") % HERE
    p = subprocess.Popen([sys.executable, "-c", code, log, db])
    time.sleep(1.0)
    takeover = time.monotonic_ns()
    p.send_signal(signal.SIGKILL)
    p.wait()
    p2 = subprocess.Popen([sys.executable, "-c", code, log, db])
    time.sleep(1.0)
    t_last = time.monotonic_ns()
    time.sleep(6.0)
    p2.send_signal(signal.SIGKILL)
    p2.wait()
    try:
        ex.dbwatch_verdict(ex.parse_dbwatch(open(log, "rb").read()), takeover, t_last, time.monotonic_ns())
        raise AssertionError("restart accepted")
    except ex.Insufficient as exc:
        assert str(exc) == "dbwatch_restart_after_takeover", str(exc)


@case
def test_hot_journal_scan():
    d, db, _ = fresh("scan")
    open(os.path.join(d, "gone.sqlite-journal"), "wb").write(dw.HOT_MAGIC + b"x" * 100)       # base missing
    alias = os.path.join(d, "alias.sqlite")
    os.link(db, alias)                                                                       # other name
    open(alias + "-journal", "wb").write(dw.HOT_MAGIC + b"y" * 100)
    open(os.path.join(d, "empty.sqlite-journal"), "wb").close()                              # empty: fine
    make_db(os.path.join(d, "zero.sqlite"), rows=1)
    open(os.path.join(d, "zero.sqlite-journal"), "wb").write(b"\0" * 512)                    # zero header
    found = dw.scan_hot_journals([d], [db])
    reasons = sorted((os.path.basename(f["journal"]), f["reason"]) for f in found)
    assert reasons == [("alias.sqlite-journal", "db_alias"), ("gone.sqlite-journal", "base_missing")], reasons


if __name__ == "__main__":
    if not isolated():
        print("RESULT " + json.dumps({"refused": "not in the isolated namespace / private /tmp/pdj_test_ dir"}))
        sys.exit(2)
    run_cases()
    ok = all(v == "ok" for v in RESULTS.values())
    print("RESULT " + json.dumps({"ok": ok, "cases": RESULTS}, sort_keys=True))
    sys.exit(0 if ok else 1)
