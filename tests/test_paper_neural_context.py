"""Durable neural context affects admission without becoming an order source."""
from dataclasses import replace
import json
from types import SimpleNamespace
import threading
from unittest.mock import Mock

import pytest

from src.services import paper_neural_context as neural
from src.services import paper_source_learning as policy
from src.services.stonkfly.config import StonkflyConfig
from src.services.stonkfly.frame import render_frame
from src.services.stonkfly.signals import build_signal
from tests.test_paper_source_learning import safe_env, context, database, insert
from tests.test_paper_source_learning_lifecycle import (
    lifecycle, _signal, _route, _open, _close_loss, _restart, _rows, START_MS,
)

NOW = START_MS


def pair_signals(config, *, observed=NOW-1000, difference=12.0, plastic_difference=-20.0):
    frame = replace(render_frame([
        {"open_time": observed-(4-i)*60000, "close": 100+i} for i in range(4)
    ], observed), reference_price=100.0)
    result = []
    for variant, diff in (("frozen", difference), ("plastic", plastic_difference)):
        cfg = replace(config, variant=variant)
        provenance = {k: "a"*64 for k in ("source_hash", "model_hash", "dataset_hash", "checkpoint_hash")}
        provenance.update(config_signature=cfg.signature, strategy_id=cfg.strategy_id,
                          connectome_version="MaleCNS v1.0", experiment_protocol="paired_intrinsic_v1",
                          pair_sequence=1)
        left, right = max(0., -diff), max(0., diff)
        result.append(build_signal(
            cfg, frame, dict(left_hz=left, right_hz=right, difference_hz=diff, gate_spikes=11),
            regime="BULL_TREND", decision_ms=observed+500, current_price=100.,
            current_market_ms=observed+500, compute_seconds=.5, provenance=provenance,
        ))
    return result


@pytest.fixture
def provider(monkeypatch):
    for key, value in (safe_env() | {neural.FLAG: "true", "STONKFLY_ENABLED": "true",
                                    "STONKFLY_PAIRED_ENABLED": "true"}).items():
        monkeypatch.setenv(key, value)
    config = StonkflyConfig(enabled=True, paired_enabled=True)
    monkeypatch.setattr(neural, "_config", config)
    monkeypatch.setattr(neural, "_source_hash", "a"*64)
    monkeypatch.setattr(neural, "_pending", None)
    monkeypatch.setattr(neural, "_latest", None)
    monkeypatch.setattr(neural, "_last_observation_ms", 0)
    monkeypatch.setattr(neural, "_wake", threading.Event())
    monkeypatch.setattr(neural, "_metrics", dict.fromkeys(
        ("pairs_received", "invalid_pairs", "contexts_used", "contexts_unavailable"), 0))
    monkeypatch.setattr(neural, "time", SimpleNamespace(time=lambda: NOW/1000))
    monkeypatch.setattr(neural, "health_valid", lambda: True)
    monkeypatch.setattr("src.services.live_quote_cache_v1.get_last_quote",
                        lambda *a, **kw: SimpleNamespace(price=100., received_at_s=NOW/1000))
    return config


def publish_pair(config, **kwargs):
    frozen, plastic = pair_signals(config, **kwargs)
    neural.on_prediction(frozen)
    neural.on_prediction(plastic)
    return frozen, plastic


def candidate(symbol="BTCUSDT"):
    return replace(_signal("same-candle", NOW), symbol=symbol)


def neural_context(meta):
    return replace(context(symbol="BTCUSDT"), neural_cohort=meta["neural_cohort"],
                   neural_bucket=meta["neural_bucket"])


def test_complete_pair_wakes_once_and_uses_frozen_values_only(provider):
    frozen, plastic = pair_signals(provider)
    neural.on_prediction(frozen)
    assert not neural.wait(0) and neural.for_signal(candidate()) == {}
    neural.on_prediction(plastic)
    assert neural.wait(0) and not neural.wait(0)
    meta = neural.for_signal(candidate())
    assert meta["neural_difference_hz"] == 12 and meta["neural_source"] == neural.FROZEN
    assert meta["neural_decision_id"] == frozen.signal_id
    assert meta["neural_pair_id"] == plastic.signal_id
    frozen.feature_snapshot["difference_hz"] = 999
    assert neural.for_signal(candidate()) == meta  # Defensive copy, not a shared mapping.
    neural.on_prediction(plastic)
    assert not neural.wait(0)
    assert neural.metrics()["pairs_received"] == 1


