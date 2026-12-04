"""Synthetic export archives for the phase-3a tests (pdj_export layout, files only under tmp_path)."""
import hashlib
import json
import os
import sqlite3

from src.services.paper_decision_journal_v1 import SCHEMA

NS = 1_000_000_000
MIN = 60 * NS
DAY_S = 86_400
DAY = DAY_S * NS
T0 = 1_800_000_000.0
BOOT = "boot-test"
PID = 4242
NONCE = "a" * 32
FREEZE = {"boot_id": BOOT, "mono_ns": 500 * DAY, "wall": T0 + 21 * DAY_S + 2 * 3600}
TEST_START = FREEZE["mono_ns"] + int((T0 + 22 * DAY_S - FREEZE["wall"]) * NS)
T_END = TEST_START + 28 * DAY
SOURCE = "trend_cost_aware_paper_probe_v2"
RDE = "P0_8_PLUS_EVIDENCE_COLLECTION"
FEATURE_KEYS = ("spread_bps", "ret_side_10", "ret_side_30", "ret_side_60", "vol_60s", "vol_180s", "range_60s_bps",
                "ticks_60s", "obi_side", "drift_since_signal_bps", "gross_expected_move_bps", "uncertainty_buffer_bps")


def features(spread=1.0, side_sign=1, regime="BULL_TREND", source=SOURCE, **override):
    f = {k: {"v": 1.0, "null_kind": "none"} for k in FEATURE_KEYS}
    f["ticks_60s"] = {"v": 40, "null_kind": "none"}
    f["spread_bps"] = {"v": spread, "null_kind": "none"}
    for k, v in override.items():
        f[k] = v
    f.update(quote={"seq": 1, "bid": 99.9, "ask": 100.1}, side_sign=side_sign, learning_source=source, regime=regime)
    return f


def simple_params(threshold=0.5):
    """Hand-made model: score = sigmoid(spread_bps) -> spread > 0 excluded at threshold 0.5."""
    return {"T0": T0, "freeze": FREEZE, "test_start_mono": TEST_START, "t_end_mono": T_END,
            "completed_wall": T0 + 21 * DAY_S + 3 * 3600,
            "model": {"cats": {"side": [], "learning_source": [], "regime": []}, "impute": {}, "indicators": [],
                      "mean": {"spread_bps": 0.0}, "sd": {"spread_bps": 1.0}, "dropped": [],
                      "columns": ["spread_bps"], "intercept": 0.0, "coef": [1.0], "threshold": threshold}}


class Trade:
    def __init__(self, k, day, pnl_pct, spread=-1.0, kind="frozen", closed=True, outcome=None, usd=None):
        self.tid = "paper_decision_%04d" % k
        self.k = k
        self.open_mono = TEST_START + day * DAY + (k % 500) * MIN + MIN
        self.entry_ts = T0 + 22 * DAY_S + day * DAY_S + (k % 500) * 60 + 60
        self.pnl_pct = pnl_pct
        self.spread = spread
        self.kind = kind                 # frozen | stopped_before | disputed
        self.closed = closed
        self.outcome = outcome or ("WIN" if pnl_pct > 0.05 else "LOSS" if pnl_pct < -0.05 else "FLAT")
        self.usd = pnl_pct if usd is None else usd
        self.open_seq = None

    def research(self):
        ref = None
        if self.kind in ("frozen", "stopped_before"):
            ref = {"run_id": 1, "attempt_seq": self.k, "collecting": self.kind == "frozen",
                   "boundary_mono_ns": self.open_mono - 1000}
        return {"boot_id": BOOT, "pid": PID, "proc_nonce": NONCE, "open_mono_ns": self.open_mono,
                "open_seq": self.open_seq, "ref": ref}

    def position(self, with_research=True):
        p = {"trade_id": self.tid, "symbol": "BTCUSDT", "learning_source": SOURCE, "rde_decision": RDE,
             "entry_ts": self.entry_ts, "side": "BUY"}
        if with_research:
            p["research"] = self.research()
        return p

    def closed_trade(self):
        return {"trade_id": self.tid, "entry_ts": self.entry_ts, "exit_ts": self.entry_ts + 300,
                "pnl_usd": self.usd, "pnl_pct": None, "net_pnl_pct": self.pnl_pct, "outcome": self.outcome,
                "exit_reason": "TP"}


