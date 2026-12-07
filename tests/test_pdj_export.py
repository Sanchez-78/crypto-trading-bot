"""Phase-3a tests: export orchestration (pdj_export) with an injected fake host, files only in tmp_path."""
import json
import os
import shutil
import sqlite3
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts", "research"))
sys.path.insert(0, HERE)
import pdj_export as ex  # noqa: E402
import pdj_evaluate as ev  # noqa: E402

NS = ex.NS
T0 = 1_800_000_000.0
TAKEOVER = 10 * NS


class Host:
    """Fake host: a clock that only moves forward, live files in tmp, scripted copy failures and dbwatch log."""

    def __init__(self, tmp, kind="train", wall_start=None, fail_copies=0, corrupt_copies=0, log=None, free=1 << 40,
                 backup_delay=0.0):
        self.backup_delay = backup_delay
        self.t = 0.0
        lo, _hi = ex.window(kind, T0)
        self.wall0 = (lo + 60) if wall_start is None else wall_start
        self.mono0 = 1000 * NS
        self.fail_copies, self.corrupt_copies, self.free = fail_copies, corrupt_copies, free
        self.live = os.path.join(str(tmp), "live")
        os.makedirs(self.live)
        self.paths = {k: os.path.join(self.live, n) for k, n in (
            ("json", "paper_open_positions.json"), ("closes", "closes.sqlite"), ("cache", "cache.sqlite"),
            ("journal", "journal.sqlite"))}
        with open(self.paths["json"], "w", encoding="utf-8") as fh:
            json.dump({"T-1": {"trade_id": "T-1"}}, fh)
        for k in ("closes", "cache", "journal"):
            c = sqlite3.connect(self.paths[k])
            c.execute("CREATE TABLE t(x)")
            c.execute("INSERT INTO t VALUES (1)")
            if k == "journal":
                c.execute("CREATE TABLE runs(run_id INTEGER PRIMARY KEY, boot_id TEXT, end_kind TEXT)")
                c.execute("INSERT INTO runs VALUES (1, 'boot', 'clean')")
            c.commit()
            c.close()
        self.log = log
        self.copies = 0

    def mono_ns(self):
        self.t += 0.01
        return self.mono0 + int(self.t * NS)

    def wall(self):
        self.t += 0.01
        return self.wall0 + self.t

    def sleep(self, s):
        self.t += s

    def copy(self, src, dst):
        self.copies += 1
        if self.copies <= self.fail_copies:
            return ex.CopyResult(False, "inotify_event")
        shutil.copyfile(src, dst)
        if self.copies <= self.fail_copies + self.corrupt_copies:
            with open(dst, "r+b") as fh:
                fh.seek(100)
                fh.write(b"\xff" * 200)
        return ex.CopyResult(True)

    def now(self):
        return self.mono0 + int(self.t * NS)

    def default_log(self, stall_after=None):
        """What a watcher would have logged by now: heartbeat every 60 s, a drained pass every 5 s."""
        nonce, now = "n" * 32, self.now()
        recs = [{"type": "start", "instance_nonce": nonce, "mono": TAKEOVER - NS}]
        events = [(m, {"type": "heartbeat", "instance_nonce": nonce, "mono": m})
                  for m in range(TAKEOVER, now + 1, 60 * NS)]
        for m in range(TAKEOVER, now + 1, 5 * NS):
            if stall_after is not None and m > stall_after:
                break
            if m + NS // 10 <= now:
                events.append((m + NS // 10, {"type": "drained", "instance_nonce": nonce, "drain_start_mono": m,
                                              "drain_end_mono": m + NS // 10}))
        return recs + [r for _m, r in sorted(events, key=lambda x: x[0])]

    def read_log(self):
        recs = self.log(self) if callable(self.log) else self.default_log()
        return "\n".join(json.dumps(r) for r in recs).encode()

    def env(self):
        return ex.Env(mono_ns=self.mono_ns, wall=self.wall, boot_id=lambda: "boot", sleep=self.sleep,
                      systemctl=lambda: {"MainPID": 42, "ExecMainStartTimestampMonotonic": 5},
                      read_json_once=lambda p: open(p, "rb").read(), copy_db_once=self.copy,
                      free_bytes=lambda p: self.free, size_of=os.path.getsize, read_dbwatch_log=self.read_log,
                      backup_journal=self.backup, paths=self.paths)

    def backup(self, dst):
        self.sleep(self.backup_delay)
        shutil.copyfile(self.paths["journal"], dst)


def export(tmp, kind="train", **kw):
    h = Host(tmp, kind=kind, **kw)
    root = os.path.join(str(tmp), "archive")
    status = ex.Exporter(h.env(), kind, T0, root, TAKEOVER).run()
    return h, root, status


def test_train_export_archives_and_loads(tmp_path):
    _h, root, status = export(tmp_path)
    assert status == {"status": "archived"}
    meta = json.load(open(os.path.join(root, "meta.json")))
    assert meta["kind"] == "train" and meta["reads"]["R1"]["t1_mono"] < meta["reads"]["R1"]["end_mono"]
    assert [s["name"] for s in meta["steps"]] == ["R1:json", "R1:paper_open_positions.closes.sqlite",
                                                  "R1:cache.sqlite", "journal_backup"]
    ev.verify_archive_manifest(root, ev.REQUIRED["train"])
    assert os.path.isfile(os.path.join(root, "dbwatch.log"))


def test_final_export_r2_three_minutes_after_r1_then_finalize(tmp_path):
    h, root, status = export(tmp_path, kind="final")
    assert status == {"status": "archived_pending_journal"}
    meta = json.load(open(os.path.join(root, "meta.json")))
    r1, r2 = meta["reads"]["R1"], meta["reads"]["R2"]
    assert r2["start_mono"] >= r1["end_mono"] + 3 * ex.MIN_NS
    assert ex.finalize(h.env(), root, T0) == {"status": "refused", "reason": "before_period_end"}
    h.t += ex.period_end(T0) - h.wall0
    assert ex.finalize(h.env(), root, T0 - 1) == {"status": "refused", "reason": "T0_mismatch"}
    assert ex.finalize(h.env(), root, T0) == {"status": "archived"}
    ev.verify_archive_manifest(root, ev.REQUIRED["final"])


def test_outside_window_and_second_attempt(tmp_path):
    lo, _hi = ex.window("train", T0)
    _h, root, status = export(tmp_path / "a", wall_start=lo - 120)
    assert status == {"status": ex.INSUFFICIENT, "reason": "outside_export_window"}
    h = Host(tmp_path / "b")
    os.makedirs(tmp_path / "b" / "arch")
    open(tmp_path / "b" / "arch" / "attempt.started", "w").close()
    assert ex.Exporter(h.env(), "train", T0, str(tmp_path / "b" / "arch"), TAKEOVER).run() == {
        "status": "refused", "reason": "not_the_first_attempt"}


def test_copy_retries_and_discards(tmp_path):
    _h, root, status = export(tmp_path, fail_copies=2, corrupt_copies=1)
    assert status == {"status": "archived"}
    r1 = json.load(open(os.path.join(root, "meta.json")))["reads"]["R1"]
    assert r1["copy_attempts"]["paper_open_positions.closes.sqlite"] == 4
    assert [d["reason"] for d in r1["discarded"]] == ["inotify_event", "inotify_event", "quick_check"]


def test_copy_failing_30_times_is_insufficient(tmp_path):
    _h, root, status = export(tmp_path, fail_copies=10_000)
    assert status == {"status": ex.INSUFFICIENT, "reason": "copy_failed_30_attempts:paper_open_positions.closes.sqlite"}
    assert not os.path.exists(os.path.join(root, "R1", "paper_open_positions.closes.sqlite"))


def test_archive_space(tmp_path):
    _h, root, status = export(tmp_path, free=1)
    assert status["reason"] == "archive_space" and not os.path.exists(root)      # without any write


def test_unparseable_json(tmp_path):
    h = Host(tmp_path)
    with open(h.paths["json"], "w") as fh:
        fh.write("{broken")
    status = ex.Exporter(h.env(), "train", T0, str(tmp_path / "arch"), TAKEOVER).run()
    assert status["reason"] == "json_unparseable"


def _log_with(extra=None, nonce_drained=None, restart=False, gap=False):
    def make(h):
        recs = h.default_log()
        if extra:
            recs.insert(2, extra)
        if restart:
            recs.insert(3, {"type": "start", "instance_nonce": "m" * 32, "mono": TAKEOVER + 120 * NS})
        if gap:
            recs = [r for r in recs if not (r["type"] == "heartbeat" and TAKEOVER + 100 * NS < r["mono"]
                                            < TAKEOVER + 900 * NS)]
        if nonce_drained:
            for r in recs:
                if r["type"] == "drained":
                    r["instance_nonce"] = nonce_drained
        return recs
    return make


@pytest.mark.parametrize("kw, reason", [
    ({"extra": {"type": "finding", "kind": "foreign_db_write", "mono": TAKEOVER + 61 * NS, "pid": 7}},
     "dbwatch_foreign_db_write"),
    ({"extra": {"type": "finding", "kind": "overflow", "mono": TAKEOVER + 61 * NS}}, "dbwatch_overflow"),
    ({"restart": True}, "dbwatch_restart_after_takeover"),
    ({"gap": True}, "dbwatch_heartbeat_gap"),
    ({"nonce_drained": "x" * 32}, "dbwatch_not_drained_within_5_min"),
])
def test_dbwatch_rules(tmp_path, kw, reason):
    _h, _root, status = export(tmp_path, log=_log_with(**kw))
    assert status == {"status": ex.INSUFFICIENT, "reason": reason}


def test_drained_must_start_after_last_read():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS},
            {"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 2 * NS,
             "drain_end_mono": TAKEOVER + 3 * NS}]
    now = TAKEOVER + 10 * NS
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + 2 * NS, now) is None          # not strictly after
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + NS, now)["drain_start_mono"] == TAKEOVER + 2 * NS


