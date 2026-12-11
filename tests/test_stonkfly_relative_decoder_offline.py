import importlib.util
import io
import json
import math
import random
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "stonkfly_relative_decoder_offline", ROOT / "scripts" / "research" / "stonkfly_relative_decoder_offline.py")
assert SPEC is not None and SPEC.loader is not None
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
SPEC.loader.exec_module(m)

STEP = 300_000


def test_spearman_ties_and_degenerate():
    assert m.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert m.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert m.spearman([1, 1, 2, 3], [1, 2, 3, 4]) == pytest.approx(0.9486833, abs=1e-6)
    assert m.spearman([1, 1, 1], [1, 2, 3]) is None
    assert m.spearman([1, 2], [1, 2]) is None


def test_protocol_constants_are_pinned():
    assert (m.WINDOW_START_MS, m.SPLIT_MS, m.WINDOW_END_MS) == (1791849600000, 1794268800000, 1795564800000)
    assert (m.HISTORY_MS, m.PAST_TOL_MS, m.BASE_N, m.BASE_MAX_AGE_MS) == (5_940_000, 180_000, 12, 4_500_000)
    assert (m.HORIZON_MS, m.MIN_PATH, m.LAST_SEC_MIN) == (600_000, 500, 590)
    assert (m.THRESHOLD_HZ, m.TP, m.SL, m.COST) == (2.0, 35.0, 25.0, 9.0)
    assert (m.BOOT_N, m.BOOT_SEED, m.MIN_N, m.MIN_DAYS) == (2000, 7, 200, 7)


def test_decoder_threshold_is_production_2hz():
    assert m.decode(2.0) == "BUY" and m.decode(-2.0) == "SELL"
    assert m.decode(1.99) == "HOLD" and m.decode(-1.99) == "HOLD" and m.decode(None) is None


def test_trade_net_same_second_is_ambiguous_with_both_variants():
    # Codex counterexample: within one second -26, +40, -30 bps -> bucket high 40, low -30.
    assert m.trade_net("BUY", [(40, -30, -30)]) == (-34.0, 26.0, True)
    assert m.trade_net("SELL", [(30, -40, 30)]) == (-34.0, 26.0, True)      # mirror
    # crossings in different seconds are ordered
    assert m.trade_net("BUY", [(10, -26, -26), (40, 0, 40)]) == (-34.0, -34.0, False)
    assert m.trade_net("BUY", [(36, 0, 36), (0, -40, -40)]) == (26.0, 26.0, False)
    assert m.trade_net("SELL", [(0, -36, -36), (40, 0, 40)]) == (26.0, 26.0, False)
    assert m.trade_net("SELL", [(26, 0, 26)]) == (-34.0, -34.0, False)
    assert m.trade_net("BUY", [(3, -3, 2)]) == (-7.0, -7.0, False)
    assert m.trade_net("SELL", [(3, -3, 2)]) == (-11.0, -11.0, False)


def _row(i, t0=m.WINDOW_START_MS, **kw):
    t = t0 + i * STEP
    row = {"id": f"r{i:06d}", "t": t, "dec_ms": t, "d": float(i % 7), "l": float(i % 5),
           "price": 100.0 * math.exp(i * 1e-4),
           "label": "BUY", "kc": 0, "ce": 0, "hist_start": t - m.HISTORY_MS - 25_000, "hist_end": t - 25_000,
           "sig_ms": t, "q2_reason": None, "r600": 0.0, "buy": [-9.0, -9.0, False], "sell": [-9.0, -9.0, False],
           "last_sec": 599}
    row.update(kw)
    if "q2_half" not in kw:
        row["q2_half"] = m.q2_half(row["t"], row["sig_ms"])
    return row


def test_relative_features_need_full_recent_baseline():
    rows = [_row(i) for i in range(14)]
    m.add_features(rows)
    assert rows[11]["RD"] is None
    prev = sorted(r["d"] for r in rows[0:12])
    assert rows[12]["RD"] == pytest.approx(rows[12]["d"] - (prev[5] + prev[6]) / 2)
    gap = [_row(i) for i in range(14)]
    for r in gap[12:]:
        r["t"] += 2 * m.BASE_MAX_AGE_MS
    m.add_features(gap)
    assert gap[12]["RD"] is None and gap[12]["RL"] is None


def test_past_return_uses_history_start_with_tolerance():
    rows = [_row(i) for i in range(40)]
    m.add_features(rows)
    # history_start = t - 99 min - 25 s -> nearest row 20 steps back (t - 100 min), 35 s before the target
    assert rows[30]["past_bps"] == pytest.approx(1e4 * math.log(rows[30]["price"] / rows[10]["price"]))
    assert rows[30]["past_offset_ms"] == -35_000
    assert rows[5]["past_bps"] is None
    rows2 = [_row(i) for i in range(40)]
    rows2[30]["hist_start"] = None
    m.add_features(rows2)
    assert rows2[30]["past_bps"] is None