def default_trades(n=1100, seed_excluded_every=4, disputed_every=0):
    trades = []
    for k in range(1, n + 1):
        day = k % 28
        pnl = (0.2 if k % 3 else -0.3)
        spread = 1.0 if k % seed_excluded_every == 0 else -1.0       # spread > 0 -> excluded
        kind = "disputed" if disputed_every and k % disputed_every == 0 else "frozen"
        trades.append(Trade(k, day, pnl, spread=spread, kind=kind))
    return trades


def write_closes(path, trades):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE paper_close_journal (trade_id TEXT PRIMARY KEY, closed_trade TEXT NOT NULL, "
                 "position TEXT NOT NULL, pnl TEXT NOT NULL, stage TEXT NOT NULL, cache_done INTEGER NOT NULL "
                 "DEFAULT 0, error TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL)")
    for t in trades:
        conn.execute("INSERT INTO paper_close_journal VALUES (?,?,?,?,?,?,?,?,?)",
                     (t.tid, json.dumps(t.closed_trade()), json.dumps(t.position(with_research=False)), "{}",
                      "done", 1, None, 0.0, 0.0))
    conn.commit()
    conn.close()


def write_cache(path, trades, override=None):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE closed_trades (id INTEGER PRIMARY KEY, trade_id TEXT UNIQUE, symbol TEXT, "
                 "entry_ts REAL, exit_ts REAL, pnl_usd REAL, pnl_pct REAL, outcome TEXT, learning_source TEXT)")
    for t in trades:
        row = {"trade_id": t.tid, "symbol": "BTCUSDT", "entry_ts": t.entry_ts, "exit_ts": t.entry_ts + 300,
               "pnl_usd": t.usd, "pnl_pct": t.pnl_pct, "outcome": t.outcome, "learning_source": SOURCE}
        row.update((override or {}).get(t.tid, {}))
        conn.execute("INSERT INTO closed_trades (trade_id, symbol, entry_ts, exit_ts, pnl_usd, pnl_pct, outcome, "
                     "learning_source) VALUES (:trade_id, :symbol, :entry_ts, :exit_ts, :pnl_usd, :pnl_pct, "
                     ":outcome, :learning_source)", row)
    conn.commit()
    conn.close()


def write_journal(path, trades, H=None, health_override=None, extra_health=None, t1=None, start_mono=None):
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO runs(run_id, start_mono_ns, boot_id, pid, proc_nonce, end_kind) VALUES (1,?,?,?,?,?)",
                 (FREEZE["mono_ns"] - DAY if start_mono is None else start_mono, BOOT, PID, NONCE, "clean"))
    for t in trades:
        if t.closed:
            conn.execute("INSERT INTO research_close VALUES (?,?,?,?)",
                         (t.tid, 1, json.dumps(t.research()),
                          json.dumps({"boot_id": BOOT, "pid": PID, "proc_nonce": NONCE, "mono_ns": t.open_mono + 300 * NS})))
        if t.kind == "frozen":
            conn.execute("INSERT INTO events(run_id, kind, trade_id, run_ref, payload) VALUES (1,'attempt',?,?,?)",
                         (t.tid, None, json.dumps({"attempt_seq": t.k, "status": "opened", "trade_id": t.tid,
                                                   "anchor": {"m0": t.open_mono - 500, "m1": t.open_mono - 400}})))
            conn.execute("INSERT INTO snapshots VALUES (1,?,?,?,?,?,?,?,?)",
                         (t.k, "1:%d" % t.k, "BTCUSDT", t.k, t.open_mono - 1000, "open", 1,
                          json.dumps(features(spread=t.spread))))
    H = H if H is not None else len(trades)
    t1 = T_END + 2 * 3600 * NS + 5 * MIN if t1 is None else t1
    mono = FREEZE["mono_ns"]
    rows = []
    while mono <= t1 + 4 * MIN:
        rows.append({"mono_ns": mono, "last_pipeline_tick_mono": mono - NS, "paper_open_seq": H,
                     "foreign_json_writes": 0, "stopped": 0, "fault": 0, "pid": PID, "proc_nonce": NONCE})
        mono += 4 * MIN
    rows.append({"mono_ns": t1 + 2 * MIN, "last_pipeline_tick_mono": t1 + MIN, "paper_open_seq": H,
                 "foreign_json_writes": 0, "stopped": 0, "fault": 0, "pid": PID, "proc_nonce": NONCE})
    for r in rows:
        r.update((health_override or {}))
    rows.extend(extra_health or [])
    for r in rows:
        conn.execute("INSERT INTO health(run_id, wall_ns, mono_ns, boot_id, fault, stopped, last_pipeline_tick_mono, "
                     "last_pipeline_tick_thread, paper_open_seq, foreign_json_writes, pid, proc_nonce) "
                     "VALUES (1, 0, ?, ?, ?, ?, ?, 77, ?, ?, ?, ?)",
                     (r["mono_ns"], BOOT, r["fault"], r["stopped"], r["last_pipeline_tick_mono"],
                      r["paper_open_seq"], r["foreign_json_writes"], r["pid"], r["proc_nonce"]))
    conn.commit()
    conn.close()
    return t1


