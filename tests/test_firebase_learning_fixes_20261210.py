"""Firebase / learning telemetry fixes of 2026-12-10 (Codex decisions in
_workspace/firebase_learning_review_20261210/codex_review.md and
_workspace/firebase_fixes_20261210/codex_decision_trades_paper_backup.md).

The fixed files live in the deploy artifact (server bytes + diff); the server copies next to it are the
"before" state. No real Firebase, runtime DB, outbox or quota DB is touched: modules are loaded by path,
Firebase / local cache modules are fakes, and metrics_publisher is built without its constructor.
"""
import ast
import hashlib
import importlib.util
import json
import logging
import os
import sys
import time
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "_workspace", "firebase_fixes_20261210")
ART = os.path.join(BASE, "artifact", "src", "services")
OLD = os.path.join(BASE, "server_copy")
OUTBOX = os.path.join(ROOT, "src", "runtime", "v5_trade_outbox.sqlite")


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


@pytest.fixture(autouse=True)
def _outbox_unchanged():
    before = _sha(OUTBOX) if os.path.exists(OUTBOX) else None
    yield
    after = _sha(OUTBOX) if os.path.exists(OUTBOX) else None
    assert before == after, "local outbox changed during the test"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── emergency_health_monitor: LEARNING_STALL only for a legacy close waiting for its update ─────────────
def _monitor():
    return _load("art_ehm_%d" % time.monotonic_ns(), os.path.join(ART, "emergency_health_monitor.py"))


def _exit(tid, bucket="A_STRICT_TAKE", reason="SL"):
    return ("python3[1]: [PAPER_EXIT] trade_id=%s symbol=ETHUSDT reason=%s entry=1.0 exit=0.99 net_pnl_pct=-1.0 "
            "outcome=LOSS hold_s=10 max_hold_s=900 bucket=%s training_bucket=%s" % (tid, reason, bucket, bucket))


def test_start_and_p0_8_plus_closes_never_stall():
    m = _monitor()
    assert m.detect_learning_stall([], 1_796_887_172.0)[0] is False          # was "1796887172s without update"
    lines = [_exit("paper_decision_a", "P0_8_PLUS_EVIDENCE_COLLECTION"),
             "[PAPER_EXIT] trade_id=paper_decision_b symbol=X entry=1 exit=1 reason=SL outcome=LOSS net_pnl_pct=0.0"]
    assert m.detect_learning_stall(lines, 1000.0)[0] is False
    assert m.detect_learning_stall([], 1000.0 + 10_000)[0] is False


def test_legacy_close_without_update_stalls_after_threshold_only():
    m = _monitor()
    assert m.detect_learning_stall([_exit("paper_aaa")], 1000.0)[0] is False
    assert m.detect_learning_stall([], 1600.0)[0] is False                   # exactly 600 s: not over
    stalled, reason = m.detect_learning_stall([], 1600.5)
    assert stalled and "paper_aaa" in reason and "600" in reason


@pytest.mark.parametrize("marker", ["[V5_BRIDGE_LEARNING_UPDATE] trade_id=%s net_pnl=-0.06",
                                    "[PAPER_CANONICAL_LEARNING_UPDATE] trade_id=%s symbol=X",
                                    "[PAPER_LEARNING_SHADOW_SKIP] trade_id=%s symbol=X",
                                    "[LEARNING_SKIPPED] trade_id=%s symbol=X reason=quarantined",
                                    "[PAPER_POSITION_QUARANTINED] trade_id=%s reason=stale"])
def test_update_or_skip_clears_in_any_order(marker):
    m = _monitor()
    m.detect_learning_stall([_exit("paper_x"), marker % "paper_x"], 1000.0)           # same batch
    assert m.detect_learning_stall([], 5000.0)[0] is False
    m.detect_learning_stall([marker % "paper_y"], 6000.0)                                # marker first
    m.detect_learning_stall([_exit("paper_y")], 6001.0)
    assert m.detect_learning_stall([], 9000.0)[0] is False
    m.detect_learning_stall([_exit("paper_z")], 10_000.0)                              # later batch
    m.detect_learning_stall([marker % "paper_z"], 10_300.0)
    assert m.detect_learning_stall([], 20_000.0)[0] is False


