**`DESIGN_READY`**. Směrový limit stojí za samostatný PAPER pilot. V historických oknech připadlo 389 a 354 zaznamenaných blokací na 798 a 738 rozhodnutí ADMIT. Skutečný přírůstek vstupů změří až pilot po opravě `read_outcomes`. [LINK](</C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_link_pilot/extra_link_24h.txt>) · [Základna](</C:/Projects/CryptoMaster_srv/_workspace/2026-12-17_read_outcomes/extra_baseline_24h.txt>)

### 1. Minimální změna

Výjimka platí jen pro P0.8+ sběr dat v režimu `paper_train` nebo `paper_live` s příznakem `=1`. Tím test míří na cestu, kde jsme blokace měřili. Zachycení bezpečnostního přepnutí při importu zabrání aktivaci výjimky v procesu spuštěném s živou konfigurací, kterou exekutor následně přepíše na PAPER. Nový log počítá kandidáty, kteří prošli směrovou kontrolou díky výjimce. Úspěšné vstupy počítá `[PAPER_ENTRY]`. [Exekutor](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:1789) · [Volající](/C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:363)

```diff
--- a/src/services/paper_trade_executor.py
+++ b/src/services/paper_trade_executor.py
@@ -43,5 +43,5 @@
     return value.strip().lower() in ("1", "true", "yes", "on", "y", "t")
 
 
-def _enforce_paper_safe_mode() -> None:
+def _enforce_paper_safe_mode() -> bool:
     """P0.1 (audit 2026-07-16): fail-closed re-validation of trading-mode env.
@@ -78,9 +78,10 @@
         os.environ["TRADING_MODE"] = "paper_live"
         os.environ["ENABLE_REAL_ORDERS"] = "0"
         os.environ["LIVE_TRADING_CONFIRMED"] = "0"
+    return live_indicated
 
 
 # P0.1: enforce paper-safe precedence immediately at import, after .env is loaded.
-_enforce_paper_safe_mode()
+_PAPER_SAFETY_OVERRIDDEN = _enforce_paper_safe_mode()
 
 # V10.49 CRITICAL: Wire learning system into exit handler
@@ -1797,11 +1798,25 @@
     if total >= 3:  # Enforce even with small samples
         buy_ratio = buy_count / max(total, 1)
-        # Force 40/60 minimum for minority side
+        directional_block = None
         if buy_ratio > 0.65 and side_raw == "BUY":
-            # Too many BUY, REJECT to force SELL
-            return {"status": "blocked", "reason": "buy_enforcement", "detail": f"BUY={buy_ratio:.0%}"}
+            directional_block = {"status": "blocked", "reason": "buy_enforcement", "detail": f"BUY={buy_ratio:.0%}"}
         elif buy_ratio < 0.35 and side_raw == "SELL":
-            # Too many SELL, REJECT to force BUY
-            return {"status": "blocked", "reason": "sell_enforcement", "detail": f"SELL={1-buy_ratio:.0%}"}
+            directional_block = {"status": "blocked", "reason": "sell_enforcement", "detail": f"SELL={1-buy_ratio:.0%}"}
+        if directional_block is not None:
+            if not (
+                reason == EXPLORE_BUCKET_CAP_BUCKET
+                and (extra or {}).get("explore_bucket") == EXPLORE_BUCKET_CAP_BUCKET
+                and os.getenv("PAPER_DIRECTIONAL_LIMIT_DISABLED") == "1"
+                and os.getenv("TRADING_MODE", "").strip().lower() in {"paper_train", "paper_live"}
+                and not _PAPER_SAFETY_OVERRIDDEN
+                and not _is_truthy_env(os.getenv("ENABLE_REAL_ORDERS"))
+                and not _is_truthy_env(os.getenv("LIVE_TRADING_CONFIRMED"))
+            ):
+                return directional_block
+            log.info(
+                "[PAPER_DIRECTIONAL_BYPASS] signal_id=%s symbol=%s side=%s reason=%s buy=%d sell=%d",
+                signal.get("trade_id"), signal.get("symbol"), side_raw,
+                directional_block["reason"], buy_count, sell_count,
+            )
 
     if not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0:
```

