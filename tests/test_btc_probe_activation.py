"""The explicit BTC PAPER research config retains blacklist and neural boundaries."""
from dataclasses import replace
import json
import numpy as np

from tests.test_paper_source_learning_lifecycle import lifecycle, _open, _close_loss, _restart, _rows, START_MS
from tests.test_paper_neural_context import provider, publish_pair, candidate, saved_neural
from tests.test_paper_cost_exploration import probe_env
from src.services import paper_source_learning as policy, paper_learning_budget as budget
from src.services import signal_router
from src.services.p0_8_plus_shadow_evaluator import (
    CandidateEvaluation, _p0_8_plus_quarantine_fn, _p0_8_plus_evidence_eligibility_fn,
)
from src.services.p0_8_plus_live_pipeline import _map_to_legacy_signal


def test_btc_probe_uses_neural_close_learning_only_after_explicit_symbol_config(lifecycle, provider, monkeypatch):
    world=lifecycle
    for key,value in probe_env().items():
        monkeypatch.setenv(key,value)
    old='BNBUSDT,XRPUSDT,BTCUSDT,DOTUSDT'
    new='BNBUSDT,XRPUSDT,DOTUSDT'
    monkeypatch.setenv('PAPER_SYMBOL_BLACKLIST',old)
    registration=world.registry.get('trend_cost_aware')
    world.registry.unregister('trend_cost_aware')
    world.registry.register(replace(registration,current_version=policy.PROBE_VERSION,
                                   allowed_symbols=frozenset({'BTCUSDT'})))
    frozen,_=publish_pair(provider)
    sig=replace(candidate(),strategy_version=policy.PROBE_VERSION,
                learning_source='trend_cost_aware_paper_probe_v2',gross_expected_move_bps=np.float64(2.))
    evaluation=signal_router.evaluate_signal_for_paper_entry(
        sig,registry=world.registry,paper_learning_fn=policy.evaluate,risk_guard_fn=world.risk,
        best_bid=99.99,best_ask=100.01,requested_notional=25.,visible_top_notional=1000.,
        realized_volatility_bps=10.,realized_volatility_bps_per_second=.1,
        decision_latency_ms=20.,now_ms=START_MS,quarantine_fn=_p0_8_plus_quarantine_fn,
        evidence_eligibility_fn=_p0_8_plus_evidence_eligibility_fn)
    assert evaluation.admitted and evaluation.net_expected_edge_bps<0
    assert evaluation.learning_metadata['neural_decision_id']==frozen.signal_id
    row=CandidateEvaluation(sig.symbol,sig.strategy_id,sig.side,sig.regime,.8,sig,evaluation,'live')
    mapped,extra=_map_to_legacy_signal(row,100.01)
    assert world.broker.open_paper_position(mapped,100.01,START_MS/1000,
        'P0_8_PLUS_EVIDENCE_COLLECTION',extra=extra)['reason']=='symbol_blacklisted'
    assert not world.broker.get_open_positions()
    monkeypatch.setenv('PAPER_SYMBOL_BLACKLIST',new)
    opened,_,mapped,extra=_open(world,sig,evaluation)
    assert world.broker.get_open_positions()[opened['trade_id']]['ev_at_entry']<0
    for symbol in new.split(','):
        other={**mapped,'symbol':symbol,'trade_id':'blocked-'+symbol}
        assert world.broker.open_paper_position(other,100.01,START_MS/1000,
            'P0_8_PLUS_EVIDENCE_COLLECTION',extra=extra)['reason']=='symbol_blacklisted'
    closed=_close_loss(world,opened,sig.side)
    assert closed['pnl_pct']<0
    _restart(world)
    stored=_rows(world)
    assert len(stored)==1 and stored[0]['readiness_eligible']==0
    meta=policy.metadata_from_tags(json.loads(stored[0]['tags_json']))
    assert meta==evaluation.learning_metadata
    ctx=policy.LearningContext(sig.learning_source,sig.strategy_version,sig.exit_profile,
        policy.profile_signature(),sig.symbol,sig.regime,sig.side,meta['neural_cohort'],meta['neural_bucket'])
    outcomes=policy.read_outcomes(world.path,ctx,as_of_ms=world.clock[0])
    learned=policy.decide(ctx,outcomes,decision_id='next',as_of_ms=world.clock[0],neural_metadata=saved_neural(meta))
    assert learned.n==1 and learned.mean_net_bps<0
    assert budget.current_reason('BTCUSDT',now_ms=world.clock[0])=='symbol_cooldown'