def test_flag_off_and_other_symbols_keep_native_path(provider, monkeypatch):
    publish_pair(provider)
    assert neural.for_signal(candidate("ETHUSDT")) == {}
    assert neural.for_signal(candidate("BNBUSDT")) == {}
    monkeypatch.delenv(neural.FLAG)
    assert not neural.enabled() and neural.for_signal(candidate()) == {}
    assert policy.decide(context(), [], decision_id="old", as_of_ms=NOW).metadata()["policy_version"] == policy.VERSION


@pytest.mark.parametrize("key,value", [
    ("PAPER_ADAPTIVE_EXPLORATION_ENABLED", "false"), ("STONKFLY_ENABLED", "false"),
    ("STONKFLY_PAIRED_ENABLED", "false"), ("STONKFLY_VARIANT", "plastic"),
    ("TRADING_MODE", "real"), ("ENABLE_REAL_ORDERS", "true"), ("REAL_ORDERS_ALLOWED", "true"),
    ("LIVE_TRADING_CONFIRMED", "true"), ("PAPER_ONLY_MODE", "false"),
])
def test_bad_configuration_cannot_activate_neural_context(key, value):
    env = safe_env() | {neural.FLAG: "true", "STONKFLY_ENABLED": "true", "STONKFLY_PAIRED_ENABLED": "true"}
    neural.validate_config(env)
    with pytest.raises(ValueError):
        neural.validate_config(env | {key: value})
    neural.validate_config({})


@pytest.mark.parametrize("change", [
    {"model_hash": "b"*64}, {"input_sha256": "b"*64}, {"checkpoint_hash": "b"*64},
    {"pair_sequence": 2}, {"config_signature": "b"*64}, {"source_hash": "b"*64},
    {"execution_allowed": True}, {"stale": True}, {"reward_type": "portfolio_delta_reference"},
    {"raw_spikes": [1, 2, 3]}, {"difference_hz": float("nan")},
])
def test_bad_or_incomplete_pair_never_wakes_or_supplies_context(provider, change):
    frozen, plastic = pair_signals(provider)
    neural.on_prediction(frozen)
    neural.on_prediction(replace(plastic, feature_snapshot=dict(plastic.feature_snapshot) | change))
    assert not neural.wait(0)
    assert neural.for_signal(candidate()) == {}
    assert neural.metrics()["invalid_pairs"] == 1


@pytest.mark.parametrize("failure", ["age", "future_candidate", "quote_age", "move", "disabled"])
def test_revalidate_at_use_and_before_entry(provider, monkeypatch, failure):
    publish_pair(provider)
    meta = neural.for_signal(candidate())
    assert meta
    now, quote = NOW, SimpleNamespace(price=100., received_at_s=NOW/1000)
    if failure == "age":
        now = NOW+11000
        quote.received_at_s = now/1000
    elif failure == "future_candidate":
        assert neural.for_signal(replace(candidate(), generated_processing_time_ms=NOW-600)) == {}
        return
    elif failure == "quote_age":
        quote.received_at_s -= 6
    elif failure == "move":
        quote.price = 100.2
    else:
        monkeypatch.setattr(neural, "health_valid", lambda: False)
        assert neural.for_signal(candidate()) == {}
    with pytest.raises(ValueError):
        neural.revalidate(meta, quote=quote, now_ms=now)


def test_future_inference_rejected_at_notification(provider):
    frozen, plastic = pair_signals(provider, observed=NOW)
    neural.on_prediction(frozen)
    neural.on_prediction(plastic)
    assert neural.for_signal(candidate()) == {}
    assert not neural.wait(0)