**Testy.** Ověřil jsem aplikovatelnost s původními konci řádků, syntaxi a 50 izolovaných případů. Pokrývají BUY i SELL, hranice poměru a počtu pozic, původní blokace při chybějícím či neplatném příznaku, legacy a živé indikátory včetně přepnutí při importu. Před nasazením integračně ověřit otevření přes běžný P0.8+ vstup, následné odmítnutí při naplněném limitu a shodný výsledek legacy a REAL s příznakem zapnutým i vypnutým. Integrační testy `NOT_RUN`.

### 2. Rizika

- **Učení.** Převaha jedné strany může vytlačit výsledky druhé ze sdíleného okna 500 výsledků na zdroj. `CONTROL=1` ponechat. Vykázat vstupy i uzavřené výsledky podle strany, strategie a symbolu, s UTC hranicí pilotu pro budoucí offline vyhodnocení adaptivní politiky. [Historie učení](/C:/Projects/CryptoMaster_srv/src/services/paper_source_learning.py:382)
- **Expozice a provoz.** Sledovat maximum souběžných BUY a SELL pozic i nominální expozice podle strany. Více uzávěrek zatíží SQLite, outbox a tick. Do Firestore součtu zahrnout V5 i přímé zápisy, přibližně jeden na `PAPER_TRADE_SAVED`. TP/SL, náklady, spread 15 bps a stávající poziční limity zůstávají pevné.
- **Stonkfly.** Směrový limit počítá celé portfolio. I výjimka omezená na jiné symboly by mohla změnit výběr BTC obchodů. Pilot spustit až po uzamčení preregistrovaného vzorku s alespoň 500 tagovanými uzavřenými BTC CONTROL obchody, 100 páry a 20 UTC dny. [Preregistrace Stonkfly](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-14_stonkfly_paired_test_prereg.md)

### 3. Preregistrované pravidlo KEEP po 24 h

Základna je celých 24 h bezprostředně před aktivací, po rozhodnutí `read_outcomes KEEP`. Pilot trvá dalších 24 h se stejnou sadou symbolů a ostatní konfigurací. Prahy níže jsou návrh k uzamčení před sběrem.

- **Objem.** Alespoň +10 % P0.8+ vstupů na 100 dokončených ticků, celkový počet vstupů alespoň na úrovni základny a alespoň jeden zaznamenaný průchod díky výjimce. Vykázat i konverzi ADMIT → vstup a blokace podle důvodu.
- **Strany.** Menšinová strana tvoří alespoň 20 % vstupů a její podíl klesne nejvýše o 10 procentních bodů proti základně. Četnost každé strany na 100 ticků dosáhne alespoň 90 % vlastní základny. P/L je popisné.
- **Provoz.** p99 rozestupu ticků ≤110 % základny, Firestore <20 000 zápisů za 24 h, počet čekajících položek outboxu na konci nejvýše jako na začátku. Souběh ≤50 i v mezích všech přísnějších stropů. Chyby `read_outcomes` ≤3,95 na 100 pokusů. Nula nových tracebacků, chyb zápisu, `interrupted`, neplánovaných restartů a výpadků Stonkfly. Ověřit pokračující signály a pokrytí BTC tagy.

Při nesplnění kritéria nebo neúplných datech odstranit drop-in a řízeně restartovat. Při porušení bezpečnosti či kvóty rollback ihned. Po restartu ověřit PAPER, původní směrové blokace, dokončené ticky a signály Stonkfly.

### 4. Podmínky nasazení

Samotné `read_outcomes KEEP` nestačí. Před pilotem uzamknout vzorek Stonkfly, dokončit integrační review a ověřit účinné stropy v nasazené konfiguraci. Exekutor čte `PAPER_MAX_OPEN_POSITIONS`, takže je potřeba doložit, kde se vynucuje požadovaný strop 50 nebo přísnější hodnota. Pak může pilot následovat jako samostatný krok s čerstvou 24h základnou. [Exekutor](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:150) · [Protokol `read_outcomes`](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-17_read_outcomes/deploy.md)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

`DESIGN_READY` · Výjimka jen pro P0.8+ PAPER. KEEP vyžaduje ≥10 % vstupů na 100 ticků při zachování objemu, zastoupení stran a provozních limitů.  
Nasazení po `read_outcomes KEEP`, uzamčení vzorku Stonkfly, ověření účinných stropů a integračním review.