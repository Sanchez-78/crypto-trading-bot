"""2026-12-22: periodic V5 documents follow PAPER_V5_PERIODIC_INTERVAL_S (30..60 s).

Decision: _workspace/2026-12-22_v5_cadence/codex_decision.md (Codex + Gemini).
bot2/main.py is not importable in tests, so helpers are loaded from its AST and the
loop wiring is checked structurally (as other bot2/main.py tests do).
"""
import ast
import logging
import os
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parents[1] / "bot2" / "main.py"
SOURCE = MAIN.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def _seg(node):
    return ast.get_source_segment(SOURCE, node) or ""


def _helpers():
    wanted = {"v5_periodic_interval_s", "v5_periodic_due"}
    nodes: list[ast.stmt] = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
    assert {n.name for n in nodes} == wanted
    ns = {"os": os, "logging": logging, "DASHBOARD_SNAPSHOT_INTERVAL": 30}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(MAIN), "exec"), ns)
    return ns["v5_periodic_interval_s"], ns["v5_periodic_due"]


@pytest.mark.parametrize("raw,expected", [
    (None, 30), ("30", 30), ("60", 60), ("44", 30), ("45", 60), (" 60 ", 60),
    ("10", 30), ("0", 30), ("-5", 30), ("300", 60), ("abc", 30), ("", 30), ("6e1", 30),
])
def test_interval_clamped_and_defaults_to_30(monkeypatch, raw, expected):
    interval, _ = _helpers()
    if raw is None:
        monkeypatch.delenv("PAPER_V5_PERIODIC_INTERVAL_S", raising=False)
    else:
        monkeypatch.setenv("PAPER_V5_PERIODIC_INTERVAL_S", raw)
    assert interval() == expected


def _simulate(due, interval_s, outcomes):
    """Replay the 30 s branch: outcomes[i] is True (publish ok) / False (publish raised)."""
    passes, published, flushed = None, [], 0
    for i, ok in enumerate(outcomes):
        if not due(passes, interval_s):
            passes += 1
        elif ok:
            published.append(i)
            passes = 0
        flushed += 1  # finally: every branch pass
    return published, flushed


def test_sixty_seconds_publishes_every_second_pass_and_flushes_every_pass():
    _, due = _helpers()
    published, flushed = _simulate(due, 60, [True] * 8)
    assert published == [0, 2, 4, 6] and flushed == 8


def test_pass_counter_is_immune_to_snapshot_jitter():
    """Codex r1 / Gemini r2: no clock comparison, so a 59.9 s or 44.5 s gap cannot skip a slot."""
    import inspect
    _, due = _helpers()
    assert list(inspect.signature(due).parameters) == ["passes_since_publish", "interval_s"]


def _bridge(writes):
    from unittest.mock import MagicMock
    from src.services.v5_legacy_bridge import V5LegacyBridge
    bridge = V5LegacyBridge.__new__(V5LegacyBridge)
    bridge.quota_guard = None
    bridge.metrics_publisher = MagicMock()
    bridge.metrics_publisher.prepare_publish_payload.return_value = {"dashboard": {}, "readiness": {}, "quota": {}}
    bridge.firebase_writer = MagicMock()
    bridge.firebase_writer.write_dashboard.return_value = writes[0]
    bridge.firebase_writer.write_readiness.return_value = writes[1]
    bridge.firebase_writer.write_quota.return_value = writes[2]
    return bridge


@pytest.mark.parametrize("writes,expected", [
    ((True, True, True), True),
    ((True, False, True), False),   # partial failure: neither written nor queued
    ((False, False, False), False),
    ((True, True, None), False),
])
def test_publish_metrics_reports_partial_failure(writes, expected):
    bridge = _bridge(writes)
    assert bridge.publish_metrics(trading_stats={}) is expected
    bridge.firebase_writer.write_quota.assert_called_once()  # later writes still attempted


def test_failed_publish_retries_on_next_pass():
    _, due = _helpers()
    published, _ = _simulate(due, 60, [False, True, True, False, True, True, True])
    assert published == [1, 4, 6]


def test_thirty_seconds_keeps_current_behaviour():
    _, due = _helpers()
    published, flushed = _simulate(due, 30, [True] * 5)
    assert published == [0, 1, 2, 3, 4] and flushed == 5


def test_dashboard_snapshot_interval_unchanged():
    assert "DASHBOARD_SNAPSHOT_INTERVAL = 30" in SOURCE


def _v5_try():
    """The try statement whose body fetches the V5 bridge in the main loop."""
    for node in ast.walk(TREE):
        if isinstance(node, ast.Try) and "_get_v5_bridge()" in _seg(node) and "publish_metrics" in _seg(node):
            return node
    raise AssertionError("V5 publish block not found")


def test_publish_is_gated_and_flush_runs_in_finally():
    node = _v5_try()
    body = "\n".join(_seg(n) for n in node.body)
    final = "\n".join(_seg(n) for n in node.finalbody)
    assert "v5_periodic_due(" in body and "publish_metrics(" in body
    assert "flush_outbox(" not in body
    assert "flush_outbox(limit=20)" in final
    # the counter resets only when publish_metrics() returns True (Codex final gate)
    assert "if v5_bridge.publish_metrics(" in body
    assert body.index("v5_passes_since_publish = 0") > body.index("if v5_bridge.publish_metrics(")


def test_interval_read_once_before_loop():
    assert SOURCE.count("v5_interval_s = v5_periodic_interval_s()") == 1
    # read_text() normalises CRLF to LF
    assert SOURCE.index("v5_interval_s = v5_periodic_interval_s()") < SOURCE.index("    while True:\n        time.sleep(10)")
