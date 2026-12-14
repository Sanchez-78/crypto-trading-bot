"""Firestore write boundary: dataclasses / numpy scalars become plain Python types.

Regression for [TRADES_PAPER_WRITE_FAILED] TypeError: ('Cannot convert to a Firestore Value',
TrendFeatures(fast_slope_bps_per_minute=np.float64(...), ...)) seen ~180x/day (2026-12-11..14).
"""
import ast
import json
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numpy as np

from src.services.trade_executor import _firestore_value


@dataclass(frozen=True)
class _Features:
    fast_slope_bps_per_minute: float
    slow_slope_bps_per_minute: float
    flags: tuple


def _plain(value):
    if isinstance(value, dict):
        return all(isinstance(k, str) and _plain(v) for k, v in value.items())
    if isinstance(value, list):
        return all(_plain(v) for v in value)
    return value is None or type(value) in (bool, int, float, str)


def test_nested_dataclass_and_numpy_become_plain_types():
    features = _Features(np.float64(0.0339), np.float64(-0.8167), (np.int64(3), np.bool_(True)))
    record = {
        "symbol": "BNBUSDT",
        "pnl": np.float32(-0.25),
        "features": features,
        "history": [np.float64(1.5), {"n": np.int32(7)}],
        "none": None,
    }

    out = cast(dict, _firestore_value(record))

    assert _plain(out)
    json.dumps(out)  # serialisable without custom encoders
    assert out["features"] == {
        "fast_slope_bps_per_minute": 0.0339,
        "slow_slope_bps_per_minute": -0.8167,
        "flags": [3, True],
    }
    assert type(out["features"]["flags"][0]) is int and type(out["features"]["flags"][1]) is bool
    assert out["pnl"] == float(np.float32(-0.25)) and out["history"] == [1.5, {"n": 7}]
    # the original object used for local storage is untouched
    assert record["features"] is features and isinstance(record["pnl"], np.float32)


def test_plain_values_pass_through_unchanged():
    record = {"a": 1, "b": 2.5, "c": "x", "d": [True, None], "e": {"f": 0}}
    assert _firestore_value(record) == record


def test_trades_paper_add_uses_conversion():
    src = Path(__file__).resolve().parents[1] / "src/services/trade_executor.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add"
        and "trades_paper" in ast.unparse(node.func.value)
    ]
    assert calls, "trades_paper .add() call not found"
    assert all(ast.unparse(c.args[0]) == "_firestore_value(paper_record)" for c in calls)