@pytest.mark.parametrize("line", [
    "[PAPER_EXIT] trade_id=p5 symbol=X reason=SL entry=1 exit=1 net_pnl_pct=0 outcome=LOSS training_bucket=A_STRICT_TAKE",
    "[PAPER_EXIT] trade_id=p6 symbol=X entry=1 exit=1 net_pnl_pct=0 outcome=LOSS bucket=A_STRICT_TAKE training_bucket=A",
])
def test_incomplete_exit_line_never_stalls(line):
    m = _monitor()
    m.detect_learning_stall([line], 1.0)
    assert m.detect_learning_stall([], 602.0)[0] is False


def test_ineligible_legacy_closes_are_ignored():
    m = _monitor()
    m.detect_learning_stall([_exit("p1", reason="TIMEOUT_NO_PRICE"), _exit("p2", bucket="D_NEG_EV_CONTROL")], 1.0)
    assert m.detect_learning_stall([], 5000.0)[0] is False


def test_bucket_is_not_read_from_training_bucket():
    m = _monitor()
    line = ("[PAPER_EXIT] trade_id=p9 symbol=X reason=SL entry=1 exit=1 net_pnl_pct=0 outcome=LOSS hold_s=1 "
            "max_hold_s=9 bucket=A_STRICT_TAKE training_bucket=P0_8_PLUS_EVIDENCE_COLLECTION")
    assert m._field(line, "bucket") == "A_STRICT_TAKE"
    m.detect_learning_stall([line], 1.0)
    assert m.detect_learning_stall([], 700.0)[0] is True


def test_tracking_is_bounded():
    m = _monitor()
    m.detect_learning_stall([_exit("p%d" % i) for i in range(m._LEARNING_TRACK_MAX + 50)], 1.0)
    assert len(m._pending_legacy_closes) == m._LEARNING_TRACK_MAX


# ── trade_executor._save_paper_trade_closed: same add attempts, [PAPER_EXIT] once, honest failure log ───
class _Log:
    def __init__(self):
        self.lines = []

    def _add(self, level, msg, *args):
        self.lines.append((level, msg % args if args else msg))

    def info(self, msg, *a):
        self._add("info", msg, *a)

    def warning(self, msg, *a):
        self._add("warning", msg, *a)

    def debug(self, msg, *a):
        self._add("debug", msg, *a)

    def count(self, tag):
        return sum(tag in m for _, m in self.lines)


class _Coll:
    def __init__(self, calls, fail):
        self.calls, self.fail = calls, fail

    def add(self, record):
        self.calls.append(dict(record))
        if self.fail:
            raise ValueError("Cannot convert to a Firestore Value", "TrendFeatures(" + "x" * 5000 + ")")


def _save_fn(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef)
            and n.name in ("_save_paper_trade_closed", "_closed_trade_is_d_neg_shadow")]
    assert len(keep) == 2
    ns = {"time": time}
    exec(compile(ast.Module(body=keep, type_ignores=[]), path, "exec"), ns)
    return ns


_FEATURES = object()      # stands for TrendFeatures (not a Firestore value); one instance for both runs


def _run(path, monkeypatch, *, fail=False, local_ok=True, db=True, trade=None):
    ns = _save_fn(path)
    ns["log"] = log = _Log()
    calls = []
    lpc = types.ModuleType("src.services.local_persistent_cache")

    def save_closed_trade(t):
        if not local_ok:
            raise OSError("disk")
    lpc.save_closed_trade = save_closed_trade
    fbc = types.ModuleType("src.services.firebase_client")
    fbc.col = lambda name: name
    fbc.db = types.SimpleNamespace(collection=lambda name: (_ for _ in ()).throw(AssertionError(name))
                                   if name != "trades_paper" else _Coll(calls, fail)) if db else None
    monkeypatch.setitem(sys.modules, "src.services.local_persistent_cache", lpc)
    monkeypatch.setitem(sys.modules, "src.services.firebase_client", fbc)
    monkeypatch.setattr(time, "time", lambda: 1_796_900_000.0)
    t = trade or {"trade_id": "paper_decision_1", "symbol": "XRPUSDT", "entry_price": 1.0, "exit_price": 0.99,
                  "exit_reason": "SL", "outcome": "LOSS", "net_pnl_pct": -1.0, "net_pnl_usd": -0.01,
                  "bucket": "P0_8_PLUS_EVIDENCE_COLLECTION", "features": _FEATURES}
    ns["_save_paper_trade_closed"](t)
    return log, calls


