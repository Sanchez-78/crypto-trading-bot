"""Phase-3a tests: B evaluation (design rev. 16 §B) over synthetic archives in tmp_path."""
import json
import os
import subprocess
import sys
from fractions import Fraction

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "research"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdj_evaluate as ev  # noqa: E402
import pdj_archive_builder as ab  # noqa: E402


def evaluate(root, params=None):
    return ev.run_safely(lambda: ev.evaluate(ev.load_archive(str(root)), params or ab.simple_params()))


def test_happy_path_exact_delta_and_classes(tmp_path):
    trades = ab.build(str(tmp_path / "a"))
    out = evaluate(tmp_path / "a")
    assert out["verdict"] != ev.INSUFFICIENT, out
    kept = [t for t in trades if t.spread < 0]
    want = Fraction(sum((100 * Fraction(t.pnl_pct) for t in kept), Fraction(0))
                    - sum((100 * Fraction(t.pnl_pct) for t in trades), Fraction(0)), len(trades))
    assert Fraction(out["delta"]) == want
    assert out["classes"] == {"frozen": len(trades), "stopped_before": 0, "disputed": 0}
    assert out["documented_kept"] == len(kept) and out["documented_excluded"] == len(trades) - len(kept)
    assert out["valid_replicas"] == ev.B_REPLICAS and len(out["daily"]) == 28
    # excluded trades are the k % 4 == 0 ones; their mix of +20/-30 bps decides the sign
    assert out["verdict"] in ("FILTER_HELPS", "POSITIVE_PL", "IMPROVEMENT_NOT_DOCUMENTED")


def test_result_is_deterministic(tmp_path):
    ab.build(str(tmp_path / "a"))
    assert evaluate(tmp_path / "a") == evaluate(tmp_path / "a")


def test_manifest_mismatch_refused(tmp_path):
    ab.build(str(tmp_path / "a"))
    with open(tmp_path / "a" / "meta.json", "a", encoding="utf-8") as fh:
        fh.write(" ")
    assert evaluate(tmp_path / "a") == {"verdict": ev.INSUFFICIENT, "reason": "archive_hash_mismatch:meta.json"}


def test_projection_mismatch_is_insufficient(tmp_path):
    trades = ab.default_trades()
    ab.build(str(tmp_path / "a"), trades=trades, cache_override={trades[5].tid: {"pnl_pct": 0.2000001}})
    out = evaluate(tmp_path / "a")
    assert out["verdict"] == ev.INSUFFICIENT and out["reason"].startswith("projection_mismatch:pnl_pct")


def test_projection_null_vs_value_is_insufficient(tmp_path):
    trades = ab.default_trades()
    ab.build(str(tmp_path / "a"), trades=trades, cache_override={trades[7].tid: {"outcome": None}})
    assert evaluate(tmp_path / "a")["reason"].startswith("projection_mismatch:outcome")


def test_orphan_projection_is_insufficient(tmp_path):
    orphan = ab.Trade(5000, 3, 0.1)
    ab.build(str(tmp_path / "a"), extra_cache=[orphan])
    assert evaluate(tmp_path / "a")["reason"] == "orphan_projection:" + orphan.tid


def test_open_seq_gap_is_insufficient(tmp_path):
    ab.build(str(tmp_path / "a"), H=1101)          # the counter saw one more open than any copy holds
    assert evaluate(tmp_path / "a")["reason"] == "P4_open_seq_gap_or_duplicate:1101"


def test_foreign_json_write_is_insufficient(tmp_path):
    ab.build(str(tmp_path / "a"), health_override={"foreign_json_writes": 1})
    assert evaluate(tmp_path / "a")["reason"] == "P4_foreign_json_writes"


def test_r1_id_missing_in_r2_is_insufficient(tmp_path):
    trades = ab.default_trades()
    ab.build(str(tmp_path / "a"), trades=trades, drop_from_r2={trades[0].tid})
    assert evaluate(tmp_path / "a")["reason"] == "P3_R1_id_missing_in_R2"


def test_no_confirming_health_is_insufficient(tmp_path):
    ab.build(str(tmp_path / "a"), health_override={"last_pipeline_tick_mono": ab.FREEZE["mono_ns"]})
    assert evaluate(tmp_path / "a")["reason"] == "P3_no_confirming_health"


