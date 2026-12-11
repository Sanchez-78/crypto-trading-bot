import sqlite3
import time
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize('reason', [
    'negative_expectancy:avg_pnl=-1', 'pf_too_low:pf=0.7',
    'timeout_rate_too_high:rate=90%', 'symbol_quarantined_p0:BTCUSDT',
    'regime_quarantined_p0:BEAR_TREND', 'p0_history_unavailable', 'p0_gate_unavailable',
])
def test_adverse_gate_cannot_be_rewritten_to_evidence(monkeypatch, initialized_paper_executor, reason):
    pte = initialized_paper_executor
    monkeypatch.setattr(pte, '_should_skip_segment_p0_strict_ev', lambda **_: (True, {'reason': reason}))
    evidence = Mock(return_value=(True, 'allowed'))
    monkeypatch.setattr(pte, '_can_admit_paper_evidence_collection', evidence)
    result = pte.open_paper_position(
        {'symbol': 'ETHUSDT', 'action': 'BUY', 'regime': 'BULL_TREND', 'ev': .1},
        100, time.time(), 'RDE_TAKE', extra={'paper_source': 'strict_take', 'training_bucket': 'A_STRICT_TAKE'})
    assert result == {'status': 'blocked', 'reason': 'p0_gate:' + reason}
    assert not pte.get_paper_open_positions()
    evidence.assert_not_called()


def test_missing_history_is_not_a_cold_start(monkeypatch, tmp_path):
    from src.services import paper_trade_executor as pte, local_persistent_cache as cache
    missing = tmp_path / 'missing.sqlite'
    monkeypatch.setattr(cache, 'LOCAL_DB_PATH', str(missing))
    reject, result = pte._should_skip_segment_p0_strict_ev('ETHUSDT', 'BUY', 'BULL_TREND', 'strict_take', 'unknown')
    assert reject and result['reason'] == 'p0_history_unavailable'
    assert not missing.exists()


def test_bootstrap_attribution_survives_close_and_next_gate(monkeypatch, tmp_path, initialized_paper_executor):
    from src.services import local_persistent_cache as cache
    pte = initialized_paper_executor
    monkeypatch.setattr(cache, 'LOCAL_DB_PATH', str(tmp_path / 'cache.sqlite'))
    cache._init_db()
    monkeypatch.setattr(pte, '_apply_paper_close_effects', Mock())
    monkeypatch.setattr(pte, '_is_stale_paper_position', lambda *_: (False, ''))
    extra = {'paper_source': 'strict_take', 'training_bucket': 'A_STRICT_TAKE', 'tp_sl_profile': 'audit'}
    result = pte.open_paper_position(
        {'symbol': 'ETHUSDT', 'action': 'BUY', 'regime': 'BULL_TREND', 'ev': .1},
        100, time.time(), 'RDE_TAKE', extra=extra)
    assert result['status'] == 'opened'
    closed = pte.close_paper_position(result['trade_id'], 100.5, time.time(), 'TP')
    assert closed['source'] == 'strict_take'
    assert closed['tp_sl_profile'] == 'audit'
    assert not closed['readiness_eligible']
    reject, decision = pte._should_skip_segment_p0_strict_ev('ETHUSDT', 'BUY', 'BULL_TREND', 'strict_take', 'audit')
    assert reject
    assert decision['stats'].n == 1
    assert decision['reason'].startswith('insufficient_evidence:')


@pytest.mark.parametrize('bucket', ['C_NEG_EV_PROBE', 'PAPER_STARVATION_DISCOVERY'])
def test_retired_buckets_do_not_bypass_positive_ev(monkeypatch, initialized_paper_executor, bucket):
    result = initialized_paper_executor.open_paper_position(
        {'symbol': 'ETHUSDT', 'action': 'BUY', 'regime': 'BULL_TREND', 'ev': -.01},
        100, time.time(), 'RDE_TAKE', extra={'training_bucket': bucket})
    assert result['status'] == 'blocked'
    assert result['reason'].startswith('weak_ev_')
