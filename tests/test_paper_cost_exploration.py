"""Bounded training admission; actual costs/P0/risk and durable outcomes remain real."""
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import sys

import pytest
import numpy as np

from src.services import paper_source_learning as policy, paper_learning_budget as budget
from src.services import signal_router as router, strategy_contracts as sc
from src.services.p0_risk_guard_v1 import RiskGuardResult
from src.services.p0_8_plus_shadow_evaluator import CandidateEvaluation
from src.services.p0_8_plus_live_pipeline import _map_to_legacy_signal, _revalidate_paper_probe
from tests.test_signal_router import _signal, _registry, _market_kwargs
from tests.test_paper_source_learning import safe_env
from tests.test_paper_source_learning_lifecycle import (
    lifecycle, _signal as lifecycle_signal, _route, _open, _close_loss,
    _rows, _restart, _context, START_MS,
)


def probe_env():
    return safe_env() | {policy.CLOSED_BAR_FLAG: "true", policy.PROBE_FLAG: "true",
                         "PAPER_UNIFIED_ENGINE_ENABLED": "true", "PAPER_P0_8_PLUS_LIVE_ENABLED": "true"}


@pytest.fixture
def training(monkeypatch, tmp_path):
    for key, value in probe_env().items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PAPER_STONKFLY_CONTEXT_ENABLED", "false")
    monkeypatch.setitem(sys.modules, "src.services.local_persistent_cache", SimpleNamespace(LOCAL_DB_PATH=str(tmp_path/'unused')))
    monkeypatch.setattr(policy, "read_outcomes", Mock(return_value=[]))
    monkeypatch.setattr(budget, "current_reason", Mock(return_value="allow"))


def signal(**changes):
    return _signal(strategy_version=policy.PROBE_VERSION,
        learning_source="trend_cost_aware_paper_probe_v2", evidence_only=True,
        **({"gross_expected_move_bps": 2.0} | changes))


def route(sig=None, **changes):
    args = _market_kwargs() | dict(registry=_registry(current_version=policy.PROBE_VERSION),
        paper_learning_fn=policy.evaluate, risk_guard_fn=Mock(return_value=RiskGuardResult(True, "fixture")))
    return router.evaluate_signal_for_paper_entry(sig or signal(), **(args | changes))


def test_safe_default_and_no_missing_guard_or_single_owner():
    assert not policy.cost_exploration_enabled({})
    assert not policy.completed_candles_enabled({})
    policy.validate_config(probe_env())
    for key in (policy.FLAG, policy.CLOSED_BAR_FLAG, "PAPER_UNIFIED_ENGINE_ENABLED",
                "PAPER_P0_8_PLUS_LIVE_ENABLED", "PAPER_ONLY_MODE"):
        with pytest.raises(ValueError):
            policy.validate_config(probe_env() | {key: "false"})
    for key in ("ENABLE_REAL_ORDERS", "REAL_ORDERS_ALLOWED", "LIVE_TRADING_CONFIRMED"):
        with pytest.raises(ValueError):
            policy.validate_config(probe_env() | {key: "true"})


def test_negative_estimate_is_explicit_evidence_with_unchanged_costs(training):
    result = route()
    assert result.admitted and result.decision_code == sc.P0_ADMIT_EVIDENCE_COLLECTION
    assert result.net_expected_edge_bps < 0 < result.expected_cost_bps
    assert not result.p0_strict_ev and not result.p0_readiness_eligible
    candidate = CandidateEvaluation("ETHUSDT", "trend_cost_aware", "BUY", "BULL_TREND", .8,
                                    signal(), result, "live")
    mapped, extra = _map_to_legacy_signal(candidate, 1900.1)
    assert mapped['ev'] == result.net_expected_edge_bps/10000 < 0
    assert extra['cost_edge_ok'] is False and extra['cost_edge_bypassed'] is True
    assert extra['cost_edge_bypass_reason'] == 'bounded_paper_cost_learning'


@pytest.mark.parametrize('change', ['flag_off', 'callback_missing', 'fake_callback', 'wrong_source',
                                  'non_evidence', 'shadow', 'real', 'registry_promoted'])
def test_probe_cannot_escape_explicit_policy_boundary(training, monkeypatch, change):
    sig, kwargs = signal(), {}
    if change == 'flag_off': monkeypatch.setenv(policy.PROBE_FLAG, 'false')
    elif change == 'callback_missing': kwargs['paper_learning_fn'] = None
    elif change == 'fake_callback': kwargs['paper_learning_fn'] = lambda _: True
    elif change == 'wrong_source': sig = replace(sig, learning_source='trend_cost_aware_v1')
    elif change == 'non_evidence': sig = replace(sig, evidence_only=False)
    elif change == 'shadow': sig = replace(sig, shadow_only=True)
    elif change == 'real': monkeypatch.setenv('REAL_ORDERS_ALLOWED', 'true')
    elif change == 'registry_promoted': kwargs['registry'] = _registry(current_version=policy.PROBE_VERSION, evidence_only=False)
    assert not route(sig, **kwargs).admitted


