## 1. Periodická kadence V5 — `CHANGES_REQUIRED`

- **Po selhání se přeskočí následující 30s průchod.** Smyčka nuluje čítač i při návratu `False`. Samotná metoda `publish_metrics()` navíc vrací `True`, i když některý zápis selže a dokument se nepodaří ani zařadit do outboxu. Čítač nulujte až po potvrzení zápisu nebo zařazení všech tří dokumentů. Regresní test má ověřit návrat `False` i částečné selhání. [Hlavní smyčka](C:/Projects/CryptoMaster_srv/bot2/main.py:2150) · [Publikace V5](C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/__init__.py:206) · [Simulace testu](C:/Projects/CryptoMaster_srv/tests/test_v5_periodic_cadence.py:45)

## 2. Rozhodovací log P1 — `APPROVE_TO_DEPLOY`

Bez blokujících nálezů. Záznam zachytí i zamítnutí kandidáta a emituje se po dokončení pokusů o otevření. Příznak je ve výchozím stavu vypnutý. Kontrola proběhla čtením vymezených částí kódu a artefaktů. Testy jsem znovu nespouštěl. [Smyčka kandidátů](C:/Projects/CryptoMaster_srv/src/services/p0_8_plus_live_pipeline.py:403)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

- V5 `CHANGES_REQUIRED` — opakování v dalším 30s průchodu závisí na správném vyhodnocení výsledku publikace.
- P1 `APPROVE_TO_DEPLOY` — bez blokujících nálezů při kontrole artefaktu.