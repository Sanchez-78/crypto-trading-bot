CHANGES_REQUIRED

V commitu `f485edd9191054a86d8e2fe1e0a2a2f13987a253` je nález R8F o restartu nebo zastavení během `du` uzavřený. Oba nové testy zachytí odstranění závěrečné kontroly i její přesun před `du`. Před nasazením zbývá doložit kontrolu identity po čekání. Její odstranění může změnit výsledek z chyby na `VERIFY_OK`.

### 1. Restart a zastavení během `du`

V obou scénářích přidá stub `sleep` třetí řádek knihy. Identita při kontrole po čekání stále souhlasí. Teprve stub `du` změní čas spuštění při zachovaném PID `555`, nebo nastaví `ActiveState=inactive`. Test vyžaduje současně nenulový návratový kód, hlášení `recorder instance changed during verify` na stderr a nepřítomnost `VERIFY_OK` na stdout. [Stub `du` a zápis knihy](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:77) · [Příprava scénářů](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:501) · [Aserce](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:524)

Z pořadí příkazů v `HEAD` jsem v paměti ověřil následující výsledky na modelu `verify` s platným přírůstkem knihy. [Pořadí kontrol v `verify`](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:369)

| Scénář | `HEAD` | Bez závěrečné kontroly | Závěrečná kontrola před `du` | Bez kontroly po čekání |
|---|---|---|---|---|
| `restart_during_du` | chyba | `VERIFY_OK` | `VERIFY_OK` | chyba |
| `stopped_during_du` | chyba | `VERIFY_OK` | `VERIFY_OK` | chyba |
| Odečet identity dočasně selhává mezi `sleep` a `du` | chyba | chyba | chyba | `VERIFY_OK` |

### 2. Přeživší mutace a důkaz z testů

**`verify_no_recheck_after_wait` je ekvivalentní pro trvalou změnu identity po restartu. Pro chování `verify` jako celku ekvivalentní není.** Služba může běžet se stejným PID a časem startu, zatímco `systemctl show` po čekání dočasně selže. `HEAD` v takovém případě ihned skončí chybou. Mutant tento odečet přeskočí a při úspěšném závěrečném odečtu vydá `VERIFY_OK`. Postup R8e výslovně požaduje odmítnutí při selhání `systemctl`. [Zpracování chyby odečtu](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:316) · [Porovnání identity](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:338) · [Požadavek R8e](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:606)

**Požadovaná oprava je pouze v testech a důkazech.** Doplnit případ, ve kterém stub `sleep` zapne chybu dotazu na identitu a stub `du` ji zruší. Kniha přitom musí růst. Test má na `HEAD` ověřit odmítnutí bez `VERIFY_OK` a po odstranění kontroly za `sleep` selhat. Chybu je důležité vázat na tuto fázi, protože při vazbě na číslo volání by se mohla přesunout až na závěrečný dotaz. [Pravidlo pro regresní test](/C:/Projects/CryptoMaster_srv/AGENTS.md:182)

Implementátor uvádí **78 prošlých testů a 30 z 31 zachycených mutací** po vyloučení statických testů `fallback_scripts_differ` a `pins_match`. V `HEAD` jsou uvedena konkrétní přiřazení testů ke čtyřem zachyceným mutacím. Pro ověření celého výsledku přiložit výstup opakovaného běhu s názvem selhavšího behaviorálního testu u každé zachycené mutace. Nezávislé opakování celé sady a mutací má stav `NOT_RUN`. Testy vytvářejí dočasné soubory a místní Git Bash skončil už při `bash -n` na `CreateFileMapping`, chyba 5. [Záznam mutací a serverových testů](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:656)

### 3. Připravenost revize 8

Ověřil jsem osm SHA-256 proti bajtům `HEAD` i pracovního stromu. Oba fallback skripty se od hlavního liší pouze hodnotou `SCRIPT_SHA`. Dva cílené testovací soubory definují 14 + 64 případů, z toho deset ve zkoumaném testu `verify`. Porovnání chráněných souborů před paměťovou zkouškou a po ní vrátilo `PROTECTED_SAME`. [Hashe vydání](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:625) · [Aktuální hash testu](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:666)

Postup R8b–R8f s aktuálními hashi vyhovuje. `upgrade-check` proběhne za běhu rev. 6, po každém rollbacku se kontrolují `WARN`, stav služby a obě cílové cesty. Okamžik zastavení rev. 6 se eviduje zvlášť a 24hodinové okno začíná značkou `start` rev. 8. K uzavření R8G zbývá uvedená regrese a úplný výpis mutací. [Postup upgradu](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:483) · [Kontroly po rollbacku a začátek okna](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:532) · [Evidence zastavení rev. 6](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:591)