def test_feature_buckets_change_post_cost_choice_without_redrawing_or_mixing_cohorts(provider):
    publish_pair(provider)
    a = neural.for_signal(candidate())
    b = dict(a, neural_difference_hz=30., neural_right_hz=30.,
             neural_bucket=neural.bucket(30., 11))
    ctx_a, ctx_b = neural_context(a), neural_context(b)
    assert ctx_a.cohort == ctx_b.cohort and ctx_a.key != ctx_b.key
    rows = []
    for ctx, value, label in ((ctx_a, -40, "bad"), (ctx_b, 40, "good")):
        rows += [policy.ClosedOutcome(label+str(i), ctx.key, NOW-90000+i*1000,
                                      NOW-40000+i*1000, value) for i in range(20)]
    different = 0
    for i in range(100):
        x = policy.decide(ctx_a, rows, decision_id=str(i), as_of_ms=NOW, neural_metadata=a)
        y = policy.decide(ctx_b, rows, decision_id=str(i), as_of_ms=NOW, neural_metadata=b)
        native = policy.decide(replace(ctx_a, neural_cohort="", neural_bucket=""), [],
                               decision_id=str(i), as_of_ms=NOW)
        assert x.draw == y.draw == native.draw
        assert (x.action == "CONTROL") == (y.action == "CONTROL") == (native.action == "CONTROL")
        if x.action != "CONTROL":
            assert x.probability < y.probability
            different += x.allowed != y.allowed
    assert different > 20
    assert ctx_a.cohort != replace(ctx_a, neural_cohort="", neural_bucket="").cohort
    assert ctx_a.cohort != replace(ctx_a, neural_cohort="b"*64).cohort


def test_neural_tags_are_bounded_versioned_and_cloud_projection_idempotent(provider):
    from src.services.v5_legacy_bridge.learning_bridge import build_close_metadata
    publish_pair(provider)
    meta = neural.for_signal(candidate())
    decision = policy.decide(neural_context(meta), [], decision_id="c", as_of_ms=NOW, neural_metadata=meta)
    data = decision.metadata()
    assert data["policy_version"] == policy.NEURAL_VERSION
    encoded = policy.encode_tag(data)
    assert len(encoded.encode()) < policy.MAX_TAG_BYTES
    assert policy.metadata_from_tags([encoded]) == data
    projected = build_close_metadata({"tags": [encoded], "readiness_eligible": True})
    assert all(projected[k] == v for k, v in data.items())
    assert projected["readiness_eligible"] is False
    assert build_close_metadata(projected) == projected
    for changed in (dict(data, neural_source=neural.PLASTIC), dict(data, raw_neurons=[1]),
                    dict(data, policy_version=policy.VERSION)):
        with pytest.raises(ValueError):
            policy.encode_tag(changed)


def test_canonical_reader_excludes_native_future_and_other_provider_history(provider, tmp_path):
    publish_pair(provider)
    meta = neural.for_signal(candidate())
    ctx = neural_context(meta)
    data = policy.decide(ctx, [], decision_id="c", as_of_ms=NOW, neural_metadata=meta).metadata()
    path = tmp_path/"closed.sqlite"
    database(path)
    insert(path, ctx, tag=[policy.encode_tag(data)], entry_ts=NOW/1000, exit_ts=(NOW+1000)/1000)
    assert policy.read_outcomes(path, ctx, as_of_ms=NOW) == []
    rows = policy.read_outcomes(path, ctx, as_of_ms=NOW+1001)
    assert len(rows) == 1 and rows[0].context_key == ctx.key
    assert policy.read_outcomes(path, replace(ctx, neural_cohort="", neural_bucket=""), as_of_ms=NOW+1001) == []
    assert policy.read_outcomes(path, replace(ctx, neural_cohort="b"*64), as_of_ms=NOW+1001) == []


