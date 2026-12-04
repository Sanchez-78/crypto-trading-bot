"""Phase-2a tests: hook artifact (market_stream, pipeline, executor) built from verified server bytes.

Each scenario runs in its own subprocess with cwd = tmp_path, so every relative runtime path of the bot code
(data/, local_learning_storage/, runtime/) lands in the private temp dir and module state never leaks.
"""
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "pdj_hook_scenarios.py")
VOLATILE = {"max_seen_ts", "min_seen_ts", "created_at_mono", "decision_ts"}


def run(tmp_path, scenario, flag, **extra_env):
    env = dict(os.environ)
    env.update(extra_env)
    env["PAPER_DECISION_JOURNAL_ENABLED"] = "true" if flag else "false"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run([sys.executable, RUNNER, scenario], cwd=str(tmp_path), env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=180)
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line, proc.stdout[-2000:] + proc.stderr[-2000:]
    return json.loads(line[len("RESULT "):])


def _drop(d, keys):
    return {k: v for k, v in d.items() if k not in keys}


@pytest.fixture
def dirs(tmp_path):
    out = []
    for name in ("off1", "off2", "on"):
        p = tmp_path / name
        p.mkdir()
        out.append(p)
    return out


def test_executor_flag_off_vs_on_operational_bytes_equal(dirs):
    off1 = run(dirs[0], "executor", False)
    off2 = run(dirs[1], "executor", False)
    on = run(dirs[2], "executor", True)
    assert off1["pdj_on"] is False and on["pdj_on"] is True
    assert off1["open"]["status"] == on["open"]["status"] == "opened"
    # keys that differ between two flag-off runs are clock noise, not hook effects
    noise = {k for k in json.loads(off1["journal_position"])
             if json.loads(off1["journal_position"]).get(k) != json.loads(off2["journal_position"]).get(k)}
    noise |= VOLATILE
    pos_off, pos_on = json.loads(off1["journal_position"]), json.loads(on["journal_position"])
    assert "research" not in pos_on and _drop(pos_on, noise) == _drop(pos_off, noise)
    ct_off, ct_on = json.loads(off1["journal_closed_trade"]), json.loads(on["journal_closed_trade"])
    ct_noise = noise | {k for k in ct_off if ct_off.get(k) != json.loads(off2["journal_closed_trade"]).get(k)}
    assert "research" not in ct_on and "research_close" not in ct_on
    assert _drop(ct_on, ct_noise) == _drop(ct_off, ct_noise)
    assert on["closed_keys"] == off1["closed_keys"]
    for getter in ("getter", "getter_one"):
        g_on = on[getter] if getter == "getter_one" else next(iter(on[getter].values()))
        assert g_on is not None and "research" not in g_on
    assert all("research" not in p for p in on["getter_list"])
    state_on = next(iter(on["state"].values()))
    r = state_on["research"]
    assert r["open_seq"] == 1 and r["pid"] > 0 and len(r["proc_nonce"]) == 32 and r["ref"]["attempt_seq"] == 1
    assert "research" not in next(iter(off1["state"].values()))
    assert on["counters"][0] == 1 and on["counters"][4] == r["proc_nonce"]


def test_journal_active_records_open_close_and_research_close(tmp_path):
    out = run(tmp_path, "journal_active", True)
    assert out["active"], out
    assert "open" in out["events"] and "close" in out["events"]
    assert out["research_close"] and out["research_close"][0]["proc_nonce"]
    assert out["counters"][2] == 0                     # no research write errors
    assert out["end_kind"] == ["clean"]


def test_save_failure_never_publishes_open_seq(tmp_path):
    out = run(tmp_path, "save_failure", True)
    assert out["open"]["reason"] == "paper_state_save_failed" and out["open_seq"] == 0
    assert out["seen_during_save"] and set(out["seen_during_save"]) == {0}   # watchdog never saw 1
    assert out["second"]["status"] == "opened" and out["second_seq"] == 1 and out["stored_seq"] == [1]


@pytest.mark.parametrize("flag", [False, True])
def test_stale_research_never_reaches_operational_copies(tmp_path, flag):
    out = run(tmp_path, "stale_research_flag_off", flag)
    assert out["pdj_on"] is flag
    assert not any(out[k] for k in ("getter", "getter_list", "getter_one", "closed", "journal_position",
                                    "journal_closed_trade")), out


def test_journal_import_failure_keeps_bot_working(tmp_path):
    out = run(tmp_path, "journal_import_fails", True)
    assert out == {"pdj_on": False, "pl_pdj": True, "open": "opened", "closed_keys": True}