def test_finding_before_takeover_is_ignored():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "finding", "kind": "foreign_db_write", "mono": TAKEOVER - NS},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS},
            {"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 2 * NS,
             "drain_end_mono": TAKEOVER + 3 * NS}]
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + NS, TAKEOVER + 10 * NS) is not None



# ── round-2 regressions (Codex review 3a-2 round 1) ──────────────────────────────────────────────────────
def test_finding_logged_before_drained_counts_even_with_later_time():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS},
            {"type": "finding", "kind": "foreign_db_write", "mono": TAKEOVER + 9 * NS},     # processed late
            {"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 5 * NS,
             "drain_end_mono": TAKEOVER + 10 * NS}]
    with pytest.raises(ex.Insufficient, match="dbwatch_foreign_db_write"):
        ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + 2 * NS, TAKEOVER + 20 * NS)


def test_unknown_finding_and_invalid_time():
    base = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS}]
    tail = [{"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 5 * NS,
             "drain_end_mono": TAKEOVER + 6 * NS}]
    with pytest.raises(ex.Insufficient, match="dbwatch_unknown_finding"):
        ex.dbwatch_verdict(base + [{"type": "finding", "kind": "weird", "mono": TAKEOVER + 2 * NS}] + tail,
                           TAKEOVER, TAKEOVER + 2 * NS, TAKEOVER + 20 * NS)
    with pytest.raises(ex.Insufficient, match="dbwatch_finding_time_invalid"):
        ex.dbwatch_verdict(base + [{"type": "finding", "kind": "gap", "mono": "x"}] + tail,
                           TAKEOVER, TAKEOVER + 2 * NS, TAKEOVER + 20 * NS)


