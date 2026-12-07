CHANGES_REQUIRED

**Stav vad 1–8**

1. Částečně
2. Opraveno
3. Opraveno
4. Opraveno
5. Částečně
6. Opraveno
7. Částečně
8. Částečně

**Blokující nálezy**

1. `pdj_e2.py:140–149,856–869` — Při neúspěšném odstranění cgroup nebo obnově řadičů orchestrátor přesto smaže záměrový záznam a pošle janitoru `done`. Na hostiteli tak může zůstat `+io` nebo testovací skupina. Zachovat záznam do ověřeného úklidu. Při selhání předat úklid janitoru, ověřit jeho výsledek a zahrnout odstranění záznamu do verdiktu.

2. `pdj_e2.py:123–125,161–167,785–789` — Privilegovaný proces otevírá `.intent.tmp` ve sdíleném `/tmp` mimo soukromý adresář. Janitor navíc přijímá cestu ke skupině podle textového prefixu. Umístit záznam do adresáře režimu `0700`, dočasný soubor vytvořit výhradně a bez následování odkazů a janitoru předat přesnou očekávanou cestu ke skupině.

3. `pdj_e2.py:347–351,591–597,678–685` — Mezi výčtem souborů a `lstat()` může writer přejmenovat dočasný soubor nebo export odstranit kopii. `FileNotFoundError` pak ukončí zdravý běh jako `E2_FAIL`. Při zmizení položky měření zopakovat, ostatní chyby čtení zachovat.

4. `pdj_e2_replay.py:80–107,221–238,303–307` — Replay přijímá záporná množství a zpětný `mono_ns`. Rychlost posuzuje jen podle celkové doby, takže prodlevu následovanou dávkou opožděných kotací může vyhodnotit jako správné tempo. Sjednotit validaci s capture, ověřit neklesající čas a kontrolovat odchylku od plánu také uvnitř prefixu.

5. `pdj_e2_replay.py:195–218,399–411` — Projekce připouští nulový počet uložených `attempt` i `snapshots`, protože podmínka úspěchu kontroluje pouze cesty. Chybějící zápisy tak mohou snížit odhad pro 20 000 pokusů denně. Porovnat uložené pokusy s `counts["attempts"]` a ověřit očekávané snímky. U checkpointu zahrnout do `ok` také úspěch `TRUNCATE` a ověřit zkrácení WAL.

6. `pdj_e2.py:739–754` — Zahlcení může projít s `drops > 0` i při nenulovém `faults`. Verdikt ochranných běhů navíc ignoruje vypočtené `rate_ok`. Vyžadovat u zahlcení `faults == 0` a u každého ochranného běhu potvrzený vstup a tempo.

7. `pdj_e2.py:591–596,620–621,646–654,669` — První potvrzený close přepíše kopii `positions.json` na drobný objekt `{"n": i}` ještě před prvním exportem. Všech 100 exportů proto měří čtení zmenšeného souboru, což může nadhodnotit úspěšnost. Při atomických aktualizacích zachovat strukturu a reprezentativní velikost kopie pozic.

**NIT** — žádné.