"""Static contract for explicit dashboard WR basis and denominator."""

from pathlib import Path
import ast
from unittest.mock import Mock
import pytest


@pytest.mark.parametrize("epoch,scope", [(None, "all_sources_recent_window"), ({"epoch_id": "new"}, "performance_epoch")])
def test_dashboard_exposes_win_rate_basis_and_denominator(epoch, scope, monkeypatch):
    source = (Path(__file__).parents[1] / "src/services/dashboard_web.py").read_text(encoding="utf-8")
    function = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "metrics")
    function.decorator_list = []
    from src.services import dashboard_read_model
    monkeypatch.setattr(dashboard_read_model, "get_metrics", lambda: {
        "performance_epoch": epoch, "win_rate_window": 12, "win_rate_pct": 58.33, "net_pnl_window": 2.0})
    namespace = {"jsonify": lambda data: data}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "dashboard_web.py", "exec"), namespace)
    payload = namespace["metrics"]()
    assert payload["win_rate_scope"] == payload["canonical_metrics_scope"] == scope
    assert payload["win_rate_denominator"] == 12
    assert payload["canonical_win_rate_pct"] == 58.33


def test_dashboard_metrics_has_compatibility_api_alias():
    source = (Path(__file__).parents[1] / "src/services/dashboard_web.py").read_text(encoding="utf-8")
    assert "@app.route('/api/metrics')" in source


def test_dashboard_exposes_canonical_recent_metrics_separately():
    source = (Path(__file__).parents[1] / "src/services/dashboard_web.py").read_text(encoding="utf-8")
    assert "canonical_win_rate_pct" in source
    assert "canonical_metrics_scope" in source


def test_dashboard_renders_negative_pnl_with_minus_sign():
    import shutil
    import subprocess
    import json
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required to execute the dashboard formatter")
    source = (Path(__file__).parents[1] / "src/services/dashboard_web.py").read_text(encoding="utf-8")
    start = source.index("function formatValue(value, type)")
    end = source.index("function getStatusClass", start)
    script = source[start:end] + "\nconsole.log(JSON.stringify([-1.25, 1.25, 0].map(v => formatValue(v, 'pnl'))));"
    result = subprocess.run([node, "-e", script], text=True, capture_output=True, check=True, timeout=10)
    assert json.loads(result.stdout) == ["-$1.25000000", "+$1.25000000", "+$0.00000000"]
