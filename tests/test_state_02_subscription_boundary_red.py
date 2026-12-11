"""RED contract for composite state/subscription readiness ordering."""

from pathlib import Path


def test_public_ready_is_published_only_after_subscription():
    source = (Path(__file__).parents[1] / "src/services/paper_trade_executor.py").read_text(encoding="utf-8")
    init_body = source[source.index("def initialize_paper_trade_executor"):]
    assert "SUBSCRIBING" in init_body
    subscribe_pos = init_body.index("subscribe_once(")
    ready_pos = init_body.index('_PAPER_STATE_STATUS = "READY"', subscribe_pos)
    assert ready_pos > subscribe_pos
