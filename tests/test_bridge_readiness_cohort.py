from dataclasses import replace

import pytest

from src.services.v5_legacy_bridge.event_models import LegacyPaperCloseEvent
from src.services.v5_legacy_bridge.learning_bridge import V5LearningBridge


def event(**changes):
    base = LegacyPaperCloseEvent(
        trade_id='cohort', symbol='ETHUSDT', side='BUY', exit_ts=100, exit_price=100,
        exit_reason='TP', gross_pnl=1, fees=.1, spread=0, net_pnl=.9,
        net_pnl_pct=.9, duration_seconds=10, learning_eligible=True,
        readiness_eligible=True, real_orders_allowed=False,
        metadata={"entry_ts": 90, "readiness_eligible": True, "real_readiness_eligible": True})
    return replace(base, **changes)


@pytest.mark.parametrize('pnl,reason', [(1, 'TP'), (-1, 'SL'), (0, 'TIMEOUT'), (-.2, 'timeout')])
def test_readiness_does_not_select_winners(pnl, reason):
    assert V5LearningBridge().check_readiness_eligible(event(net_pnl=pnl, net_pnl_pct=pnl, exit_reason=reason))


@pytest.mark.parametrize('changes', [
    {'readiness_eligible': False}, {'learning_eligible': False},
    {'real_orders_allowed': True}, {'net_pnl': float('nan')}, {'exit_reason': 'TIMEOUT_NO_PRICE'},
])
def test_callback_cannot_promote_ineligible_event(changes):
    assert not V5LearningBridge(lambda _: True).build_learning_update(event(**changes))['readiness_eligible']


def test_failed_readiness_callback_fails_closed():
    def broken(_):
        raise RuntimeError('policy unavailable')
    assert not V5LearningBridge(broken).build_learning_update(event())['readiness_eligible']