def test_bad_research_ref_stored_as_none_and_open_succeeds(tmp_path):
    out = run(tmp_path, "bad_research_ref", True)
    assert out["open"] == "opened" and out["ref"] is None
    assert out["good_ref"] == {"run_id": 1, "attempt_seq": 1, "collecting": True, "boundary_mono_ns": 5}
    assert out["huge_open"] == "opened" and out["huge_ref"] is None


def test_executor_not_ready_stops_journal_but_paper_trades(tmp_path):
    out = run(tmp_path, "executor_nonce_fails", True)
    assert out == {"pdj_on": False, "stopped": True, "reason": "executor_not_ready", "ms_hook": False,
                   "reader": False, "open": "opened"}


def test_failed_replace_does_not_mark_next_save_foreign(tmp_path):
    out = run(tmp_path, "replace_failure", True)
    assert out["a"] == "opened" and out["b"] == "paper_state_save_failed" and out["c"] == "opened"
    assert out["foreign"] == 0


def test_activation_off_main_thread_stops_collection(tmp_path):
    out = run(tmp_path, "activate_off_main_thread", True)
    assert out["stopped"] is True and out["reason"] == "sigterm_handler_missing"
    assert out["ms_hook"] is False and out["missing"] == 1


def test_sigterm_handler_reentry_runs_one_shutdown_and_chains_once():
    import signal
    import threading
    from src.services import paper_decision_journal_v1 as pdj
    assert threading.current_thread() is threading.main_thread()
    original = signal.getsignal(signal.SIGTERM)
    chained, shutdowns = [], []

    class FakeJournal:
        def shutdown(self, reason, timeout_s):
            shutdowns.append((reason, timeout_s))
            handler(signal.SIGTERM, None)              # a second SIGTERM arrives during the end
    try:
        signal.signal(signal.SIGTERM, lambda s, f: chained.append(s))
        assert pdj._install_sigterm(FakeJournal()) is True
        handler = signal.getsignal(signal.SIGTERM)
        handler(signal.SIGTERM, None)
        assert shutdowns == [("shutdown", 2.0)] and chained == [signal.SIGTERM]
        box = {}
        th = threading.Thread(target=lambda: box.update(ok=pdj._install_sigterm(FakeJournal())))
        th.start()
        th.join(5)
        assert box["ok"] is False
    finally:
        signal.signal(signal.SIGTERM, original)


def test_foreign_json_replace_is_counted(tmp_path):
    out = run(tmp_path, "foreign_json", True)
    assert out["before"] == 0 and out["after"] == 1


def test_market_stream_hook_after_validation_and_fault_isolated(tmp_path):
    out = run(tmp_path, "market_stream", True)
    assert out["calls"] == [["BTCUSDT", 100.0, 100.1, 1.0, 2.0, True, "binance_ws"]]
    assert out["faults"] == 1 and out["sol_price"] == pytest.approx(10.005)


def test_pipeline_anchor_and_boundary(tmp_path):
    out = run(tmp_path, "pipeline", True)
    assert out["tick"] is True
    assert out["research_ref"]["collecting"] is True
    assert out["attempt"]["anchor"]["entry_wall"] == out["ts"]
    a = out["attempt"]["anchor"]
    assert 0 <= a["m1"] - a["m0"] <= 50_000_000
    assert out["boundary_marks"] == 1
    ident = out["expected_identity"]
    for d in (out["attempt"], out["mark_ref"]):
        assert d["decision_id"] == ident["decision_id"] == "sig-p"
        assert d["decision_namespace"] == ident["decision_namespace"]
        assert d["decision_trade_id"] == ident["trade_id"]


def test_pipeline_flag_off_no_research(tmp_path):
    out = run(tmp_path, "pipeline", False)
    assert out["research_ref"] is None and out["tick"] is False and isinstance(out["ts"], float)


# ── phase 2b ───────────────────────────────────────────────────────────────────────────────────────────────
def test_pipeline_audit_one_final_record_per_candidate(tmp_path):
    out = run(tmp_path, "pipeline_audit", True)
    assert out["opens"] == ["sig-p"] and out["ctx_after"] and out["fault"] is False, out["fault_where"]
    a = sorted(out["attempts"], key=lambda p: p["attempt_seq"])
    assert [(p["stage"], p["outcome"]) for p in a] == [
        ("router", "reject"), ("quote", "reject"), ("quote", "reject"), ("probe", "reject"), ("open", "pass")]
    assert [p["reason"] for p in a[:4]] == ["REJECT_COST", "quote_synthetic", "quote_aged_out",
                                            "paper_probe_symbol_cap"]
    assert a[0]["eval_pre"]["expected_cost_bps"] is None and a[0]["eval_pre"]["net_expected_edge_bps"] is None
    assert a[3]["eval_pre"]["net_expected_edge_bps"] == 5.0
    assert a[0]["learning"] == {"status": "learning_not_recorded"}
    assert a[3]["learning"] == a[4]["learning"] == {"action_before_budget": "BUY", "budget_reason": "allow",
                                                    "allowed": True}
    assert a[4]["status"] == "opened" and a[4]["trade_id"] == "T-sig-p" and "anchor" in a[4]
    assert a[4]["decision_id"] == "sig-p"
    assert out["late_marks"] == [p["attempt_seq"] for p in a[:4]] and out["open_marks"] == [a[4]["attempt_seq"]]
    assert out["eval"] == [{"symbol": "BTCUSDT", "counters": {"insufficient_candles": 0, "generator_error": 0,
                                                              "router_error": 1},
                            "error": None, "learning_dropped": 0}]


