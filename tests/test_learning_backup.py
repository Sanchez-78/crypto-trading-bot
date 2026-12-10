"""scripts/ops/learning_backup.py on a fake server tree in tmp_path (no real runtime DB is opened)."""
import json
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "ops"))
import learning_backup as lb  # noqa: E402


def _tree(root, outcome_rows=3):
    (root / "local_learning_storage").mkdir(parents=True)
    (root / "data").mkdir()
    c = sqlite3.connect(root / "local_learning_storage" / "cache.sqlite")
    c.execute("CREATE TABLE closed_trades (trade_id TEXT, symbol TEXT, side TEXT, regime TEXT, tp_sl_profile TEXT,"
              " entry_ts REAL, exit_ts REAL, pnl_pct REAL, tags_json TEXT, learning_source TEXT, paper_source TEXT)")
    for i in range(outcome_rows):
        c.execute("INSERT INTO closed_trades VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  ("t%d" % i, "BTCUSDT", "BUY", "BULL", "p", i, i + 1.5, -0.1, '["x"]', "probe",
                   "p0_8_plus_evidence_collection"))
    c.execute("INSERT INTO closed_trades VALUES ('old','X','BUY','R','p',1,2,0.1,NULL,'s','strict_take')")
    c.commit()
    c.close()
    j = sqlite3.connect(root / "data" / "paper_open_positions.closes.sqlite")
    j.execute("CREATE TABLE paper_close_journal (id INTEGER PRIMARY KEY, stage TEXT)")
    j.execute("INSERT INTO paper_close_journal (stage) VALUES ('done')")
    j.commit()
    j.close()
    (root / "local_learning_storage" / "performance_epoch.json").write_text('{"epoch": 1}')
    return root


def test_snapshot_then_verify_round_trip(tmp_path):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    m = lb.snapshot(root, out)
    assert m["attempt"] == 1
    cache = m["files"]["local_learning_storage__cache.sqlite"]
    assert cache["outcomes"]["rows"] == 3 and cache["counts"] == {"closed_trades": 4}
    assert set(m["files"]) == {"local_learning_storage__cache.sqlite", "data__paper_open_positions.closes.sqlite",
                               "local_learning_storage__performance_epoch.json"}       # optional ones absent
    assert lb.verify(out) == {"verified": 3, "outcome_rows": 3}


def test_sources_are_not_modified(tmp_path):
    root = _tree(tmp_path / "srv")
    before = {p: lb.sha256(p) for p in root.rglob("*") if p.is_file()}
    out = tmp_path / "out"
    out.mkdir()
    lb.snapshot(root, out)
    assert {p: lb.sha256(p) for p in root.rglob("*") if p.is_file()} == before


def test_changed_sources_retry_the_whole_set(tmp_path, monkeypatch):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    states = iter([{"a": 1}, {"a": 2}, {"a": 2}, {"a": 2}])
    monkeypatch.setattr(lb, "file_state", lambda r: next(states))
    monkeypatch.setattr(lb.time, "sleep", lambda s: None)
    assert lb.snapshot(root, out)["attempt"] == 2


def test_always_changing_sources_give_up(tmp_path, monkeypatch):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    counter = iter(range(100))
    monkeypatch.setattr(lb, "file_state", lambda r: {"n": next(counter)})
    monkeypatch.setattr(lb.time, "sleep", lambda s: None)
    with pytest.raises(SystemExit, match="sources_kept_changing"):
        lb.snapshot(root, out)


@pytest.mark.parametrize("case", ["missing_required", "empty_outcomes", "non_empty_out"])
def test_snapshot_refuses(tmp_path, case):
    root = _tree(tmp_path / "srv", outcome_rows=0 if case == "empty_outcomes" else 2)
    out = tmp_path / "out"
    out.mkdir()
    if case == "missing_required":
        os.remove(root / "data" / "paper_open_positions.closes.sqlite")
    if case == "non_empty_out":
        (out / "x").write_text("x")
    with pytest.raises(SystemExit):
        lb.snapshot(root, out)


def test_verify_catches_tampering(tmp_path):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    lb.snapshot(root, out)
    p = out / "local_learning_storage__cache.sqlite"
    p.write_bytes(p.read_bytes()[:-10] + b"0123456789")
    with pytest.raises(SystemExit, match="sha256_mismatch"):
        lb.verify(out)


