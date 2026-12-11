"""Separate bot decision telemetry from financial metrics and learner configuration."""
from __future__ import annotations

import ast
import builtins
import copy
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess

import pytest

from src.services import dashboard_read_model as read_model
from src.services import decision_metrics_snapshot as snapshots


NOW = 1_800_000_000
WEB_SOURCE = Path(__file__).parents[1] / "src/services/dashboard_web.py"


def _snapshot():
    return {
        "schema_version": 1, "generated_at_epoch": NOW - 30, "writer_pid": 123,
        "decision_engine": {
            "engine": "central_p0", "counter_scope": "since_start",
            "unified_scheduler_enabled": True, "evidence_stop_rule_enabled": True,
            "sources": {"volatility_breakout": {
                "evaluated": 42, "last_code": "COST_REJECT",
                "last_evaluated_at_ms": (NOW - 40) * 1000,
                "budget_code": "STOP_NO_EDGE", "budget_n": 40,
                "budget_evaluated_at_ms": (NOW - 400) * 1000,
            }},
        },
        "stonkfly": {
            "stonkfly_status": "running", "stonkfly_variant": "paired",
            "stonkfly_execution_allowed": False, "stonkfly_pairs_total": 57,
            "stonkfly_last_observation_age": 12.5,
        },
    }


@pytest.fixture
def environment(tmp_path, monkeypatch):
    cache = tmp_path / "cache.sqlite"
    state = tmp_path / "learning.json"
    positions = tmp_path / "positions.json"
    quota = tmp_path / "quota.json"
    with sqlite3.connect(cache) as connection:
        connection.execute(
            "CREATE TABLE closed_trades (trade_id TEXT, symbol TEXT, entry_price REAL, "
            "exit_price REAL, pnl_usd REAL, pnl_pct REAL, exit_reason TEXT, "
            "entry_ts REAL, exit_ts REAL, regime TEXT, win INTEGER, side TEXT, outcome TEXT)"
        )
        connection.execute(
            "INSERT INTO closed_trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("loss-1", "BTCUSDT", 100, 99, -0.01, -1.0, "SL", NOW - 2000,
             NOW - 1000, "TREND", 0, "BUY", "LOSS"),
        )
    state.write_text(json.dumps({"lifetime_n": 1, "regime_tp_learning_enabled": True}), encoding="utf-8")
    positions.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(read_model, "_paths", lambda: tuple(map(str, (cache, state, positions, quota))))
    original_reader = snapshots.read_snapshot
    monkeypatch.setattr(snapshots, "read_snapshot", lambda path: original_reader(path, now=NOW))
    return tmp_path / "decision_engine_snapshot.json"


def _write(path, data=None):
    path.write_text(json.dumps(_snapshot() if data is None else data), encoding="utf-8")


def test_primary_and_enhanced_read_bot_snapshot_from_cache_sibling(environment):
    _write(environment)
    primary = read_model.get_metrics()
    enhanced = read_model.get_enhanced_metrics()
    assert primary["decision_status"] == enhanced["decision_status"]
    status = primary["decision_status"]
    assert status["known"] is True and status["stale"] is False
    assert status["snapshot_age_s"] == 30
    assert status["writer_pid"] == 123
    assert status["decision_engine"] == _snapshot()["decision_engine"]
    assert status["stonkfly"]["stonkfly_execution_allowed"] is False


@pytest.mark.parametrize("function_name", ["metrics", "enhanced_metrics"])
def test_existing_api_handlers_preserve_decision_status(environment, function_name):
    _write(environment)
    # Execute only the endpoint; importing dashboard_web starts an unrelated monitor.
    module = ast.parse(WEB_SOURCE.read_text(encoding="utf-8"))
    function = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == function_name)
    function.decorator_list = []
    namespace = {"jsonify": lambda value: value}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "dashboard_endpoint", "exec"), namespace)
    result = namespace[function_name]()
    assert result["decision_status"]["known"] is True
    assert result["decision_status"]["decision_engine"]["sources"]["volatility_breakout"]["budget_code"] == "STOP_NO_EDGE"


def test_observability_does_not_change_financial_or_learning_policy(environment):
    before = read_model.get_metrics()
    _write(environment)
    after = read_model.get_metrics()
    for key in ("net_pnl", "net_pnl_window", "win_rate_pct", "closed_trades", "open_positions",
                "recommendation", "learning_status", "performance_epoch", "errors", "degraded"):
        assert before[key] == after[key]
    assert after["net_pnl"] == -0.01
    assert after["win_rate_pct"] == 0
    assert after["learning_status"] == "UČENÍ"


def test_degraded_financial_read_preserves_independent_decision_snapshot(environment, monkeypatch):
    _write(environment)
    monkeypatch.setattr(read_model, "_load_learning_state", lambda errors: {"lifetime_n": "broken"})
    result = read_model.get_metrics()
    assert result["degraded"] is True
    assert "internal_error" in result["errors"]
    assert result["decision_status"]["known"] is True
    assert result["decision_status"]["writer_pid"] == 123


@pytest.mark.parametrize("condition", ["missing", "corrupt", "stale", "invalid"])
def test_unavailable_snapshot_is_explicit_without_affecting_finances(environment, condition):
    if condition == "corrupt":
        environment.write_text("{", encoding="utf-8")
    elif condition in ("stale", "invalid"):
        data = _snapshot()
        if condition == "stale":
            data["generated_at_epoch"] = NOW - 901
        else:
            data["decision_engine"]["engine"] = "untrusted"
        _write(environment, data)
    result = read_model.get_metrics()
    status = result["decision_status"]
    assert status["known"] is False and status["stale"] is True
    assert status["decision_engine"] == status["stonkfly"] == {}
    assert result["degraded"] is False and result["net_pnl"] == -0.01