def test_past_price_is_paired_by_decision_time_not_observation_time():
    # Codex R2.1: candidate observed +179 s after the chart start, its decision (price) +184 s -> outside +-180 s.
    t = m.WINDOW_START_MS + 10 * m.DAY_MS
    cur = _row(0, t0=t)
    start = cur["hist_start"]
    cand = _row(0, t0=start + 179_000, dec_ms=start + 184_000, id="cand")
    rows = [cand, cur]
    m.add_features(rows)
    assert rows[1]["past_bps"] is None
    cand_ok = _row(0, t0=start + 170_000, dec_ms=start + 175_000, id="cand", price=90.0)
    rows = [cand_ok, _row(0, t0=t)]
    m.add_features(rows)
    assert rows[1]["past_offset_ms"] == 175_000
    assert rows[1]["past_bps"] == pytest.approx(1e4 * math.log(rows[1]["price"] / 90.0))


def test_q1_pairs_a_known_price_without_future_path():
    t = m.WINDOW_START_MS + 10 * m.DAY_MS
    cur = _row(0, t0=t, r600=None, buy=None, sell=None, q2_reason="data_quality_sparse")
    past = _row(0, t0=cur["hist_start"] + 30_000, r600=None, buy=None, sell=None, q2_reason="path_buckets", price=99.0)
    rows = [past, cur]
    m.add_features(rows)
    assert rows[1]["past_bps"] == pytest.approx(1e4 * math.log(cur["price"] / 99.0))


