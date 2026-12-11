"""Stonkfly C1: offline relative-decoder check on stored LIVE shadow predictions (read-only, aggregates only).

Pre-registered protocol: _workspace/2026-11-25_stonkfly_c1_relative_decoder_protocol.md (revision 2, after
Codex review _workspace/2026-11-25_codex_review_stonkfly_c1_protocol.md). Nothing may be tuned after the run.

Two steps, so the saturated production host only reads:
  extract (server, stdlib only): `nice -n 19 ionice -c3 python3 - extract < this_file` streams one JSON line per
          non-stale prediction to stdout and a final {"end": true, "count": n} line. DB opened mode=ro +
          query_only; cursor iterated (no fetchall), paths read only for rows that can use them.
  analyse (local, numpy): `python this_file analyse rows.jsonl > result.json`; refuses a file without the
          matching end line (incomplete transfer).

Q1 sample (information available at decision time only; never filtered by the forward path):
  every non-stale row with the feature and a past pair. past_bps = 1e4*ln(P_decision / P_start), P_decision =
  this row's reference price, P_start = reference price of the non-stale row nearest to this row's
  history_start within PAST_TOL_MS. Half by observation_ms. A proxy of the chart trend, not of the drawn closes.
Q2 sample: additionally a forward path with data_quality 'ok', horizon_ms == 600000, >= MIN_PATH buckets, a
  price-direction side (not SELL), last bucket offset >= LAST_SEC_MIN (last used price at most 10 s before the
  600th second), and the whole window [signal_ts_ms, signal_ts_ms + horizon_ms] inside the half
  (TRAIN ends at SPLIT_MS, TEST at WINDOW_END_MS). Straddling rows are counted and excluded.
Features: D, L, RD = D - median(D of previous BASE_N non-stale rows, all within BASE_MAX_AGE_MS), RL alike.
  Previous rows may come from the other half (causal reference).
Verdicts per feature/question: NOT_EVALUABLE (reason) unless each half has >= MIN_N pairs on >= MIN_DAYS days,
  a defined rho and a valid bootstrap; then REPLICATED when the 95 % day-bootstrap CI excludes 0 on TRAIN and on
  TEST with the same sign, else NOT_REPLICATED (= the rule was not met; not proof of no relation).
Economics (descriptive): RD >= +2 BUY, <= -2 SELL. TP 35 / SL 25 bps, 600 s, 9 bps. A second whose bucket reaches
  both the TP and the SL level is AMBIGUOUS (1 s buckets keep only the final extremes): reported as a lower
  variant (SL first) and an upper variant (TP first), with the count.
"""
from __future__ import annotations

import json
import math
import sqlite3
import statistics as st
import sys

DB = "file:/opt/cryptomaster/local_learning_storage/shadow_excursion.sqlite?mode=ro"
STRATEGY = "stonkfly_frozen_paired_v1"
WINDOW_START_MS = 1791849600000   # 2026-10-13 00:00 UTC
SPLIT_MS = 1794268800000          # 2026-11-10 00:00 UTC
WINDOW_END_MS = 1795564800000     # 2026-11-25 00:00 UTC
HISTORY_MS = 5_940_000            # expected chart window (reported, not assumed)
PAST_TOL_MS = 180_000
BASE_N = 12
BASE_MAX_AGE_MS = 75 * 60_000
HORIZON_MS = 600_000
MIN_PATH = 500
LAST_SEC_MIN = 590
TP, SL, COST = 35.0, 25.0, 9.0
THRESHOLD_HZ = 2.0
BOOT_N, BOOT_SEED = 2000, 7
MIN_N, MIN_DAYS = 200, 7
DAY_MS = 86_400_000
FEATURES = ("D", "L", "RD", "RL")
EXPECTED_Q1_SIGN = {"D": 1, "L": -1}
SELL_SIDES = {"SELL", "SHORT"}


# ---------------------------------------------------------------- extract (server, stdlib only)

