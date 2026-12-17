"""Chronological PAPER adaptation; all data are disposable fixtures."""
from dataclasses import replace
import json
import sqlite3
from unittest.mock import Mock

import pytest

from src.services import paper_source_learning as policy

NOW = 1_790_000_000_000


def context(**changes):
    return replace(policy.LearningContext("trend_cost_aware_v1", "1", "dynamic_trend_exit_v1",
                                         "a" * 64, "ETHUSDT", "BULL_TREND", "BUY"), **changes)


def history(value, n=20, ctx=None):
    ctx = ctx or context()
    return [policy.ClosedOutcome(f"t{i}", ctx.key, NOW - 100000 + i * 1000,
                                 NOW - 50000 + i * 1000, value) for i in range(n)]


def decision(rows=(), **kwargs):
    return policy.decide(context(), rows, decision_id="candidate", as_of_ms=NOW, **kwargs)


def safe_env():
    return {policy.FLAG: "true", "PAPER_EVIDENCE_STOP_RULE_ENABLED": "false",
            "TRADING_MODE": "paper_train", "PAPER_ONLY_MODE": "true",
            "ENABLE_REAL_ORDERS": "false", "REAL_ORDERS_ALLOWED": "false", "LIVE_TRADING_CONFIRMED": "false",
            "PAPER_TP_ZONE_BPS": "35", "PAPER_SL_ZONE_BPS": "25", "PAPER_MAX_POSITION_AGE_S": "900",
            "PAPER_FEE_PCT": "0.0008", "PAPER_SLIPPAGE_PCT": "0.0001"}


def test_safe_default_and_explicit_policy_config():
    assert not policy.enabled({})
    policy.validate_config({})
    policy.validate_config(safe_env())


@pytest.mark.parametrize("key,value", [("TRADING_MODE", "real"), ("PAPER_ONLY_MODE", "false"),
    ("ENABLE_REAL_ORDERS", "true"), ("REAL_ORDERS_ALLOWED", "true"), ("LIVE_TRADING_CONFIRMED", "true"),
    ("PAPER_EVIDENCE_STOP_RULE_ENABLED", "true"), ("PAPER_TP_ZONE_BPS", "nan"),
    ("PAPER_SL_ZONE_BPS", "0"), ("PAPER_FEE_PCT", "-0.01"), ("PAPER_MAX_POSITION_AGE_S", "inf")])
def test_misconfiguration_never_enables_learning(key, value):
    env = safe_env() | {key: value}
    with pytest.raises(ValueError):
        policy.validate_config(env)


@pytest.mark.parametrize("key", list(safe_env()))
def test_required_configuration_is_explicit(key):
    if key in {policy.FLAG, "PAPER_EVIDENCE_STOP_RULE_ENABLED"}:
        return
    env = safe_env()
    del env[key]
    with pytest.raises(ValueError):
        policy.validate_config(env)


def test_losses_reduce_admission_and_wins_increase_it_on_same_new_candidates():
    losses, wins = history(-40), history(40)
    accepted_loss = accepted_win = controls = 0
    for i in range(500):
        a = policy.decide(context(), losses, decision_id=str(i), as_of_ms=NOW)
        b = policy.decide(context(), wins, decision_id=str(i), as_of_ms=NOW)
        assert (a.action == "CONTROL") == (b.action == "CONTROL")
        if a.action != "CONTROL":
            assert a.probability < b.probability
            assert a.mean_net_bps < 0 < b.mean_net_bps
        else:
            controls += 1
        accepted_loss += a.allowed
        accepted_win += b.allowed
        assert policy.decide(context(), losses, decision_id=str(i), as_of_ms=NOW) == a
    assert 50 < controls < 160
    assert controls < accepted_loss < accepted_win < 500


def test_empty_history_collects_evidence_without_claiming_edge():
    result = decision()
    assert result.allowed and result.action in {"WARMUP", "CONTROL"}
    assert result.n == 0 and result.mean_net_bps == 0


def test_future_outcome_does_not_change_decision_or_provenance():
    rows = history(-30)
    future = policy.ClosedOutcome("future", context().key, NOW, NOW + 1, 10000)
    assert decision(rows + [future]) == decision(rows)


def test_order_dedup_and_bounded_recovery():
    rows = history(-1, 700)
    # Use a later as-of so all 700 are closed; bounded replay remains deterministic.
    a = policy.decide(context(), rows, decision_id="c", as_of_ms=NOW + 1000000)
    b = policy.decide(context(), rows[::-1], decision_id="c", as_of_ms=NOW + 1000000)
    assert a == b and a.n == policy.MAX_HISTORY
    with pytest.raises(ValueError, match="duplicate"):
        decision(history(1) + history(1))


def test_probe_after_quiet_period_keeps_paper_exploring():
    rows = history(-50)
    t = max(row.exit_ms for row in rows) + policy.PROBE_INTERVAL_MS
    results = [policy.decide(context(), rows, decision_id=str(i), as_of_ms=t) for i in range(30)]
    assert all(r.allowed for r in results)
    assert any(r.action == "PROBE" for r in results)


def test_more_recent_closes_have_more_weight_and_contexts_are_distinct():
    rows = history(-30)
    mixed = [replace(row, net_bps=30 if i >= 10 else -30) for i, row in enumerate(rows)]
    reverse_values = [replace(row, net_bps=-row.net_bps) for row in mixed]
    assert decision(mixed).mean_net_bps > decision(reverse_values).mean_net_bps
    other = history(30, ctx=context(side="SELL"))
    other = [replace(r, trade_id="other" + r.trade_id) for r in other]
    assert decision(rows + other).context_n == len(rows)


