"""P0.8+ learning → Firebase copy + telemetry (Codex design 2026-12-10, P2/P3). Loads the artifact by path;
never opens a real runtime DB (temp SQLite only) and never talks to Firestore (fake client)."""
import dataclasses
import importlib.util
import json
import sqlite3
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
P08 = ROOT / "_workspace" / "firebase_fixes_20261210" / "p08"
_n = 0


def _load(path: Path):
    global _n
    _n += 1
    spec = importlib.util.spec_from_file_location("p08_mod_%d" % _n, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod                       # dataclasses look their module up while it executes
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.modules.pop(spec.name, None)
    return mod


@pytest.fixture
def m(monkeypatch):
    mod = _load(P08 / "src" / "services" / "p08_learning_firebase.py")
    monkeypatch.setenv(mod.FLAG, "1")
    monkeypatch.setattr(mod, "_ensure_thread", lambda: None)
    return mod


def _ctx(key="a" * 64):
    return (SimpleNamespace(learning_source="trend_cost_aware_v1", symbol="ETHUSDT", regime="TREND", side="BUY",
                            exit_profile="p"),
            lambda n, ctx_n=0, action="ADAPTIVE": SimpleNamespace(
                context_key=key, cohort="c" * 64, action=action, n=n, context_n=ctx_n, mean_net_bps=-3.2,
                probability=0.42, last_close_ms=5, training_hash="d" * 64))


def _out(*ids):
    return [SimpleNamespace(trade_id=i, exit_ms=k + 1) for k, i in enumerate(ids)]



# ── P3 ────────────────────────────────────────────────────────────────────────────────────────────────
def _snap(m):
    s = m.close_interval()
    m.ack_interval(s["seq"])
    return s


def test_disabled_records_nothing(m, monkeypatch):
    monkeypatch.delenv(m.FLAG)
    ctx, dec = _ctx()
    m.note_evaluation(ctx, _out("t1"), dec(1))
    assert _snap(m)["evaluations"] == 0


def test_first_read_of_each_window_is_baseline(m):
    ctx, dec = _ctx()
    m.note_evaluation(ctx, _out("t1", "t2"), dec(2))              # baseline of this window
    m.note_evaluation(ctx, _out("t1", "t2", "t3"), dec(3))        # before the first snapshot: still counted
    m.note_evaluation(ctx, _out("t1", "t2", "t3"), dec(3))        # same ids again: no double count
    s = _snap(m)
    assert s["baselines"] == 1 and s["new_ids"] == 1 and s["last_new_trade_id"] == "t3" and s["evaluations"] == 3
    assert s["contexts"][0]["policy_n"] == 3 and s["contexts"][0]["probability"] == 0.42
    other = SimpleNamespace(**dict(vars(ctx), learning_source="volatility_breakout_v1"))
    m.note_evaluation(other, _out("v1", "v2"), dec(2))             # a new window: baseline, not "learned"
    s = _snap(m)
    assert s["baselines"] == 1 and s["new_ids"] == 0
    s = _snap(m)
    assert s["evaluations"] == 0 and s["new_ids"] == 0             # idle period: nothing claimed


def test_failed_publish_is_merged_not_lost(m, monkeypatch):
    ctx, dec = _ctx()
    m.note_evaluation(ctx, _out("t1"), dec(1))
    m.note_evaluation(ctx, _out("t1", "t2"), dec(2))
    calls = []

    def publish(snap):
        calls.append(snap)
        if len(calls) == 1:
            raise RuntimeError("network")
    monkeypatch.setattr(m, "publish_snapshot", publish)
    m.cycle(None, "x")
    m.note_evaluation(ctx, _out("t1", "t2", "t3"), dec(3))
    m.cycle(None, "x")
    assert calls[1]["seq"] == calls[0]["seq"] and calls[1]["merged_intervals"] == 2
    assert calls[1]["new_ids"] == 2 and calls[1]["evaluations"] == 3 and calls[1]["last_new_trade_id"] == "t3"
    m.cycle(None, "x")
    assert calls[2]["seq"] == calls[0]["seq"] + 1 and calls[2]["evaluations"] == 0


def test_budget_hold_and_bounds(m, monkeypatch):
    monkeypatch.setattr(m, "MAX_CONTEXTS", 3)
    for k in range(5):
        ctx, dec = _ctx(key=str(k) * 64)
        m.note_evaluation(ctx, _out(), dec(0, action="HOLD"), "symbol_budget")
    s = _snap(m)
    assert s["budget_holds"] == 5 and len(s["contexts"]) == 3 and s["contexts"][0]["context_key"] == "4" * 64


def test_note_never_raises(m):
    m.note_evaluation(None, None, None)
    m.note_evaluation(object(), [object()], object(), 1)


def test_dead_worker_is_restarted(monkeypatch):
    mod = _load(P08 / "src" / "services" / "p08_learning_firebase.py")
    started = []

    class T:
        def __init__(self, **kw):
            self.alive = True

        def start(self):
            started.append(self)

        def is_alive(self):
            return self.alive
    monkeypatch.setattr(mod.threading, "Thread", T)
    mod._ensure_thread()
    mod._ensure_thread()
    assert len(started) == 1
    started[0].alive = False
    mod._ensure_thread()
    assert len(started) == 2


def test_worker_survives_init_failure(monkeypatch):
    mod = _load(P08 / "src" / "services" / "p08_learning_firebase.py")
    seen, sleeps = [], []

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) > 2:
            raise SystemExit
    monkeypatch.setattr(mod.time, "sleep", sleep)
    monkeypatch.setattr(mod, "_db_path", lambda: (_ for _ in ()).throw(RuntimeError("no cache yet")))
    monkeypatch.setattr(mod, "cycle", lambda ex, err=None: seen.append((ex, err)))
    with pytest.raises(SystemExit):
        mod._worker()
    assert seen == [(None, "RuntimeError"), (None, "RuntimeError")]       # retried every cycle