def _synthetic(n_days=30, seed=1, couple=True):
    rnd = random.Random(seed)
    rows, price = [], 100.0
    t0 = m.SPLIT_MS - (n_days // 2) * m.DAY_MS
    for i in range(n_days * (m.DAY_MS // STEP)):
        price *= math.exp(rnd.gauss(0, 5e-4))
        r600 = rnd.gauss(0, 5)
        rows.append(_row(i, t0=t0, price=price, r600=r600, buy=[r600 - 9, r600 - 9, False],
                         sell=[-r600 - 9, -r600 - 9, False]))
    m.add_features(rows)
    for r in rows:
        r["l"] = (-0.05 * (r["past_bps"] or 0.0) if couple else 0.0) + rnd.gauss(0, 1)
        r["d"] = 15.0 - r["l"]
    return rows


def test_analyse_detects_coupled_input_and_rejects_noise():
    coupled = m.analyse(_synthetic(couple=True))
    q1 = coupled["questions"]["Q1_past_chart"]
    assert q1["L"]["verdict"] == "REPLICATED" and q1["L"]["sign_vs_a2"] == "matches_a2"
    assert q1["D"]["verdict"] == "REPLICATED" and q1["D"]["sign_vs_a2"] == "matches_a2"
    noise = m.analyse(_synthetic(couple=False, seed=2))
    assert noise["questions"]["Q1_past_chart"]["L"]["verdict"] == "NOT_REPLICATED"
    assert noise["questions"]["Q2_future_600s"]["L"]["verdict"] == "NOT_REPLICATED"
    dec = coupled["fixed_decoder_RD_2hz"]["TEST"]
    assert dec["ALL_TRADED"]["n"] == dec["BUY"]["n"] + dec["SELL"]["n"]
    assert set(dec["ALL_TRADED"]) >= {"lower", "upper", "ambiguous_same_second"}
    json.dumps(coupled, allow_nan=False)


def test_q1_sample_does_not_depend_on_future_path():
    rows = _synthetic(n_days=16, couple=True)
    damaged = json.loads(json.dumps(rows))
    for r in damaged[::3]:
        r.update(r600=None, buy=None, sell=None, q2_reason="path_end_before_590s")
    a, b = m.analyse(rows), m.analyse(damaged)
    assert a["q1_rows_before_pairing"] == b["q1_rows_before_pairing"]
    assert a["questions"]["Q1_past_chart"] == b["questions"]["Q1_past_chart"]
    assert sum(b["q2_n"].values()) < sum(a["q2_n"].values())
    assert b["q2_excluded"]["path_end_before_590s"] == len(damaged[::3])


def test_q2_forward_window_must_close_inside_its_half():
    assert m.q2_half(m.SPLIT_MS - 300_000, m.SPLIT_MS - 295_000) is None      # 23:55 -> ends 00:05 in TEST
    assert m.q2_half(m.SPLIT_MS - 600_000, m.SPLIT_MS - 600_000) == "TRAIN"  # ends exactly at the split
    assert m.q2_half(m.SPLIT_MS - 600_000, m.SPLIT_MS - 599_999) is None     # 1 ms over
    assert m.q2_half(m.SPLIT_MS, m.SPLIT_MS) == "TEST"
    assert m.q2_half(m.WINDOW_END_MS - 300_000, m.WINDOW_END_MS - 295_000) is None
    assert m.q2_half(m.SPLIT_MS - 700_000, m.SPLIT_MS - 500_000) is None     # path starts at the decision
    assert m.q2_half(m.SPLIT_MS - 10_000, m.SPLIT_MS + 5_000) is None        # observed TRAIN, decided TEST
    assert m.q2_half(m.WINDOW_START_MS + 1_000, m.WINDOW_START_MS - 1) is None   # start before the window
    assert m.q2_half(m.SPLIT_MS + 5_000, None) is None and m.q2_half(m.SPLIT_MS + 5_000, True) is None


def _summary(**verdicts):
    block = {}
    for f in m.FEATURES:
        v = verdicts.get(f, "NOT_REPLICATED")
        sign = None
        if isinstance(v, tuple):
            v, sign = v
        block[f] = {"verdict": v, **({"sign_vs_a2": sign} if sign else {})}
    return m.q1_summary(block)


def test_q1_joint_reading_is_derived_from_all_four_features():
    all_four = _summary(D=("REPLICATED", "matches_a2"), L=("REPLICATED", "matches_a2"), RD="REPLICATED", RL="REPLICATED")
    assert all_four["label"] == "direct_matches_a2" and all_four["relative_replicated"] == ["RD", "RL"]
    assert _summary(RD="REPLICATED")["label"] == "relative_only"
    assert _summary(D="NOT_EVALUABLE", RL="REPLICATED")["label"] == "relative_replicated_direct_not_evaluable"
    assert _summary(D=("REPLICATED", "matches_a2"), L=("REPLICATED", "opposite_to_a2"))["label"] == "direct_conflicting_signs"
    assert _summary(L=("REPLICATED", "opposite_to_a2"), RD="REPLICATED")["label"] == "direct_opposite_to_a2"
    assert _summary()["label"] == "none_replicated"
    assert _summary(D="NOT_EVALUABLE", L="NOT_EVALUABLE", RD="NOT_EVALUABLE", RL="NOT_EVALUABLE")["label"] == "NOT_EVALUABLE"


def test_analyse_reports_joint_q1_reading():
    out = m.analyse(_synthetic(couple=True))
    assert out["q1_summary"]["label"] == "direct_matches_a2"
    assert "sign_vs_a2" not in out["questions"]["Q1_past_chart"]["RD"]


def test_not_evaluable_is_separate_from_not_replicated():
    assert m.analyse([]) == {"status": "NOT_EVALUABLE", "reason": "empty_export"}
    small = m.analyse([_row(i) for i in range(60)])
    for question in small["questions"].values():
        for entry in question.values():
            assert entry["verdict"] == "NOT_EVALUABLE" and entry["reasons"]
    const = _synthetic(n_days=20)
    for r in const:
        r["l"] = 5.0
    out = m.analyse(const)
    assert out["questions"]["Q1_past_chart"]["L"]["verdict"] == "NOT_EVALUABLE"
    assert "rho_undefined" in " ".join(out["questions"]["Q1_past_chart"]["L"]["reasons"])


def test_missing_kc_is_missing_not_zero():
    rows = [_row(i) for i in range(20)]
    rows[0]["kc"] = None
    rows[1]["ce"] = None
    out = m.analyse(rows)
    assert out["kc"] == {"positive": 0, "missing": 1} and out["changed_edges"] == {"positive": 0, "missing": 1}


def _db(tmp_path, specs):
    db = tmp_path / "shadow.sqlite"
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE shadow_strategy_predictions (decision_id, strategy_id, observation_ms, decision_ms, stale, prediction_label, metadata_json)")
    c.execute("CREATE TABLE shadow_excursion_observations (observation_id, entry_ref_price, data_quality, signal_ts_ms, horizon_ms, side)")
    c.execute("CREATE TABLE shadow_path_1s (observation_id, second_offset, high_bps, low_bps, close_bps)")
    for i, (stale, quality, seconds, meta_extra, t) in enumerate(specs):
        did = f"d{i}"
        dec = t + 5_000
        meta = {"difference_hz": 14.0, "left_hz": 10.0, "KC_spikes": 0, "changed_edges": 0,
                "history_start": t - m.HISTORY_MS, "history_end": t - 20_000, **meta_extra}
        meta = {k: v for k, v in meta.items() if v is not None}
        c.execute("INSERT INTO shadow_strategy_predictions VALUES (?,?,?,?,?,?,?)",
                  (did, m.STRATEGY, t, dec, stale, "BUY", json.dumps(meta)))
        c.execute("INSERT INTO shadow_excursion_observations VALUES (?,?,?,?,?,?)", (did, 100.0, quality, dec, 600_000, "OBSERVE"))
        c.executemany("INSERT INTO shadow_path_1s VALUES (?,?,?,?,?)", [(did, s, 1.0, -1.0, 0.5) for s in seconds])
    c.commit()
    c.close()
    return db


def test_extract_is_read_only_streams_and_marks_q2_reasons(tmp_path):
    t = m.WINDOW_START_MS
    db = _db(tmp_path, [
        (0, "ok", range(600), {}, t),                       # usable
        (1, "ok", range(600), {}, t + STEP),                # stale -> skipped
        (0, "ok", range(500), {}, t + 2 * STEP),            # 0..499: ends before 590 s
        (0, "sparse", range(600), {}, t + 3 * STEP),
        (0, "ok", range(100), {"KC_spikes": None}, t + 4 * STEP),
        (0, "ok", range(600), {}, m.WINDOW_END_MS),         # outside the window
    ])
    before = db.read_bytes()
    buf = io.StringIO()
    count = m.extract(f"file:{db.as_posix()}?mode=ro", out=buf)
    assert db.read_bytes() == before
    lines = [json.loads(x) for x in buf.getvalue().splitlines()]
    assert count == 4 and lines[-1] == {"end": True, "count": 4}
    rows = lines[:-1]
    assert rows[0]["q2_reason"] is None and rows[0]["r600"] == 0.5 and rows[0]["last_sec"] == 599
    assert rows[0]["buy"] == [0.5 - 9, 0.5 - 9, False] and rows[0]["sell"] == [-0.5 - 9, -0.5 - 9, False]
    assert rows[0]["dec_ms"] == t + 5_000 and rows[0]["q2_half"] == "TRAIN"
    assert rows[1]["q2_reason"] == "path_end_before_590s" and rows[1]["r600"] is None
    assert rows[2]["q2_reason"] == "data_quality_sparse"
    assert rows[3]["q2_reason"] == "path_buckets" and rows[3]["kc"] is None


def test_extract_never_reads_a_path_that_crosses_a_boundary(tmp_path):
    # Codex R2.2: 23:55 before the split and before the window end, good 0..599 paths, decision +5 s.
    db = _db(tmp_path, [(0, "ok", range(600), {}, m.SPLIT_MS - 300_000),
                        (0, "ok", range(600), {}, m.WINDOW_END_MS - 300_000),
                        (0, "ok", range(600), {}, m.SPLIT_MS - 605_000)])     # ends exactly at the split
    buf = io.StringIO()
    m.extract(f"file:{db.as_posix()}?mode=ro", out=buf)
    rows = [json.loads(x) for x in buf.getvalue().splitlines()][:-1]
    by_t = {r["t"]: r for r in rows}
    for t in (m.SPLIT_MS - 300_000, m.WINDOW_END_MS - 300_000):
        r = by_t[t]
        assert r["q2_reason"] == "forward_window_crosses_boundary_or_invalid_start"
        assert r["q2_half"] is None and r["last_sec"] is None and r["r600"] is None
        assert r["buy"] is None and r["sell"] is None                 # no path was read or sent
        assert r["price"] == 100.0 and r["d"] == 14.0                 # still a Q1 row
    exact = by_t[m.SPLIT_MS - 605_000]
    assert exact["q2_half"] == "TRAIN" and exact["r600"] == 0.5 and exact["last_sec"] == 599
    out = m.analyse(rows)
    assert out["q2_excluded"]["forward_window_crosses_boundary_or_invalid_start"] == 2


def test_read_rows_refuses_incomplete_transfer(tmp_path):
    good = tmp_path / "good.jsonl"
    good.write_text(json.dumps(_row(0)) + "\n" + json.dumps({"end": True, "count": 1}) + "\n", encoding="utf-8")
    assert len(m.read_rows(good)) == 1
    cut = tmp_path / "cut.jsonl"
    cut.write_text(json.dumps(_row(0)) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete_extract"):
        m.read_rows(cut)
    wrong = tmp_path / "wrong.jsonl"
    wrong.write_text(json.dumps(_row(0)) + "\n" + json.dumps({"end": True, "count": 2}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete_extract"):
        m.read_rows(wrong)
