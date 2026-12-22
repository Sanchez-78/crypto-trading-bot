"""2026-12-22 PAPER pilot: P0.8+-only exemption from the BUY/SELL balance limit.

Design: _workspace/2026-12-22_directional_limit/codex_design.md (Codex DESIGN_READY).
Without PAPER_DIRECTIONAL_LIMIT_DISABLED=1 (exact), outside paper_train/paper_live,
for any caller other than P0.8+ evidence collection, or with any live indicator,
the limit behaves exactly as before.
"""
import logging
import time

import pytest

from src.services import paper_trade_executor as pte

P0 = "P0_8_PLUS_EVIDENCE_COLLECTION"


@pytest.fixture(autouse=True)
def _clean(monkeypatch, initialized_paper_executor):
    monkeypatch.setattr(pte, "_MIN_EV_THRESHOLD", float("-inf"))
    monkeypatch.setattr(pte, "_PAPER_SAFETY_OVERRIDDEN", False)
    monkeypatch.setenv("TRADING_MODE", "paper_train")
    monkeypatch.delenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", raising=False)
    monkeypatch.delenv("ENABLE_REAL_ORDERS", raising=False)
    monkeypatch.delenv("LIVE_TRADING_CONFIRMED", raising=False)
    monkeypatch.delenv("PAPER_SYMBOL_BLACKLIST", raising=False)
    yield


def _seed(side, n=3):
    now = time.time()
    for i, sym in enumerate(["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"][:n]):
        pte._POSITIONS[f"seed_{i}"] = {
            "symbol": sym, "side": side, "entry_ts": now, "max_hold_s": 900,
            "explore_bucket": None, "training_bucket": None, "paper_source": "seed",
        }


def _open(side, reason=P0, bucket=P0, symbol="XRPUSDT"):
    signal = {"symbol": symbol, "action": side, "ev": 0.001, "score": 0.6,
              "regime": "BULL_TREND", "trade_id": f"t_{side}_{reason}_{time.time_ns()}"}
    return pte.open_paper_position(signal, 2.0, time.time(), reason,
                                   extra={"explore_bucket": bucket, "training_bucket": bucket})


@pytest.mark.parametrize("side,expected", [("BUY", "buy_enforcement"), ("SELL", "sell_enforcement")])
def test_flag_absent_keeps_current_block(side, expected):
    _seed(side)
    result = _open(side)
    assert result["status"] == "blocked" and result["reason"] == expected


@pytest.mark.parametrize("side,blocked", [("BUY", "buy_enforcement"), ("SELL", "sell_enforcement")])
def test_flag_exempts_p0_evidence_collection(monkeypatch, caplog, side, blocked):
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    _seed(side)
    with caplog.at_level(logging.INFO, logger=pte.log.name):
        result = _open(side)
    assert result.get("reason") != blocked
    assert "[PAPER_DIRECTIONAL_BYPASS]" in caplog.text and f"reason={blocked}" in caplog.text


@pytest.mark.parametrize("env,value", [
    ("PAPER_DIRECTIONAL_LIMIT_DISABLED", "true"),
    ("PAPER_DIRECTIONAL_LIMIT_DISABLED", "0"),
    ("TRADING_MODE", "live_real"),
    ("TRADING_MODE", "replay_train"),
    ("ENABLE_REAL_ORDERS", "1"),
    ("LIVE_TRADING_CONFIRMED", "yes"),
])
def test_guard_conditions_keep_block(monkeypatch, env, value):
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    monkeypatch.setenv(env, value)
    _seed("BUY")
    assert _open("BUY")["reason"] == "buy_enforcement"


def test_import_time_safety_override_keeps_block(monkeypatch):
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    monkeypatch.setattr(pte, "_PAPER_SAFETY_OVERRIDDEN", True)
    _seed("BUY")
    assert _open("BUY")["reason"] == "buy_enforcement"