def trade_net(side, path):
    """Returns (lower, upper, ambiguous). path rows: (high_bps, low_bps, close_bps) in price direction."""
    sign = 1 if side == "BUY" else -1
    for hi, lo, _close in path:
        fav, adv = (hi, lo) if sign == 1 else (-lo, -hi)
        up, dn = fav >= TP, adv <= -SL
        if up and dn:
            return -SL - COST, TP - COST, True
        if up:
            return TP - COST, TP - COST, False
        if dn:
            return -SL - COST, -SL - COST, False
    net = sign * path[-1][2] - COST
    return net, net, False


def _int_or_none(value):
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def q2_half(t, sig_ms):
    """Half whose closed interval holds the whole forward window [sig_ms, sig_ms + 600 s] AND the observation
    time t (half by observation_ms); None for a crossing or an invalid start. Used before any path read."""
    if not isinstance(sig_ms, int) or isinstance(sig_ms, bool) or not isinstance(t, int):
        return None
    end = sig_ms + HORIZON_MS
    if WINDOW_START_MS <= t < SPLIT_MS and WINDOW_START_MS <= sig_ms and end <= SPLIT_MS:
        return "TRAIN"
    if SPLIT_MS <= t < WINDOW_END_MS and SPLIT_MS <= sig_ms and end <= WINDOW_END_MS:
        return "TEST"
    return None


