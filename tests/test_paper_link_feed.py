"""PAPER-only LINK pilot (Codex PAPER_LINK_24H, 2026-12-16): the feed and the
P0.8+ evaluator add LINKUSDT only with PAPER_LINK_FEED_ENABLED=1 in a PAPER mode."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


class EndProbe(BaseException):
    pass


@pytest.mark.parametrize("mode,flag,add", [
    ("paper_train", None, False),
    ("paper_train", "1", True),
    ("paper_live", "1", True),
    ("live_real", "1", False),
    ("replay_train", "1", False),
    ("invalid", "1", False),
])
def test_link_feed(monkeypatch, mode, flag, add):
    from src.services import market_stream as feed
    from src.services import p0_8_plus_shadow_evaluator as evaluator

    monkeypatch.setenv("TRADING_MODE", mode)
    monkeypatch.delenv("PAPER_P0_8_PLUS_SYMBOLS", raising=False)
    monkeypatch.delenv("PAPER_LINK_FEED_ENABLED", raising=False)
    if flag is not None:
        monkeypatch.setenv("PAPER_LINK_FEED_ENABLED", flag)

    expected = "BTCUSDT ETHUSDT ADAUSDT BNBUSDT DOTUSDT SOLUSDT XRPUSDT".split()
    if add:
        expected.append("LINKUSDT")
    assert evaluator._env_symbols() == tuple(expected)

    ws = Mock(side_effect=EndProbe)
    monkeypatch.setattr(feed, "websocket", SimpleNamespace(WebSocketApp=ws))
    monkeypatch.setattr(feed, "_geo_blocked", False)
    with pytest.raises(EndProbe):
        feed.start()
    streams = ws.call_args.args[0].split("streams=")[1].split("/")
    assert [s for s in streams if s.endswith("@bookTicker")] == [
        f"{symbol.lower()}@bookTicker" for symbol in expected
    ]

    poll = Mock(side_effect=EndProbe)
    monkeypatch.setattr(feed, "_binance_rest_poll", poll)
    monkeypatch.setattr(feed, "_geo_blocked", True)
    with pytest.raises(EndProbe):
        feed.start()
    poll.assert_called_once_with(expected)

    monkeypatch.setenv("PAPER_P0_8_PLUS_SYMBOLS", "BTCUSDT")
    assert evaluator._env_symbols() == ("BTCUSDT",)


def test_active_symbols_unchanged_by_flag(monkeypatch):
    from src.services import portfolio_discovery as pd
    monkeypatch.setenv("TRADING_MODE", "paper_train")
    monkeypatch.setenv("PAPER_LINK_FEED_ENABLED", "1")
    assert "LINKUSDT" not in pd.get_active_symbols()
    assert pd.get_market_symbols()[-1] == "LINKUSDT"


def test_coingecko_link_tick_is_not_an_executable_quote(monkeypatch):
    """Codex review r1: the CoinGecko midprice proxy must not satisfy quote=live for LINK."""
    import io
    import json
    from src.services import market_stream as feed
    from src.services import live_quote_cache_v1 as quotes
    from src.services import paper_trade_executor as pte

    monkeypatch.setenv("TRADING_MODE", "paper_train")
    monkeypatch.setenv("PAPER_LINK_FEED_ENABLED", "1")
    body = json.dumps({"chainlink": {"usd": 10.0}, "bitcoin": {"usd": 100.0}}).encode()

    class Resp(io.BytesIO):
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(feed.urllib.request, "urlopen", lambda *a, **k: Resp(body))
    monkeypatch.setattr(pte, "update_paper_positions", lambda *a, **k: [])
    ticks = []
    monkeypatch.setattr(feed, "publish", lambda topic, data: ticks.append(data))
    monkeypatch.setattr(quotes, "_last_quotes", {})

    assert feed._coingecko_poll(["BTCUSDT", "LINKUSDT"]) is True
    by_symbol = {t["symbol"]: t for t in ticks}
    assert "bid" not in by_symbol["LINKUSDT"] and "ask" not in by_symbol["LINKUSDT"]
    assert by_symbol["LINKUSDT"]["price"] == pytest.approx(10.0)
    assert "bid" in by_symbol["BTCUSDT"] and "ask" in by_symbol["BTCUSDT"]
    for tick in ticks:
        quotes._on_price_tick(tick)
    assert quotes.get_last_quote("LINKUSDT", max_age_s=30) is None
    assert quotes.get_last_quote("BTCUSDT", max_age_s=30) is not None


@pytest.mark.parametrize("p0_symbols", [None, "BTCUSDT,ETHUSDT,ADAUSDT,BNBUSDT,DOTUSDT,SOLUSDT,XRPUSDT"])
def test_legacy_signal_path_ignores_link(monkeypatch, p0_symbols):
    """Codex review r1: LINK never reaches legacy signal generation, also during a rollback."""
    from src.services import signal_generator as sg

    monkeypatch.setenv("TRADING_MODE", "paper_train")
    monkeypatch.setenv("PAPER_LINK_FEED_ENABLED", "1")
    if p0_symbols:
        monkeypatch.setenv("PAPER_P0_8_PLUS_SYMBOLS", p0_symbols)
    monkeypatch.setattr(sg, "_first_run", False)
    before = len(sg.prices.get("LINKUSDT", []))
    assert sg.on_price({"symbol": "LINKUSDT", "price": 10.0, "ts": 1_700_000_000}) is None
    assert len(sg.prices.get("LINKUSDT", [])) == before