NEW_TE, OLD_TE = os.path.join(ART, "trade_executor.py"), os.path.join(OLD, "trade_executor.py")


@pytest.mark.parametrize("fail", [False, True])
def test_same_add_attempts_and_content_as_before(monkeypatch, fail):
    _, new_calls = _run(NEW_TE, monkeypatch, fail=fail)
    _, old_calls = _run(OLD_TE, monkeypatch, fail=fail)
    assert len(new_calls) == len(old_calls) == 1
    assert new_calls == old_calls


def test_success_logs_exit_once_and_saved(monkeypatch):
    log, _ = _run(NEW_TE, monkeypatch)
    assert log.count("[PAPER_EXIT]") == 1 and log.count("[PAPER_TRADE_SAVED]") == 1
    assert log.count("WRITE_FAILED") == 0


def test_failed_add_still_logs_exit_once_with_honest_short_error(monkeypatch):
    log, _ = _run(NEW_TE, monkeypatch, fail=True)
    assert log.count("[PAPER_EXIT]") == 1                                   # old code: 0
    fails = [m for _, m in log.lines if "[TRADES_PAPER_WRITE_FAILED]" in m]
    assert len(fails) == 1 and "trade_id=paper_decision_1" in fails[0] and "ValueError" in fails[0]
    assert len(fails[0]) < 400 and log.count("LEARNING_WRITE_FAILED") == 0
    old_log, _ = _run(OLD_TE, monkeypatch, fail=True)
    assert old_log.count("[PAPER_EXIT]") == 0 and old_log.count("[LEARNING_WRITE_FAILED]") == 1


def test_no_exit_line_without_local_save_but_add_still_tried(monkeypatch):
    log, calls = _run(NEW_TE, monkeypatch, local_ok=False)
    assert log.count("[PAPER_EXIT]") == 0 and log.count("[LOCAL_CACHE_SAVE_FAILED]") == 1 and len(calls) == 1


@pytest.mark.parametrize("bad", [None, "n/a", {"x": 1}, 10 ** 400, 10 ** 5000],
                         ids=["none", "text", "dict", "overflow", "huge_int"])
def test_bad_number_still_gives_exactly_one_exit_line_and_one_add(monkeypatch, bad):
    trade = {"trade_id": "p2", "symbol": "X", "net_pnl_pct": bad, "net_pnl_usd": bad, "bucket": "A_STRICT_TAKE"}
    log, calls = _run(NEW_TE, monkeypatch, trade=trade)
    exits = [m for _, m in log.lines if "[PAPER_EXIT]" in m]
    assert len(exits) == 1 and "trade_id=p2" in exits[0] and len(calls) == 1


def test_no_firebase_still_logs_exit(monkeypatch):
    log, calls = _run(NEW_TE, monkeypatch, db=False)
    assert log.count("[PAPER_EXIT]") == 1 and calls == []


# ── firebase_learning_persistence: newest snapshot only, own document, write outside the lock ───────────
@pytest.fixture
def flp(monkeypatch):
    fbc = types.ModuleType("src.services.firebase_client")
    fbc.sets, fbc.writes, fbc.allowed = [], [], True
    fbc.col = lambda name: name

    class _Doc:
        def __init__(self, path):
            self.path = path

        def set(self, payload):
            fbc.sets.append((self.path, payload))

    fbc.db = types.SimpleNamespace(collection=lambda c: types.SimpleNamespace(document=lambda d: _Doc((c, d))))
    fbc._can_write = lambda n=1: (fbc.allowed, 5, 10)
    fbc._record_write = lambda n=1: fbc.writes.append(n)

    def _no_trade_batch(*a, **k):
        raise AssertionError("learning state must not go through the trade batch writer")
    fbc.save_batch = _no_trade_batch
    monkeypatch.setitem(sys.modules, "src.services.firebase_client", fbc)
    services = sys.modules.get("src.services")
    if services is not None:
        monkeypatch.setattr(services, "firebase_client", fbc, raising=False)
    mod = _load("art_flp_%d" % time.monotonic_ns(), os.path.join(ART, "firebase_learning_persistence.py"))
    return mod, fbc


