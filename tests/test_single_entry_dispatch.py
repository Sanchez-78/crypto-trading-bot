"""Regression checks for one authoritative decision-to-execution path."""
import ast
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_rejected_signals_are_not_published_to_execution():
    # Exercise the actual production dispatch function without importing the
    # legacy module's unrelated Redis/Firebase subscriptions.
    tree = ast.parse((ROOT / "src/services/signal_generator.py").read_text(encoding="utf-8"))
    dispatch = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "dispatch_signal")
    on_price = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "on_price")
    assert sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "dispatch_signal" for n in ast.walk(on_price)) == 1
    scope = {"publish": Mock()}
    exec(compile(ast.Module(body=[dispatch], type_ignores=[]), "signal_generator.py", "exec"), scope)
    signal = {"symbol": "ETHUSDT", "action": "BUY", "price": 100.0}
    scope["dispatch_signal"](signal, None)
    assert not any(call.args[0] == "signal_created" for call in scope["publish"].call_args_list)
    scope["publish"].reset_mock()
    admitted = dict(signal, ev=0.01)
    scope["dispatch_signal"](signal, admitted)
    scope["publish"].assert_called_once_with("signal_created", admitted)


@pytest.mark.parametrize("file", ["realtime_decision_engine.py"])
def test_decision_engine_cannot_open_positions(file):
    tree = ast.parse((ROOT / "src/services" / file).read_text(encoding="utf-8"))
    forbidden = {"open_paper_position", "maybe_open_training_sample", "maybe_open_paper_exploration_from_reject"}
    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not calls.intersection(forbidden)


def test_executor_observer_cannot_open_a_position():
    tree = ast.parse((ROOT / "src/services/paper_trade_executor.py").read_text(encoding="utf-8"))
    observer = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_on_signal_created")
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open_paper_position" for n in ast.walk(observer))


def test_portfolio_reject_has_no_training_or_exploration_execution_fallback():
    source = (ROOT / "src/services/trade_executor.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert not any(n.func.id in {"_maybe_route_to_paper_training", "paper_exploration_override"} for n in calls)
    assert sum(n.func.id == "open_paper_position" for n in calls) == 1
