"""Production-linked subscription boundary checks for STATE-02."""

import threading


def _reset_state(pte):
    pte._PAPER_STATE_STATUS = "UNINITIALIZED"
    pte._PAPER_TRADE_EXECUTOR_SUBSCRIBED = False


def test_subscription_failure_leaves_component_failed(monkeypatch):
    from src.services import paper_trade_executor as pte

    _reset_state(pte)
    monkeypatch.setattr(pte, "_load_paper_state", lambda: None)

    def fail_subscribe(*_args, **_kwargs):
        raise RuntimeError("synthetic subscription failure")

    monkeypatch.setattr(pte, "subscribe_once", fail_subscribe)
    pte.initialize_paper_trade_executor()

    assert pte._PAPER_STATE_STATUS == "FAILED"
    assert pte._PAPER_TRADE_EXECUTOR_SUBSCRIBED is False


def test_open_during_subscribing_is_blocked(monkeypatch):
    from src.services import paper_trade_executor as pte

    _reset_state(pte)
    monkeypatch.setattr(pte, "_load_paper_state", lambda: None)
    observed = {}

    def subscribe_and_probe(*_args, **_kwargs):
        observed["status_at_subscription"] = pte._PAPER_STATE_STATUS
        observed["open_result"] = pte.open_paper_position(
            {"symbol": "BTCUSDT", "action": "BUY", "ev": 0.2},
            100.0,
            1.0,
            "RDE_TAKE",
        )

    monkeypatch.setattr(pte, "subscribe_once", subscribe_and_probe)
    pte.initialize_paper_trade_executor()

    assert observed["status_at_subscription"] == "SUBSCRIBING"
    assert observed["open_result"]["reason"] == "paper_state_not_ready"
    assert pte._PAPER_STATE_STATUS == "READY"


def test_concurrent_initializers_register_subscription_once(monkeypatch):
    from src.services import paper_trade_executor as pte

    _reset_state(pte)
    monkeypatch.setattr(pte, "_load_paper_state", lambda: None)
    calls = []

    def subscribe_once(*_args, **_kwargs):
        calls.append(1)
        if len(calls) == 1:
            threading.Event().wait(0.05)

    monkeypatch.setattr(pte, "subscribe_once", subscribe_once)
    errors = []

    def run():
        try:
            pte.initialize_paper_trade_executor()
        except Exception as exc:  # pragma: no cover - diagnostic only
            errors.append(exc)

    first = threading.Thread(target=run)
    second = threading.Thread(target=run)
    first.start()
    second.start()
    first.join(timeout=3)
    second.join(timeout=3)

    assert not errors
    # One registration for accepted signals and one for rejected observations.
    assert len(calls) == 2
    assert pte._PAPER_STATE_STATUS == "READY"
