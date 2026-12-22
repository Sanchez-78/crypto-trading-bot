**CHANGES_REQUIRED**

**P1 — Při nastavení 60 s může mezi publikacemi V5 uplynout 90 s.** Hlavní smyčka kontroluje minutový interval uvnitř 30s větve a měří ho až po volání mobilního snapshotu. V simulaci skutečné větve se snapshot a flush spustily v časech 0, 30,1, 60,2 a 90,3 s. Rozdíl mezi první a třetí monotónní kontrolou byl kvůli kolísání doby volání 59,9 s. Třetí průchod proto publikaci přeskočil a V5 publikovalo až ve čtvrtém průchodu, 90 s po první publikaci. To překračuje minutovou kadenci pro readiness a kvótu. [Hlavní smyčka](/C:/Projects/CryptoMaster_srv/bot2/main.py:2102) · [Kontrakt V5](/C:/Projects/CryptoMaster_srv/docs/V5_ANDROID_METRICS_CONTRACT.md:146)

Vyhodnocujte termín publikace V5 samostatně v hlavní smyčce před voláním snapshotu. Snapshot a flush ponechte ve stávající 30s větvi a při výchozích 30 s zachovejte publikaci v každém jejím průchodu. Doplňte regresní test skutečné větve s proměnlivou dobou volání snapshotu. Dodaný test používá přesné 30s kroky. [Test kadence](/C:/Projects/CryptoMaster_srv/tests/test_v5_periodic_cadence.py:45)

**Ověřeno lokálně.** Oba SHA‑256 souhlasí s manifestem, aplikace patche reprodukuje výsledný soubor bajt po bajtu a ten odpovídá `bot2/main.py`. Předobraz odpovídá `HEAD` po sjednocení konců řádků. Všech 17 případů kadence prošlo přímým spuštěním. Simulace také potvrdila pokus o flush při výjimce v přípravě metrik a pokračování po výjimce ve flushi. Hlášených 49 testů jsem nezopakoval. `full_suite.txt` byl při kontrole prázdný a doručení a potvrzení čekající položky outboxu zůstává `NOT_VERIFIED`. [Manifest](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_v5_cadence/MANIFEST.sha256) · [Záznam plné sady](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_v5_cadence/full_suite.txt)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

`CHANGES_REQUIRED` — kolísání doby před kontrolou V5 reprodukovatelně prodlouží interval z 60 na 90 s.  
Před nasazením opravit plánování, doplnit regresní test a ověřit doručení a potvrzení položky outboxu.