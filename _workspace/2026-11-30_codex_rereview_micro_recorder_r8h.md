APPROVE_TO_DEPLOY

Revize 8 v commitu `a8048993afa868bf26c87b970a34cc176f0856be` je připravená k nasazení postupem R8b–R8g. Nový regresní test uzavírá poslední nález z kola G. U všech 31 mutací jsem ověřil přiřazení ke konkrétnímu testu chování.

### 1. Dočasné selhání identity po čekání

Ve scénáři `identity_unreadable_after_wait` začíná kniha dvěma řádky. Stub `sleep` přidá třetí řádek a nastaví příznak `show_fails`. Od té chvíle dotaz `systemctl show` na identitu sběrače vrací chybu. Příznak odstraní až stub `du`. Selhání je tedy vázané na fázi mezi `sleep` a `du` a služba si po celou dobu zachovává PID i čas spuštění. [Stuby příkazů](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:43) · [Příprava scénáře](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:481)

V `HEAD` selže `same_instance` ihned po čekání. Test vyžaduje nenulový návratový kód, hlášení `recorder instance changed during verify` na stderr a nepřítomnost `VERIFY_OK` na stdout. Po odstranění této kontroly projde přírůstek knihy ze dvou řádků na tři, `du` obnoví čitelnost identity a závěrečná kontrola dovolí `VERIFY_OK`. Přesně tento případ zachytil mutaci `verify_no_recheck_after_wait`. [Pořadí kontrol](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:369) · [Aserce testu](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:529) · [Výsledek mutace](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-30_micro_recorder_r8_mutation_run.txt:32)

### 2. Úplnost mutačního výpisu

Dodaný serverový výpis uvádí **79 prošlých testů, jedno varování a 31/31 zachycených mutací**. V `HEAD` jsem napočítal 65 případů pro deploy a 14 pro sběrač. Výpis obsahuje 31 různých názvů mutací. Všech 70 odkazů na selhavší testy jsem jednoznačně přiřadil ke 35 různým případům, včetně zkrácených názvů parametrů. U žádné mutace není jako důkaz uveden statický test shody bajtů. Odstranění závěrečné kontroly i její přesun před `du` nadále zachycují oba scénáře `restart_during_du` a `stopped_during_du`. [Úplný výpis mutací a testů](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-30_micro_recorder_r8_mutation_run.txt:7)

### 3. Rozsah schválení a postup nasazení

Nezávisle jsem přepočítal SHA-256 osmi souborů v `HEAD` a porovnal je s pracovním stromem. Souhlasí hlavní deploy skript, oba fallback skripty, zdrojová i release kopie sběrače, systemd jednotka a oba testovací soubory. Oba fallback skripty se od hlavního liší pouze řádkem `SCRIPT_SHA`. Pro nasazení platí deploy `be423619…`, fallback rev. 6 `ed10bcad…` a sběrač `2c899fec…`. [Úplné hashe vydání](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:625) · [Hash testu kola H](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:674)

`upgrade-check` musí vydat `UPGRADE_CHECK_OK` ještě za běhu rev. 6. Po každém rollbacku se kontrolují `WARN`, stav služby a obě cílové cesty. Při nesouladu se postup zastaví. Čas zastavení rev. 6 se eviduje zvlášť. Po 10 minutách následuje `verify`, po přibližně 65 minutách kontrola `msgs_hour` pro `market` i `public`. Začátkem 24hodinového okna je značka `start` rev. 8. [Postup upgradu a návratu](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:483) · [Kontroly po rollbacku](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:532) · [Evidence zastavení rev. 6](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:591)

Vlastní opakování pytest a mutací má stav `NOT_RUN`, protože testy vytvářejí dočasné soubory. Výsledky běhu přebírám z přiloženého serverového výpisu. SSH ani nasazení jsem neprovedl.