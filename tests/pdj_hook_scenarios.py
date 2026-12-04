"""Scenario runner for the phase-2a hook artifact (run in a subprocess with cwd = a private temp dir).

Loads the artifact copies of the bot files (built from verified server bytes) as src.services.* and prints one
JSON result line. Relative runtime paths (data/, local_learning_storage/, runtime/) resolve inside the temp dir.
Usage: python pdj_hook_scenarios.py <scenario>
"""
import importlib.util
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "_workspace", "decision_journal_20261204", "artifact", "src", "services")
sys.path.insert(0, ROOT)
B = "P0_8_PLUS_EVIDENCE_COLLECTION"

# The V5 bridge resolves its outbox/quota DBs relative to its own module (src/runtime/), not the cwd.
# Redirect them into the private temp dir before anything creates an outbox, and refuse to run otherwise.
from src.services.v5_legacy_bridge import config as _v5cfg  # noqa: E402

_v5cfg.RUNTIME_DIR = os.path.join(os.getcwd(), "runtime")
_v5cfg.V5_QUOTA_DB_PATH = os.path.join(_v5cfg.RUNTIME_DIR, "v5_quota_usage.sqlite")
_v5cfg.V5_OUTBOX_DB_PATH = os.path.join(_v5cfg.RUNTIME_DIR, "v5_trade_outbox.sqlite")
for _p in (_v5cfg.RUNTIME_DIR, _v5cfg.V5_QUOTA_DB_PATH, _v5cfg.V5_OUTBOX_DB_PATH):
    if not os.path.abspath(_p).startswith(os.path.abspath(os.getcwd())) or \
            os.path.abspath(os.getcwd()).startswith(os.path.abspath(ROOT)):
        sys.exit("refusing: runtime path outside the private temp dir")


