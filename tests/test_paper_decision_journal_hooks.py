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


def run(tmp_path, scenario, flag):
    env = dict(os.environ)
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


def test_save_failure_returns_open_seq(tmp_path):
    out = run(tmp_path, "save_failure", True)
    assert out["open"]["reason"] == "paper_state_save_failed" and out["open_seq"] == 0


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


def test_pipeline_flag_off_no_research(tmp_path):
    out = run(tmp_path, "pipeline", False)
    assert out["research_ref"] is None and out["tick"] is False and isinstance(out["ts"], float)