def test_drained_records_do_not_mask_missing_heartbeats():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0}]
    recs += [{"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + k * 5 * NS,
              "drain_end_mono": TAKEOVER + k * 5 * NS + 1} for k in range(1, 200)]
    with pytest.raises(ex.Insufficient, match="dbwatch_heartbeat_gap"):
        ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + 600 * NS, TAKEOVER + 2000 * NS)


def test_drained_in_the_future_or_late():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS},
            {"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 2 * NS,
             "drain_end_mono": TAKEOVER + 50 * NS}]
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + NS, TAKEOVER + 10 * NS) is None   # end after now
    late = [dict(r) for r in recs]
    late[2].update(drain_start_mono=TAKEOVER + 2 * NS, drain_end_mono=TAKEOVER + 400 * NS)
    late.insert(2, {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + 2 * NS})
    with pytest.raises(ex.Insufficient, match="dbwatch_drained_late"):
        ex.dbwatch_verdict(late, TAKEOVER, TAKEOVER + NS, TAKEOVER + 500 * NS)


def test_stalled_watcher_times_out(tmp_path):
    _h, _root, status = export(tmp_path, log=lambda h: h.default_log(stall_after=TAKEOVER))
    assert status == {"status": ex.INSUFFICIENT, "reason": "dbwatch_not_drained_within_5_min"}


