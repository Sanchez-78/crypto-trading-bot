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

    def __init__(self, tmp, kind="train", wall_start=None, fail_copies=0, corrupt_copies=0, log=None, free=1 << 40):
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

    def default_log(self):
        nonce = "n" * 32
        recs = [{"type": "start", "instance_nonce": nonce, "mono": TAKEOVER - NS}]
        recs += [{"type": "heartbeat", "instance_nonce": nonce, "mono": m}
                 for m in range(TAKEOVER, self.mono0 + int((self.t + 4000) * NS), 60 * NS)]
        last = recs[-1]["mono"]
        recs.append({"type": "drained", "instance_nonce": nonce, "drain_start_mono": last + NS,
                     "drain_end_mono": last + 2 * NS})
        return recs

    def read_log(self):
        recs = self.log(self) if callable(self.log) else self.default_log()
        return "\n".join(json.dumps(r) for r in recs).encode()

    def env(self):
        return ex.Env(mono_ns=self.mono_ns, wall=self.wall, boot_id=lambda: "boot", sleep=self.sleep,
                      systemctl=lambda: {"MainPID": 42, "ExecMainStartTimestampMonotonic": 5},
                      read_json_once=lambda p: open(p, "rb").read(), copy_db_once=self.copy,
                      free_bytes=lambda p: self.free, size_of=os.path.getsize, read_dbwatch_log=self.read_log,
                      backup_journal=lambda dst: shutil.copyfile(self.paths["journal"], dst), paths=self.paths)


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
                                                  "R1:cache.sqlite"]
    ev.verify_archive_manifest(root, ev.REQUIRED["train"])
    assert os.path.isfile(os.path.join(root, "dbwatch.log"))


def test_final_export_r2_three_minutes_after_r1_then_finalize(tmp_path):
    h, root, status = export(tmp_path, kind="final")
    assert status == {"status": "archived_pending_journal"}
    meta = json.load(open(os.path.join(root, "meta.json")))
    r1, r2 = meta["reads"]["R1"], meta["reads"]["R2"]
    assert r2["start_mono"] >= r1["end_mono"] + 3 * ex.MIN_NS
    assert ex.finalize(h.env(), root, T0, lambda: "clean") == {"status": "refused", "reason": "before_period_end"}
    h.t += ex.period_end(T0) - h.wall0
    assert ex.finalize(h.env(), root, T0, lambda: None)["reason"] == "journal_end_kind_missing"
    assert ex.finalize(h.env(), root, T0, lambda: "clean") == {"status": "archived"}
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
    _h, _root, status = export(tmp_path, free=1)
    assert status["reason"] == "archive_space"


def test_unparseable_json(tmp_path):
    h = Host(tmp_path)
    with open(h.paths["json"], "w") as fh:
        fh.write("{broken")
    status = ex.Exporter(h.env(), "train", T0, str(tmp_path / "arch"), TAKEOVER).run()
    assert status["reason"] == "json_unparseable"


def _log_with(extra=None, nonce_drained=None, drain_start_delta=10 * NS, restart=False, gap=False):
    def make(h):
        recs = h.default_log()
        if extra:
            recs.insert(2, extra)
        if restart:
            recs.insert(3, {"type": "start", "instance_nonce": "m" * 32, "mono": TAKEOVER + 120 * NS})
        if gap:
            recs = [r for r in recs if not (r["type"] == "heartbeat" and TAKEOVER + 100 * NS < r["mono"]
                                            < TAKEOVER + 900 * NS)]
        d = recs[-1]
        if nonce_drained:
            d["instance_nonce"] = nonce_drained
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
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + 2 * NS) is None          # not strictly after
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + NS)["drain_start_mono"] == TAKEOVER + 2 * NS


def test_finding_before_takeover_is_ignored():
    recs = [{"type": "start", "instance_nonce": "n", "mono": 0},
            {"type": "finding", "kind": "foreign_db_write", "mono": TAKEOVER - NS},
            {"type": "heartbeat", "instance_nonce": "n", "mono": TAKEOVER + NS},
            {"type": "drained", "instance_nonce": "n", "drain_start_mono": TAKEOVER + 2 * NS,
             "drain_end_mono": TAKEOVER + 3 * NS}]
    assert ex.dbwatch_verdict(recs, TAKEOVER, TAKEOVER + NS) is not None