def test_only_newest_snapshot_waits_and_is_written_once(flp):
    mod, _ = flp
    written = []
    for i in range(50):
        mod._queue_firebase_snapshot({"n": i})
    assert mod._sync_once(written.append) is True
    assert written == [{"n": 49}]
    assert mod._sync_once(written.append) is False and written == [{"n": 49}]


def test_writer_runs_outside_the_lock_and_failure_keeps_newer(flp):
    mod, _ = flp
    mod._queue_firebase_snapshot({"n": 1})

    def failing(data):
        assert not mod._firebase_sync_lock.locked()
        raise RuntimeError("net")
    assert mod._sync_once(failing) is False
    assert mod._firebase_sync_pending[1] == {"n": 1}                        # put back for retry

    def newer_then_fail(data):
        mod._queue_firebase_snapshot({"n": 2})
        raise RuntimeError("net")
    assert mod._sync_once(newer_then_fail) is False
    assert mod._firebase_sync_pending[1] == {"n": 2}                        # the newer one is kept
    assert mod._sync_once(lambda d: None) is True and mod._firebase_sync_pending is None


def test_state_document_round_trips_nested_arrays(flp):
    mod, fbc = flp
    data = {"rolling100": [[-0.06, 1.0, "DOTUSDT:BULL_TREND:BUY"]], "recorded_trade_ids": ["a", "b"],
            "timestamp": "2026-12-07T01:24:25", "schema_version": 1}
    mod._write_state_document(data)
    (path, payload), = fbc.sets
    assert path == ("learning_state", "regime_tp_strategy") and fbc.writes == [1]
    assert json.loads(payload["state_json"]) == data and payload["state_timestamp"] == data["timestamp"]


def test_quota_exhausted_raises_without_write(flp):
    mod, fbc = flp
    fbc.allowed = False
    with pytest.raises(RuntimeError, match="write_quota_exhausted"):
        mod._write_state_document({"a": 1})
    assert fbc.sets == [] and fbc.writes == []


@pytest.mark.parametrize("quota_ok", [True, False])
def test_oversized_state_is_dropped_not_retried(flp, quota_ok):
    mod, fbc = flp
    fbc.allowed = quota_ok                                    # size is judged before Firebase and quota
    mod._queue_firebase_snapshot({"blob": "x" * (mod._FIREBASE_STATE_MAX_BYTES + 1)})
    assert mod._sync_once() is False
    assert fbc.sets == [] and fbc.writes == [] and mod._firebase_sync_pending is None


def test_save_keeps_local_json_and_queues_newest(flp, tmp_path):
    mod, _ = flp
    p = mod.FirebaseLearningPersistence(state_file=str(tmp_path / "s" / "state.json"))
    assert p.save_learning_state({"lifetime_metrics": {"trades_closed": 1}, "k": 1}) is True
    assert p.save_learning_state({"lifetime_metrics": {"trades_closed": 2}, "k": 2}) is True
    assert json.load(open(tmp_path / "s" / "state.json"))["k"] == 2
    assert mod._firebase_sync_pending[1]["k"] == 2 and mod._firebase_sync_pending[0] == 2


# ── metrics_publisher: legacy scope label on dashboard and readiness ────────────────────────────────────
@pytest.fixture
def publisher(caplog):
    mp = _load("src.services.v5_legacy_bridge._art_metrics_publisher_%d" % time.monotonic_ns(),
               os.path.join(ART, "v5_legacy_bridge", "metrics_publisher.py"))
    pub = mp.V5MetricsPublisher.__new__(mp.V5MetricsPublisher)       # no quota DB, no snapshot writer
    pub.quota_guard, pub.outbox = None, None
    caplog.set_level(logging.INFO)
    return mp, pub


def test_dashboard_and_readiness_carry_the_legacy_scope(publisher, caplog):
    mp, pub = publisher
    d = pub.build_dashboard_metrics({}, {}, {}, {"learning_updates": 0}, {"paper_exits_1h": 0})
    r = pub.build_readiness_metrics({"learning_updates": 0, "eligible_closes": 0}, {"paper_learning_updates_1h": 0})
    assert d.get("learning_metrics_scope") == r.get("learning_metrics_scope") == "legacy_paper_adaptive"
    text = caplog.text
    assert "[V5_BRIDGE_DASHBOARD_METRICS]" in text and "[V5_BRIDGE_READINESS_METRICS]" in text
    assert text.count("scope=legacy_paper_adaptive") >= 2