def test_reader_failure_still_returns_unknown_in_degraded_envelope(environment, monkeypatch):
    def fail(path):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(snapshots, "read_snapshot", fail)
    result = read_model._degraded_envelope(["internal_error"], "now")
    assert result["decision_status"] == {
        "known": False, "stale": True, "snapshot_age_s": None,
        "generated_at_epoch": None, "writer_pid": None, "decision_engine": {}, "stonkfly": {},
    }


def test_http_refresh_does_not_refresh_snapshot_age(environment, monkeypatch):
    _write(environment)
    monkeypatch.setattr(read_model, "_now_iso", lambda: "new-http-request")
    result = read_model.get_metrics()
    assert result["last_update"] == "new-http-request"
    assert result["decision_status"]["generated_at_epoch"] == NOW - 30
    assert result["decision_status"]["snapshot_age_s"] == 30


def test_snapshot_read_never_imports_live_router_or_firebase(environment, monkeypatch):
    _write(environment)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if any(part in name for part in ("signal_router", "firebase_client", "local_persistent_cache", "stonkfly.runtime")):
            raise AssertionError("dashboard must read the snapshot, not runtime modules")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    assert read_model.get_metrics()["decision_status"]["known"] is True


def _render(*statuses):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute dashboard UI behavior")
    source = WEB_SOURCE.read_text(encoding="utf-8")
    script = source[source.index("function decisionTime("):source.index("function updateLearningMetrics(")]
    harness = """
class Element {
    constructor() { this.textContent = ''; this.children = []; }
    replaceChildren() { this.children = []; }
    appendChild(child) { this.children.push(child); }
    set innerHTML(value) { throw new Error('unsafe HTML insertion'); }
}
const elements = Object.fromEntries(['decision_status', 'decision_sources', 'decision_stonkfly'].map(k => [k, new Element()]));
const document = { getElementById: id => elements[id], createElement: () => new Element() };
const output = inputs.map(status => {
    updateDecisionStatus(status);
    return {summary: elements.decision_status.textContent,
            sources: elements.decision_sources.children.map(row => row.textContent),
            stonkfly: elements.decision_stonkfly.textContent};
});
console.log(JSON.stringify(output));
"""
    result = subprocess.run([node, "-e", script + "\nconst inputs = " + json.dumps(statuses) + ";\n" + harness],
                            check=True, text=True, encoding="utf-8", capture_output=True, timeout=10)
    return json.loads(result.stdout)


def _status():
    data = _snapshot()
    return {"known": True, "stale": False, "snapshot_age_s": 30,
            **{key: data[key] for key in ("generated_at_epoch", "writer_pid", "decision_engine", "stonkfly")}}


def test_ui_keeps_budget_timestamp_distinct_from_later_cost_rejection():
    status = _status()
    older = copy.deepcopy(status)
    older["decision_engine"]["sources"]["volatility_breakout"]["last_evaluated_at_ms"] -= 60_000
    current, previous = _render(status, older)
    row, old_row = current["sources"][0], previous["sources"][0]
    assert "COST_REJECT" in row and "STOP_NO_EDGE" in row and "n=40" in row
    assert row.split("; poslední kontrola evidence:")[0] != old_row.split("; poslední kontrola evidence:")[0]
    assert row.split("; poslední kontrola evidence:")[1] == old_row.split("; poslední kontrola evidence:")[1]
    assert "vstup zastaven" in row


def test_ui_adds_snapshot_age_to_stonkfly_observation_age_and_labels_shadow():
    status = _status()
    status["decision_engine"]["sources"] = {"stonkfly_frozen_paired_v1": {
        "last_code": "SHADOW_ONLY", "last_evaluated_at_ms": (NOW - 40) * 1000,
    }}
    result = _render(status)[0]
    assert "(pozorování)" in result["sources"][0]
    assert "před 43 s" in result["stonkfly"]  # 12.5 at capture + 30 since capture
    assert "páry 57" in result["stonkfly"]
    assert "bez oprávnění otevírat obchody" in result["stonkfly"]


@pytest.mark.parametrize("unknown", [None, {"known": False, "stale": True},
                                     {"known": False, "stale": True, "snapshot_age_s": 901}])
def test_ui_clears_previous_stop_and_neural_status_when_snapshot_unavailable(unknown):
    first, second = _render(_status(), unknown)
    assert first["sources"]
    assert not second["sources"]
    assert "není ověřen" in second["summary"]
    assert "není ověřen" in second["stonkfly"]
    if unknown and unknown.get("snapshot_age_s"):
        assert "zastaralý" in second["summary"]


def test_ui_empty_source_map_does_not_claim_every_source_stopped():
    status = _status()
    status["decision_engine"]["sources"] = {}
    result = _render(status)[0]
    assert result["sources"] == ["V tomto záznamu nejsou vyhodnocení jednotlivých zdrojů."]
    assert "STOP" not in result["summary"]


def test_ui_dynamic_source_text_never_uses_html_insertion():
    status = _status()
    status["decision_engine"]["sources"] = {"<img src=x onerror=alert(1)>": {
        "last_code": "<script>bad()</script>", "last_evaluated_at_ms": (NOW - 40) * 1000,
    }}
    result = _render(status)[0]
    assert "<img src=x onerror=alert(1)>" in result["sources"][0]


def test_learning_configuration_and_page_refresh_are_not_trade_activity_labels():
    source = WEB_SOURCE.read_text(encoding="utf-8")
    assert "Konfigurace adaptivního učení" in source
    assert "data.learning_enabled ? 'Zapnuto' : 'Vypnuto'" in source
    assert "✓ ACTIVE" not in source
    assert "Načtení dashboardu" in source
    assert "nikoli o současné povolení obchodovat" in source
