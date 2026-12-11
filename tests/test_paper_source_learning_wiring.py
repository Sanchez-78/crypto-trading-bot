"""Feature flag, production adapter and dashboard behavior without runtime writes."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.services import paper_source_learning as policy
from src.services import p0_8_plus_shadow_evaluator as evaluator
from src.services.p0_8_plus_config_validation import assert_p0_8_plus_config_valid, P0_8_PlusConfigError
from src.services.strategy_registry import StrategyRegistry
from tests.test_paper_source_learning import safe_env, database, NOW
from tests.test_signal_router import _signal
from tests.test_p0_8_plus_shadow_evaluator import _fake_cache, _trending_candles
from tests.test_dashboard_decision_status import _status, _render


@pytest.mark.parametrize("flag", [None, "false", "true"])
def test_evaluator_injects_policy_only_when_explicitly_enabled(monkeypatch, flag):
    monkeypatch.delenv(policy.FLAG, raising=False)
    if flag is not None:
        monkeypatch.setenv(policy.FLAG, flag)
    monkeypatch.setenv("PAPER_EVIDENCE_STOP_RULE_ENABLED", "false")
    router = Mock(return_value=object())
    monkeypatch.setattr(evaluator.signal_router, "evaluate_signal_for_paper_entry", router)
    registry = StrategyRegistry()
    evaluator.ensure_registered(["ETHUSDT"], registry=registry)
    evaluator.evaluate_symbol("ETHUSDT", cache=_fake_cache(_trending_candles(seed=1)), registry=registry)
    assert router.call_count > 0
    for call in router.call_args_list:
        assert ("paper_learning_fn" in call.kwargs) == (flag == "true")
        if flag == "true":
            assert call.kwargs["paper_learning_fn"] is policy.evaluate
        assert "evidence_budget_fn" not in call.kwargs


def test_startup_rejects_conflicting_policies_and_any_real_guard(monkeypatch):
    for key, value in safe_env().items():
        monkeypatch.setenv(key, value)
    assert_p0_8_plus_config_valid()
    monkeypatch.setenv("PAPER_EVIDENCE_STOP_RULE_ENABLED", "true")
    with pytest.raises(P0_8_PlusConfigError):
        assert_p0_8_plus_config_valid()
    monkeypatch.setenv("PAPER_EVIDENCE_STOP_RULE_ENABLED", "false")
    monkeypatch.setenv("ENABLE_REAL_ORDERS", "true")
    with pytest.raises(P0_8_PlusConfigError):
        assert_p0_8_plus_config_valid()


def test_production_adapter_reads_initialized_cache_and_preserves_shadow_boundary(tmp_path, monkeypatch):
    path = tmp_path / "cache.sqlite"
    database(path)
    for key, value in safe_env().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setitem(sys.modules, "src.services.local_persistent_cache", SimpleNamespace(LOCAL_DB_PATH=str(path)))
    assert policy.evaluate(_signal()).n == 0
    for changes in (dict(shadow_only=True), dict(evidence_only=False), dict(learning_source="stonkfly_frozen_v1")):
        with pytest.raises(ValueError):
            policy.evaluate(_signal(**changes))
    monkeypatch.delitem(sys.modules, "src.services.local_persistent_cache")
    with pytest.raises(ValueError, match="not_initialized"):
        policy.evaluate(_signal())


def test_ui_reports_learning_samples_probability_and_last_decision():
    status = _status()
    status["decision_engine"]["adaptive_exploration_enabled"] = True
    status["decision_engine"]["evidence_stop_rule_enabled"] = False
    status["decision_engine"]["sources"] = {"volatility_breakout": {
        "last_code": "P0_REJECT_PAPER_LEARNING", "last_evaluated_at_ms": NOW,
        "policy_action": "HOLD", "policy_n": 12, "policy_probability": .25,
        "policy_mean_net_bps": -3.15, "policy_evaluated_at_ms": NOW}}
    result = _render(status)[0]
    assert "PAPER adaptace" in result["summary"]
    assert "HOLD" in result["sources"][0] and "vzorky 12" in result["sources"][0]
    assert "25%" in result["sources"][0] and "-3.15 bps" in result["sources"][0]
    cleared = _render(status, None)[1]
    assert "PAPER adaptace" not in cleared["summary"] and not cleared["sources"]
