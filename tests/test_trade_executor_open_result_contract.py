"""RED contract for trade-executor paper admission handling."""

import ast
from pathlib import Path


def test_trade_executor_does_not_discard_paper_open_result():
    path = Path(__file__).parents[1] / "src/services/trade_executor.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            child._parent = parent
    discarded = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open_paper_position":
            if isinstance(getattr(node, "_parent", None), ast.Expr):
                discarded.append(node.lineno)
    assert not discarded, f"trade executor discards open result at lines {discarded}"


def test_exploration_marker_is_set_after_successful_open_only():
    source = (Path(__file__).parents[1] / "src/services/trade_executor.py").read_text(encoding="utf-8")
    assert "_explored = True\n                            open_paper_position(" not in source