# ── evaluate() hook: the decision is identical with and without (and with a failing) telemetry ─────────
def _evaluate_both(monkeypatch, tmp_path, learning_source, note):
    fake_cache = types.ModuleType("src.services.local_persistent_cache")
    fake_cache.LOCAL_DB_PATH = str(tmp_path / "x.sqlite")
    fake_neural = types.ModuleType("src.services.paper_neural_context")
    fake_neural.for_signal = lambda s: {}
    fake_p08 = types.ModuleType("src.services.p08_learning_firebase")
    fake_p08.note_evaluation = note
    monkeypatch.setitem(sys.modules, "src.services.local_persistent_cache", fake_cache)
    monkeypatch.setitem(sys.modules, "src.services.paper_neural_context", fake_neural)
    monkeypatch.setitem(sys.modules, "src.services.p08_learning_firebase", fake_p08)
    fake_budget = types.ModuleType("src.services.paper_learning_budget")
    import src.services.paper_learning_budget as real_budget
    fake_budget.SOURCES = real_budget.SOURCES
    fake_budget.current_reason = lambda symbol, now_ms: "symbol_budget"
    signal = SimpleNamespace(shadow_only=False, evidence_only=True, side="LONG", learning_source=learning_source,
                             strategy_version="v1", exit_profile="p", symbol="ETHUSDT", regime="TREND",
                             generated_processing_time_ms=10_000_000, signal_id="sig-1")
    decisions = []
    for path in (P08 / "server_copy" / "paper_source_learning.py", P08 / "src" / "services" / "paper_source_learning.py"):
        mod = _load(path)
        monkeypatch.setattr(mod, "enabled", lambda: True)
        monkeypatch.setattr(mod, "validate_config", lambda: None)
        monkeypatch.setattr(mod, "profile_signature", lambda: "sig")
        monkeypatch.setattr(mod, "probe_signal_valid", lambda s: True)
        monkeypatch.setattr(mod, "read_outcomes", lambda db, ctx, as_of_ms: [
            mod.ClosedOutcome("t%d" % k, ctx.key, 1000 + k, 2000 + k, float(k - 3)) for k in range(8)])
        monkeypatch.setitem(sys.modules, "src.services.paper_learning_budget", fake_budget)
        decisions.append(mod.evaluate(signal))
    return decisions[0], decisions[1], [dataclasses.asdict(d) for d in decisions]