@pytest.mark.parametrize('kwargs', [
    {'best_bid':1800., 'best_ask':2000.}, {'best_bid':float('nan')},
    {'best_ask':float('inf')}, {'quarantine_fn':lambda *_:(True,'test')},
    {'evidence_eligibility_fn':lambda *_:(False,'test')},
    {'risk_guard_fn':lambda **_:RiskGuardResult(False,'test')},
    {'now_ms':1_700_000_100_000},
])
def test_cost_data_freshness_p0_and_risk_can_still_reject(training, kwargs):
    assert not route(**kwargs).admitted


def test_probe_cost_ceiling_rejects_even_when_net_estimate_is_positive(training):
    result = route(signal(gross_expected_move_bps=60), best_bid=1898., best_ask=1902.)
    assert result.expected_cost_bps > 20
    assert result.net_expected_edge_bps > 0
    assert not result.admitted


def test_legacy_negative_cost_candidate_still_rejected_even_with_probe_flag(training):
    result = route(_signal(gross_expected_move_bps=2), registry=_registry())
    assert not result.admitted and result.decision_code == sc.REJECT_NEGATIVE_NET_EDGE


@pytest.mark.parametrize('reason', ['rolling_hour_limit','rolling_day_limit','symbol_cooldown'])
def test_pacing_restriction_cannot_be_overridden_by_warmup_or_control(training, monkeypatch, reason):
    monkeypatch.setattr(budget, 'current_reason', lambda *a, **k:reason)
    result = route()
    assert not result.admitted and result.learning_metadata['policy_action'] == 'HOLD'
    assert result.learning_metadata['policy_probability'] == 0


def test_last_hour_slot_rechecked_between_pre_evaluated_candidates(training, monkeypatch):
    sig = signal()
    result = route(sig)
    now = sig.generated_processing_time_ms
    entries = [budget.Entry(str(i),'OTHER',now-10000-i) for i in range(5)]
    monkeypatch.setattr(budget, 'current_reason', lambda sym, now_ms:budget.pacing_reason(entries,symbol=sym,now_ms=now_ms))
    candidate = CandidateEvaluation(sig.symbol,sig.strategy_id,sig.side,sig.regime,.8,sig,result,'live')
    quote = SimpleNamespace(bid=1899.9,ask=1900.1,received_at_s=now/1000)
    first = _revalidate_paper_probe(candidate, quote, now_ms=now)
    assert first.evaluation.net_expected_edge_bps < 0
    entries.append(budget.Entry('just-opened', 'OTHER', now))
    with pytest.raises(ValueError,match='rolling_hour_limit'):
        _revalidate_paper_probe(candidate, quote, now_ms=now)


def test_final_quote_cost_and_signal_age_fail_closed(training):
    sig = signal()
    candidate = CandidateEvaluation(sig.symbol,sig.strategy_id,sig.side,sig.regime,.8,sig,route(sig),'live')
    with pytest.raises(ValueError,match='final_cost'):
        _revalidate_paper_probe(candidate, SimpleNamespace(bid=1800,ask=2000,received_at_s=sig.generated_processing_time_ms/1000),now_ms=sig.generated_processing_time_ms)
    with pytest.raises(ValueError,match='final_invariant'):
        _revalidate_paper_probe(candidate, SimpleNamespace(bid=1899,ask=1900),now_ms=sig.generated_processing_time_ms+100000)


def test_completed_and_probe_and_legacy_cohorts_never_merge():
    from tests.test_paper_source_learning import context
    legacy = context()
    closed = replace(legacy, learning_source='trend_cost_aware_closed_v2',strategy_version=policy.CLOSED_BAR_VERSION)
    probe = replace(legacy, learning_source='trend_cost_aware_paper_probe_v2',strategy_version=policy.PROBE_VERSION)
    assert len({legacy.cohort, closed.cohort, probe.cohort}) == 3


