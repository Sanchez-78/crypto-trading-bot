"""RED contract: every paper-state save call must handle its acknowledgement."""

import ast
from pathlib import Path


def test_all_save_calls_are_acknowledged():
    source_path = Path(__file__).parents[1] / "src/services/paper_trade_executor.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            child._parent = parent
    unhandled = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name) or node.func.id != "_save_paper_state":
            continue
        parent = getattr(node, "_parent", None)
        if parent is None:
            continue
        if isinstance(parent, (ast.Assign, ast.AnnAssign, ast.Return, ast.Raise)):
            continue
        cursor = parent
        acknowledged_test = False
        while cursor is not None:
            if isinstance(cursor, ast.If):
                acknowledged_test = any(desc is node for desc in ast.walk(cursor.test))
                break
            cursor = getattr(cursor, "_parent", None)
        if acknowledged_test:
            continue
        unhandled.append(node.lineno)
    assert not unhandled, f"unacknowledged _save_paper_state call-sites: {unhandled}"