@pytest.mark.parametrize("note_raises", [False, True])
def test_evaluate_decision_unchanged(monkeypatch, tmp_path, note_raises):
    seen = []

    def note(context, outcomes, decision, hold):
        seen.append((len(outcomes), decision.action, hold))
        if note_raises:
            raise RuntimeError("boom")
    old, new, (a, b) = _evaluate_both(monkeypatch, tmp_path, "trend_cost_aware_v1", note)
    assert a == b and seen == [(8, new.action, None)]


def test_evaluate_reports_budget_hold(monkeypatch, tmp_path):
    import src.services.paper_learning_budget as real_budget
    probe = sorted(real_budget.SOURCES)[0]
    seen = []
    old, new, (a, b) = _evaluate_both(monkeypatch, tmp_path, probe, lambda c, o, d, h: seen.append((d.action, h)))
    assert a == b and new.action == "HOLD" and seen == [("HOLD", "symbol_budget")]


# ── P2 ────────────────────────────────────────────────────────────────────────────────────────────────
def _db(tmp_path, rows):
    path = tmp_path / "cache.sqlite"
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE closed_trades (id INTEGER PRIMARY KEY, trade_id TEXT UNIQUE, symbol TEXT, side TEXT,"
              " regime TEXT, tp_sl_profile TEXT, entry_ts REAL, exit_ts REAL, pnl_pct REAL, tags_json TEXT,"
              " learning_source TEXT, paper_source TEXT)")
    for r in rows:
        c.execute("INSERT OR REPLACE INTO closed_trades (trade_id,symbol,side,regime,tp_sl_profile,entry_ts,exit_ts,"
                  "pnl_pct,tags_json,learning_source,paper_source) VALUES (?,?,?,?,?,?,?,?,?,?,?)", r)
    c.commit()
    c.close()
    return path


def _row(tid, exit_ts, src="trend_cost_aware_v1", paper="p0_8_plus_evidence_collection", pnl=-0.001, tags="[]"):
    return (tid, "ETHUSDT", "BUY", "TREND", "p", exit_ts - 60, exit_ts, pnl, tags, src, paper)


WINDOW_SQL = ("SELECT trade_id FROM closed_trades WHERE paper_source=? AND learning_source=? AND exit_ts<=? "
              "ORDER BY exit_ts DESC, trade_id DESC LIMIT ?")       # = read_outcomes' SQL
INSERT = ("INSERT OR REPLACE INTO closed_trades (trade_id,symbol,side,regime,tp_sl_profile,entry_ts,exit_ts,"
          "pnl_pct,tags_json,learning_source,paper_source) VALUES (?,?,?,?,?,?,?,?,?,?,?)")


def test_full_history_export_reproduces_every_window(m, tmp_path):
    rows = [_row("a%02d" % k, 100 + 10 * k) for k in range(8)] + [
        _row("b%02d" % k, 105 + 10 * k, src="volatility_breakout_v1") for k in range(2)]
    path = _db(tmp_path, rows)
    c = sqlite3.connect(path)
    sent = {}

    def writer(d, r, res):
        res()
        sent[(d["trade_id"], r)] = (r, d)
        return "created"
    ex = m.Exporter(path, tmp_path / "s.json", writer=writer, today=lambda: "d")

    def drain():
        while any(v for k, v in ex.run_once().items() if k != "stopped"):
            pass
    drain()
    # later: a new close, a late close, a replaced close with changed P/L, one whose exit_ts moves back
    # (Codex r2 case: an old row re-enters the window), a revert to the earlier content, another source
    for r in [_row("a90", 500), _row("a91", 165), _row("a07", 170, pnl=0.7), _row("a06", 50),
              _row("a07", 170), _row("b90", 600, src="volatility_breakout_v1")]:
        c.execute(INSERT, r)
        c.commit()
        drain()
    (tmp_path / "restore").mkdir()
    rc = sqlite3.connect(_db(tmp_path / "restore", []))
    for row_id, d in sorted(sent.values(), key=lambda x: x[0]):       # highest row_id per trade_id wins
        rc.execute("INSERT OR REPLACE INTO closed_trades (" + ",".join(m.FIELDS) + ",paper_source) VALUES (" +
                   ",".join("?" * (len(m.FIELDS) + 1)) + ")", [d[k] for k in m.FIELDS] + [m.PAPER_SOURCE])
    rc.commit()
    for src in ("trend_cost_aware_v1", "volatility_breakout_v1"):
        for limit in (2, 3, 500):
            for as_of in (60, 100, 150, 170, 175, 200, 499, 500, 10_000):
                live = c.execute(WINDOW_SQL, (m.PAPER_SOURCE, src, as_of, limit)).fetchall()
                assert live == rc.execute(WINDOW_SQL, (m.PAPER_SOURCE, src, as_of, limit)).fetchall()
                ids = [x[0] for x in live]
                q = ("SELECT " + ",".join(m.FIELDS) + " FROM closed_trades WHERE trade_id IN (%s) ORDER BY trade_id"
                     % ",".join("?" * len(ids)))
                assert c.execute(q, ids).fetchall() == rc.execute(q, ids).fetchall()
    assert rc.execute("SELECT pnl_pct FROM closed_trades WHERE trade_id='a07'").fetchone()[0] == -0.001  # reverted
    c.close()
    rc.close()


