**DECISION: THROTTLE_V5_PERIODIC — 60 s**

Minutová kadence odpovídá kontraktu pro readiness a kvótu. Hodnota `QUOTA_SNAPSHOT_INTERVAL_S=300` se na této cestě nepoužívá a překročila by minutovou kadenci. Lokální zdroj Androidu čte `dashboard_snapshot/latest` s hranicí stáří 60 s. Odkazy na `v5_dashboard/current`, `v5_readiness/current` ani `v5_quota/{date}` jsem v něm nenašel. Nasazený klient ještě potřebuje provozní ověření. [Podklady](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_v5_cadence/evidence.md) · [Kontrakt V5](/C:/Projects/CryptoMaster_srv/docs/V5_ANDROID_METRICS_CONTRACT.md:139) · [Android](/C:/Projects/CryptoMaster_app/src/services/beginnerSnapshot.js:165)

### Přesný diff

V PAPER nastavit `PAPER_V5_PERIODIC_INTERVAL_S=60`. Chybějící nebo neplatná hodnota zachová 30 s. Celé číslo se omezí na 30–60 s. Monotónní čas řídí pouze `publish_metrics()`, která obsluhuje všechny tři dokumenty V5. Mobilní snapshot i ruční pokus o vyprázdnění outboxu dál běží v 30s větvi. `finally` zajistí pokus o flush i při výjimce v přípravě metrik. [Hlavní smyčka](/C:/Projects/CryptoMaster_srv/bot2/main.py:2080) · [Publikace V5](/C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/__init__.py:171)

```diff
--- a/bot2/main.py
+++ b/bot2/main.py
@@ -1725,4 +1725,12 @@
     initialize_stonkfly()
 
+    try:
+        v5_periodic_interval_s = int(os.getenv("PAPER_V5_PERIODIC_INTERVAL_S", "30"))
+    except ValueError:
+        logging.warning("[V5_BRIDGE_INTERVAL_INVALID] Using 30 s")
+        v5_periodic_interval_s = 30
+    v5_periodic_interval_s = max(30, min(v5_periodic_interval_s, 60))
+    last_v5_periodic_publish = None
+
     while True:
         time.sleep(10)
@@ -2087,8 +2095,15 @@
 
             # V5 Legacy Bridge: Publish metrics and flush outbox (Phase 4 hook)
+            v5_bridge = None
+            v5_now = time.monotonic()
             try:
                 from src.services.paper_trade_executor import _get_v5_bridge, get_paper_open_positions
                 v5_bridge = _get_v5_bridge()
-                if v5_bridge:
+                if v5_bridge and (
+                    v5_periodic_interval_s == DASHBOARD_SNAPSHOT_INTERVAL
+                    or last_v5_periodic_publish is None
+                    or v5_now - last_v5_periodic_publish >= v5_periodic_interval_s
+                ):
+                    last_v5_periodic_publish = v5_now
                     open_positions = get_paper_open_positions()
                     trading_stats = {
@@ -2122,7 +2137,9 @@
                         paper_metrics=paper_metrics,
                     )
-                    v5_bridge.flush_outbox(limit=20)
             except Exception as _v5_publish_e:
                 logging.debug(f"[V5_BRIDGE_METRICS_PUBLISH_ERROR] {_v5_publish_e}")
+            finally:
+                if v5_bridge:
+                    v5_bridge.flush_outbox(limit=20)
 
             # Czech Cycle Report: Kompletní český výpis stavu po každém cyklu
```

### Testy a přijetí

- **Kadence a outbox.** Návrh prošel kontrolou syntaxe a simulací v paměti. Při časech 0/30/60/90 s se snapshot i flush volají čtyřikrát a publikace V5 dvakrát. Flush proběhl i při simulované výjimce. Před nasazením ověřit doručení a potvrzení čekající položky s testovacím klientem. Po nasazení zkontrolovat, že fronta neroste.
- **Zápisy.** Očekávám pokles z přibližně 8 300 na 4 100–4 320 periodických zápisů za den. Při dvojnásobku ostatních zápisů V5 vychází odhad kolem 6 000 denně. Kritérium přijetí je nejvýše **6 500 z 10 000** v přepočtu při dvojnásobném objemu. Po prvním úplném kvótovém dni použít skutečné přírůstky `writes_used` a započítat i replay outboxu. [Výchozí měření](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_v5_cadence/evidence.md) · [Kvóta V5](/C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/config.py:30)
- **Android.** Na nasazené verzi porovnat stáří `generated_at`, přechody do stavu zastaralých dat a četnost použití záložního zdroje před změnou a po ní. Ověřit 30s volání při běžné zátěži. Samotný zápis podléhá existující deduplikaci a 300s heartbeatu. Provozní ověření je `NOT_RUN`. [Zápis mobilního snapshotu](/C:/Projects/CryptoMaster_srv/src/services/firebase_client.py:1408)

### Nasazení

**Počkat na uzavření `read_outcomes`.** Paralelní relace nasadí změnu jako samostatný PAPER krok až po uložení výsledků sběru naplánovaného na **23. 12. 2026 v 10:55 UTC** a vydání verdiktu. Změna kadence by zasáhla měřené zápisy, stav outboxu a restart by přerušil měřený běh. [Protokol `read_outcomes`](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-17_read_outcomes/deploy.md:33)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

`THROTTLE_V5_PERIODIC` na 60 s po verdiktu `read_outcomes`. Mobilní snapshot a flush mají dál 30s větev.  
Přijetí vyžaduje ověření nasazeného Androidu, průchodný outbox a odhad ≤ 6 500 zápisů V5 za den při dvojnásobném objemu.