@pytest.mark.parametrize("change", [{"learning_source": "volatility_breakout_v1"},
                                  {"strategy_version": "2"}, {"exit_profile": "changed"},
                                  {"profile_signature": "b" * 64}, {"side": "SELL"}])
def test_same_signal_id_is_namespaced_by_source_version_profile_and_context(change):
    a = decision()
    b = policy.decide(context(**change), [], decision_id="candidate", as_of_ms=NOW)
    assert a.context_key != b.context_key and a.draw != b.draw


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), True, "2", None])
def test_nonfinite_or_ambiguous_outcomes_rejected(value):
    with pytest.raises(ValueError):
        history(value)


def test_bounded_tag_roundtrip_and_no_arbitrary_metadata():
    metadata = decision().metadata()
    assert policy.metadata_from_tags([policy.encode_tag(metadata)]) == metadata
    with pytest.raises(ValueError):
        policy.encode_tag(metadata | {"secret": "must_not_pass"})
    with pytest.raises(ValueError):
        policy.metadata_from_tags([policy.encode_tag(metadata)] * 2)
    with pytest.raises(ValueError):
        policy.metadata_from_tags([policy.TAG_PREFIX + "not-json"])


def database(path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE closed_trades (trade_id TEXT PRIMARY KEY, symbol TEXT, side TEXT, regime TEXT, "
                 "tp_sl_profile TEXT, entry_ts REAL, exit_ts REAL, pnl_pct REAL, tags_json TEXT, "
                 "paper_source TEXT, learning_source TEXT)")
    conn.close()


def insert(path, ctx, *, tag=None, value=-0.3, trade_id="closed", **changes):
    fields = dict(trade_id=trade_id, symbol=ctx.symbol, side=ctx.side, regime=ctx.regime,
                  tp_sl_profile=ctx.exit_profile, entry_ts=(NOW - 20000) / 1000,
                  exit_ts=(NOW - 10000) / 1000, pnl_pct=value,
                  tags_json=json.dumps([policy.encode_tag(decision().metadata())] if tag is None else tag),
                  paper_source="p0_8_plus_evidence_collection", learning_source=ctx.learning_source)
    fields.update(changes)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT OR REPLACE INTO closed_trades VALUES (" + ",".join("?" for _ in fields) + ")", tuple(fields.values()))


def test_canonical_close_replay_is_readonly_idempotent_and_does_not_fabricate_old_labels(tmp_path):
    path = tmp_path / "cache.sqlite"
    database(path)
    assert policy.read_outcomes(path, context(), as_of_ms=NOW) == []
    insert(path, context())
    insert(path, context())  # retry same close, not two samples
    insert(path, context(), tag=[], trade_id="old-policy")
    insert(path, context(learning_source="volatility_breakout_v1"), trade_id="other-source")
    before = path.read_bytes()
    rows = policy.read_outcomes(path, context(), as_of_ms=NOW)
    assert len(rows) == 1 and rows[0].net_bps == -30
    assert decision(rows).n == 1 and decision(rows).mean_net_bps < 0
    assert policy.read_outcomes(path, context(), as_of_ms=NOW) == rows
    assert path.read_bytes() == before


def test_profile_cohorts_are_separate_and_future_rows_excluded(tmp_path):
    path = tmp_path / "cache.sqlite"
    database(path)
    insert(path, context())
    assert not policy.read_outcomes(path, context(profile_signature="b" * 64), as_of_ms=NOW)
    assert not policy.read_outcomes(path, context(), as_of_ms=NOW - 15000)


@pytest.mark.parametrize("change", [dict(side="SELL"), dict(regime="SIDEWAYS"), dict(pnl_pct=float("inf")),
                                  dict(tags_json="broken"), dict(entry_ts=0), dict(entry_ts=NOW / 1000)])
def test_corrupt_or_misattributed_close_fails_closed(tmp_path, change):
    path = tmp_path / "cache.sqlite"
    database(path)
    insert(path, context(), **change)
    with pytest.raises((ValueError, TypeError)):
        policy.read_outcomes(path, context(), as_of_ms=NOW)


def test_missing_or_corrupt_db_is_not_empty_history(tmp_path):
    with pytest.raises(sqlite3.Error):
        policy.read_outcomes(tmp_path / "missing", context(), as_of_ms=NOW)
    path = tmp_path / "corrupt"
    path.write_bytes(b"not sqlite")
    with pytest.raises(sqlite3.Error):
        policy.read_outcomes(path, context(), as_of_ms=NOW)


def test_read_outcomes_progress_handler_is_bounded_but_coarse(monkeypatch, tmp_path):
    """2026-12-17: 1.0 s deadline checked every 100_000 VM steps (Codex, read_outcomes fix)."""
    import sqlite3 as real_sqlite3
    from src.services import paper_source_learning as module
    db = tmp_path / "cache.sqlite"
    con = real_sqlite3.connect(db)
    con.execute("CREATE TABLE closed_trades(trade_id, symbol, side, regime, tp_sl_profile, entry_ts, exit_ts, "
                "pnl_pct, tags_json, paper_source, learning_source)")
    con.commit(); con.close()
    seen = {}
    real_connect = real_sqlite3.connect
    class Recorder:
        def __init__(self, inner): self._inner = inner
        def set_progress_handler(self, handler, n):
            seen["n"], seen["handler"] = n, handler
            return self._inner.set_progress_handler(handler, n)
        def __getattr__(self, name): return getattr(self._inner, name)
    monkeypatch.setattr(module.sqlite3, "connect", lambda *a, **k: Recorder(real_connect(*a, **k)))
    clock = [1000.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    assert module.read_outcomes(db, context(), as_of_ms=NOW) == []
    assert seen["n"] == 100_000
    clock[0] = 1000.75
    assert seen["handler"]() == 0
    clock[0] = 1001.01
    assert seen["handler"]() == 1