def test_two_percent_rule(tmp_path):
    trades = ab.default_trades()
    open_ids = {t.tid for t in trades[:30]}         # 30 / 1100 = 2.7 % without projection
    ab.build(str(tmp_path / "a"), trades=trades, open_ids=open_ids)
    assert evaluate(tmp_path / "a")["reason"] == "no_projection_over_2_percent"
    trades = ab.default_trades()
    open_ids = {t.tid for t in trades[:20]}         # 1.8 %: allowed, reported as open
    ab.build(str(tmp_path / "b"), trades=trades, open_ids=open_ids)
    out = evaluate(tmp_path / "b")
    assert out["verdict"] != ev.INSUFFICIENT, out
    assert set(out["no_projection"].values()) == {"open"} and len(out["no_projection"]) == 20


def test_disputed_adverse_assignment(tmp_path):
    trades = ab.default_trades(disputed_every=10)
    ab.build(str(tmp_path / "a"), trades=trades)
    out = evaluate(tmp_path / "a")
    disputed = [t for t in trades if t.kind == "disputed"]
    assert out["classes"]["disputed"] == len(disputed)

    def keep(t):
        return (100 * Fraction(t.pnl_pct) <= 0) if t.kind == "disputed" else t.spread < 0
    want = Fraction(sum((100 * Fraction(t.pnl_pct) for t in trades if keep(t)), Fraction(0))
                    - sum((100 * Fraction(t.pnl_pct) for t in trades), Fraction(0)), len(trades))
    assert Fraction(out["delta"]) == want


def test_stopped_before_keeps(tmp_path):
    trades = ab.default_trades()
    for t in trades[:50]:
        t.kind = "stopped_before"
    ab.build(str(tmp_path / "a"), trades=trades)
    out = evaluate(tmp_path / "a")
    assert out["classes"]["stopped_before"] == 50


def test_boundary_before_test_start_is_disputed(tmp_path):
    trades = ab.default_trades()
    ab.build(str(tmp_path / "a"), trades=trades)
    a = ev.load_archive(str(tmp_path / "a"))
    t = trades[0]
    research, _ = ev.research_of(t.tid, a)
    research = dict(research, ref=dict(research["ref"], boundary_mono_ns=ab.TEST_START - 1))
    w = ev.Window.from_params(ab.simple_params())
    run = {"boot_id": ab.BOOT}
    cls, keep = ev.classify_keep(t.tid, research, w, run, a, ev.Model(**ab.simple_params()["model"]),
                                 Fraction(20), {})
    assert (cls, keep) == ("disputed", False)


def test_minimum_trades(tmp_path):
    ab.build(str(tmp_path / "a"), trades=ab.default_trades(n=900))
    assert evaluate(tmp_path / "a")["reason"] == "minimum_pnl_known_1000"


def test_unavailable_ns_rules():
    m, H = ab.MIN, [{"boot_id": "b", "mono_ns": None, "stopped": 0, "fault": 0}]
    rows = [{"boot_id": "b", "mono_ns": t * m, "stopped": 0, "fault": 0} for t in range(0, 61, 4)]
    assert ev.unavailable_ns(rows + H, 0, 60 * m, "b") == 0
    rows2 = [r for r in rows if not 20 * m < r["mono_ns"] < 40 * m]          # 20 -> 40 gap
    assert ev.unavailable_ns(rows2, 0, 60 * m, "b") == 20 * m
    rows3 = [dict(r, stopped=1) if r["mono_ns"] == 8 * m else r for r in rows]
    assert ev.unavailable_ns(rows3, 0, 60 * m, "b") == 4 * m
    assert ev.unavailable_ns([], 0, 60 * m, "b") == 60 * m
    assert ev.unavailable_ns(rows, 0, 70 * m, "b") == 10 * m                 # tail after the last row


def test_mean_lower_r10_counterexample():
    """R10: 4 days +10 kept, 24 days -1 excluded, one disputed -> K_r = 0 share > 1 % (POSITIVE_PL insufficient)."""
    import numpy as np
    docs = [(Fraction(10), 1, []) for _ in range(4)] + [(Fraction(0), 0, []) for _ in range(24)]
    docs[5] = (Fraction(0), 0, [Fraction(-1)])
    idx = np.random.default_rng(7).integers(0, 28, size=(2000, 28))
    lower, k0 = ev.bootstrap_mean_lower(docs, idx)
    assert k0 > Fraction(1, 100)                    # -> positive_pl_status INSUFFICIENT_DATA in evaluate()
    assert lower is not None                        # 24 failures < the 50th order statistic


