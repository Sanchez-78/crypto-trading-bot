CHANGES_REQUIRED

Re-review R8E commitu `c8a5d874728e7c3d54c591381ac2f93e6d18986c`. Oprava odmítá oba případy z R8D se starou značkou `start`. **Nasazení rev. 8 stále blokuje ověření původu knihy.** V paměťové zkoušce vrátil ověřovací blok z `HEAD` hodnotu `since_start 1`, přestože aktuální instance zapsala vlastní `start` a žádný řádek knihy.

### 1. Blokující nález — `verify` přijal knihu předchozí instance

Čas značky `start` pochází z hodin serveru. Čas `book.ts_s` sběrač odvozuje z pole `E` zprávy burzy. Řádek knihy neobsahuje identitu zapisující instance a `verify` ho započte, jakmile `ts_s * 1000 >= start_ms`. Při rozdílu hodin proto může časová podmínka platit i pro řádek uložený před restartem. [Čas knihy](/C:/Projects/CryptoMaster_srv/scripts/research/micro_recorder.py:134) · [Čas značky](/C:/Projects/CryptoMaster_srv/scripts/research/micro_recorder.py:156) · [Podmínka ve `verify`](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:354)

Zkouška použila dvě instance skutečné třídy `Recorder`, gzip v paměti a ověřovací blok z `HEAD`. Všechny časy jsou UTC.

| Událost | Výsledek |
|---|---|
| PID `444` dokončil zápis ve `12:00:00` podle serveru | Jediný řádek knihy měl burzovní čas `12:00:15`. |
| PID `555` měl start podle systemd ve `12:00:10.126890` | Zapsal vlastní značku ve `12:00:10.555`. Obsah knihy zůstal bajtově shodný. |
| `verify` dostal identitu PID `555` | Vybral správnou značku a přesto vrátil `rows 1 since_start 1`. |

**Požadovaná oprava:** doložit alespoň jeden dokončený zápis knihy během ověřovaného běhu. Bez změny formátu CSV může `verify` zachytit výchozí konec knihy a při stejné identitě služby ověřit, že přibyl čitelný řádek, včetně přechodu přes půlnoc. Regrese musí odmítnout případ z tabulky i při platné značce a stabilním PID.

### 2. Identita, výběr značky a závěrečná kontrola

- **Identita.** `MainPID` a celý `ExecMainStartTimestamp` v UTC s mikrosekundami jsou vhodné pro porovnání dvou pozorování služby. Formát `LC_ALL=C` a `--timestamp=us+utc` odpovídá systemd 255. Pro porovnání se značkou skript převádí čas na milisekundy, což odpovídá přesnosti `gaps.ts_ms`. [Implementace](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:315) · [Dokumentace systemd 255](https://www.freedesktop.org/software/systemd/man/255/systemctl.html#--timestamp=)
- **Nejnovější `start`.** Pro denní soubory vytvářené sběračem je výběr správný. V paměťových případech prošel platný start z předchozího dne. Novější značka cizího PID, stará značka znovu přiděleného PID i novější značka uložená mimo časové pořadí uvnitř dne byly odmítnuty. [Výběr značky](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:338)
- **Závěr `verify`.** Po čtení CSV skript znovu kontroluje `is-active` a celou identitu. Potom ale ještě spouští `du -sh`. Když se služba zastaví nebo restartuje během `du`, skript může vypsat `VERIFY_OK` pro předchozí instanci. Přesunout `du` před poslední kontrolu a načíst `ActiveState`, `MainPID` a `ExecMainStartTimestamp` jedním voláním `systemctl show` s kontrolou návratového kódu. Toto pořadí jsem ověřil čtením kódu. [Závěr `verify`](/C:/Projects/CryptoMaster_srv/_workspace/micro_recorder_release/deploy_micro_recorder.sh:358)

### 3. Regrese, důkazy a postup nasazení

Šest případů `verify` pokrývá běžný průchod, cizí PID, novější cizí značku, starou značku stejného PID, chybějící knihu od startu a změnu PID během čtení. Vedle blokujícího případu chybí regrese, v níž při závěrečném dotazu zůstane PID stejný a změní se pouze `ExecMainStartTimestamp`. Ta by zachytila zjednodušení závěrečné kontroly na samotný PID. [Regresní případy](/C:/Projects/CryptoMaster_srv/tests/test_deploy_micro_recorder_script.py:482)

Nezávisle jsem ověřil osm SHA-256 proti dokumentaci i bajtům `HEAD`. Oba fallback skripty se od hlavního liší pouze pinem sběrače. Přímým voláním prošlo sedm případů z cílených testů bez zápisu. Porovnání chráněných souborů před zkouškami a po nich vrátilo `PROTECTED_SAME`. **Serverových `74 passed`, zachycených `26/26` mutací a živý průchod** jsou výsledky zaznamenané implementátorem. Jejich nezávislé opakování má stav `NOT_RUN`. Úplné sady vytvářejí dočasné soubory a lokální Git Bash skončil před syntaktickou kontrolou na `CreateFileMapping`, chyba 5. [Hashe a záznam výsledků](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:574)

Postup R8b–R8d vyhovuje v pořadí `upgrade-check` za běhu rev. 6, kontrole `WARN`, služby a cílových cest po rollbacku i ve vymezení 24hodinového okna od značky `start` rev. 8. Doplnění správně rozlišuje zastavení při `disable --now` od pozdějšího výpisu `ROLLBACK_OK`. **Rev. 8 doporučuji ponechat před nasazením do opravy `verify` a opakování uvedených regresí.** [Postup upgradu](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:483) · [Kontroly po rollbacku](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:532) · [Čas zastavení](/C:/Projects/CryptoMaster_srv/_workspace/2026-11-26_micro_recorder_design.md:591)