def test_exporter_streams_rows_once_with_restart_and_quota_stop(m, tmp_path):
    path = _db(tmp_path, [_row("a%d" % k, 100 + k) for k in range(5)] + [_row("t1", 50, paper="other")])
    sent = []

    def writer(doc, row_id, reserve):
        if len(sent) == 3:
            raise m.QuotaStop("write_quota_exhausted")           # refused before anything was sent
        reserve()
        sent.append((doc["trade_id"], row_id))
        return "created"
    state = tmp_path / "state.json"
    ex = m.Exporter(path, state, writer=writer, today=lambda: "2026-12-10")
    ex.state["watermark"] = 0
    r = ex.run_once()
    assert r["created"] == 3 and r["stopped"] == "write_quota_exhausted" and sent == [("a0", 1), ("a1", 2), ("a2", 3)]
    assert ex.state["watermark"] == 3 and ex.state["attempts_today"] == 3      # a refusal is not an attempt
    ex2 = m.Exporter(path, state, writer=lambda d, r, res: (res(), sent.append((d["trade_id"], r)), "created")[2],
                     today=lambda: "2026-12-10")                        # restart: resumes from the watermark
    assert ex2.run_once()["created"] == 2 and [s[0] for s in sent] == ["a0", "a1", "a2", "a3", "a4"]
    assert ex2.run_once()["created"] == 0


def test_failed_send_never_advances_but_counts(m, tmp_path):
    path = _db(tmp_path, [_row("a0", 100)])

    def boom(doc, row_id, reserve):
        reserve()                                                # sent, then the network failed
        raise OSError("network")
    ex = m.Exporter(path, tmp_path / "s.json", writer=boom, today=lambda: "d")
    ex.state["watermark"] = 0
    with pytest.raises(OSError):
        ex.run_once()
    assert ex.state["watermark"] == 0 and ex.state["attempts_today"] == 1


def test_conflict_stops_without_advancing(m, tmp_path):
    path = _db(tmp_path, [_row("a0", 100), _row("a1", 101)])

    def writer(doc, row_id, reserve):
        raise m.ExportConflict(doc["trade_id"])
    ex = m.Exporter(path, tmp_path / "s.json", writer=writer, today=lambda: "d")
    ex.state["watermark"] = 0
    r = ex.run_once()
    assert r["stopped"] == "conflict:a0" and ex.state["watermark"] == 0


@pytest.mark.parametrize("bad", [b"[]", b"{", b'{"watermark": "x"}', b'{"watermark": 3}', b"\xff\xfe",
                                 b'{"watermark": 3, "attempts_today": -500, "day": "2026-12-10"}',
                                 b'{"watermark": -1, "attempts_today": 0}',
                                 b'{"watermark": 3, "attempts_today": 0, "day": 5}',
                                 b'{"watermark": 3, "attempts_today": 2500, "day": "xxxxxxxxxx"}',
                                 b'{"watermark": 3, "attempts_today": 0, "day": "2026-13-45"}',
                                 b'{"watermark": 3, "attempts_today": 2500}',
                                 b'{"watermark": 3, "attempts_today": 2500, "day": null}'])