def test_train_backup_after_window_refused(tmp_path):
    lo, hi = ex.window("train", T0)
    _h, root, status = export(tmp_path, wall_start=hi - 30, backup_delay=60.0)     # only the backup is late
    assert status == {"status": ex.INSUFFICIENT, "reason": "read_ended_after_window"}
    steps = json.load(open(os.path.join(root, "meta.json")))["steps"]
    assert steps[2]["end_wall"] <= hi < steps[3]["end_wall"]


def test_space_counts_every_copy(tmp_path):
    h = Host(tmp_path)
    with open(h.paths["journal"], "ab") as fh:
        fh.write(b"\0" * 4096)
    need = 6 * ex.GIB + 3 * sum(os.path.getsize(h.paths[k]) for k in ("json", "closes", "cache", "journal"))
    h.free = need - 1
    status = ex.Exporter(h.env(), "train", T0, str(tmp_path / "arch"), TAKEOVER).run()
    assert not os.path.exists(tmp_path / "arch")
    assert status["reason"] == "archive_space"


def test_finalize_refuses_changed_archive(tmp_path):
    h, root, status = export(tmp_path, kind="final")
    with open(os.path.join(root, "R1", "paper_open_positions.json"), "ab") as fh:
        fh.write(b" ")
    h.t += ex.period_end(T0) - h.wall0
    assert ex.finalize(h.env(), root, T0)["reason"] == "manifest_mismatch:R1/paper_open_positions.json"


def test_finalize_needs_end_kind_of_the_export_boot(tmp_path):
    h, root, _status = export(tmp_path, kind="final")
    c = sqlite3.connect(h.paths["journal"])
    c.execute("UPDATE runs SET end_kind=NULL")
    c.commit()
    c.close()
    h.t += ex.period_end(T0) - h.wall0
    assert ex.finalize(h.env(), root, T0)["reason"] == "journal_end_kind_missing"
    assert not os.path.exists(os.path.join(root, "decision_journal.sqlite"))


def test_archive_parent_must_be_real(tmp_path):
    h = Host(tmp_path)
    status = ex.Exporter(h.env(), "train", T0, str(tmp_path / "missing" / "arch"), TAKEOVER).run()
    assert status == {"status": "refused", "reason": "archive_parent_not_a_real_directory"}



# ── round-3 regressions (Codex review 3a-2 round 2) ──────────────────────────────────────────────────────
def test_negative_finding_time_is_invalid():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS},
            {"type": "finding", "kind": "foreign_db_write", "mono": -5},
            {"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 2 * NS,
             "drain_end_mono": TAKEOVER + 3 * NS}]
    with pytest.raises(ex.Insufficient, match="dbwatch_finding_time_invalid"):
        ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + NS, TAKEOVER + 10 * NS)


