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


def fp(params):
    return ev.params_fingerprint(params)


def simple():
    p = ab.simple_params()
    p["model_sha256"] = __import__("hashlib").sha256(json.dumps(p["model"], sort_keys=True).encode()).hexdigest()
    return p


def evaluate(root, params=None, fingerprint=None, publications=None):
    params = params or simple()
    pubs = publications if publications is not None else [
        {"params_sha256": fingerprint or fp(params), "published_wall": params["completed_wall"] + 1}]
    return ev.run_safely(lambda: ev.evaluate(ev.load_archive(str(root), "final"), params,
                                             fingerprint or fp(params), pubs))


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
    trades = ab.default_trades(n=1200, disputed_every=10)       # 1080 documented >= 1000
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
    a = ev.load_archive(str(tmp_path / "a"), "final")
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
    assert ev.unavailable_ns(rows, 0, 70 * m, "b") == 5 * m                  # tail: 5 min grace after the last row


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
    ab.build(root, trades=trades, kind="train")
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
    params = ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)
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


# ── round-2 regressions (Codex review 3a-1 round 1) ──────────────────────────────────────────────────────
def _patch_meta(root, fn):
    with open(os.path.join(root, "meta.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    fn(meta)
    with open(os.path.join(root, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    ab.write_manifest(root)


def _sql(root, *stmts):
    import sqlite3
    conn = sqlite3.connect(os.path.join(root, "decision_journal.sqlite"))
    for st in stmts:
        conn.execute(*st) if isinstance(st, tuple) else conn.execute(st)
    conn.commit()
    conn.close()
    ab.write_manifest(root)


def test_params_fingerprint_and_threshold_tamper(tmp_path):
    ab.build(str(tmp_path / "a"))
    p = simple()
    good = fp(p)
    p2 = json.loads(json.dumps(p))
    p2["model"]["threshold"] = 0.99
    assert evaluate(tmp_path / "a", p2, good)["reason"] == "params_fingerprint_mismatch"


def test_manifest_must_list_every_read_file(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    with open(os.path.join(root, "manifest.sha256"), "w", encoding="utf-8") as fh:
        fh.write("")
    assert evaluate(root)["reason"].startswith("archive_file_not_in_manifest:")


def test_final_export_outside_window(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    _patch_meta(root, lambda m: m["reads"]["R1"].update(start_wall=m["reads"]["R1"]["start_wall"] + 86_400))
    assert evaluate(root)["reason"] == "final_export_outside_window"


def test_thread_identity_must_be_documented(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    _sql(root, "UPDATE health SET last_pipeline_tick_thread=NULL")
    assert evaluate(root)["reason"] == "P3_pipeline_thread_not_documented"


def test_foreign_json_writes_null_is_not_zero(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    _sql(root, "UPDATE health SET foreign_json_writes=NULL WHERE id=5")
    assert evaluate(root)["reason"] == "P4_foreign_json_writes"


def test_research_close_alone_does_not_fill_the_series(tmp_path):
    root = str(tmp_path / "a")
    trades = ab.default_trades()
    ab.build(root, trades=trades, drop_from_r2=(), skip_cache=())
    # remove the last trade from both close copies: only research_close still knows its open_seq
    import sqlite3
    for r in ("R1", "R2"):
        c = sqlite3.connect(os.path.join(root, r, "paper_open_positions.closes.sqlite"))
        c.execute("DELETE FROM paper_close_journal WHERE trade_id=?", (trades[-1].tid,))
        c.commit()
        c.close()
    c = sqlite3.connect(os.path.join(root, "R1", "cache.sqlite"))
    c.execute("DELETE FROM closed_trades WHERE trade_id=?", (trades[-1].tid,))
    c.commit()
    c.close()
    ab.write_manifest(root)
    assert evaluate(root)["reason"] == "P4_open_seq_gap_or_duplicate:%d" % len(trades)


def test_foreign_pid_in_r2_copy_detected_before_dedup(tmp_path):
    root = str(tmp_path / "a")
    trades = ab.default_trades()
    ab.build(root, trades=trades, open_ids={trades[0].tid})
    path = os.path.join(root, "R2", "paper_open_positions.json")
    with open(path, encoding="utf-8") as fh:
        state = json.load(fh)
    state[trades[0].tid]["research"]["pid"] = 9999
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    ab.write_manifest(root)
    assert evaluate(root)["reason"] == "P4_foreign_open_pid"


def test_member_close_without_research_close_even_without_projection(tmp_path):
    root = str(tmp_path / "a")
    trades = ab.default_trades()
    ab.build(root, trades=trades, skip_cache={trades[3].tid})
    _sql(root, ("UPDATE research_close SET research_close=json_set(research_close, '$.proc_nonce', 'zzz') "
                "WHERE trade_id=?", (trades[3].tid,)))
    assert evaluate(root)["reason"] == "member_close_without_main_research_close:" + trades[3].tid


def test_snapshot_conflict_is_disputed_not_stopped_before(tmp_path):
    root = str(tmp_path / "a")
    trades = ab.default_trades()
    ab.build(root, trades=trades)
    a = ev.load_archive(root, "final")
    t = trades[1]
    research, _ = ev.research_of(t.tid, a)
    research = dict(research, ref=dict(research["ref"], collecting=False, boundary_mono_ns=research["ref"]
                                       ["boundary_mono_ns"] + 1))
    w = ev.Window.from_params(ab.simple_params())
    cls, keep = ev.classify_keep(t.tid, research, w, {"boot_id": ab.BOOT}, a,
                                 ev.Model(**ab.simple_params()["model"]), Fraction(20), {})
    assert (cls, keep) == ("disputed", False)


def test_minima_exclude_disputed(tmp_path):
    trades = ab.default_trades(n=1010, disputed_every=50)        # 20 disputed -> 990 documented
    ab.build(str(tmp_path / "a"), trades=trades)
    assert evaluate(tmp_path / "a")["reason"] == "minimum_pnl_known_1000"


def test_unavailability_tail_gap_across_t_end():
    m = ab.MIN
    rows = [{"boot_id": "b", "mono_ns": 58 * m, "stopped": 0, "fault": 0},
            {"boot_id": "b", "mono_ns": 70 * m, "stopped": 0, "fault": 0}]
    head = [{"boot_id": "b", "mono_ns": t * m, "stopped": 0, "fault": 0} for t in range(0, 57, 4)]
    assert ev.unavailable_ns(head + rows, 0, 60 * m, "b") == 2 * m      # 58 -> 70 gap, 2 min inside TEST


def test_journal_only_needs_same_run_attempt(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    _sql(root,
         ("INSERT INTO runs(run_id, boot_id, pid, proc_nonce) VALUES (2, ?, ?, ?)", (ab.BOOT, ab.PID, "x")),
         ("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (2, 'open', 'ghost', ?)",
          (json.dumps({"trade_id": "ghost", "learning_source": ab.SOURCE}),)),
         ("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1, 'attempt', 'ghost', ?)",
          (json.dumps({"status": "opened", "trade_id": "ghost", "anchor": {"m0": ab.TEST_START + 10}}),)))
    out = evaluate(root)
    assert out["verdict"] != ev.INSUFFICIENT and out["journal_only"] == []


def test_train_identity_not_in_health_excluded(tmp_path):
    import random
    rnd = random.Random(5)
    trades = []
    for k in range(1, 401):
        t = ab.Trade(k, 0, 0.1)
        t.entry_ts = ab.T0 + (k % 20) * ab.DAY_S + 100
        t.spread = rnd.gauss(0, 1)
        trades.append(t)
    root = str(tmp_path / "train")
    ab.build(root, trades=trades, kind="train")
    _sql(root, *[("INSERT INTO labels(run_id, trade_id, label) VALUES (1, ?, ?)",
                  (t.tid, 1 if t.spread > 0.4 else 0)) for t in trades],
         ("UPDATE research_close SET research=json_set(research, '$.pid', 1) WHERE trade_id=?", (trades[0].tid,)))
    params = ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)
    assert params["excluded"] == {trades[0].tid: "origin_anomaly"} and params["n_fit"] == 399


def test_train_snapshot_outside_window(tmp_path):
    root = str(tmp_path / "train")
    ab.build(root, trades=ab.default_trades(n=10), kind="train")
    _patch_meta(root, lambda m: m["reads"]["R1"].update(start_wall=ab.T0 + 30 * ab.DAY_S))
    with pytest.raises(ev.Insufficient, match="train_snapshot_outside_window"):
        ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)


def test_uri_with_hash_in_path(tmp_path):
    root = str(tmp_path / "x#y")
    ab.build(root, trades=ab.default_trades(n=5))
    assert len(ev.load_closes(os.path.join(root, "R1", "paper_open_positions.closes.sqlite"))) == 5


# ── round-3 regressions (Codex review 3a-1 round 2) ──────────────────────────────────────────────────────
def _train(tmp_path, n=400, labels=True):
    import random
    rnd = random.Random(11)
    trades = []
    for k in range(1, n + 1):
        t = ab.Trade(k, 0, 0.1)
        t.entry_ts = ab.T0 + (k % 20) * ab.DAY_S + 100
        t.spread = rnd.gauss(0, 1)
        trades.append(t)
    root = str(tmp_path / "train")
    ab.build(root, trades=trades, kind="train")
    if labels:
        _sql(root, *[("INSERT INTO labels(run_id, trade_id, label) VALUES (1, ?, ?)",
                      (t.tid, 1 if t.spread > 0.4 else 0)) for t in trades])
    return root, trades


def test_train_snapshot_after_copy_excluded(tmp_path):
    root, trades = _train(tmp_path, n=401)
    a = ev.load_archive(root, "train")
    t1 = a.meta["reads"]["R1"]["t1_mono"]
    late = trades[0]
    _sql(root, ("UPDATE snapshots SET boundary_mono_ns=? WHERE run_ref=?", (t1 + 1, "1:%d" % late.k)),
         ("UPDATE research_close SET research=json_set(research, '$.ref.boundary_mono_ns', ?) WHERE trade_id=?",
          (t1 + 1, late.tid)))
    params = ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)
    assert params["excluded"] == {late.tid: "snapshot_after_train_copy"} and params["n_fit"] == 400


def test_train_identity_must_match_ref_run(tmp_path):
    root, trades = _train(tmp_path, n=401)
    _sql(root, ("INSERT INTO health(run_id, mono_ns, boot_id, pid, proc_nonce) VALUES (2, 1, ?, 77, 'other')",
                (ab.BOOT,)),
         ("UPDATE research_close SET research=json_set(research, '$.pid', 77, '$.proc_nonce', 'other') "
          "WHERE trade_id=?", (trades[0].tid,)))
    params = ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)
    assert params["excluded"] == {trades[0].tid: "origin_anomaly"}      # identity of run 2, ref of run 1


def test_wal_sidecar_in_archive_refused(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root, trades=ab.default_trades(n=5))
    open(os.path.join(root, "R1", "cache.sqlite-wal"), "wb").close()
    with pytest.raises(ev.Insufficient, match="archive_db_sidecar_present:cache.sqlite-wal"):
        ev.load_archive(root, "final")


def test_r1_end_before_t1_refused(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    _patch_meta(root, lambda m: m["reads"]["R1"].update(end_mono=m["reads"]["R1"]["t1_mono"] - 1))
    assert evaluate(root)["reason"] == "R2_less_than_3_min_after_R1"


def test_journal_only_pairs_per_run_before_dedup(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    _sql(root,
         ("INSERT INTO runs(run_id, boot_id, pid, proc_nonce) VALUES (0, 'old-boot', 1, 'x')",),
         ("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (0, 'open', 'ghost', ?)",
          (json.dumps({"trade_id": "ghost", "learning_source": ab.SOURCE}),)),
         ("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1, 'open', 'ghost', ?)",
          (json.dumps({"trade_id": "ghost", "learning_source": ab.SOURCE}),)),
         ("INSERT INTO events(run_id, kind, trade_id, payload) VALUES (1, 'attempt', 'ghost', ?)",
          (json.dumps({"status": "opened", "trade_id": "ghost", "anchor": {"m0": ab.TEST_START + 10}}),)))
    out = evaluate(root)
    assert out["journal_only"] == ["ghost"] and out["no_projection"]["ghost"] == "journal_only"


def test_snapshot_attempt_seq_mismatch_is_conflict(tmp_path):
    root = str(tmp_path / "a")
    trades = ab.default_trades()
    ab.build(root, trades=trades)
    _sql(root, ("UPDATE snapshots SET attempt_seq=attempt_seq+1 WHERE run_ref=?", ("1:%d" % trades[6].k,)))
    a = ev.load_archive(root, "final")
    research, _ = ev.research_of(trades[6].tid, a)
    assert ev.snapshot_for(trades[6].tid, research, a.journal) == ("conflict", None)



# ── round-4 regressions (Codex review 3a-1 round 3) ──────────────────────────────────────────────────────
def test_train_copy_after_freeze_refused(tmp_path):
    root, _trades = _train(tmp_path, n=10, labels=False)
    _patch_meta(root, lambda m: m["reads"]["R1"].update(t1_mono=ab.FREEZE["mono_ns"] + 1))
    with pytest.raises(ev.Insufficient, match="train_copy_after_freeze"):
        ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)


def test_non_int_ref_run_id_is_an_anomaly_not_a_crash(tmp_path):
    root, trades = _train(tmp_path, n=401)
    _sql(root, ("UPDATE research_close SET research=json_set(research, '$.ref.run_id', json('[1]')) "
                "WHERE trade_id=?", (trades[0].tid,)))
    params = ev.fit(ev.load_archive(root, "train"), ab.T0, ab.FREEZE)
    assert params["excluded"] == {trades[0].tid: "origin_anomaly"}


def test_late_completed_fit_is_refused_by_evaluate(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    p = simple()
    p["completed_wall"] = ab.T0 + 22 * ab.DAY_S - 1800                # after the deadline T0+22d-1h
    pubs = [{"params_sha256": fp(p), "published_wall": ab.T0 + 21 * ab.DAY_S}]
    assert evaluate(root, p, publications=pubs)["reason"] == "fit_completed_after_deadline"


def test_publication_record_required_and_on_time(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    p = simple()
    assert evaluate(root, p, publications=[])["reason"] == "fit_publication_not_documented"   # crash after link
    late = [{"params_sha256": fp(p), "published_wall": ab.T0 + 22 * ab.DAY_S - 1}]
    assert evaluate(root, p, publications=late)["reason"] == "fit_publication_not_documented"
    other = [{"params_sha256": "0" * 64, "published_wall": ab.T0}]
    assert evaluate(root, p, publications=other)["reason"] == "fit_publication_not_documented"


def test_params_without_completed_wall_is_insufficient_not_crash(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    p = simple()
    del p["completed_wall"]
    assert evaluate(root, p, fingerprint="0" * 64, publications=[])["reason"] == "params_incomplete"


def test_write_result_never_overwrites(tmp_path):
    out = str(tmp_path / "params.json")
    ev.write_result(out, {"a": 1})
    with pytest.raises(FileExistsError):
        ev.write_result(out, {"a": 2})
    assert json.load(open(out)) == {"a": 1}
    assert [f for f in os.listdir(tmp_path) if f.startswith(".pdj_result.")] == []      # no temp file left



def test_write_result_cleans_up_on_dump_failure(tmp_path):
    out = str(tmp_path / "r.json")
    with pytest.raises(TypeError):
        ev.write_result(out, {"bad": object()})
    assert os.listdir(tmp_path) == []



def test_publication_before_completion_refused(tmp_path):
    root = str(tmp_path / "a")
    ab.build(root)
    p = simple()
    early = [{"params_sha256": fp(p), "published_wall": p["completed_wall"] - 1}]
    assert evaluate(root, p, publications=early)["reason"] == "fit_publication_not_documented"


def test_missing_publication_log_file_is_insufficient(tmp_path):
    with pytest.raises(ev.Insufficient, match="fit_publication_not_documented"):
        ev.read_publications(str(tmp_path / "missing.log"))
    log = str(tmp_path / "pub.log")
    ev.append_publication(log, {"params_sha256": "a", "published_wall": 1.0})
    assert ev.read_publications(log) == [{"params_sha256": "a", "published_wall": 1.0}]