def extract(db=DB, out=sys.stdout):
    c = sqlite3.connect(db, uri=True, timeout=5)
    c.execute("PRAGMA query_only=ON")
    q = ("SELECT p.decision_id, p.observation_ms, p.decision_ms, p.stale, p.prediction_label, p.metadata_json, "
         "o.entry_ref_price, o.data_quality, o.signal_ts_ms, o.horizon_ms, o.side FROM shadow_strategy_predictions p "
         "LEFT JOIN shadow_excursion_observations o ON o.observation_id=p.decision_id "
         "WHERE p.strategy_id=? AND p.observation_ms>=? AND p.observation_ms<? ORDER BY p.observation_ms, p.decision_id")
    paths = c.cursor()
    count = 0
    for did, t, dec_ms, stale, label, meta, price, quality, sig_ms, horizon, side in c.cursor().execute(
            q, (STRATEGY, WINDOW_START_MS, WINDOW_END_MS)):
        if stale:
            continue
        m = json.loads(meta)
        ref = price if price else m.get("decision_reference_price")
        half = q2_half(t, sig_ms)
        row = {"id": did, "t": t, "dec_ms": _int_or_none(dec_ms), "d": float(m["difference_hz"]),
               "l": float(m["left_hz"]), "price": float(ref) if ref else None, "label": label,
               "kc": _int_or_none(m.get("KC_spikes")), "ce": _int_or_none(m.get("changed_edges")),
               "hist_start": _int_or_none(m.get("history_start")), "hist_end": _int_or_none(m.get("history_end")),
               "sig_ms": sig_ms, "q2_half": half, "q2_reason": None, "r600": None, "buy": None, "sell": None,
               "last_sec": None}
        if half is None:
            # checked before any path read: no price after the half / window end leaves the server
            row["q2_reason"] = "forward_window_crosses_boundary_or_invalid_start"
        elif quality != "ok":
            row["q2_reason"] = "data_quality_" + str(quality)
        elif horizon != HORIZON_MS:
            row["q2_reason"] = "horizon_ms"
        elif str(side or "").upper() in SELL_SIDES:
            row["q2_reason"] = "side_not_price_direction"
        else:
            path = paths.execute("SELECT second_offset, high_bps, low_bps, close_bps FROM shadow_path_1s "
                                 "WHERE observation_id=? AND second_offset>=0 AND second_offset<? ORDER BY second_offset",
                                 (did, HORIZON_MS // 1000)).fetchall()
            row["last_sec"] = path[-1][0] if path else None
            if len(path) < MIN_PATH:
                row["q2_reason"] = "path_buckets"
            elif path[-1][0] < LAST_SEC_MIN:
                row["q2_reason"] = "path_end_before_590s"
            else:
                ohlc = [(hi, lo, cl) for _, hi, lo, cl in path]
                row["r600"] = ohlc[-1][2]
                row["buy"] = trade_net("BUY", ohlc)
                row["sell"] = trade_net("SELL", ohlc)
        out.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
        count += 1
    c.close()
    out.write(json.dumps({"end": True, "count": count}) + "\n")
    return count


def read_rows(path):
    rows, end = [], None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            item = json.loads(line)
            if item.get("end") is True:
                end = item
            elif end is not None:
                raise ValueError("data_after_end_marker")
            else:
                rows.append(item)
    if end is None or end.get("count") != len(rows):
        raise ValueError("incomplete_extract")
    return rows


# ---------------------------------------------------------------- analyse (local, numpy)

def add_features(rows):
    """rows sorted by (t, id). Adds D, L, RD, RL, past_bps, past_offset_ms in place.

    The reference price is recorded at the decision, so the past price is paired by decision_ms (dec_ms): the
    row whose decision is nearest to this row's history_start within PAST_TOL_MS and earlier than this decision;
    the reported offset uses the same decision time."""
    import bisect
    priced = sorted((r["dec_ms"], i) for i, r in enumerate(rows) if r.get("dec_ms") is not None and r.get("price"))
    dec_times = [p[0] for p in priced]
    for i, r in enumerate(rows):
        prev = rows[max(0, i - BASE_N):i]
        if len(prev) == BASE_N and all(r["t"] - p["t"] <= BASE_MAX_AGE_MS for p in prev):
            r["RD"] = r["d"] - st.median(p["d"] for p in prev)
            r["RL"] = r["l"] - st.median(p["l"] for p in prev)
        else:
            r["RD"] = r["RL"] = None
        r["D"], r["L"] = r["d"], r["l"]
        r["past_bps"] = r["past_offset_ms"] = None
        target, own = r.get("hist_start"), r.get("dec_ms")
        if target is None or own is None:
            continue
        k0 = bisect.bisect_left(dec_times, target)
        best = None
        for k in (k0 - 1, k0):
            if 0 <= k < len(priced) and priced[k][1] != i and dec_times[k] < own \
                    and abs(dec_times[k] - target) <= PAST_TOL_MS:
                if best is None or abs(dec_times[k] - target) < abs(dec_times[best] - target):
                    best = k
        if best is None:
            continue
        p0, p1 = rows[priced[best][1]]["price"], r["price"]
        if p0 and p1 and p0 > 0 and p1 > 0:
            r["past_bps"] = 1e4 * math.log(p1 / p0)
            r["past_offset_ms"] = dec_times[best] - target


def _ranks(np, v):
    _, inverse, counts = np.unique(v, return_inverse=True, return_counts=True)
    starts = np.cumsum(counts) - counts
    return ((starts + starts + counts - 1) / 2.0)[inverse]


def spearman(a, b):
    import numpy as np
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.size < 3:
        return None
    ra, rb = _ranks(np, a), _ranks(np, b)
    ra, rb = ra - ra.mean(), rb - rb.mean()
    den = math.sqrt(float((ra * ra).sum() * (rb * rb).sum()))
    return float((ra * rb).sum() / den) if den else None


def day_bootstrap(times, stat, n=BOOT_N, seed=BOOT_SEED):
    """Resample whole UTC days; stat(idx) -> float|None. Returns (lo, hi, days)."""
    import numpy as np
    days = np.asarray(times, dtype=np.int64) // DAY_MS
    keys = np.unique(days)
    if keys.size < 2:
        return None, None, int(keys.size)
    groups = [np.flatnonzero(days == k) for k in keys]
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(n):
        idx = np.concatenate([groups[k] for k in rng.integers(0, len(groups), len(groups))])
        v = stat(idx)
        if v is not None:
            values.append(v)
    if len(values) < 0.9 * n:
        return None, None, int(keys.size)
    lo, hi = np.quantile(values, [0.025, 0.975])
    return float(lo), float(hi), int(keys.size)


def correlation_block(rows, feature, target):
    import numpy as np
    sel = [r for r in rows if r.get(feature) is not None and r.get(target) is not None]
    x = np.array([r[feature] for r in sel], float)
    y = np.array([r[target] for r in sel], float)
    lo, hi, days = day_bootstrap([r["t"] for r in sel], lambda idx: spearman(x[idx], y[idx]))
    block = {"n": len(sel), "days": days, "rho": spearman(x, y), "ci95": [lo, hi]}
    if len(sel) < MIN_N or days < MIN_DAYS:
        block["not_evaluable"] = f"coverage n={len(sel)} days={days} (need >= {MIN_N}, >= {MIN_DAYS})"
    elif block["rho"] is None:
        block["not_evaluable"] = "rho_undefined (constant feature or target)"
    elif lo is None or hi is None:
        block["not_evaluable"] = "bootstrap_invalid"
    return block


def ci_sign(block):
    lo, hi = block["ci95"]
    return 1 if lo > 0 else -1 if hi < 0 else 0


def verdict(train, test):
    reasons = [f"{name}: {b['not_evaluable']}" for name, b in (("TRAIN", train), ("TEST", test)) if "not_evaluable" in b]
    if reasons:
        return "NOT_EVALUABLE", None, reasons
    s_train, s_test = ci_sign(train), ci_sign(test)
    return ("REPLICATED" if s_train != 0 and s_train == s_test else "NOT_REPLICATED"), s_test, []


def decode(rd):
    if rd is None:
        return None
    if rd >= THRESHOLD_HZ:
        return "BUY"
    if rd <= -THRESHOLD_HZ:
        return "SELL"
    return "HOLD"


def mean_block(items):
    """items: (t, lower, upper, ambiguous)."""
    import numpy as np
    out: dict = {"n": len(items), "ambiguous_same_second": int(sum(1 for i in items if i[3]))}
    for name, col in (("lower", 1), ("upper", 2)):
        nets = np.array([i[col] for i in items], float)
        lo, hi, days = day_bootstrap([i[0] for i in items], lambda idx: float(nets[idx].mean()))
        out[name] = {"mean_net_bps": float(nets.mean()), "ci95_day": [lo, hi], "days": days,
                     "win_rate": float((nets > 0).mean())}
    return out


def q1_summary(block):
    """Joint Q1 reading, derived only after all four features are evaluated."""
    v = {f: block[f]["verdict"] for f in FEATURES}
    signs = {f: block[f].get("sign_vs_a2") for f in ("D", "L")}
    direct_rep = [f for f in ("D", "L") if v[f] == "REPLICATED"]
    relative_rep = [f for f in ("RD", "RL") if v[f] == "REPLICATED"]
    direct_ne = [f for f in ("D", "L") if v[f] == "NOT_EVALUABLE"]
    if all(x == "NOT_EVALUABLE" for x in v.values()):
        label = "NOT_EVALUABLE"
    elif direct_rep:
        kinds = {signs[f] for f in direct_rep}
        label = ("direct_matches_a2" if kinds == {"matches_a2"} else
                 "direct_opposite_to_a2" if kinds == {"opposite_to_a2"} else "direct_conflicting_signs")
    elif relative_rep:
        label = "relative_replicated_direct_not_evaluable" if direct_ne else "relative_only"
    else:
        label = "none_replicated"
    return {"label": label, "direct_replicated": direct_rep, "relative_replicated": relative_rep,
            "direct_not_evaluable": direct_ne, "verdicts": v}


def _describe(values):
    if not values:
        return None
    s = sorted(values)
    return {"n": len(s), "min": s[0], "median": s[len(s) // 2], "max": s[-1]}


def analyse(rows):
    if not rows:
        return {"status": "NOT_EVALUABLE", "reason": "empty_export"}
    rows = sorted(rows, key=lambda r: (r["t"], r["id"]))
    add_features(rows)
    q1 = {"TRAIN": [r for r in rows if r["t"] < SPLIT_MS], "TEST": [r for r in rows if r["t"] >= SPLIT_MS]}
    q2 = {"TRAIN": [], "TEST": []}
    q2_excluded = {}
    for r in rows:
        if r["r600"] is None:
            key = r["q2_reason"] or "no_forward_value"
        else:
            half = q2_half(r["t"], r.get("sig_ms"))     # re-verify the server-side decision
            if half and half == r.get("q2_half"):
                q2[half].append(r)
                continue
            key = "forward_window_crosses_boundary_or_invalid_start"
        q2_excluded[key] = q2_excluded.get(key, 0) + 1
    labels = {}
    for r in rows:
        labels[str(r["label"])] = labels.get(str(r["label"]), 0) + 1
    out = {"status": "EVALUATED", "n_rows_non_stale": len(rows), "labels": labels,
           "kc": {"positive": sum(1 for r in rows if r["kc"]), "missing": sum(1 for r in rows if r["kc"] is None)},
           "changed_edges": {"positive": sum(1 for r in rows if r["ce"]),
                             "missing": sum(1 for r in rows if r["ce"] is None)},
           "q1_rows_before_pairing": {k: len(v) for k, v in q1.items()},
           "q2_n": {k: len(v) for k, v in q2.items()}, "q2_excluded": q2_excluded,
           "checks": {"chart_window_ms": _describe([r["hist_end"] - r["hist_start"] for r in rows
                                                     if r["hist_end"] is not None and r["hist_start"] is not None]),
                      "observation_minus_history_end_ms": _describe([r["t"] - r["hist_end"] for r in rows
                                                                     if r["hist_end"] is not None]),
                      "decision_minus_observation_ms": _describe([r["dec_ms"] - r["t"] for r in rows
                                                                  if r.get("dec_ms") is not None]),
                      "past_price_offset_ms": _describe([r["past_offset_ms"] for r in rows
                                                         if r["past_offset_ms"] is not None]),
                      "q2_last_second": _describe([r["last_sec"] for h in q2.values() for r in h])},
           "questions": {}}
    for question, target, halves in (("Q1_past_chart", "past_bps", q1), ("Q2_future_600s", "r600", q2)):
        block = {}
        for feature in FEATURES:
            train = correlation_block(halves["TRAIN"], feature, target)
            test = correlation_block(halves["TEST"], feature, target)
            result, test_sign, reasons = verdict(train, test)
            entry = {"TRAIN": train, "TEST": test, "verdict": result}
            if reasons:
                entry["reasons"] = reasons
            if question.startswith("Q1") and result == "REPLICATED" and feature in EXPECTED_Q1_SIGN:
                entry["sign_vs_a2"] = "matches_a2" if test_sign == EXPECTED_Q1_SIGN[feature] else "opposite_to_a2"
            block[feature] = entry
        out["questions"][question] = block
    out["q1_summary"] = q1_summary(out["questions"]["Q1_past_chart"])
    decoder = {}
    for half, part in q2.items():
        buys, sells, hold, no_base = [], [], 0, 0
        for r in part:
            side = decode(r["RD"])
            if side == "BUY":
                buys.append((r["t"], *r["buy"]))
            elif side == "SELL":
                sells.append((r["t"], *r["sell"]))
            elif side == "HOLD":
                hold += 1
            else:
                no_base += 1
        decoder[half] = {"HOLD_n": hold, "NO_BASELINE_n": no_base,
                         "BUY": mean_block(buys) if buys else {"n": 0},
                         "SELL": mean_block(sells) if sells else {"n": 0},
                         "ALL_TRADED": mean_block(buys + sells) if buys or sells else {"n": 0}}
    out["fixed_decoder_RD_2hz"] = decoder
    return out


def main(argv):
    mode = argv[1] if len(argv) > 1 else ""
    if mode == "extract":
        extract()
    elif mode == "analyse" and len(argv) == 3:
        json.dump(analyse(read_rows(argv[2])), sys.stdout, indent=1, sort_keys=True, allow_nan=False)
    else:
        raise SystemExit("usage: extract | analyse rows.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
