from dataclasses import replace
from types import SimpleNamespace

import pytest

from src.services import paper_neural_context as neural
from tests.test_paper_neural_context import NOW, candidate, pair_signals, provider


@pytest.mark.parametrize("age,expected", [
    (1000, False), (1001, True), (1_800_000, True), (1_800_001, False),
])
def test_committed_pair_window(provider, monkeypatch, age, expected):
    monkeypatch.setattr(neural, "_research_receipt", None)
    frozen, plastic = pair_signals(provider, observed=NOW - 1000)
    neural.on_prediction(frozen)
    neural.on_prediction(plastic)
    decision = NOW - 1000 + age
    monkeypatch.setattr(neural, "time", SimpleNamespace(time=lambda: decision / 1000))
    signal = replace(candidate(), generated_processing_time_ms=decision)
    monkeypatch.delenv("PAPER_STONKFLY_RESEARCH_TAG", raising=False)
    assert neural.research_tag(signal) is None
    monkeypatch.setenv("PAPER_STONKFLY_RESEARCH_TAG", "1")
    tag = neural.research_tag(signal)
    assert bool(tag) == expected
    if expected:
        assert tag.split(":")[1:3] == [frozen.signal_id, plastic.signal_id]
    assert neural.research_tag(replace(signal, symbol="ETHUSDT")) is None


def test_bad_plastic_object_after_valid_pair_does_not_raise(provider, monkeypatch):
    monkeypatch.setattr(neural, "_research_receipt", None)
    frozen, plastic = pair_signals(provider, observed=NOW - 1000)
    neural.on_prediction(frozen)
    neural.on_prediction(plastic)
    before = neural._research_receipt
    assert before is not None
    bad = SimpleNamespace(strategy_id=neural.PLASTIC)  # no signal_id, rejected by the adapter
    neural.on_prediction(bad)
    assert neural._research_receipt is before
