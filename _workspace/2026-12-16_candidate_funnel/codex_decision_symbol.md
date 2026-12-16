**1. DOT při naměřené ceně strukturálně vyřazuje velikost ticku.** Při bid/ask 0,539/0,540 USDT činí nejmenší možný spread `10 000 × 0,001 / 0,5395 = 18,54 bps`. Všechny tři strategie mají strop 15 bps. Při stejném ticku může jednoticková kotace projít až při středové ceně alespoň 0,6667 USDT. To vysvětluje vyřazení při pozorované ceně. Pro celé období od srpna historické kotace chybějí. **Strop 15 bps i DOT ponechat.** Zachování DOT umožní jeho automatický návrat při změně ceny a při pilotu se změní jediný symbol. [Provozní měření a odkazy na tři strategie](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_candidate_funnel/evidence.md)

**2. Jako první přidat `LINKUSDT` na 24 hodin přímo v PAPER.** LINK měl ze šesti kandidátů nejužší pozorovaný spread, 1,44 bps proti 2,44 bps u dříve navrženého LTC. To je zároveň horní mez jednotickového spreadu v okamžiku měření. LINK má mapování `chainlink` pro cenový fallback a podporu v PAPER exekutoru. Větev `P0_8_PLUS_EVIDENCE_COLLECTION` přijímá symbol po kontrole registrace a routeru. Úprava exekutoru není potřeba. [Kotace kandidátů](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_candidate_funnel/candidate_symbols_spread.txt) · [Fallback](C:/Projects/CryptoMaster_srv/src/services/market_stream.py:321) · [Exekutor](C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:597)

Hloubka knihy a nízká korelace LINK se stávající šesticí jsou `NOT_VERIFIED`. Pro interpretaci pilotu zaznamenat spotový obrat v USDT za 24 h, hloubku na obou stranách pro velikost PAPER pokynu a korelace synchronních 15minutových výnosů vůči všem šesti párům. **Předchozí offline replay už nevyžaduji.** Cílem je počet skutečně otevřených PAPER pozic a replay se syntetickou kotací minul právě omezení, které vyřazuje DOT. Dvě sousední 24h okna postačí pro provozní rozhodnutí. Rozdílný trh v obou dnech omezuje kauzální výklad. [Replay DOT](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_candidate_funnel/evidence.md) · [Tržní data Binance Spot](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/market)

**3. Minimální diff pro review.** Přidání omezit na cenový feed a výchozí sadu evaluátoru. Explicitní `PAPER_P0_8_PLUS_SYMBOLS` má dál přednost, což umožní ukončit nové vstupy LINK a dál oceňovat otevřenou pozici.

```diff
--- a/src/services/portfolio_discovery.py
+++ b/src/services/portfolio_discovery.py
@@ -1,1 +1,3 @@
+import os
+
 BASE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "ADAUSDT", "BNBUSDT", "DOTUSDT", "SOLUSDT", "XRPUSDT"]
@@ -10,1 +12,12 @@
     return list(BASE_SYMBOLS)
+
+
+def paper_link_symbols() -> tuple[str, ...]:
+    if (os.getenv("PAPER_LINK_FEED_ENABLED") == "1"
+            and os.getenv("TRADING_MODE", "").lower() in ("paper_train", "paper_live")):
+        return ("LINKUSDT",)
+    return ()
+
+
+def get_market_symbols() -> list[str]:
+    return [*get_active_symbols(), *paper_link_symbols()]
--- a/src/services/market_stream.py
+++ b/src/services/market_stream.py
@@ -31,1 +31,1 @@
-from src.services.portfolio_discovery import get_active_symbols
+from src.services.portfolio_discovery import get_market_symbols
@@ -196,1 +196,1 @@
-    short = "/".join(s.replace("USDT", "") for s in get_active_symbols())
+    short = "/".join(s.replace("USDT", "") for s in get_market_symbols())
@@ -374,1 +374,1 @@
-    symbols = get_active_symbols()
+    symbols = get_market_symbols()
@@ -458,1 +458,1 @@
-                _stream_url(get_active_symbols()),
+                _stream_url(get_market_symbols()),
--- a/src/services/p0_8_plus_shadow_evaluator.py
+++ b/src/services/p0_8_plus_shadow_evaluator.py
@@ -57,1 +57,2 @@
 from src.services import candle_cache_v1
+from src.services.portfolio_discovery import paper_link_symbols
@@ -195,1 +196,1 @@
-    return symbols if symbols else _DEFAULT_SYMBOLS
+    return symbols or (_DEFAULT_SYMBOLS + paper_link_symbols())
```

Navržený `tests/test_paper_link_feed.py` zachytí skutečné argumenty obou transportů před síťovým I/O. Stav diffu a testů je `NOT_RUN`.

```python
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
```

Drop-in pro aktivaci v současném `paper_train`:

```ini
[Service]
Environment="PAPER_LINK_FEED_ENABLED=1"
```

**4. Nasazení je samostatný krok.** Schvaluji společný restart s diagnostickým logováním z `codex_decision_dot.md` po review obou diffů a cílených testech. Před nasazením zachytit úplnou 24h základnu při cooldownu 60 s, ověřit hashe předobrazů a zálohu. Po instalaci ověřit výsledné hashe, načíst drop-in a provést jeden řízený restart. Zkontrolovat `paper_train`, osm symbolů v úvodním výpisu, čerstvý oboustranný `quote=live` pro LINK, dokončené ticky a signály Stonkfly. [Logovací diff](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_candidate_funnel/codex_decision_dot.md) · [Výchozí provozní měření](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_cooldown60/eval_24h.md)

**KEEP po 24 h** vyžaduje alespoň jeden doložený vstup LINK, počet unikátních otevření P0.8+ celkem **i** na 100 dokončených ticků alespoň na úrovni základny, p99 rozestupu ticků ≤ 110 % základny a nerostoucí outbox. Firestore musí zůstat **pod 20 000 zápisy/den včetně přímých `.add()`**. Dosavadní odhad je přibližně 9 300/den. Vyžaduji také nulu nových chyb zápisu, `interrupted`, nových tracebacků, neočekávaných restartů a výpadků Stonkfly. Při nesplnění vrátit evaluátor na původních sedm symbolů, ponechat feed do uzavření případné pozice LINK a pak odstranit pilotní konfiguraci. [Základna a účtování Firestore](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_cooldown60/eval_24h.md)

DECISION: `PAPER_LINK_24H` — LINK jako osmý sledovaný symbol, DOT ponechat, 15 bps zachovat. Nasazení po review a testech.

**ZÁPIS_DO_SDÍLENÉ_PAMĚTI**  
2026-12-16 · Codex · Schválen návrh 24h PAPER pilotu LINK bez povinného replaye. KEEP vyžaduje vstup LINK, zachování obou měr objemu a splnění provozních limitů.