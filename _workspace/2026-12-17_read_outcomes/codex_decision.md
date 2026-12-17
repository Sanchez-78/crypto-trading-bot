**DECISION: Opravit `read_outcomes` samostatně po 24h vyhodnocení LINK.** Prodloužit limit dotazu na 1,0 s, volat progress handler po 100 000 krocích a do důvodu odmítnutí přidat kód a text chyby SQLite. Nasazení podmínit cílenými testy a review patche.

**1. Nejpravděpodobnější příčina je `SQLITE_INTERRUPT` při soupeření o GIL/CPU.** Na kopii DB stejný dotaz při třech vytížených Python vláknech a kontrole každých 1 000 kroků dvakrát ze tří pokusů skončil `interrupted`. Při 100 000 krocích doběhl třikrát ze tří za 0,28–0,40 s. To vysvětluje i samostatné čtení za 22–35 ms. Zámek zapisovatele zůstává možný. **Rozhodující kontrola je přečíst kód skutečné výjimky** zachycené v `signal_router.py:365` při selhání `read_outcomes`. `SQLITE_INTERRUPT` ukáže přerušení dotazu, `SQLITE_BUSY` nebo `SQLITE_LOCKED` konflikt zámků. Dosavadní log kód nezachytil. Read-only `PRAGMA journal_mode` zjistí režim databáze, ale příčinu těch 42 výjimek zpětně neurčí. [Měření stejného dotazu](C:/Projects/CryptoMaster_srv/_workspace/interrupted_fix_20261208/read_outcomes_measurement.md:13) · [Produkční pozorování](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_link_pilot/deploy.md:91)

**2. Přesná změna k review**

```diff
--- a/src/services/paper_source_learning.py
+++ b/src/services/paper_source_learning.py
@@ -387,2 +387,2 @@
-        deadline = time.monotonic() + 0.5
-        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
+        deadline = time.monotonic() + 1.0
+        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 100_000)
--- a/src/services/signal_router.py
+++ b/src/services/signal_router.py
@@ -39,1 +39,2 @@
 import os
+import sqlite3
@@ -374,1 +375,4 @@
                 p0_reason += f" site={frame.f_globals.get('__name__', '?')}.{frame.f_code.co_name}:{tb.tb_lineno}"
+            if isinstance(exc, sqlite3.Error):
+                detail = " ".join(str(exc).split())[:120]
+                p0_reason += f" sqlite={getattr(exc, 'sqlite_errorname', 'UNKNOWN')} detail={detail!r}"
```

Každá výjimka dál odmítne kandidáta. Retry i delší busy timeout by při konfliktu prodloužily tick. Cache pouze podle `learning_source` by vyžadovala další filtrování podle kontextu a `as_of_ms`. Index nyní neschvaluji. Případná migrace vyžaduje výslovný souhlas, ověření plánu a výsledků na kopii DB, ověřenou zálohu a servisní okno.

**Testy (`NOT_RUN`, návrh rozhodnutí).** V `test_paper_source_learning.py` zachytit registraci handleru, ověřit interval `100_000` a řízenými hodinami výsledek callbacku po 0,75 s a 1,01 s. V `test_paper_source_learning_router.py` ověřit, že přerušení, exkluzivní zámek na dočasné DB i poškozená DB vrátí `P0_REJECT_PAPER_LEARNING` s odpovídajícím kódem a místem chyby.

**Objem.** Ve vzorku lze získat zpět nejvýše 42 vyhodnocení na řádku 389 za přibližně 40 minut. Další jedna chyba nastala při `fetchall` na řádku 393. Očekávám více dokončených vyhodnocení. Přírůstek otevřených pozic nelze z těchto počtů vyčíslit, protože dál rozhodují HOLD, rozpočet a obsazenost symbolu.

**3. `buy_enforcement` ponechat.** Od tří otevřených PAPER pozic blokuje další BUY při podílu BUY nad 65 % a další SELL při podílu BUY pod 35 %. Ovlivňuje tedy i složení vzorku P0.8+, včetně přijatých LINK BUY. Při vyhodnocení počítat tyto blokace samostatně. [Podmínka v exekutoru](C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:1793)

**4. Nasazení a KEEP.** Nejdřív uzavřít LINK okno 17. 12. kolem 13:47 UTC. Pro opravu porovnat dvě 24h okna se stejnou sadou symbolů. Navrhuji KEEP při poklesu `OperationalError` z `read_outcomes` na 100 pokusů o čtení alespoň o 90 %, bez poklesu unikátních vstupů celkem i na 100 ticků. P99 rozestupu ticků nejvýše 110 % základny, outbox bez růstu, Firestore pod 20 000 zápisů/den, žádný `interrupted`, nová chyba zápisu, traceback, neplánovaný restart ani výpadek Stonkfly. Limit 1 s se kontroluje mezi bloky kroků a dotaz ho může překročit. Při nesplnění vrátit samostatný patch. Před nasazením žurnálu přestavět jeho artefakt z nového předobrazu. [Provozní kritéria LINK](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_link_pilot/deploy.md:60)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-17 · Codex · Po vyhodnocení LINK samostatná oprava `read_outcomes` k review: 1,0 s / 100 000 kroků, diagnostika SQLite, 24h KEEP. `buy_enforcement` ponechat.