def test_finalize_needs_the_exact_file_set(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    with open(os.path.join(root, "manifest.sha256"), "w") as fh:
        fh.write("")
    assert ex.finalize(h.env(), root, T0)["reason"] == "manifest_file_set_mismatch"


def test_finalize_existing_target_and_bad_schema(tmp_path):
    h, root, _s = export(tmp_path / "a", kind="final")
    h.t += ex.period_end(T0) - h.wall0
    c = sqlite3.connect(h.paths["journal"])
    c.execute("DROP TABLE runs")
    c.commit()
    c.close()
    assert ex.finalize(h.env(), root, T0)["reason"] == "journal_copy_schema"
    assert not os.path.exists(os.path.join(root, "decision_journal.sqlite"))


def test_copy_target_created_exclusively(tmp_path):
    h = Host(tmp_path)
    seen = []

    def copy(src, dst):
        seen.append(os.path.getsize(dst))               # the exporter created it empty before the copy
        return h.copy(src, dst)
    env = h.env()
    env.copy_db_once = copy
    status = ex.Exporter(env, "train", T0, str(tmp_path / "arch"), TAKEOVER).run()
    assert status == {"status": "archived"} and seen == [0, 0]



# ── round-4 regressions (Codex review 3a-2 round 3) ──────────────────────────────────────────────────────
def test_duplicate_manifest_path_refused(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    man = os.path.join(root, "manifest.sha256")
    lines = open(man).read().splitlines()
    meta_line = next(l for l in lines if l.endswith("  meta.json"))
    with open(man, "w") as fh:
        fh.write("\n".join(["0" * 64 + "  meta.json"] + lines) + "\n")
    assert ex.finalize(h.env(), root, T0)["reason"] == "manifest_duplicate_path:meta.json"
    assert meta_line


def test_concurrent_finalize_is_deterministic(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    lock = os.path.abspath(root) + ".finalize.lock"
    fd = os.open(lock, os.O_CREAT | os.O_WRONLY)
    assert ex._try_lock(fd)                                              # another finalize holds the lock
    try:
        assert ex.finalize(h.env(), root, T0) == {"status": "refused", "reason": "finalize_in_progress"}
    finally:
        os.close(fd)                                                     # holder gone -> lock released
    assert ex.finalize(h.env(), root, T0) == {"status": "archived"}


def test_stale_lock_file_without_holder_does_not_block(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    open(os.path.abspath(root) + ".finalize.lock", "w").close()          # left by a killed finalize
    assert ex.finalize(h.env(), root, T0) == {"status": "archived"}


def test_manifest_failure_rolls_back_to_pending(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    real = ex.write_manifest
    ex.write_manifest = lambda r: (_ for _ in ()).throw(OSError("disk"))
    try:
        assert ex.finalize(h.env(), root, T0)["reason"] == "finalize_write_failed"
    finally:
        ex.write_manifest = real
    assert not os.path.exists(os.path.join(root, "decision_journal.sqlite"))
    ex.verify_manifest(root, ex.FINAL_PENDING)                           # consistent pending archive again
    assert ex.finalize(h.env(), root, T0) == {"status": "archived"}


def test_failed_seal_removes_sidecars(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    env = h.env()

    def backup(dst):
        shutil.copyfile(h.paths["journal"], dst)
        open(dst + "-wal", "wb").close()                # left behind -> seal fails
    env.backup_journal = backup
    real = ex.seal_db
    ex.seal_db = lambda p: (_ for _ in ()).throw(ex.Insufficient("archive_db_sidecar_left"))
    try:
        assert ex.finalize(env, root, T0)["reason"] == "journal_copy_failed"
    finally:
        ex.seal_db = real
    assert not any(n.startswith("decision_journal") for n in os.listdir(root))



def test_meta_write_failure_keeps_old_meta_and_drops_copy(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    import tempfile
    real, real_mkstemp = ex.write_json_replace, tempfile.mkstemp

    def no_space(*a, **k):
        raise OSError(28, "No space left")
    ex.write_json_replace = no_space
    tempfile.mkstemp = no_space                          # ENOSPC persists: any further write must not be needed
    try:
        assert ex.finalize(h.env(), root, T0)["reason"] == "finalize_write_failed"
    finally:
        ex.write_json_replace, tempfile.mkstemp = real, real_mkstemp
    assert not os.path.exists(os.path.join(root, "decision_journal.sqlite"))
    ex.verify_manifest(root, ex.FINAL_PENDING)
    assert ex.finalize(h.env(), root, T0) == {"status": "archived"}



def test_rollback_reports_when_copy_cannot_be_removed(tmp_path):
    h, root, _s = export(tmp_path, kind="final")
    h.t += ex.period_end(T0) - h.wall0
    real_m, real_r = ex.write_manifest, ex.remove_copy
    ex.write_manifest = lambda r: (_ for _ in ()).throw(OSError("disk"))
    ex.remove_copy = lambda p: (_ for _ in ()).throw(OSError("busy"))
    try:
        assert ex.finalize(h.env(), root, T0)["reason"] == "finalize_rollback_incomplete"
    finally:
        ex.write_manifest, ex.remove_copy = real_m, real_r
    meta = json.load(open(os.path.join(root, "meta.json")))
    assert meta["status"]["status"] == "archived_pending_journal"          # old metadata restored anyway
