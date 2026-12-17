"""New training policy is a restriction inside the existing admission path."""
from dataclasses import replace
from unittest.mock import Mock

import pytest

from src.services import paper_source_learning as policy, signal_router as router, strategy_contracts as sc
from src.services.evidence_budget import decide_evidence_budget
from src.services.p0_risk_guard_v1 import RiskGuardResult
from tests.test_signal_router import _signal, _registry, _market_kwargs
from tests.test_paper_source_learning import context, history, NOW


def training_decision(allowed=True):
    result = policy.decide(context(), history(-30), decision_id="candidate", as_of_ms=NOW)
    return replace(result, allowed=allowed, action="ADAPTIVE" if allowed else "HOLD")


def run(*, sig=None, policy_fn=None, risk=None, **kwargs):
    return router.evaluate_signal_for_paper_entry(sig or _signal(), registry=_registry(),
        risk_guard_fn=risk or Mock(return_value=RiskGuardResult(True, "ok")),
        paper_learning_fn=policy_fn, **(_market_kwargs() | kwargs))


def test_default_keeps_existing_admission_and_empty_metadata():
    result = run()
    assert result.admitted and result.learning_metadata == {}


def test_training_rejection_prevents_risk_and_carries_provenance():
    risk = Mock()
    result = run(policy_fn=lambda _: training_decision(False), risk=risk)
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING
    assert result.learning_metadata["policy_action"] == "HOLD"
    risk.assert_not_called()


def test_training_accept_still_requires_risk_and_never_grants_readiness():
    risk = Mock(return_value=RiskGuardResult(False, "quota"))
    result = run(policy_fn=lambda _: training_decision(), risk=risk)
    assert not result.admitted and result.decision_code == sc.REJECT_RISK_DENIED
    assert not result.p0_strict_ev and not result.p0_readiness_eligible
    risk.assert_called_once()


@pytest.mark.parametrize("sig,kwargs,code", [
    (_signal(gross_expected_move_bps=0.01), {}, sc.REJECT_NEGATIVE_NET_EDGE),
    (_signal(shadow_only=True), {}, sc.REJECT_SHADOW_ONLY),
    (_signal(learning_source="stonkfly_plastic_v1"), {}, sc.REJECT_SHADOW_ONLY),
    (_signal(), {"now_ms": 1_700_100_000_000}, sc.REJECT_STALE_MARKET_DATA),
    (_signal(), {"quarantine_fn": lambda *_: (True, "quarantine")}, sc.P0_REJECT_QUARANTINED),
    (_signal(), {"evidence_budget_fn": lambda _: decide_evidence_budget([-1] * 40)}, sc.P0_REJECT_EVIDENCE_BUDGET),
])
def test_learner_cannot_override_prior_gate(sig, kwargs, code):
    learner = Mock(return_value=training_decision())
    result = run(sig=sig, policy_fn=learner, **kwargs)
    assert not result.admitted and result.decision_code == code
    learner.assert_not_called()


@pytest.mark.parametrize("value", [True, None, {}, "ALLOW"])
def test_invalid_learner_result_is_rejected(value):
    result = run(policy_fn=lambda _: value)
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING


def test_learner_exception_reason_names_failure_site():
    def read_outcomes(_):
        raise OSError("unavailable")
    result = run(policy_fn=read_outcomes)
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING
    reason = result.decision_reasons[0]
    assert "error=OSError" in reason and "site=" in reason and ".read_outcomes:" in reason


def test_learner_sqlite_error_reason_names_sqlite_code():
    import sqlite3
    def read_outcomes(_):
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE t(x)")
        connection.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(2000)])
        connection.set_progress_handler(lambda: 1, 10)
        connection.execute("SELECT count(*) FROM t a, t b").fetchall()
    result = run(policy_fn=read_outcomes)
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING
    reason = result.decision_reasons[0]
    assert "error=OperationalError" in reason and ".read_outcomes:" in reason
    assert "sqlite=SQLITE_INTERRUPT" in reason and "detail='interrupted'" in reason


def test_learner_io_error_fails_closed():
    result = run(policy_fn=Mock(side_effect=OSError("unavailable")))
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING


def test_snapshot_exposes_bounded_policy_statistics_without_trade_hashes(monkeypatch):
    from src.services.decision_metrics_snapshot import sanitize_metrics
    monkeypatch.setattr(router, "_source_metrics", {})
    monkeypatch.setenv(policy.FLAG, "true")
    run(policy_fn=lambda _: training_decision())
    raw = router.get_decision_metrics()
    engine, _ = sanitize_metrics(raw, {})
    assert engine["adaptive_exploration_enabled"] is True
    row = engine["sources"]["trend_cost_aware"]
    assert row["policy_n"] == 20 and row["policy_mean_net_bps"] < 0
    assert not any(key in row for key in ("policy_context", "policy_training_hash", "policy_draw"))


def test_snapshot_older_schema_still_readable_and_invalid_probability_rejected():
    from src.services.decision_metrics_snapshot import sanitize_metrics
    raw = {"engine": "central_p0", "counter_scope": "since_start", "unified_scheduler_enabled": True,
           "evidence_stop_rule_enabled": True, "sources": {}}
    assert "adaptive_exploration_enabled" not in sanitize_metrics(raw, {})[0]
    raw["sources"] = {"source": {"policy_probability": 2}}
    with pytest.raises(ValueError):
        sanitize_metrics(raw, {})

def _schema_db(path):
    import sqlite3
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE closed_trades(trade_id, symbol, side, regime, tp_sl_profile, entry_ts, exit_ts, "
                "pnl_pct, tags_json, paper_source, learning_source)")
    con.commit()
    return con


def _real_reader(db):
    return lambda _: policy.read_outcomes(db, context(), as_of_ms=NOW)


def test_exclusive_lock_through_router_reports_sqlite_busy(tmp_path):
    db = tmp_path / "cache.sqlite"
    writer = _schema_db(db)
    writer.isolation_level = None
    writer.execute("BEGIN EXCLUSIVE")
    try:
        result = run(policy_fn=_real_reader(db))
    finally:
        writer.execute("ROLLBACK"); writer.close()
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING
    reason = result.decision_reasons[0]
    assert "sqlite=SQLITE_BUSY" in reason and "site=src.services.paper_source_learning.read_outcomes:" in reason


def test_corrupt_db_through_router_reports_sqlite_notadb(tmp_path):
    db = tmp_path / "cache.sqlite"
    db.write_bytes(b"not sqlite" * 512)
    result = run(policy_fn=_real_reader(db))
    assert not result.admitted and result.decision_code == sc.P0_REJECT_PAPER_LEARNING
    reason = result.decision_reasons[0]
    assert "sqlite=SQLITE_NOTADB" in reason and "site=src.services.paper_source_learning.read_outcomes:" in reason