def build(root, trades=None, open_ids=(), cache_override=None, drop_from_r2=(), H=None, health_override=None,
          extra_health=None, skip_cache=(), extra_cache=(), kind="final"):
    """Final-export archive: closed trades in both close copies, open_ids only in the JSON copies."""
    trades = trades if trades is not None else default_trades()
    for i, t in enumerate(trades, 1):
        t.open_seq = i
    t1_train = None
    start_mono = FREEZE["mono_ns"] - DAY
    if kind == "train":                       # TRAIN timeline: opens and the copy before freeze, same boot
        t1_train = FREEZE["mono_ns"] + int((T0 + 21 * DAY_S + 3600 + 60 - FREEZE["wall"]) * NS)
        for t in trades:
            t.open_mono = FREEZE["mono_ns"] + int((t.entry_ts - FREEZE["wall"]) * NS)
        start_mono = min([t.open_mono for t in trades] + [t1_train]) - DAY   # process started before any open
    os.makedirs(os.path.join(root, "R1"))
    os.makedirs(os.path.join(root, "R2"))
    closed = [t for t in trades if t.tid not in open_ids]
    opened = [t for t in trades if t.tid in open_ids]
    for t in opened:
        t.closed = False
    for r in ("R1", "R2"):
        state = {t.tid: t.position() for t in opened if not (r == "R2" and t.tid in drop_from_r2)}
        with open(os.path.join(root, r, "paper_open_positions.json"), "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        write_closes(os.path.join(root, r, "paper_open_positions.closes.sqlite"),
                     [t for t in closed if not (r == "R2" and t.tid in drop_from_r2)])
    write_cache(os.path.join(root, "R1", "cache.sqlite"),
                [t for t in closed if t.tid not in skip_cache] + list(extra_cache), cache_override)
    t1 = write_journal(os.path.join(root, "decision_journal.sqlite"), trades, H, health_override, extra_health,
                       t1_train, start_mono)
    systemctl = {"MainPID": PID, "ExecMainStartTimestampMonotonic": start_mono // 1000}
    t_end_wall = T0 + 50 * DAY_S
    if kind == "final":
        meta = {"kind": "final", "reads": {
            "R1": {"boot_id": BOOT, "t1_mono": t1, "end_mono": t1 + 30 * NS, "systemctl": systemctl,
                   "start_wall": t_end_wall + 2 * 3600 + 6 * 60, "end_wall": t_end_wall + 2 * 3600 + 6 * 60 + 30},
            "R2": {"boot_id": BOOT, "start_mono": t1 + 4 * MIN, "systemctl": systemctl,
                   "start_wall": t_end_wall + 2 * 3600 + 10 * 60, "end_wall": t_end_wall + 2 * 3600 + 10 * 60 + 20}}}
    else:
        meta = {"kind": "train", "reads": {"R1": {
            "boot_id": BOOT, "t1_mono": t1, "end_mono": t1 + 30 * NS, "systemctl": systemctl,
            "start_wall": T0 + 21 * DAY_S + 3600 + 60, "end_wall": T0 + 21 * DAY_S + 3600 + 120}}}
    with open(os.path.join(root, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    write_manifest(root)
    return trades


def write_manifest(root):
    lines = []
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            if name == "manifest.sha256":
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace("\\", "/")
            with open(full, "rb") as fh:
                lines.append("%s  %s" % (hashlib.sha256(fh.read()).hexdigest(), rel))
    with open(os.path.join(root, "manifest.sha256"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(sorted(lines, key=lambda l: l.split("  ", 1)[1])) + "\n")