@pytest.mark.parametrize('numeric', [float, np.float64])
def test_actual_probe_close_loss_learns_and_survives_restart_and_cloud_projection(lifecycle, monkeypatch, numeric):
    world = lifecycle
    for key,value in probe_env().items(): monkeypatch.setenv(key,value)
    world.registry.unregister('trend_cost_aware')
    world.registry.register(_registry(current_version=policy.PROBE_VERSION).get('trend_cost_aware'))
    sig = replace(lifecycle_signal('negative-probe', START_MS),
        learning_source='trend_cost_aware_paper_probe_v2',strategy_version=policy.PROBE_VERSION,
        gross_expected_move_bps=numeric(2.))
    opened,evaluation,mapped,extra = _open(world,sig)
    pos = world.broker.get_open_positions()[opened['trade_id']]
    assert pos['ev_at_entry'] < 0 and not pos['cost_edge_ok'] and pos['cost_edge_bypassed']
    closed = _close_loss(world,opened,'BUY')
    assert closed['pnl_pct'] < 0
    row = _rows(world)[0]
    assert row['predicted_net_edge_bps'] == pytest.approx(evaluation.net_expected_edge_bps)
    assert row['readiness_eligible'] == 0
    journal = world.broker._paper_close_journal().get(opened['trade_id'])
    from src.services.v5_legacy_bridge.learning_bridge import build_close_metadata
    cloud = build_close_metadata(journal['closed_trade'],journal['position'])
    assert cloud['ev_at_entry'] < 0 and cloud['cost_edge_bypassed'] and not cloud['cost_edge_ok']
    assert cloud['cost_edge_bypass_reason'] == 'bounded_paper_cost_learning'
    assert cloud['readiness_eligible'] is False and cloud['real_readiness_eligible'] is False
    assert budget.current_reason(sig.symbol,now_ms=world.clock[0]) == 'symbol_cooldown'
    _restart(world)
    assert budget.current_reason(sig.symbol,now_ms=world.clock[0]) == 'symbol_cooldown'
    assert world.broker.open_paper_position(mapped,100,world.clock[0]/1000,'P0_8_PLUS_EVIDENCE_COLLECTION',extra=extra)['reason'] == 'duplicate_decision'
    assert len(_rows(world)) == 1
    next_sig = replace(sig,signal_id='next',generated_processing_time_ms=START_MS+budget.SYMBOL_COOLDOWN_MS+1,
                       market_data_event_time_ms=START_MS+budget.SYMBOL_COOLDOWN_MS+1)
    after = _route(world,next_sig)
    assert after.learning_metadata['policy_n'] == 1
    assert after.learning_metadata['policy_mean_net_bps'] < 0


def test_run_live_tick_cannot_use_last_budget_slot_twice(training, monkeypatch):
    from src.services import p0_8_plus_live_pipeline as live
    sig = signal()
    now = sig.generated_processing_time_ms
    result = route(sig)
    candidate = CandidateEvaluation(sig.symbol,sig.strategy_id,sig.side,sig.regime,.8,sig,result,'live')
    entries = [budget.Entry(str(i),'OTHER',now-10000-i) for i in range(5)]
    monkeypatch.setattr(budget,'current_reason',lambda sym,now_ms:budget.pacing_reason(entries,symbol=sym,now_ms=now_ms))
    monkeypatch.setattr(live,'evaluate_symbol',lambda *a,**k:[candidate,replace(candidate,signal=replace(sig,signal_id='second'))])
    monkeypatch.setattr(live,'ensure_registered',lambda *_:None)
    monkeypatch.setattr(live.live_quote_cache_v1,'ensure_subscribed',lambda:None)
    monkeypatch.setattr(live.live_quote_cache_v1,'get_last_quote',lambda *a,**k:SimpleNamespace(bid=1899.9,ask=1900.1,received_at_s=now/1000))
    monkeypatch.setattr(live.time,'time',lambda:now/1000)
    def open_once(*args,**kwargs):
        entries.append(budget.Entry('opened','ETHUSDT',now))
        return {'status':'opened','trade_id':'opened'}
    opened = Mock(side_effect=open_once)
    monkeypatch.setitem(sys.modules,'src.services.paper_trade_executor',SimpleNamespace(open_paper_position=opened))
    assert len(live.run_live_tick(symbols=['ETHUSDT'])) == 1
    opened.assert_called_once()


def test_final_budget_delay_cannot_consume_an_aged_quote(training,monkeypatch):
    from src.services import p0_8_plus_live_pipeline as live
    sig=signal()
    candidate=CandidateEvaluation(sig.symbol,sig.strategy_id,sig.side,sig.regime,.8,sig,route(sig),'live')
    ticks=iter([10.,11.])
    monkeypatch.setattr(live.time,'monotonic',lambda:next(ticks))
    with pytest.raises(ValueError,match='final_freshness'):
        _revalidate_paper_probe(candidate,SimpleNamespace(bid=1899.9,ask=1900.1,
            received_at_s=sig.generated_processing_time_ms/1000-4.5),now_ms=sig.generated_processing_time_ms)