@pytest.mark.parametrize("reason,bucket", [("RDE_TAKE", P0), (P0, "SOME_OTHER_BUCKET"), ("RDE_TAKE", None)])
def test_other_callers_keep_block(monkeypatch, reason, bucket):
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    _seed("BUY")
    assert _open("BUY", reason=reason, bucket=bucket)["reason"] == "buy_enforcement"


def test_below_three_positions_never_blocks():
    _seed("BUY", n=2)
    assert _open("BUY").get("reason") != "buy_enforcement"


def test_safe_mode_reports_live_indicator(monkeypatch):
    monkeypatch.setenv("TRADING_MODE", "paper_train")
    assert pte._enforce_paper_safe_mode() is False
    monkeypatch.setenv("ENABLE_REAL_ORDERS", "1")
    assert pte._enforce_paper_safe_mode() is True
    import os
    assert os.environ["TRADING_MODE"] == "paper_live" and os.environ["ENABLE_REAL_ORDERS"] == "0"


def test_exempt_entry_still_hits_bucket_cap(monkeypatch):
    """After the exemption, the P0.8+ bucket cap (PAPER_EXPLORE_MAX_OPEN_PER_BUCKET) still binds."""
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    monkeypatch.setenv("PAPER_EXPLORE_MAX_OPEN_PER_BUCKET", "3")
    now = time.time()
    for i, sym in enumerate(["BTCUSDT", "ETHUSDT", "SOLUSDT"]):
        pte._POSITIONS[f"p0_{i}"] = {"symbol": sym, "side": "BUY", "entry_ts": now, "max_hold_s": 900,
                                     "explore_bucket": P0, "training_bucket": P0,
                                     "paper_source": "p0_8_plus_evidence_collection"}
    result = _open("BUY")
    assert result["status"] == "blocked" and result["reason"] == "max_open_per_bucket"


def test_exempt_entry_opens_through_normal_path(monkeypatch):
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    _seed("BUY")
    result = _open("BUY")
    assert result["status"] == "opened", result
    assert sum(1 for p in pte._POSITIONS.values() if p.get("side") == "BUY") == 4


def test_conflicting_training_bucket_keeps_block(monkeypatch):
    """Codex review r1: explore_bucket=P0.8+ but the cap bucket (training_bucket) differs."""
    monkeypatch.setenv("PAPER_DIRECTIONAL_LIMIT_DISABLED", "1")
    _seed("BUY")
    signal = {"symbol": "XRPUSDT", "action": "BUY", "ev": 0.001, "score": 0.6,
              "regime": "BULL_TREND", "trade_id": f"t_conflict_{time.time_ns()}"}
    result = pte.open_paper_position(signal, 2.0, time.time(), P0,
                                     extra={"explore_bucket": P0, "training_bucket": "A_STRICT_TAKE"})
    assert result["reason"] == "buy_enforcement"


def test_import_time_live_indicator_is_remembered(tmp_path):
    """Codex review r1: a process started with a live indicator keeps the block after the clamp."""
    import os
    import subprocess
    import sys
    code = (
        "import os, time\n"
        "from src.services import paper_trade_executor as pte\n"
        "assert pte._PAPER_SAFETY_OVERRIDDEN is True\n"
        "assert os.environ['TRADING_MODE'] == 'paper_live' and os.environ['ENABLE_REAL_ORDERS'] == '0'\n"
        "P0 = 'P0_8_PLUS_EVIDENCE_COLLECTION'\n"
        "assert pte._directional_limit_exempt(P0, {'explore_bucket': P0, 'training_bucket': P0}) is False\n"
        "print('OK')\n"
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FIREBASE", "GOOGLE"))}
    env.update(TRADING_MODE="paper_train", ENABLE_REAL_ORDERS="1", PAPER_DIRECTIONAL_LIMIT_DISABLED="1")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    proc = subprocess.run([sys.executable, "-c", code], cwd=str(tmp_path), env={**env, "PYTHONPATH": root},
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0 and "OK" in proc.stdout, proc.stderr[-2000:]