def test_real_paper_close_retains_neural_attribution_and_replay_exactly_once(lifecycle, provider):
    from src.services.signal_router import evaluate_signal_for_paper_entry
    from src.services.p0_8_plus_shadow_evaluator import (
        _p0_8_plus_quarantine_fn, _p0_8_plus_evidence_eligibility_fn,
    )
    world = lifecycle
    registration = world.registry.get("trend_cost_aware")
    world.registry.unregister("trend_cost_aware")
    world.registry.register(replace(registration, allowed_symbols=frozenset({"BTCUSDT"})))
    frozen, _ = publish_pair(provider)
    signal = candidate()
    # Use the existing production P0.8+ scope; the legacy router default quarantines BTC.
    evaluation = evaluate_signal_for_paper_entry(
        signal, registry=world.registry, paper_learning_fn=policy.evaluate, risk_guard_fn=world.risk,
        best_bid=99.99, best_ask=100.01, requested_notional=25., visible_top_notional=1000.,
        realized_volatility_bps=10., realized_volatility_bps_per_second=.1,
        decision_latency_ms=20., now_ms=NOW, quarantine_fn=_p0_8_plus_quarantine_fn,
        evidence_eligibility_fn=_p0_8_plus_evidence_eligibility_fn,
    )
    opened, ev, mapped, extra = _open(world, signal, evaluation)
    assert ev.learning_metadata["neural_decision_id"] == frozen.signal_id
    _close_loss(world, opened, signal.side)
    _restart(world)
    saved = policy.metadata_from_tags(json.loads(_rows(world)[0]["tags_json"]))
    assert saved == ev.learning_metadata
    assert world.broker.open_paper_position(mapped, opened["entry_price"], world.clock[0]/1000,
                                           "P0_8_PLUS_EVIDENCE_COLLECTION", extra=extra)["reason"] == "duplicate_decision"
    assert len(_rows(world)) == 1
    ctx = policy.LearningContext(signal.learning_source, signal.strategy_version, signal.exit_profile,
                                 policy.profile_signature(), signal.symbol, signal.regime, signal.side,
                                 saved["neural_cohort"], saved["neural_bucket"])
    outcomes = policy.read_outcomes(world.path, ctx, as_of_ms=world.clock[0])
    assert len(outcomes) == 1 and outcomes[0].net_bps < 0
    learned = policy.decide(ctx, outcomes, decision_id="next", as_of_ms=world.clock[0], neural_metadata=saved_neural(saved))
    assert learned.n == 1 and learned.mean_net_bps < 0


def saved_neural(data):
    return {k: data[k] for k in neural.FIELDS}


@pytest.mark.parametrize("failure,expected", [
    ("cost", "REJECT_NEGATIVE_NET_EDGE"),
    ("quarantine", "P0_REJECT_QUARANTINED"),
    ("shadow", "REJECT_SHADOW_ONLY"),
    ("risk", "REJECT_RISK_DENIED"),
])
def test_neural_context_cannot_override_core_admission(provider, failure, expected):
    from src.services.signal_router import evaluate_signal_for_paper_entry
    from src.services.p0_risk_guard_v1 import RiskGuardResult
    from tests.test_signal_router import _registry, _market_kwargs, _signal as base_signal
    publish_pair(provider)
    meta = neural.for_signal(candidate())
    decision = policy.decide(neural_context(meta), [], decision_id="c", as_of_ms=NOW, neural_metadata=meta)
    learner = Mock(return_value=decision)
    risk = Mock(return_value=RiskGuardResult(failure != "risk", "fixture"))
    signal = base_signal()
    kwargs = {}
    if failure == "cost":
        signal = replace(signal, gross_expected_move_bps=.01)
    elif failure == "quarantine":
        kwargs["quarantine_fn"] = lambda *_: (True, "quarantined")
    elif failure == "shadow":
        signal = replace(signal, learning_source=neural.FROZEN)
    result = evaluate_signal_for_paper_entry(
        signal, registry=_registry(), paper_learning_fn=learner, risk_guard_fn=risk,
        **(_market_kwargs() | kwargs))
    assert not result.admitted and result.decision_code == expected
    assert not result.p0_readiness_eligible and not result.p0_strict_ev
    if failure != "risk":
        learner.assert_not_called()