def test_corrupt_state_restarts_from_zero_next_day(m, tmp_path, bad):
    s = tmp_path / "s.json"
    s.write_bytes(bad)
    path = _db(tmp_path, [_row("a0", 100)])
    ex = m.Exporter(path, s, writer=lambda d, r, res: (res(), "created")[1], today=lambda: "2026-12-10")
    assert ex.state["watermark"] == 0 and ex.state["attempts_today"] == m.EXPORT_PER_DAY
    assert ex.run_once()["stopped"] == "daily_cap"                 # today's budget counts as spent
    ex.today = lambda: "2026-12-11"
    assert ex.run_once()["created"] == 1


def test_state_io_error_fails_init_and_keeps_file(m, tmp_path, monkeypatch):
    s = tmp_path / "s.json"
    s.write_text('{"watermark": 41, "attempts_today": 7, "day": "2026-12-10"}')
    real = m.Path.read_bytes

    def flaky(self, *a, **k):
        if self == s:
            raise PermissionError("busy")
        return real(self, *a, **k)
    monkeypatch.setattr(m.Path, "read_bytes", flaky)
    with pytest.raises(PermissionError):
        m.Exporter(tmp_path / "x.sqlite", s)
    monkeypatch.setattr(m.Path, "read_bytes", real)
    assert m.Exporter(tmp_path / "x.sqlite", s).state["watermark"] == 41


def test_daily_cap(m, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "EXPORT_PER_DAY", 2)
    path = _db(tmp_path, [_row("a%d" % k, 100 + k) for k in range(4)])
    ex = m.Exporter(path, tmp_path / "s.json", writer=lambda d, r, res: (res(), "created")[1], today=lambda: "d1")
    ex.state["watermark"] = 0
    assert ex.run_once()["created"] == 2 and ex.run_once()["stopped"] == "daily_cap"
    ex.today = lambda: "d2"
    assert ex.run_once()["created"] == 2


def test_digest_covers_exactly_the_learning_fields(m):
    doc = dict(zip(m.FIELDS, ("t", "ETHUSDT", "BUY", "TREND", "p", 1.0, 2.0, -0.1, None, "trend_cost_aware_v1")))
    d = m.row_digest(doc)
    assert m.row_digest(dict(doc, extra=1)) == d
    assert m.row_digest(dict(doc, pnl_pct=-0.2)) != d and m.row_digest(dict(doc, tags_json="[]")) != d


def test_doc_id_is_firestore_safe(m):
    assert m.doc_id("paper_decision_abc", 7) == "paper_decision_abc~r7"
    for bad in ("a/b", "__x__", "x" * 600, ""):
        assert m.doc_id(bad, 1).startswith("sha256_") and "/" not in m.doc_id(bad, 1)


class _Ref:
    def __init__(self, store, key):
        self.store, self.key = store, key

    def create(self, data):
        if self.key in self.store:
            raise type("AlreadyExists", (Exception,), {})()
        self.store[self.key] = data

    def set(self, data):
        self.store[self.key] = data

    def get(self):
        data = self.store.get(self.key)
        return SimpleNamespace(exists=data is not None, to_dict=lambda: data)


def _fake_fc(monkeypatch, allowed=True):
    store, calls = {}, {"w": 0, "r": 0}
    fc = types.ModuleType("src.services.firebase_client")
    fc.db = SimpleNamespace(collection=lambda name: SimpleNamespace(document=lambda key: _Ref(store, (name, key))))
    fc.col = lambda n: n
    fc._can_write = lambda n=1: (allowed, 0, 20000)
    fc._record_write = lambda n=1: calls.__setitem__("w", calls["w"] + n)
    fc._record_read = lambda n=1, label="": calls.__setitem__("r", calls["r"] + n)
    import src.services as pkg
    monkeypatch.setitem(sys.modules, "src.services.firebase_client", fc)
    monkeypatch.setattr(pkg, "firebase_client", fc, raising=False)
    return store, calls




DOC = ("t1", "ETHUSDT", "BUY", "TREND", "p", 1.0, 2.0, -0.1, "[]", "trend_cost_aware_v1")


def test_write_outcome_created_same_conflict(m, monkeypatch):
    store, calls = _fake_fc(monkeypatch)
    doc = dict(zip(m.FIELDS, DOC))
    assert m.write_outcome(doc, 7) == "created"
    assert m.write_outcome(doc, 7) == "same"                                  # retry after a lost ack
    assert m.write_outcome(dict(doc, pnl_pct=0.3), 9) == "created"            # a new revision = new document
    assert m.write_outcome(doc, 11) == "created"                              # revert = newest revision
    assert store[("learning_p08_outcomes", "t1~r7")]["pnl_pct"] == -0.1       # never overwritten
    with pytest.raises(m.ExportConflict):
        m.write_outcome(dict(doc, pnl_pct=0.4), 7)                           # same revision, other content
    assert calls == {"w": 5, "r": 2}