def test_verify_catches_wrong_outcomes_even_with_matching_sha(tmp_path):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    lb.snapshot(root, out)
    m = json.loads((out / "manifest.json").read_text())
    m["files"]["local_learning_storage__cache.sqlite"]["outcomes"]["sha256"] = "0" * 64
    (out / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(SystemExit, match="outcome_mismatch"):
        lb.verify(out)


def _set(tmp_path):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    lb.snapshot(root, out)
    return out


@pytest.mark.parametrize("mutation,error", [
    (lambda f: f.pop("data__paper_open_positions.closes.sqlite"), "manifest_file_set"),
    (lambda f: f.pop("local_learning_storage__performance_epoch.json"), "manifest_file_set"),
    (lambda f: f["data__paper_open_positions.closes.sqlite"].pop("counts"), "manifest_missing_counts"),
    (lambda f: f["local_learning_storage__cache.sqlite"].pop("outcomes"), "manifest_missing_outcomes"),
    (lambda f: f.__setitem__("evil.sqlite", {"source": "evil.sqlite", "sha256": "0"}), "manifest_file_set"),
    (lambda f: f["local_learning_storage__cache.sqlite"].__setitem__("source", "data/x.sqlite"), "manifest_bad_source"),
    (lambda f: f["local_learning_storage__cache.sqlite"].__setitem__("source", "local_learning_storage__cache.sqlite"),
     "manifest_bad_source"),
])
def test_verify_rejects_incomplete_or_foreign_manifest(tmp_path, mutation, error):
    out = _set(tmp_path)
    m = json.loads((out / "manifest.json").read_text())
    mutation(m["files"])
    (out / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(SystemExit, match=error):
        lb.verify(out)


def test_lock_budget_interrupts_and_releases_the_read_lock(tmp_path):
    root = _tree(tmp_path / "srv")
    src = root / "data" / "paper_open_positions.closes.sqlite"
    w = sqlite3.connect(src, timeout=0)
    w.executemany("INSERT INTO paper_close_journal (stage) VALUES (?)", [("x" * 500,)] * 20000)
    w.commit()
    with pytest.raises(lb.LockBudgetExceeded):
        lb.copy_sqlite(src, tmp_path / "copy.sqlite", False, budget_s=0.0)
    w.execute("INSERT INTO paper_close_journal (stage) VALUES ('after')")   # timeout=0: fails if still locked
    w.commit()
    w.close()


def test_lock_budget_retries_the_set(tmp_path, monkeypatch):
    root = _tree(tmp_path / "srv")
    out = tmp_path / "out"
    out.mkdir()
    real, calls = lb.copy_sqlite, []

    def flaky(src, dst, want, *a, **k):
        calls.append(src)
        if len(calls) == 1:
            raise lb.LockBudgetExceeded("query")
        return real(src, dst, want, *a, **k)
    monkeypatch.setattr(lb, "copy_sqlite", flaky)
    monkeypatch.setattr(lb.time, "sleep", lambda s: None)
    assert lb.snapshot(root, out)["attempt"] == 2
    assert lb.verify(out)["verified"] == 3


def test_row_counts_are_interruptible(tmp_path):
    db = tmp_path / "big.sqlite"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE t (x TEXT)")
    c.executemany("INSERT INTO t VALUES (?)", [("y" * 50,)] * 20000)
    c.commit()
    calls = []
    c.set_progress_handler(lambda: calls.append(1) or 1, 1000)   # interrupt at the first chance
    with pytest.raises(sqlite3.OperationalError, match="interrupt"):
        lb.table_counts(c)
    assert calls                                                 # COUNT(*) would never reach the handler
    c.close()


def test_busy_source_is_bounded_and_retried(tmp_path, monkeypatch):
    import time as _t
    root = _tree(tmp_path / "srv")
    src = root / "data" / "paper_open_positions.closes.sqlite"
    holder = sqlite3.connect(src, isolation_level=None)
    holder.execute("BEGIN EXCLUSIVE")
    t0 = _t.monotonic()
    with pytest.raises(lb.LockBudgetExceeded, match="busy"):
        lb.copy_sqlite(src, tmp_path / "c.sqlite", False, budget_s=0.3)
    assert _t.monotonic() - t0 < 2.0
    holder.execute("ROLLBACK")
    holder.close()


def test_vanishing_journal_does_not_abort(tmp_path, monkeypatch):
    root = _tree(tmp_path / "srv")
    journal = str(root / "local_learning_storage" / "cache.sqlite-journal")
    real_stat, real_exists = lb.Path.stat, lb.Path.exists

    def exists(self, *a, **k):                          # it was there at the existence check ...
        return True if str(self) == journal else real_exists(self, *a, **k)

    def stat(self, *a, **k):                            # ... and gone before stat()
        if str(self) == journal:
            raise FileNotFoundError(journal)
        return real_stat(self, *a, **k)
    monkeypatch.setattr(lb.Path, "exists", exists)
    monkeypatch.setattr(lb.Path, "stat", stat)
    state = lb.file_state(root)
    assert "local_learning_storage/cache.sqlite" in state
    assert "local_learning_storage/cache.sqlite-journal" not in state