def load(name):
    spec = importlib.util.spec_from_file_location("src.services." + name, os.path.join(ART, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["src.services." + name] = mod
    spec.loader.exec_module(mod)
    return mod


def signal_extra(tid="sig-1", ref=True, symbol="BTCUSDT"):
    sig = {"symbol": symbol, "action": "BUY", "side": "BUY", "regime": "BULL_TREND", "confidence": 0.6,
           "ev": 0.001, "score": 0.6, "learning_source": "trend_cost_aware_paper_probe_v2", "strict_ev": False,
           "readiness_eligible": False, "segment_key": f"{symbol}:BULL_TREND:BUY", "p0_gate_reason": "ADMIT",
           "trade_id": tid}
    extra = {"paper_source": "p0_8_plus_evidence_collection", "explore_bucket": B, "training_bucket": B,
             "tp_sl_profile": "trend", "strategy_id": "trend_cost_aware_v2", "quote_source": "live"}
    if ref:
        extra["research_ref"] = {"run_id": 1, "attempt_seq": 1, "collecting": True, "boundary_mono_ns": 5}
    return sig, extra


def open_close(ex, ts=1_800_000_000.0, tid="sig-1", ref=True):
    sig, extra = signal_extra(tid, ref)
    r = ex.open_paper_position(sig, 100000.0, ts, reason=B, extra=extra)
    out = {"open": r, "state": json.load(open("data/paper_open_positions.json"))}
    out["getter"] = ex.get_open_positions()
    out["getter_list"] = ex.get_paper_open_positions()
    out["getter_one"] = ex.get_paper_trade_by_id(r.get("trade_id"))
    closed = ex.close_paper_position(r["trade_id"], 100100.0, ts + 30, "TP")
    out["closed_keys"] = sorted(closed.keys()) if closed else None
    import sqlite3
    row = sqlite3.connect("data/paper_open_positions.closes.sqlite").execute(
        "SELECT position, closed_trade FROM paper_close_journal").fetchone()
    out["journal_position"] = row[0]
    out["journal_closed_trade"] = row[1]
    out["counters"] = list(ex._pdj_counters())
    return out


def scenario_executor():
    load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    ex._PAPER_STATE_STATUS = "READY"
    out = open_close(ex)
    out["pdj_on"] = ex._PDJ_ON
    return out


def scenario_journal_active():
    pdj = load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    load("market_stream")
    ex._PAPER_STATE_STATUS = "READY"
    j = pdj.activate_runtime()
    out = {"active": j is not None and not j.stopped, "reason": getattr(j, "stopped_reason", None)}
    res = open_close(ex)
    out["counters"] = res["counters"]
    out["before_shutdown"] = {"stopped": j.stopped, "reason": j.stopped_reason, "events_q": len(j.events),
                              "prio_q": j.priority.qsize(), "counters": dict(j.counters)}
    time.sleep(0.3)
    j.shutdown()
    import sqlite3
    con = sqlite3.connect("local_learning_storage/paper_decision_journal.sqlite")
    out["events"] = [r[0] for r in con.execute("SELECT kind FROM events ORDER BY id")]
    out["research_close"] = [json.loads(r[0]) for r in con.execute("SELECT research_close FROM research_close")]
    out["end_kind"] = [r[0] for r in con.execute("SELECT end_kind FROM runs")]
    return out


def scenario_save_failure():
    load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    ex._PAPER_STATE_STATUS = "READY"
    real_save = ex._save_paper_state
    seen = []

    def failing_save():
        seen.append(ex._pdj_counters()[0])          # what the watchdog could read during the save
        return False
    ex._save_paper_state = failing_save
    sig, extra = signal_extra()
    r = ex.open_paper_position(sig, 100000.0, 1_800_000_000.0, reason=B, extra=extra)
    after_fail = ex._OPEN_SEQ
    ex._save_paper_state = real_save
    r2 = ex.open_paper_position(sig, 100000.0, 1_800_000_000.0, reason=B, extra=extra)
    state = json.load(open("data/paper_open_positions.json"))
    return {"open": r, "open_seq": after_fail, "seen_during_save": seen, "second": r2,
            "second_seq": ex._OPEN_SEQ, "stored_seq": [p["research"]["open_seq"] for p in state.values()]}


def scenario_stale_research_flag_off():
    """Flag off, but loaded state still carries a research key from an earlier flag-on process."""
    load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    ex._PAPER_STATE_STATUS = "READY"
    sig, extra = signal_extra(ref=False)
    r = ex.open_paper_position(sig, 100000.0, 1_800_000_000.0, reason=B, extra=extra)
    tid = r["trade_id"]
    ex._POSITIONS[tid]["research"] = {"open_seq": 7, "pid": 1}
    out = {"pdj_on": ex._PDJ_ON,
           "getter": "research" in ex.get_open_positions()[tid],
           "getter_list": any("research" in p for p in ex.get_paper_open_positions()),
           "getter_one": "research" in ex.get_paper_trade_by_id(tid)}
    closed = ex.close_paper_position(tid, 100100.0, 1_800_000_030.0, "TP")
    import sqlite3
    row = sqlite3.connect("data/paper_open_positions.closes.sqlite").execute(
        "SELECT position, closed_trade FROM paper_close_journal").fetchone()
    out.update(closed="research" in closed, journal_position="research" in json.loads(row[0]),
               journal_closed_trade="research" in json.loads(row[1]))
    return out


def scenario_journal_import_fails():
    """Flag on, but the journal module cannot be imported: the bot files must still load and trade."""
    sys.modules["src.services.paper_decision_journal_v1"] = None    # import -> ImportError
    ex = load("paper_trade_executor")
    load("market_stream")
    pl = load("p0_8_plus_live_pipeline")
    ex._PAPER_STATE_STATUS = "READY"
    out = open_close(ex)
    return {"pdj_on": ex._PDJ_ON, "pl_pdj": pl._pdj is None, "open": out["open"]["status"],
            "closed_keys": out["closed_keys"] is not None}


def scenario_bad_research_ref():
    load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    ex._PAPER_STATE_STATUS = "READY"
    sig, extra = signal_extra()
    extra["research_ref"] = {"run_id": 1, "attempt_seq": 1, "collecting": True, "boundary_mono_ns": float("nan")}
    r = ex.open_paper_position(sig, 100000.0, 1_800_000_000.0, reason=B, extra=extra)
    sig2, extra2 = signal_extra("sig-2", symbol="ETHUSDT")
    r2 = ex.open_paper_position(sig2, 3000.0, 1_800_000_000.0, reason=B, extra=extra2)
    state = json.load(open("data/paper_open_positions.json"))
    out = {"open": r["status"], "ref": state[r["trade_id"]]["research"]["ref"],
           "good_ref": state[r2["trade_id"]]["research"]["ref"]}
    ex.close_paper_position(r["trade_id"], 100100.0, 1_800_000_030.0, "TP")    # free the slot for case 3
    sig3, extra3 = signal_extra("sig-3", symbol="SOLUSDT")
    extra3["research_ref"] = {"run_id": 1, "attempt_seq": 1, "collecting": True, "boundary_mono_ns": 10 ** 5000}
    r3 = ex.open_paper_position(sig3, 150.0, 1_800_000_040.0, reason=B, extra=extra3)
    state = json.load(open("data/paper_open_positions.json"))
    out.update(huge_open=r3["status"], huge_reason=r3.get("reason"),
               huge_ref=state.get(r3.get("trade_id"), {}).get("research", {}).get("ref", "missing"))
    return out


def scenario_executor_nonce_fails():
    """Flag on, os.urandom fails at executor import: PAPER trading continues, the journal stops."""
    pdj = load("paper_decision_journal_v1")
    real = os.urandom

    def boom(n):
        raise OSError("no entropy")
    os.urandom = boom
    ex = load("paper_trade_executor")
    os.urandom = real
    ms = load("market_stream")
    ex._PAPER_STATE_STATUS = "READY"
    j = pdj.activate_runtime()
    out = open_close(ex)
    return {"pdj_on": ex._PDJ_ON, "stopped": j.stopped, "reason": j.stopped_reason, "ms_hook": ms._J is not None,
            "reader": j.executor_reader is not None, "open": out["open"]["status"]}


def scenario_foreign_json():
    load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    ex._PAPER_STATE_STATUS = "READY"
    sig, extra = signal_extra("sig-a")
    ex.open_paper_position(sig, 100000.0, 1_800_000_000.0, reason=B, extra=extra)
    before = ex._FOREIGN_JSON_WRITES
    tmp = "data/foreign.tmp"
    with open(tmp, "w") as fh:
        fh.write("{}")
    os.replace(tmp, "data/paper_open_positions.json")      # a foreign writer replaces the file
    sig, extra = signal_extra("sig-b", symbol="ETHUSDT")
    r2 = ex.open_paper_position(sig, 3000.0, 1_800_000_100.0, reason=B, extra=extra)
    return {"before": before, "after": ex._FOREIGN_JSON_WRITES, "second": r2}


def scenario_replace_failure():
    """A failed os.replace must not make the untouched state file look foreign on the next save."""
    load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    ex._PAPER_STATE_STATUS = "READY"
    sig, extra = signal_extra("sig-a")
    ra = ex.open_paper_position(sig, 100000.0, 1_800_000_000.0, reason=B, extra=extra)
    real_replace = os.replace

    def failing_replace(a, b):
        raise OSError("replace failed")
    os.replace = failing_replace
    sig, extra = signal_extra("sig-b", symbol="ETHUSDT")
    rb = ex.open_paper_position(sig, 3000.0, 1_800_000_050.0, reason=B, extra=extra)
    os.replace = real_replace
    status_after_fail = ex._PAPER_STATE_STATUS
    ex._PAPER_STATE_STATUS = "READY"              # operator re-arm after the failed save
    sig, extra = signal_extra("sig-c", symbol="SOLUSDT")
    rc = ex.open_paper_position(sig, 150.0, 1_800_000_100.0, reason=B, extra=extra)
    return {"a": ra["status"], "b": rb.get("reason"), "c": rc["status"], "c_reason": rc.get("reason"),
            "status_after_fail": status_after_fail, "foreign": ex._FOREIGN_JSON_WRITES}


def scenario_market_stream():
    load("paper_decision_journal_v1")
    load("paper_trade_executor")
    ms = load("market_stream")
    calls, faults = [], []
    ms._J = lambda *a: calls.append(list(a))
    ms._J_FAULT = lambda: faults.append(1)
    ms._dispatch("BTCUSDT", 100.0, 100.1, 1.0, 2.0, src="binance_ws", qty_present=True)
    ms._dispatch("ETHUSDT", 0.0, 1.0)                      # invalid: rejected before the hook

    def boom(*a):
        raise RuntimeError("hook")
    ms._J = boom
    ms._dispatch("SOLUSDT", 10.0, 10.01, src="binance_rest", qty_present=False)
    return {"calls": calls, "faults": len(faults), "sol_price": ms._symbol_prices.get("SOLUSDT")}


class _Sig:
    reference_price = 100.0
    signal_id = "sig-p"
    learning_source = "trend_cost_aware_paper_probe_v2"
    gross_expected_move_bps = 12.0
    uncertainty_buffer_bps = 3.0
    market_data_event_time_ms = 0


class _Eval:
    admitted = True
    decision_code = "ADMIT"
    net_expected_edge_bps = 5.0
    evaluated_at_ms = 0
    learning_metadata = {}


class _Cand:
    symbol = "BTCUSDT"
    strategy_id = "trend_cost_aware_v2"
    side = "LONG"
    regime = "BULL_TREND"
    quote_source = "live"
    signal = _Sig()
    evaluation = _Eval()


class _Quote:
    bid, ask, received_at_s = 99.9, 100.1, time.time()


def scenario_pipeline():
    pdj = load("paper_decision_journal_v1")
    ex = load("paper_trade_executor")
    load("market_stream")
    pl = load("p0_8_plus_live_pipeline")
    seen = {}

    def fake_open(signal, price, ts, reason=None, extra=None):
        seen.update(ts=ts, extra=dict(extra or {}))
        return {"status": "opened", "trade_id": "T-1"}

    ex.open_paper_position = fake_open
    pl.evaluate_symbol = lambda symbol, cache=None: [_Cand()]
    pl.live_quote_cache_v1.ensure_subscribed = lambda: None
    pl.live_quote_cache_v1.get_last_quote = lambda *a, **k: _Quote()
    pl.ensure_registered = lambda syms: None
    pl._revalidate_paper_probe = lambda r, q, now_ms: r
    pl._map_to_legacy_signal = lambda r, price: ({"symbol": r.symbol, "trade_id": r.signal.signal_id},
                                                 {"paper_source": pl.PAPER_SOURCE, "strategy_id": r.strategy_id})
    j = None
    if pdj.flag_enabled():
        j = pdj.activate(pdj.JournalConfig(), start_threads=False)
    pl.run_live_tick(symbols=("BTCUSDT",))
    out = {"ts": seen.get("ts"), "research_ref": seen.get("extra", {}).get("research_ref"),
           "tick": pdj._LAST_PIPELINE_TICK is not None}
    if j is not None:
        evs = list(j.events)
        out["attempt"] = next((p for (_m, k, p) in evs if k == "attempt"), None)
        out["boundary_marks"] = sum(1 for it in j.stream if it[1] == pdj.MARK and it[2] == "boundary")
        out["mark_ref"] = next((it[-1] for it in j.stream if it[1] == pdj.MARK and it[2] == "boundary"), None)
        out["expected_identity"] = ex._paper_decision_identity({"trade_id": "sig-p"},
                                                               {"strategy_id": "trend_cost_aware_v2"})
    return out


def scenario_activate_off_main_thread():
    """activate_runtime outside the main thread: no SIGTERM handler -> collection stops, no tick hook bound."""
    import threading
    pdj = load("paper_decision_journal_v1")
    load("paper_trade_executor")
    ms = load("market_stream")
    box = {}
    th = threading.Thread(target=lambda: box.update(j=pdj.activate_runtime()))
    th.start()
    th.join(10)
    j = box.get("j")
    return {"stopped": j.stopped, "reason": j.stopped_reason, "ms_hook": ms._J is not None,
            "missing": j.counters.get("sigterm_handler_missing")}


if __name__ == "__main__":
    result = globals()["scenario_" + sys.argv[1]]()
    print("RESULT " + json.dumps(result, default=str, sort_keys=True))