def test_fit_model_minimums_and_threshold():
    import random
    rnd = random.Random(1)

    def x(v):
        d = {c: rnd.gauss(0, 1) for c in ev.CONT}
        d["ticks_60s"] = rnd.randint(1, 50)
        d["spread_bps"] = v
        d.update(side="BUY", learning_source=ab.SOURCE, regime="BULL_TREND")
        return d
    xs = [x(rnd.gauss(0, 1)) for _ in range(400)]
    ys = [1 if xx["spread_bps"] + rnd.gauss(0, 1) > 0.8 else 0 for xx in xs]
    m = ev.fit_model(xs, ys)
    scores = sorted(m.score(xx) for xx in xs)
    assert m.threshold == scores[320 - 1]
    assert m.coef[m.columns.index("spread_bps")] > 0
    assert "cat:regime:BULL_TREND" in m.columns and "cat:side:SELL" not in m.columns
    with pytest.raises(ev.Insufficient, match="fit_too_few_trades"):
        ev.fit_model(xs[:299], ys[:299])
    with pytest.raises(ev.Insufficient, match="fit_class_below_60"):
        ev.fit_model(xs, [0] * 350 + [1] * 50)


def test_fit_on_train_archive(tmp_path):
    """fit() over a TRAIN archive: population by entry_ts in TRAIN, labels from the journal."""
    import sqlite3
    import random
    rnd = random.Random(3)
    trades = []
    for k in range(1, 501):
        t = ab.Trade(k, 0, 0.1)
        t.entry_ts = ab.T0 + (k % 20) * ab.DAY_S + 100
        t.spread = rnd.gauss(0, 1)
        trades.append(t)
    root = str(tmp_path / "train")
    ab.build(root, trades=trades)
    conn = sqlite3.connect(os.path.join(root, "decision_journal.sqlite"))
    for t in trades:
        conn.execute("INSERT INTO labels(run_id, trade_id, label) VALUES (1, ?, ?)",
                     (t.tid, 1 if t.spread + rnd.gauss(0, 0.5) > 0.5 else 0))
        conn.execute("UPDATE snapshots SET features=? WHERE run_ref=?",
                     (json.dumps(ab.features(spread=t.spread, ret_side_10={"v": rnd.gauss(0, 1), "null_kind": "none"})),
                      "1:%d" % t.k))
    conn.commit()
    conn.close()
    ab.write_manifest(root)
    params = ev.fit(ev.load_archive(root), ab.T0, ab.FREEZE)
    assert params["n_fit"] == 500 and params["test_start_mono"] == ab.TEST_START
    assert params["t_end_mono"] == ab.T_END and len(params["model_sha256"]) == 64


def test_test_window_needs_30_minutes():
    with pytest.raises(ev.Insufficient, match="test_start_too_close_to_freeze"):
        ev.test_window(ab.T0, {"boot_id": "b", "mono_ns": 0, "wall": ab.T0 + 22 * ab.DAY_S - 600})


def test_projection_mapping_matches_real_save_closed_trade(tmp_path):
    """E1: projection_of equals the row save_closed_trade actually writes (run with cwd = tmp_path)."""
    code = r"""
import json, sqlite3, sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])
from src.services import local_persistent_cache as lpc
import pdj_evaluate as ev
cases = [{"trade_id": "a", "entry_ts": 1.5, "exit_ts": 2.25, "pnl_usd": 0.1, "pnl_pct": None, "net_pnl_pct": 0.07},
         {"trade_id": "b", "entry_ts": 1.5, "exit_ts": 2.25, "pnl_usd": -0.3, "pnl_pct": -0.2, "outcome": "LOSS"},
         {"trade_id": "c", "entry_ts": 1.5, "exit_ts": 2.25, "pnl_usd": 0.0, "pnl_pct": None, "net_pnl_pct": None},
         {"trade_id": "d", "entry_ts": 1.5, "exit_ts": 2.25, "pnl_usd": 0.01, "pnl_pct": 0.05, "outcome": None}]
out = []
for c in cases:
    assert lpc.save_closed_trade(dict(c))
    row = sqlite3.connect(lpc.LOCAL_DB_PATH).execute(
        "SELECT entry_ts, exit_ts, pnl_usd, pnl_pct, outcome FROM closed_trades WHERE trade_id=?", (c["trade_id"],)).fetchone()
    want = ev.projection_of(c)
    got = dict(zip(("entry_ts", "exit_ts", "pnl_usd", "pnl_pct", "outcome"), row))
    out.append(all(ev.same_value(got[k], want[k]) for k in got))
print("RESULT " + json.dumps(out))
"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.run([sys.executable, "-c", code, root, os.path.join(root, "scripts", "research")],
                          cwd=str(tmp_path), capture_output=True, text=True, timeout=120)
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line, proc.stderr[-2000:]
    assert json.loads(line[7:]) == [True, True, True, True]
    assert os.path.isfile(tmp_path / "local_learning_storage" / "cache.sqlite")