def test_same_is_judged_by_stored_fields_not_stored_digest(m, monkeypatch):
    store, _ = _fake_fc(monkeypatch)
    doc = dict(zip(m.FIELDS, DOC))
    m.write_outcome(doc, 1)
    store[("learning_p08_outcomes", "t1~r1")]["pnl_pct"] = 9.9               # content changed, digest field kept
    with pytest.raises(m.ExportConflict):
        m.write_outcome(doc, 1)


def test_quota_exhausted_writes_nothing(m, monkeypatch):
    store, calls = _fake_fc(monkeypatch, allowed=False)
    reserved = []
    with pytest.raises(m.QuotaStop):
        m.write_outcome(dict(zip(m.FIELDS, DOC)), 1, lambda: reserved.append(1))
    assert reserved == []                                          # nothing reserved when nothing is sent
    with pytest.raises(m.QuotaStop):
        m.publish_snapshot({"x": 1})
    assert store == {} and calls["w"] == 0


def test_cycle_publishes_snapshot_with_export_status(m, monkeypatch, tmp_path):
    store, _ = _fake_fc(monkeypatch)
    path = _db(tmp_path, [_row("a0", 100)])
    ex = m.Exporter(path, tmp_path / "s.json", today=lambda: "d")
    ex.state["watermark"] = 0
    m.cycle(ex)
    snap = store[("learning_p08", "current")]
    assert snap["export"]["created"] == 1 and snap["export"]["watermark"] == 1 and snap["seq"] == 1
    assert ("learning_p08_outcomes", "a0~r1") in store


def test_reset_is_saved_so_a_restart_does_not_repeat_it(m, tmp_path):
    s = tmp_path / "s.json"
    s.write_bytes(b"{")
    path = _db(tmp_path, [_row("a0", 100)])
    m.Exporter(path, s, today=lambda: "2026-12-10")
    assert json.loads(s.read_text())["day"] == "2026-12-10"            # durable reset
    ex = m.Exporter(path, s, writer=lambda d, r, res: (res(), "created")[1], today=lambda: "2026-12-11")
    assert ex.run_once()["created"] == 1                                # next day: export resumes


def test_midnight_inside_a_batch_rolls_the_budget(m, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "EXPORT_PER_DAY", 5)
    path = _db(tmp_path, [_row("a%d" % k, 100 + k) for k in range(6)])
    days = iter(["d1", "d1", "d2"])                    # run_once start, 1st reserve, then midnight passes

    def today():
        return next(days, "d2")
    ex = m.Exporter(path, tmp_path / "s.json", writer=lambda d, r, res: (res(), "created")[1], today=today)
    ex.state.update(day="d1", attempts_today=1)
    r = ex.run_once()                                   # budget 4 rows: 1 counted on d1, 3 on d2
    assert r["created"] == 4 and ex.state["day"] == "d2" and ex.state["attempts_today"] == 3


def test_reserve_refuses_over_the_cap(m, tmp_path, monkeypatch):
    monkeypatch.setattr(m, "EXPORT_PER_DAY", 1)
    ex = m.Exporter(tmp_path / "x.sqlite", tmp_path / "s.json", today=lambda: "2026-12-10")
    ex._reserve()
    with pytest.raises(m.QuotaStop):
        ex._reserve()


def test_deeply_nested_state_is_a_durable_reset(m, tmp_path):
    s = tmp_path / "s.json"
    s.write_bytes(b"[" * 100000 + b"]" * 100000)
    path = _db(tmp_path, [_row("a0", 100)])
    ex = m.Exporter(path, s, writer=lambda d, r, res: (res(), "created")[1], today=lambda: "2026-12-10")
    assert ex.run_once()["stopped"] == "daily_cap" and json.loads(s.read_text())["watermark"] == 0
    ex2 = m.Exporter(path, s, writer=lambda d, r, res: (res(), "created")[1], today=lambda: "2026-12-11")
    assert ex2.run_once()["created"] == 1