@pytest.mark.parametrize("failure", ["quote_move", "expired", "provider_down"])
def test_final_quote_change_prevents_execution_of_neural_candidate(provider, monkeypatch, failure):
    from src.services import p0_8_plus_live_pipeline as pipeline
    from src.services import paper_trade_executor as executor
    from src.services.strategy_contracts import SignalEvaluation
    from src.services.p0_8_plus_shadow_evaluator import CandidateEvaluation
    publish_pair(provider)
    meta = neural.for_signal(candidate())
    decision = policy.decide(neural_context(meta), [], decision_id="c", as_of_ms=NOW, neural_metadata=meta)
    ev = SignalEvaluation("same-candle", True, "P0_ADMIT_EVIDENCE_COLLECTION", (),
                          100, 10, 0, 90, "", False, False, True, "ok", NOW, decision.metadata())
    row = CandidateEvaluation("BTCUSDT", "trend_cost_aware", "BUY", "BULL_TREND", .8, candidate(), ev, "live")
    monkeypatch.setattr(pipeline, "ensure_registered", lambda *_: None)
    monkeypatch.setattr(pipeline, "evaluate_symbol", lambda *a, **kw: [row])
    monkeypatch.setattr(pipeline.live_quote_cache_v1, "ensure_subscribed", lambda: None)
    quote = SimpleNamespace(price=100., bid=99.99, ask=100.01, received_at_s=NOW/1000)
    monkeypatch.setattr(pipeline.live_quote_cache_v1, "get_last_quote", lambda *a, **kw: quote)
    clock = [NOW]
    monkeypatch.setattr(pipeline, "time", SimpleNamespace(time=lambda: clock[0]/1000))
    if failure == "quote_move":
        quote.price, quote.bid, quote.ask = 100.2, 100.19, 100.21
    elif failure == "expired":
        clock[0] += 11000
        quote.received_at_s = clock[0]/1000
    else:
        monkeypatch.setattr(neural, "health_valid", lambda: False)
    open_position = Mock(return_value={"status": "opened"})
    monkeypatch.setattr(executor, "open_paper_position", open_position)
    assert pipeline.run_live_tick(("BTCUSDT",)) == []
    open_position.assert_not_called()
    quote.price, quote.bid, quote.ask = 100., 99.99, 100.01
    clock[0] = NOW
    quote.received_at_s = NOW/1000
    monkeypatch.setattr(neural, "health_valid", lambda: True)
    assert pipeline.run_live_tick(("BTCUSDT",)) == [{"status": "opened"}]
    open_position.assert_called_once()


def test_initialize_and_durable_pair_publication_reach_candidate_context(provider, monkeypatch, tmp_path):
    from src.core import event_bus
    from src.services.shadow_excursion_recorder import ShadowExcursionRecorder
    from src.services.signal_router import evaluate_signal_for_paper_entry
    monkeypatch.setattr(neural, "_config", None)
    monkeypatch.setattr(neural, "source_signature", lambda: "a"*64)
    monkeypatch.setattr(event_bus, "_subscribers", {})
    monkeypatch.setattr(event_bus, "_subscription_keys", set())
    neural.initialize()
    neural.initialize()
    assert len(event_bus._subscribers["research_prediction_committed"]) == 1
    recorder = ShadowExcursionRecorder(db_path=str(tmp_path/"research.sqlite"))
    try:
        for signal in pair_signals(provider):
            evaluation = evaluate_signal_for_paper_entry(
                signal, best_bid=100, best_ask=100, requested_notional=0,
                visible_top_notional=0, realized_volatility_bps=0,
                realized_volatility_bps_per_second=0, decision_latency_ms=0)
            assert evaluation.decision_code == "REJECT_SHADOW_ONLY"
            assert recorder.record_prediction(signal, evaluation)
        assert neural.wait(0)
        assert neural.for_signal(candidate())["neural_source"] == neural.FROZEN
        assert recorder._db().execute("SELECT count(*) FROM shadow_strategy_predictions").fetchone()[0] == 2
    finally:
        recorder.close()


def test_ui_neural_context_status_and_attribution_are_explicit():
    from tests.test_dashboard_decision_status import _status, _render
    status = _status()
    status["decision_engine"]["neural_context"] = {
        "enabled": True, "contexts_used": 3, "pairs_received": 2,
        "contexts_unavailable": 1, "invalid_pairs": 0}
    status["decision_engine"]["sources"] = {"trend_cost_aware": {
        "last_code": "P0_ADMIT_EVIDENCE_COLLECTION", "last_evaluated_at_ms": NOW,
        "neural_source": neural.FROZEN, "neural_bucket": "nonnegative:2:2"}}
    rendered = _render(status, None)
    assert "Stonkfly kontext BTC aktivní" in rendered[0]["summary"]
    assert "3 vyhodnoceních" in rendered[0]["summary"]
    assert neural.FROZEN in rendered[0]["sources"][0]
    assert "nonnegative:2:2" in rendered[0]["sources"][0]
    assert "Stonkfly kontext" not in rendered[1]["summary"]