def test_pipeline_audit_flag_off_same_opens(tmp_path):
    out = run(tmp_path, "pipeline_audit", False)
    assert out["opens"] == ["sig-p"] and out["ctx_after"] and "attempts" not in out


def test_evaluator_counts_only_inside_run_live_tick(tmp_path):
    out = run(tmp_path, "evaluator_insufficient_candles", True)
    assert out["shadow"] == [] and out["fault"] is False
    assert [e["counters"]["insufficient_candles"] for e in out["eval"]] == [1]


@pytest.mark.parametrize("flag", [False, True])
def test_learning_reason_recorded_and_return_unchanged(tmp_path, flag):
    out = run(tmp_path, "learning_reason", flag)
    assert out["returns"] == [{"allowed": False, "action": "HOLD", "probability": 0.0},
                              {"allowed": True, "action": "BUY", "probability": 0.7},
                              {"allowed": True, "action": "BUY", "probability": 0.7}]
    assert out["after_fault"] == {"allowed": True, "action": "BUY", "probability": 0.7}
    assert out["flaky"] == {"allowed": True, "action": "BUY", "probability": 0.7}   # unchanged return
    if flag:
        assert out["learning"] == {
            "s1": {"action_before_budget": "BUY", "budget_reason": "symbol_cap", "allowed": False},
            "s2": {"action_before_budget": "BUY", "budget_reason": "allow", "allowed": True},
            "s3": {"action_before_budget": "BUY", "budget_reason": "not_checked", "allowed": True}}
        assert out["fault"] is True
    else:
        assert out["learning"] is None


@pytest.mark.parametrize("flag", [False, True])
def test_stop_move_event_after_lock(tmp_path, flag):
    out = run(tmp_path, "stop_move", flag)
    assert out["res"] is None and out["sl"] == 99.5
    if flag:
        assert len(out["moves"]) == 1
        m = out["moves"][0]
        assert (m["trade_id"], m["old_sl"], m["new_sl"]) == ("T-1", 99.0, 99.5) and m["mono_ns"] > 0
    else:
        assert "moves" not in out


def test_open_audit_failure_keeps_open_result(tmp_path):
    out = run(tmp_path, "pipeline_open_audit_fails", True)
    assert out["opens"] == ["sig-p"] and out["returned"] == 1 and out["fault"] is True
    assert [(p["stage"], p["outcome"]) for p in out["attempts"]][:4] == [
        ("router", "reject"), ("quote", "reject"), ("quote", "reject"), ("probe", "reject")]
    assert all(p.get("stage") != "open" or p.get("outcome") != "error" for p in out["attempts"])


def test_quote_lookup_exception_recorded_and_reraised(tmp_path):
    out = run(tmp_path, "pipeline_quote_raises", True)
    assert out["raised"] == "KeyError('quote cache')" and out["ctx_after"]
    assert (out["attempts"][-1]["stage"], out["attempts"][-1]["outcome"], out["attempts"][-1]["reason"]) == (
        "quote", "error", "KeyError")


def test_stop_move_audit_failure_still_moves_stop(tmp_path):
    out = run(tmp_path, "stop_move", True, PDJ_TEST_MONO_FAILS="1")
    assert out["res"] is None and out["sl"] == 99.5 and out["fault"] is True and out["moves"] == []


def test_open_record_keeps_2a_fields_when_audit_enrichment_fails(tmp_path):
    out = run(tmp_path, "pipeline_bad_audit_quote", True)
    rec = next(p for p in out["attempts"] if p.get("status") == "opened")
    assert rec["audit_incomplete"] is True and rec["trade_id"] == "T-sig-p" and rec["decision_id"] == "sig-p"
    assert rec["decision_namespace"] and 0 <= rec["anchor"]["m1"] - rec["anchor"]["m0"] <= 50_000_000
    assert out["opens"] == ["sig-p"]
