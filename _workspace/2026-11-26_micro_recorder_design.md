# Sběrač order booku a likvidací pro výzkum: návrh a limity (Claude, 2026-11-26, rev. 5)

Rev. 2 zapracovává review `_workspace/2026-11-26_codex_review_micro_recorder_design.md`:
- likvidace jsou jen vzorek, výstup se jmenuje `liq_sampled`;
- ztráta dat při nedostatku disku se zapíše do `gaps`;
- vypnutí tick-recorderu je samostatná fáze a log se nemaže;
- `aggTrade` se nepřidává;
- přidán připnutý fázovaný nasazovací skript.

Rev. 3 zapracovává re-review `_workspace/2026-11-26_codex_rereview_micro_recorder_r2.md`:
- `stop-tick` vypne službu jen v přesně ověřeném rozbitém stavu: unit `active`, platný MainPID, cmdline obsahuje `tick_recorder.py` a některý FD odkazuje přesně na `…/tick_l1.sqlite (deleted)`. Jinak skončí `FAIL` bez `disable` a bez forenziky.
- Cesty a interpret jsou v produkci pevné. Proměnné `UNIT_DIR`, `APP_DIR`, `DATA_DIR`, `PY`, `MEMINFO`, `TICK_LOG`, `FORENSICS_ROOT`, `CHECK_WAIT` a `PROC_ROOT` se přijmou jen s `MICRO_DEPLOY_TEST_MODE=1`, jinak `FAIL`. Preflight navíc ověří, že unit má přesně `ExecStart=/usr/bin/python3 -I /opt/cryptomaster-micro/micro_recorder.py --out /var/lib/cryptomaster-micro` a `StateDirectory=cryptomaster-micro`.
- Preflight nic nezapisuje: kontrola syntaxe přes `compile()` v paměti s `-B`, bez `py_compile` a `__pycache__`.
- `place()` při chybě `cp`, `chmod`, `chown`, pinu nebo `mv` smaže dočasný soubor. Rollback navíc uklidí `.micro.*` v cílových adresářích.
- Nové testy:
  - `stop-tick` odmítne neaktivní službu, cizí proces a opravenou (nesmazanou) DB;
  - produkční režim odmítne přepsání cest;
  - preflight nic nezapíše;
  - rollback a úklid při selhání `systemd-analyze verify`, `enable --now` (služba běží, enable selže) a `chown`.
- Celkem 17 testů skriptu. Mutace (vypnutá kontrola cmdline, návrat `py_compile`, vypnutá kontrola přepsání) zachytí vždy aspoň 1 test.

Rev. 4 zapracovává `_workspace/2026-11-26_codex_rereview_micro_recorder_r3.md`:
- `stop-tick` **těsně před `disable`** znovu volá `verify_tick_state()`. Musí sedět stejný PID, cmdline a FD na přesný smazaný inode, jinak `FAIL` bez vypnutí.
- Rollback maže jen dočasné soubory vytvořené tímto během (pole `TEMPS`), cizí `.micro.*` nechá.
- `check_target_dirs` (v preflightu i po `mkdir` v instalaci) odmítne cílové cesty se symlinkem (`realpath -m` ≠ `realpath -m -s`). V produkci navíc kanonické cesty musí být `/opt/cryptomaster-micro` a `/etc/systemd/system`.
- Umístění souboru je bez přepsání: hard link `ln tmp dst` selže, když cíl mezitím vznikl. Pak se nic nepřepíše a proběhne rollback, který cizí cíl nechá (není připnutý).
- Nové testy: změna PID během forenziky, cizí `.micro.*` přežije rollback, cíl vzniklý po preflightu se nepřepíše.
- Test se symlinkem se na Windows přeskočí. Logika `realpath` i odmítnutí `ln` nad existujícím cílem jsou ověřené na Linuxu serveru v dočasném `/tmp` adresáři (hned smazán): symlink `HAS_SYMLINK`, čistá cesta `clean`, `ln refused existing dst`.
- Mutace (bez opakovaného ověření, úklid globem, `mv -f`) zachytí každá 1 test.
- Celkem 21 testů skriptu (20 prošlo, 1 přeskočen na Windows) a 10 testů sběrače.

Rev. 5 zapracovává `_workspace/2026-11-26_codex_rereview_micro_recorder_r4.md`:
- Codex schválil A (`stop-tick`). **Fáze A proběhla 2026-11-26 10:47:09 UTC**, rc 0, `TICK_STOPPED`:
  - služba je `inactive` a `disabled`;
  - uvolněno 1,24 GB disku (`free_kb` 14 940 156 → 16 181 436) a ~50 MB RAM;
  - PID bota 3840326 se nezměnil;
  - forenzní záznam je v `/root/tick-recorder-forensics-20261126T104709Z/` (gzip archiv 826 937 B, `gzip -t` OK);
  - log zůstal v `/tmp/tick_recorder.log`. Mezi hashem a zastavením proces zapsal ještě 1 řádek (gzip ohlásil `file size changed`). Konečná velikost 282 469 161 B a SHA-256 `f920ad60…` jsou doplněné jako dodatek do `state.txt`; archiv obsahuje už konečnou verzi.
- B: automatický rollback (po neúspěšné instalaci) maže a vypíná **jen cíle, které tento běh sám vytvořil**:
  - `CREATED` se plní po úspěšném `ln`;
  - `APP_DIR` se maže, jen když ho běh vytvořil;
  - unit se vypíná a kontroluje, jen když ho běh vytvořil.
- Ruční `rollback` (samostatné spuštění po úspěšné instalaci) dál maže podle pinu.
- Nové testy:
  - cizí cíl se **stejnými připnutými bajty** vzniklý po preflightu automatický rollback nechá a nevypne ho;
  - ruční rollback po úspěšné instalaci odstraní připnuté soubory.
- Mutace „automatický rollback jako ruční“ zachytí 1 test.
- Celkem 23 testů skriptu (22 prošlo, 1 přeskočen na Windows) a 10 testů sběrače.

Krok 2 z doporučení C (Codex `_workspace/2026-11-26_codex_review_event_screen_result.md` a následná
zpráva):
- **Krok 1:** měřicí okno doběhne do 2026-12-02 09:00 UTC beze změny.
- **Krok 2:** samostatně připravit sběr nové informační třídy. Nasadit až po schválení.

Sběrač **neobchoduje** a neimportuje kód bota. Nečte `.env`, Firebase ani runtime DB. Nic
neposílá ven, jen přijímá veřejný stream Binance.

Data samotná zisk neprokazují. Využijí se až v samostatném, předem zapsaném screeningu po nasbírání
(cíl ≥ 6 týdnů).

## Nález: stávající `tick-recorder.service` je od 10. 7. 2026 nefunkční

Zjištěno jen čtením, 2026-11-26:

- **Stav služby:** `active` od 2026-07-09, 0 restartů, RSS 115 MB, 120 otevřených FD (eventpoll
  roste). Skript `/opt/cryptomaster/tick_recorder.py` na disku už neexistuje, proces běží ze
  staré kopie v paměti.
- **Smazaná DB:** cílová `/opt/cryptomaster/local_learning_storage/tick_l1.sqlite` je smazaná, ale
  proces ji drží otevřenou (`fd 3 → … (deleted)`). Zabírá tak 1 271 099 392 B disku (mtime
  2026-07-10 06:39). Každý flush končí chybou `attempt to write a readonly database`.
- **Log:** `/tmp/tick_recorder.log` má 282 MB a 6 007 506 těchto chyb.
- **Důsledek:** L1 data pro maker-fill výzkum se 4,5 měsíce nesbírají.
- **Návrh v rámci nasazení:**
  1. `systemctl disable --now tick-recorder.service`. Uvolní se 115 MB RAM a 1,27 GB disku (smazaný
     inode) a zastaví se růst logu.
  2. Smazat `/tmp/tick_recorder.log`.
  3. Unit soubor ponechat kvůli dohledatelnosti.

  Nový sběrač bude mít i L1 (bid1/ask1/qty každou sekundu), takže starý nenahrazovat opravou.

## Co se sbírá

Jedno kombinované websocket spojení na `wss://fstream.binance.com/stream`. Symboly: BTC, ETH, SOL,
ADA, BNB, DOT, XRP (USDT perp).

| stream | výstup | řádek |
|---|---|---|
| `<sym>@depth20@500ms` | `book/YYYY-MM-DD.csv.gz` | 1 na symbol a sekundu (poslední snímek dané sekundy) |
| `<sym>@forceOrder` | `liq_sampled/YYYY-MM-DD.csv.gz` | 1 na **přijatou** událost. Binance posílá nejvýš 1 událost na symbol za 1000 ms (od 2026-04 tu největší v intervalu), takže **nejde o všechny likvidace**, jen o vzorkovaný proxy signál. |
| — | `gaps/YYYY-MM-DD.csv.gz` | `start` (pid), `connect`, `disconnect`, `dropped_rows`, `disk_skip`. Výzkum vyloučí sekundy v mezerách. |

**Pole order booku:**
- `ts_s`, `event_ms`, `updates` (počet snímků v sekundě);
- `bid1`, `ask1`, `spread_bps`, `bid1_qty`, `ask1_qty`;
- notional na každé straně do 5/10/25 bps od mid, notional celých 20 úrovní;
- `bid_range_bps` a `ask_range_bps` (kam 20 úrovní sahá, tedy pokrytí pásem);
- `imbalance_10bps`.

Jde o částečné snímky top 20 úrovní (`depth20`), ne o rekonstruovanou úplnou knihu. Prázdná nebo překřížená kniha se nezapíše. Neplatná čísla se zahodí.

**Evidence výpadků:**
- Chyba zápisu vede na exit 3 a restart. Díra v datech pak končí řádkem `start`, další stopa je v journald.
- Při restartu během nedostatku disku se okno ztráty v paměti ztratí. Díra je ale vidět jako chybějící sekundy mezi posledním řádkem a `start` a v journald (rate-limited hláška).
- Neúplný poslední gzip člen po pádu musí čtečka tolerovat (číst po členech a zachytit `EOFError`).

**Pole likvidací:** čas, symbol, strana, typ, stav, cena, průměrná cena, množství, plněno,
notional.

## Limity (fail-closed)

| limit | hodnota | kde |
|---|---|---|
| paměť | `MemoryHigh=96M`, `MemoryMax=128M`, `MemorySwapMax=0` | systemd unit |
| CPU | `CPUQuota=20%`, `Nice=10`, `IOSchedulingClass=idle`, `TasksMax=16` | unit |
| buffer | max 50 000 řádků na druh mezi flushi. Nadbytek se zahodí a zapíše jako `dropped_rows`. | `MAX_BUFFER` |
| zápis | flush 1× za 60 s (jeden gzip člen + `fsync`). Chyba zápisu → exit 3 → systemd restart (max 10 za 10 min). | `FLUSH_SECONDS`, `run()` |
| disk | při volném místě < 5 GiB se **datové** řádky nezapisují. Ztráta se drží jako okno (`from_ms`, `to_ms`, počty řádků podle druhu). Po obnovení zápisu jde do `gaps` jeden řádek `disk_skip`. Značky mezer se mezitím drží v bufferu (strop 50 000) a zapíšou se. Log max 1× za 5 min. | `MIN_FREE_BYTES`, `flush()` |
| retence | soubory > 120 dní a nad 4 GiB celkem se mažou od nejstarších (nikdy dnešní). Kontrola 1× za hodinu. | `prune()` |
| logy | jen journald, rate-limit (aplikace 1 řádek za 5 min na druh chyby, journald 20 za 60 s). Žádný `/tmp` log. | unit, `_rate_log` |
| izolace | `DynamicUser`, `StateDirectory=cryptomaster-micro`, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp`, `NoNewPrivileges`, `RestrictAddressFamilies` | unit |

**Změřeno lokálně** (2026-11-26, 185 s proti živému Binance streamu, jen na PC):
- 1 900 zpráv, 1 011 řádků order booku;
- **≈ 26 MB za den** (gzip, při flush 30 s);
- likvidace 0 (ve 3 min běžné);
- špička Python heapu 1,2 MB.

Odhad na serveru:
- **disk** ~0,8 GB za 30 dní, limit 4 GiB vydrží ~150 dní (retence 120 dní platí dřív);
- **RAM** proces ~30–50 MB (interpret + websocket-client), strop 128 MB;
- **CPU:** ~10 zpráv za s, JSON a pár součtů.

Server má dnes `available` ~2,2 GB a 15 GB volného disku. Po vypnutí tick-recorderu přibude
~115 MB RAM a 1,27 GB disku.

## Kód a testy

- Kód: `scripts/research/micro_recorder.py`. Na serveru jako `/opt/cryptomaster-micro/micro_recorder.py`,
  mimo strom bota.
- Závislosti: stdlib a `websocket-client` 1.9.0, který je už v systémovém `/usr/bin/python3`
  (ověřeno čtením).
- Testy: `tests/test_micro_recorder.py` (10 testů), bez sítě:
  - výpočet pásem, nerovnováhy a pokrytí;
  - parsování likvidací;
  - 1 řádek za sekundu s posledním snímkem a počtem aktualizací;
  - neuzavření běžící sekundy;
  - jedna hlavička přes víc gzip členů;
  - strop bufferu a záznam do `gaps`;
  - disková pojistka: okno ztráty `disk_skip` zapsané po obnovení, značky mezer přežijí,
    zahozená data se neobnoví, rate-limit logu;
  - bez dat se okno ztráty neotevře;
  - retence podle stáří a velikosti, nikdy dnešní soubor;
  - směrování streamů.
- Unit: `_workspace/micro_recorder_release/cryptomaster-micro-recorder.service`.

## Postup nasazení (až po APPROVE): `_workspace/micro_recorder_release/deploy_micro_recorder.sh`

Skript má připnuté hashe `micro_recorder.py` a unitu. Fáze se spouštějí odděleně a každá končí
značkou OK nebo `FAIL`.

1. **`stop-tick`** (samostatná fáze, nezávislá na instalaci):
   - forenzní záznam do `/root/tick-recorder-forensics-<UTC>/` (`umask 077`):
     - stav služby a držený smazaný inode;
     - velikost, SHA-256 a počet chyb logu;
     - prvních 50 a posledních 200 řádků;
     - gzip kopie logu;
   - `systemctl disable --now tick-recorder.service`;
   - kontroly: neaktivní, PID bota beze změny, volné místo před a po, **log zůstává na místě**;
   - smazání logu není součástí žádné fáze.
2. **`preflight`** (jen čtení):
   - piny release souborů;
   - `python3 -I -c "import websocket"` a `py_compile`;
   - cílový unit i skript ještě neexistují;
   - volný disk ≥ 6 GiB a `MemAvailable` ≥ 1 GiB;
   - platný PID bota.
3. **`install`:** preflight a poté:
   - cílová cesta dostane jen připnuté bajty (dočasná kopie, ověření pinu, `chmod`, `chown`, `mv`);
   - `daemon-reload`, `systemd-analyze verify`, `enable --now`;
   - po 120 s kontroly:
     - `is-active`;
     - `MemoryCurrent` < 128 MiB;
     - journal bez `Traceback` a `write failed`;
     - existuje soubor `gaps`;
     - PID bota beze změny;
     - dashboard 200.
   - **Každý nenulový exit po prvním zápisu** spustí automatický rollback (trap EXIT).
4. **`verify`** (po 10 min a po 24 h): kontroly z bodu 3, čitelné řádky `book` a `gaps`, `du`.
5. **`rollback`:**
   - `disable --now`;
   - smaže **jen soubory s připnutým hashem** (cizí soubor nechá a vypíše varování);
   - `daemon-reload`;
   - data ve `/var/lib/cryptomaster-micro` zůstávají;
   - tick-recorder se neobnovuje, protože byl nefunkční.

Testy skriptu: `tests/test_deploy_micro_recorder_script.py` (23 testů, bash s nahrazenými
`systemctl`, `curl`, `df`, `journalctl`):
- piny odpovídají release souborům;
- preflight odmítne změněný skript;
- úspěšná instalace;
- rollback při 4 typech selhání kontrol (neaktivní, paměť, journal, HTTP);
- rollback nechá cizí unit;
- `stop-tick` archivuje forenziku a log nechá beze změny.

Mutace „rollback vypnutý“ zachytí 4 testy. Testy sběrače: `tests/test_micro_recorder.py` (10 testů,
včetně okna ztráty při nedostatku disku).

Bot (`cryptomaster.service`) se nerestartuje a jeho nastavení se nemění. Měřicí okno to
neovlivní: jiný proces, nízká priorita, žádné sdílené soubory.

## Otázky na review

1. Jsou limity a izolace dostatečné pro 4GB produkci?
2. Je fáze `stop-tick` (forenzika, vypnutí, log zůstává) přijatelná jako samostatný krok?
3. `aggTrade` se podle review nepřidává. Případně až samostatně po změření provozu.

---

## Rev. 6 (2026-11-27): likvidace se nesbíraly, oprava adres streamů

**Nález při verify 24 h** (2026-11-27 11:13 UTC, `docs/OPERATING_STATE.md`): `VERIFY_OK`, order book 1 řádek
za sekundu na symbol, ale za 24 h **0 souborů `liq_sampled`**.

**Příčina** (sonda ze serveru, 2026-11-27 ~11:15 UTC, jen čtení veřejných streamů):

| Adresa | `forceOrder` | `depth20@500ms` |
|---|---|---|
| `wss://fstream.binance.com/stream` (dosavadní) | **0 zpráv / 120 s** (`!forceOrder@arr` i BTC/ETH) | 40 / 20 s |
| `wss://fstream.binance.com/public/stream` | – | 40 / 20 s, stejný formát `{"stream","data"}` |
| `wss://fstream.binance.com/market/stream` | 20 / 120 s napříč trhem | 0 |

Binance rozdělil USD-M WebSocket adresy. Na staré adrese už `forceOrder` nechodí.

**Oprava** (`scripts/research/micro_recorder.py`, SHA-256 `b09b31b1…d466`, release kopie identická):
- **Dvě spojení:**
  - `public` = `/public/stream` s `<sym>@depth20@500ms`;
  - `market` = `/market/stream` s `<sym>@forceOrder`.
- **Dispatch, výpočty, limity, výstupy a unit beze změny.**
- **`connection_loop()`** (testovatelná, s injektovaným `run_once`, hodinami a `sleep`):
  - `connect` / `disconnect` mají v `detail` jméno spojení;
  - backoff 1–60 s pro každé spojení zvlášť.
- **Spadlé vlákno spojení** (neočekávaná výjimka) ukončí proces (`os._exit(4)`), takže restartuje systemd.
  Nikdy nezůstane tiše jen polovina sběrače.
- **Každou hodinu** jeden řádek logu s počtem zpráv na spojení (diagnostika ticha). Dosud se o tichém
  streamu nedalo zjistit nic.
- **Deploy skript:** změněný jen pin `SCRIPT_SHA` (`e69e0464…e4a4`). Unit `35b35cc0…` beze změny.
- **Testy:**
  - `tests/test_micro_recorder.py`: 11 testů, nové jsou URL obou spojení a `connection_loop` (značky podle
    spojení, počty, backoff 2/4/8);
  - `tests/test_deploy_micro_recorder_script.py`: 23 testů beze změny, 1 přeskočen na Windows.
  - Lokálně 33 testů prošlo, 1 přeskočen, `PROTECTED_SAME`.
- **Živý smoke test na serveru** (2026-11-27, ~130 s, výstup do `mktemp -d /tmp/micro-smoke-*`, poté smazán;
  produkční služba nedotčena, PID bota 3840326):
  - book 833 řádků (119 na symbol);
  - **`liq_sampled` 4** (BTC/ETH);
  - gaps `start`, `connect public`, `connect market`.

**Postup upgradu** (žádná nová logika v deploy skriptu, jen dvě už schválené fáze):
1. Nový adresář `/root/micro-recorder-20261127/` s rev. 6: `micro_recorder.py`, unit a deploy skript s novým
   pinem. Ověřit 3 hashe a spustit `preflight`.
   - Očekávané selhání: unit a aplikace ještě existují (`already exists`). Preflight se proto spustí až po
     kroku 2.
2. Starý adresář `/root/micro-recorder-20261126/`: `bash deploy_micro_recorder.sh rollback` (ruční; pin
   `252dd1f7…` odpovídá nainstalovanému souboru) → `ROLLBACK_OK`. Data v `/var/lib/cryptomaster-micro`
   zůstávají.
3. Nový adresář: `preflight` → `install`.
   - 120 s kontroly, automatický rollback jen vlastních souborů při selhání.
   - Nový `start` marker uzavře díru po kroku 2, která trvá jednotky sekund.
4. **`verify`** po 10 min, navíc `liq_sampled` existuje a v gaps je `connect public` a `connect market`.
   Po 24 h znovu.
5. **Návrat při problému:**
   - nový adresář `rollback`;
   - starý adresář `install`, který obnoví rev. 5 (soubory tam zůstaly, pin sedí).

**Riziko:** Binance může později přesunout i `depth20` ze staré adresy. Proto rev. 6 už používá `/public`.

## Rev. 7 (2026-11-27): upgrade zastaven v preflightu, oprava kontroly datového adresáře

**Průběh upgradu** (po Codex APPROVE_TO_DEPLOY R6, `_workspace/2026-11-27_codex_review_micro_recorder_r6.md`):
1. Nový adresář `/root/micro-recorder-20261127/` nahrán, 3 hashe sedí (`b09b31b1…`, `e69e0464…`, `35b35cc0…`).
2. 13:39:08 UTC, starý adresář `rollback` → `ROLLBACK_OK`, data zůstala.
3. Nový adresář `preflight` → **FAIL: `target path /var/lib/cryptomaster-micro contains a symlink`**.
   `install` se nespustil. Sběrač od té doby stojí. Bot má PID 3840326 beze změny.

**Příčina:** `DynamicUser=yes` + `StateDirectory=cryptomaster-micro`. Systemd při prvním startu uložil data do
`/var/lib/private/cryptomaster-micro` (root:root 0700 pro `private`) a vytvořil odkaz
`/var/lib/cryptomaster-micro -> private/cryptomaster-micro`. `check_target_dirs()` vyžaduje u `DATA` cestu bez
symlinku. To platí jen před první instalací. Skript rev. 5 má stejnou kontrolu, proto nefunguje ani návrat
na rev. 5. Návrh upgradu i review R6 to přehlédly.

**Oprava** (jen `deploy_micro_recorder.sh`, sha `a00b12669a9cd3919fb5445c1ff83604d887600057c85f624d46f754eb33b3b6`):
- nová funkce `data_dir_ok()`. `DATA` je buď bez symlinku (jako dosud), nebo **přesně** odkaz systemd:
  - rodič `DATA` je bez symlinku;
  - `DATA` je symlink a `readlink` = `private/<basename>`;
  - `<rodič>/private` je skutečný adresář (ne symlink), vlastník root (v test režimu aktuální uid), režim 700;
  - `<rodič>/private/<basename>` je skutečný adresář.
- `APP_DIR` a adresář unity mají dál přísnou kontrolu bez symlinku. Ostatní logika beze změny.
- `install` do existujícího datového adresáře nic nezapisuje: data vlastní služba, deploy skript `DATA` jen
  kontroluje.

**Testy** (`tests/test_deploy_micro_recorder_script.py`, sha `0b70fced…5d12`, +7 testů):
- přijetí přesného odkazu;
- odmítnutí: jiný cíl odkazu, `private` 0755, `private` jako symlink, vnitřní adresář jako symlink, rodič
  jako symlink;
- upgrade `install` nad zachovanými daty (data nedotčena, odkaz zůstal).
- Windows symlinky nedovolí (7 testů se lokálně přeskočí). Proto běžely na serveru: dočasný adresář
  `/tmp/micro-r7-test-*`, uživatel `nobody`, venv s pytest, systémové příkazy stubované, adresář poté smazán.
  Výsledek: **30 passed**. Lokálně 33 passed, 8 skipped, `PROTECTED_SAME`.
- **Mutace** `data_dir_ok()` na serveru: zabité jsou bez kontroly `readlink`, bez kontroly vlastníka a režimu,
  vnitřní adresář jako symlink a rodič jako symlink. **Přežila** `private` jako symlink. Je ekvivalentní:
  `stat -c '%u %a'` bez `-L` čte samotný odkaz (777), takže symlinkovaný `private` odmítne už kontrola
  režimu. Explicitní `! -L` zůstává kvůli čitelnosti.

**Záložní varianta pro návrat na rev. 5:** `_workspace/micro_recorder_release/rev5_fallback/deploy_micro_recorder.sh`
(sha `5832d085…b4f3`). Je to rev. 7 skript, který se liší jen pinem `SCRIPT_SHA=252dd1f7…`, tedy sběrač rev. 5,
jehož soubor je na serveru v `/root/micro-recorder-20261126/`.

**Postup po schválení:**
1. Do `/root/micro-recorder-20261127/` nahrát rev. 7 `deploy_micro_recorder.sh` místo `e69e0464…` a ověřit 3
   hashe (`b09b31b1…`, `a00b1266…`, `35b35cc0…`).
2. `preflight` → `install` (120 s kontroly, při selhání automatický rollback vlastních souborů).
3. `verify` po 10 min. Navíc ručně `connect public` / `connect market` v gaps. `liq_sampled` je podle R6
   jen informace, ne podmínka.
4. Po 24 h znovu `verify`, `liq_sampled` a hodinové počty zpráv.
5. Návrat: `rollback` v novém adresáři. Pak záložní skript rev. 5: nahrát ho do `/root/micro-recorder-20261126/`
   místo `8f471aca…` → `preflight` → `install`.

## Rev. 8 (2026-11-27): log se vyprazdňuje, read-only `upgrade-check`, `du` přes symlink

**Nasazení rev. 6** (13:51:53 UTC, deploy skript rev. 7): `INSTALL_OK`, verify po 10 min `VERIFY_OK`, 6 likvidací.
Audit výsledku Codexem: **ACCEPT** (`_workspace/2026-11-27_codex_review_micro_recorder_deploy_result.md`).

**Nález z auditu (bod 4):** sběrač loguje přes `print` bez vyprázdnění. Pod systemd je stdout blokově bufferovaný
(8 KiB). Hodinový řádek počtů (~100 B) by se tak v journalu objevil až po ~80 h. Horší je, že `os._exit(3/4)`
buffer nevyprázdní, takže **poslední hláška před ukončením („write failed“, „connection … crashed“) se
ztratí**. Na `journalctl | grep 'write failed'` v `checks()` se proto nedá spolehnout. `PYTHONUNBUFFERED`
v unitě nepomůže, protože `-I` proměnné `PYTHON*` ignoruje.

**Změny:**
- `scripts/research/micro_recorder.py` (sha `fdad490b…21aa`, release kopie identická): nová funkce
  `log_line()` = `print(message, flush=True)`, výchozí `log` třídy `Recorder`. Jinak beze změny.
- `deploy_micro_recorder.sh` (sha `8d403e96…e895`):
  - nový pin `SCRIPT_SHA` a nový `PREV_SCRIPT_SHA=b09b31b1…` (rev. 6, právě nainstalovaná);
  - `preflight` rozdělen na `release_checks` (piny, websocket, kompilace, ExecStart/StateDirectory, cesty
    vč. `data_dir_ok`) a `resource_checks` (disk, paměť, PID bota). Chování `preflight` je stejné;
  - **nová fáze `upgrade-check`** (doporučení R7 a auditu výsledku), jen pro čtení, spouští se, dokud běží
    předchozí revize. Ověří:
    - `release_checks`;
    - nainstalovaná unit je skutečný soubor s pinem `UNIT_SHA`, takže ji rollback předchozího release
      odstraní;
    - nainstalovaný sběrač je skutečný soubor s pinem `PREV_SCRIPT_SHA`;
    - služba je `active`;
    - `resource_checks`, které `preflight` při existující unitě nikdy nedošel ověřit.
  - `verify`: `du -sh "$DATA/"`, tedy přes symlink. Dřív vypisoval `0`.
  - Unit beze změny (`35b35cc0…`).
- Testy:
  - `tests/test_micro_recorder.py` (sha `516f7b44…454`, +1: výchozí log volá `flush`);
  - `tests/test_deploy_micro_recorder_script.py` (sha `831a17fd…1701`, +5: `upgrade-check` projde nad
    předchozí revizí bez jakéhokoli zápisu a volání `enable`/`disable`/`daemon-reload`; odmítne jiný
    nainstalovaný sběrač, jinou unit, neaktivní službu a změněný nový release).
  - Lokálně 39 passed, 8 skipped (symlinky), `PROTECTED_SAME`. Server (dočasný adresář, `nobody`, smazán):
    **47 passed**.
  - Mutace: zabito 5/5 (bez kontroly PREV pinu, bez kontroly pinu unity, bez kontroly `active`, bez
    `release_checks` v `upgrade-check`, log bez `flush`).

**Postup upgradu rev. 6 → rev. 8** (poprvé s `upgrade-check` před odinstalací):
1. Nahrát do `/root/micro-recorder-20261127-r8/` sběrač `fdad490b…`, deploy skript `8d403e96…`, unit
   `35b35cc0…` a ověřit 3 hashe.
2. Nový adresář `upgrade-check` → `UPGRADE_CHECK_OK`. Rev. 6 stále běží. Při selhání konec, nic se neodinstaluje.
3. Starý adresář `/root/micro-recorder-20261127/` (skript rev. 7, pin `b09b31b1…`): `rollback` → `ROLLBACK_OK`.
4. Nový adresář `preflight` → `install`.
5. `verify` po 10 min (gaps `start`/`connect public`/`connect market`, `liq_sampled` jen informace). Po ~65 min
   v journalu řádek `[MICRO] messages in the last hour` s počty `public` i `market`. Verify 24 h podle tabulky
   z auditu výsledku.
6. Návrat: `rollback` v novém adresáři → `install` ve starém (rev. 7 skript s rev. 6 sběračem projde přes
   symlink StateDirectory).

### Rev. 8 po review R8 (Codex CHANGES_REQUIRED, `_workspace/2026-11-27_codex_review_micro_recorder_r8.md`)

**Opravy:**
1. **P1, sada pro návrat se neověřovala.** Nový adresář `FALLBACK` (výchozí `/root/micro-recorder-rev6-fallback`,
   přepsatelný jen v test režimu). Obsahuje sběrač rev. 6, unit a deploy skript rev. 8, který se liší jen
   `SCRIPT_SHA=b09b31b1…` (`rev6_fallback/deploy_micro_recorder.sh`). `upgrade-check` volá `fallback_checks`:
   - sběrač v `FALLBACK` = `PREV_SCRIPT_SHA`;
   - unit = `UNIT_SHA`;
   - deploy skript má právě jeden řádek `SCRIPT_SHA`, a to `PREV_SCRIPT_SHA`;
   - bez řádků `SCRIPT_SHA` je bajtově shodný s tímto skriptem (`cmp`), takže pin se nedá zacyklit.
   - Rev. 6 se pak odinstaluje `rollback` z `FALLBACK` (pin `b09b31b1…`), ne skriptem rev. 7.
2. **P1, journal z dřívějších instalací.** `checks()` čte journal jen od mtime souboru unity
   (`stat -c %Y`), který `install` pokaždé umísťuje nově. Restarty po instalaci se počítají, chyby dřívější
   revize ne. Platí i pro návrat, protože ten jde přes rev. 8 skript s pinem rev. 6.
   - **Mutační test navíc odhalil skutečnou dřívější chybu:** `journalctl | grep -q` pod `set -o pipefail`.
     `grep -q` skončí při první shodě, `journalctl` dostane SIGPIPE a roura vrátí 141. `if` je pak nepravdivé
     a **chyba v journalu se přehlédne**, kdykoli za ní následuje další výstup. To platilo ve všech
     dosavadních revizích. Oprava: výstup se nejdřív uloží (`journal="$(…)"`, při selhání `die`) a teprve pak
     se v něm hledá přes `grep -q <<<`.
   - Regresní test: chyba + 3000 dalších řádků. Se starou formou selže, s novou projde.
3. **P2, `.pyc`.** `import websocket` se spouští s `-I -B`. Test obalí `PY` a ověří, že všechna volání
   Pythonu začínají `-I -B`.
4. **Dashboard už předem:** `upgrade-check` vyžaduje HTTP 200, dokud rev. 6 běží. `preflight` beze změny, aby
   selhání po instalaci dál vedlo k rollbacku.
5. Test „bez zápisu“ porovnává jména i SHA-256 obsahu.

**Soubory:**

| Soubor | SHA-256 |
|---|---|
| `scripts/research/micro_recorder.py` = release kopie (beze změny) | `fdad490b…21aa` |
| `deploy_micro_recorder.sh` | `97180eeb589748b8c4747b7c9c4b79a4a6c0863839156d001c0388f3ca02178f` |
| `rev6_fallback/deploy_micro_recorder.sh` | `0f64e008a7f2eae6c7a8b0916631a18a8249e6326e9b4ce1b9d69f50fa085a5a` |
| `rev5_fallback/deploy_micro_recorder.sh` (přegenerován z rev. 8) | `58025e2597b99b1919d52fd9e75ab37896054df853d7433d39295bdff6d50d27` |
| `tests/test_deploy_micro_recorder_script.py` | `1fb1cccb8d1c999da491dad361ce63794d5078dc01729dd5a13bec33c1eb3470` |
| `tests/test_micro_recorder.py` | `516f7b44…454` |

**Testy:**
- server (dočasný adresář, `nobody`, smazán): **59 passed**;
- lokálně 51 passed / 8 skipped (symlinky), `PROTECTED_SAME`;
- **mutace 14/14 zabity**: PREV pin, pin unity, `active`, celé `fallback_checks`, pin sběrače, unity a
  skriptu ve fallbacku, `cmp`, dashboard předem, journal bez `--since`, roura `grep -q`, import bez `-B`, bez
  `release_checks`, log bez `flush`.

**Postup upgradu rev. 6 → rev. 8 (nahrazuje předchozí):**
1. Nahrát a ověřit hashe:
   - `/root/micro-recorder-20261127-r8/`: `fdad490b…`, `97180eeb…`, `35b35cc0…`;
   - `/root/micro-recorder-rev6-fallback/`: sběrač `b09b31b1…` (kopie z `/root/micro-recorder-20261127/`),
     unit `35b35cc0…`, skript `0f64e008…`.
2. `/root/micro-recorder-20261127-r8`: `upgrade-check` → `UPGRADE_CHECK_OK`. Rev. 6 běží. Při selhání konec.
3. `/root/micro-recorder-rev6-fallback`: `rollback` → `ROLLBACK_OK`.
4. `/root/micro-recorder-20261127-r8`: `preflight` → `install`.
5. `verify` po 10 min. `start` a `connect public`/`connect market` musí být z nového běhu (nový pid) a přírůstek
   knihy po startu. Po ~65 min v journalu `[MICRO] messages in the last hour` (klíč `market` může při nule
   chybět).
6. Návrat: r8 `rollback` → fallback `preflight` + `install`.

### Rev. 8 po re-review R8b (Codex CHANGES_REQUIRED, `_workspace/2026-11-27_codex_rereview_micro_recorder_r8b.md`)

**Nový provozní nález (2026-11-27 ~14:37 UTC, jen čtení):** journal serveru je **jen v paměti**
(`/run/log/journal`, `RuntimeMaxUse=100M` v `journald.conf.d/90-size-limit.conf`). Bot do něj zapisuje
**~17 300 řádků za minutu** (`[BULL_EDGE_DIAG]` atd.), takže journal sahá jen **~4 minuty zpět** (head 14:32:58,
tail 14:36:39). Pro sběrač to znamená:
- kontrola chyb v `checks()` vidí jen čerstvé minuty. Při `install` (120 s) stačí, u pozdějšího `verify` je
  prakticky slepá;
- hodinový log počtů zpráv by se z journalu ztratil. **Počty se proto nově ukládají do dat** jako řádek
  `gaps` s `kind=msgs_hour` a `detail={"market": N, "public": M}`. Oba klíče jsou vždy přítomné, 0 = ticho;
- výpadky ani restarty sběrače se z journalu zpětně zjistit nedají. Platné důkazy jsou `gaps` (`start`,
  `connect`/`disconnect`, `msgs_hour`), časy v `book` a `NRestarts`.
- Bot a journald zůstávají beze změny (měřicí okno do 2. 12.). Nález se týká provozu obecně, i kontrol typu
  `journalctl | grep PAPER_ENTRY`, a patří do práce po okně.

**Opravy podle R8b:**
1. **P1, fallback musí přežít odinstalaci:** všechny tři soubory fallbacku musí být běžné soubory (`-f`, ne
   `-L`) na cestě bez symlinků (`no_symlink_path`). Odkaz na instalovanou unit nebo sběrač se odmítne,
   dokud rev. 6 běží.
2. **Porovnání skriptu zachová pořadí řádků:** `sed` vrátí ve fallbacku jen hodnotu pinu na `SCRIPT_SHA` této
   revize, pak bajtový `cmp` s tímto skriptem. Přesunutý řádek neprojde.
3. **`grep` fail-closed:** 0 = chyba v journalu, 1 = čisto, jiný kód = `die`. Selhání `journalctl` = `die`.
   Netestovaná zůstává jen větev rc ≥ 2, kterou je těžké simulovat.
4. **Hranice journalu s nanosekundami:** `date -r UNIT_PATH +%s.%N` a `journalctl --since @<s.ns>`.
   Na serveru ověřeno, že systemd 255 zlomky přijímá: s `@…​.5` vrátil první záznam `….507734`.
5. **Sběrač** (`ff52cab5…a499a`): nová funkce `hourly_stats()` (log + řádek `msgs_hour`), vyčleněná z
   `run()` a testovaná.
6. **Postup** doplněn o větve a o 24h kontrolu (níže).

**Testy** (`tests/test_deploy_micro_recorder_script.py` `d1616f9c…f0`, `tests/test_micro_recorder.py`
`fb995ae5…fb82`):
- nové: fallback soubor jako symlink na instalovanou unit; celý průchod `upgrade-check` → fallback
  `rollback` → `install` rev. 8 → `rollback` → fallback `install` (obnoví přesně předchozí bajty); hranice
  journalu ve `verify` (stejná sekunda před a po, chyba po restartu téže instalace, selhání `journalctl`);
  `msgs_hour` v gaps.
- Stub `journalctl` porovnává zlomky sekund. Stub `systemctl enable` po `disable` vrací `active`.
- Výsledky: server (dočasný adresář, `nobody`, smazán) **66 passed**; lokálně 57 passed / 9 skipped
  (symlinky), `PROTECTED_SAME`.
- **Mutace 18/18 zabity**: předchozích 14 + fallback symlink, journal jen celé sekundy, ignorované selhání
  `journalctl`, `msgs_hour` neukládán.

| Soubor | SHA-256 |
|---|---|
| `scripts/research/micro_recorder.py` = release kopie | `ff52cab59451153bc1f6c5fadb517c5ca7ae4196deac7dce07c291e25b8a499a` |
| `deploy_micro_recorder.sh` | `2ed95ece25fd29c4a19c0ff7cb3e9b47f54db432fd4b7c3925a7aa902e4b370c` |
| `rev6_fallback/deploy_micro_recorder.sh` | `5d7d44afe1a67bf0cb13fb4d9d0377fe2ad9b6b92b76516053e1e076e471b263` |
| `rev5_fallback/deploy_micro_recorder.sh` | `884c383e7248b50c4066054c2f8c8e0328f5f68930b7abd6d49a67635857d9a7` |
| unit (beze změny) | `35b35cc039cdb7e1fb007548bfa2f75f4e35f5e366ea419fe2eb20ff9f40d0a8` |

**Postup upgradu rev. 6 → rev. 8 (platný, nahrazuje oba předchozí):**
1. Nahrát a ověřit SHA-256:
   - `/root/micro-recorder-20261127-r8/`: sběrač `ff52cab5…`, skript `2ed95ece…`, unit `35b35cc0…`;
   - `/root/micro-recorder-rev6-fallback/` (nový adresář, běžné soubory, žádné odkazy): sběrač `b09b31b1…`
     (kopie `cp` z `/root/micro-recorder-20261127/`), unit `35b35cc0…`, skript `5d7d44af…`.
2. r8: `upgrade-check` → `UPGRADE_CHECK_OK`. Rev. 6 běží. **Při selhání konec, nic se nezastavuje.**
3. Fallback: `rollback` → `ROLLBACK_OK`. Zapsat čas přechodu (UTC).
4. r8: `preflight` → `install`.
   - **Selže `preflight`:** nic se neinstalovalo. Ověřit, že unit i `/opt/cryptomaster-micro/micro_recorder.py`
     neexistují, a rovnou fallback `preflight` + `install`.
   - **Selže `install`:** automatický úklid vlastních souborů. Ověřit prázdné cíle, pak fallback `preflight`
     + `install`. Ruční r8 `rollback` jen tehdy, když rev. 8 opravdu zůstala nainstalovaná.
5. `verify` po 10 min. Nový pid v `start`, `connect public` i `connect market` z nového běhu, přírůstek
   `book` po startu, `du` bez nuly. Po ~65 min řádek `msgs_hour` v `gaps` s oběma klíči.
6. Návrat kdykoli později: r8 `rollback` → fallback `preflight` + `install`.
7. **Verify 24 h:** 2026-11-28 ~14:00 UTC pro rev. 6, nebo 24 h od přechodu na rev. 8. Okno [přechod,
   přechod + 24 h) podle tabulky z auditu výsledku: kniha po symbolech (unikátní sekundy, nejdelší mezera,
   přes půlnoc), `liq_sampled` po hodinách vůči `msgs_hour`, gaps, `NRestarts`, paměť, CPU, PID bota,
   dashboard, disk. Čas přechodu mezi revizemi je v datech viditelný jako `start` (nový pid).

### Rev. 8 po re-review R8c (Codex CHANGES_REQUIRED, `_workspace/2026-11-27_codex_rereview_micro_recorder_r8c.md`)

**Opravy:**
1. **Souběh v hodinových počtech** (Codex reprodukoval falešné `market=0`). Nová třída `MessageCounts`:
   - `add()` a `take()` (atomická výměna slovníku) běží pod vlastním zámkem;
   - log a řádek `msgs_hour` vznikají až mimo zámek;
   - `hourly_stats()` se volá **před** `flush()`, takže řádek se zapíše ve stejném průchodu.
   - Test pustí 200 000 přírůstků z druhého vlákna proti opakovanému `take()` a součet musí sedět přesně.
     Na verzi bez zámku selhal 3× ze 3.
2. **Soubory nové sady** musí být běžné soubory na cestě bez symlinků (`release_checks`, platí i pro
   `preflight`). Test: unit nové sady jako odkaz na instalovanou unit se odmítne, dokud rev. 6 běží.
3. **Journal:** hledání přímo v Bashi (`[[ "$journal" == *Traceback* || … *"write failed"* ]]`). Žádná roura,
   here-string ani návratový kód `grep`, který by šel špatně vyložit.
4. **`verify` dokládá aktuální běh a čte data streamovaně:**
   - vyžaduje značku `start pid=<MainPID služby>`, hledá ji od nejnovějšího dne zpět;
   - vyžaduje aktuální knihu, která má aspoň jeden řádek s `ts_s` ≥ tímto startem;
   - řádky čte postupně. Dřívější `list(csv.DictReader)` by u plného dne podle Codexu potřeboval ~0,8 GB mimo
     limit služby;
   - na serveru ověřeno, že `MainPID` = pid ve značce `start` (2041483).
   - Testy: OK, chybějící start pro běžící pid, žádná kniha od startu, start v souboru předchozího dne.
5. **Nízké místo na disku:** pod 5 GiB se nezapisuje ani `gaps`. Řádky zůstanou ve frontě a při restartu
   se mohou ztratit. Je to vědomé omezení. **Pravidla pro výzkum:**
   - `kind=msgs_hour` se při výpočtu mezer ignoruje;
   - chybějící souhrn = chybějící důkaz, ne ticho;
   - `liq_sampled` se porovnává s intervaly daného běhu podle časů souhrnů a značek `start`, protože
     intervaly nejsou zarovnané na celé hodiny UTC;
   - rev. 6 žádné `msgs_hour` nemá;
   - duplicitní (`symbol`, `ts_s`) se deduplikují (verify 24 h: 19–26 za den na symbol).

**Doplněk postupu** (k „Postup upgradu rev. 6 → rev. 8 (platný…)“):
- Po každém `rollback` zkontrolovat `WARN` ve výstupu, stav služby a obě cílové cesty. `remove_pinned()`
  cizí soubor ponechá a `ROLLBACK_OK` přesto vypíše. **Při nesouladu se postup zastaví** a jde ke Codexu.
- Zapsat zvlášť čas zastavení rev. 6 (`ROLLBACK_OK`) a čas `start` rev. 8. 24h okno nové revize se počítá
  od `start`.
- Verify 24 h rev. 6 už proběhlo, zpětně 2026-11-30, viz `docs/OPERATING_STATE.md`.

**Soubory:**

| Soubor | SHA-256 |
|---|---|
| `scripts/research/micro_recorder.py` = release kopie | `2c899fec29461f50285ac041e29b57d10293456e0a83f04333e9f8c9a96923ea` |
| `deploy_micro_recorder.sh` | `757713565ee2d16f3d0e409bf960bcebda4681c5c7d1b2c013f454c0ac8149a2` |
| `rev6_fallback/deploy_micro_recorder.sh` | `1d50edc7f3dce8fd7ddf7c5bf44b4d6efdbde4470cbb6fa492a86b9d254717e1` |
| `rev5_fallback/deploy_micro_recorder.sh` | `fe3e2e596d7bacca2a71e81842763ab558faddd2884832b71a07a03964be210f` |
| `tests/test_micro_recorder.py` | `0bc3f19431dd5ea356e8f9d29434e2f7b50c047edbd1dd0e0d5ad62ee62e850b` |
| `tests/test_deploy_micro_recorder_script.py` | `950b4908121062cdad67521dbcb69ea5782b9104832b2c3cf68d9dc496b34d2d` |

V postupu platí nové hashe: sběrač `2c899fec…`, skript `75771356…` a fallback skript `1d50edc7…`.

**Testy:** server (dočasný adresář, `nobody`, smazán) **71 passed**; lokálně 61 passed / 10 skipped
(symlinky), `PROTECTED_SAME`. **Mutace 23/23 zabity**: předchozích 18 bez roury `grep -q` + symlink v nové
sadě, vypnuté hledání v journalu, nehledání `Traceback`, `verify` ignoruje pid, `verify` ignoruje přírůstek od
startu, čítač bez zámku.

### Rev. 8 po re-review R8d (Codex CHANGES_REQUIRED, `_workspace/2026-11-30_codex_rereview_micro_recorder_r8d.md`)

**Oprava `verify`: data se váží na konkrétní spuštění služby, ne jen na číslo PID** (to se může znovu přidělit):
- `run_identity()` = `MainPID` + `ExecMainStartTimestamp` z `systemctl show --timestamp=us+utc` (v `LC_ALL=C`,
  přesnost µs, např. `Fri 2026-11-27 13:51:53.126890 UTC`).
- Python vezme **nejnovější** značku `start` vůbec (od nejnovějšího dne, v něm nejvyšší `ts_ms`). Ta musí mít
  `pid=<MainPID>` a `ts_ms ≥ systemd start` (v ms). Novější značka jiného procesu i starší značka téhož PID
  vedou k odmítnutí.
- Přírůstek knihy od této značky (beze změny).
- **Těsně před `VERIFY_OK`** se znovu ověří `is-active` a stejná identita. Změna instance během čtení =
  `die`.
- Ověřeno na živých datech (jen čtení, 2026-11-30): identita `2041483 2026-11-27 13:51:53.126890`, značka
  `1795787513555` (0,43 s po startu podle systemd), `since_start` 190 765, RSS kontroly 15 MB, 1,2 s.
- Regrese: OK; start jiného PID; novější start jiného PID (Codexův případ znovu přiděleného PID); značka
  téhož PID starší než start podle systemd; žádná kniha od startu; změna instance během čtení (stub vrátí
  při druhém dotazu jiný PID). Žádný z těchto případů nesmí vypsat `VERIFY_OK`.

**Soubory:**

| Soubor | SHA-256 |
|---|---|
| `scripts/research/micro_recorder.py` = release kopie (beze změny od R8c) | `2c899fec29461f50285ac041e29b57d10293456e0a83f04333e9f8c9a96923ea` |
| `deploy_micro_recorder.sh` | `0471f41749ec54929947e25b097f6a81edfb6c64f69e690110d2fa11bc2ec82e` |
| `rev6_fallback/deploy_micro_recorder.sh` | `1a0d0d1461d4fd6d38e9a6661e18cbf988dfc1b43e2a9ffe3df9c1e3af57e153` |
| `rev5_fallback/deploy_micro_recorder.sh` | `d4798d9fc60bfba6460fbf0825ea2bbda203211f95298e1b7e4a4cc6ab09023e` |
| `tests/test_micro_recorder.py` (beze změny) | `0bc3f19431dd5ea356e8f9d29434e2f7b50c047edbd1dd0e0d5ad62ee62e850b` |
| `tests/test_deploy_micro_recorder_script.py` | `087e56fc7295b9bc9a9b6313306afd6ff01be3d7682e99f970afe867cc2a1ef0` |

V postupu platí: sběrač `2c899fec…`, skript `0471f417…`, fallback skript `1a0d0d14…`.

**Testy:** server (dočasný adresář, `nobody`, smazán) **74 passed**. **Mutace 26/26 zabity**: předchozích 23
+ ignorovaný start podle systemd, první místo nejnovější značky, chybějící závěrečná kontrola identity
(mutace „ignoruje pid“ je přepsaná na novou podmínku).

**K postupu (R8d bod 3):** čas zastavení rev. 6 = okamžik `disable --now` uvnitř fallback `rollback`, ne pozdější
výpis `ROLLBACK_OK`. Zapíše se čas těsně před spuštěním `rollback` a poslední řádek knihy rev. 6.

### Rev. 8 po re-review R8e (Codex CHANGES_REQUIRED, `_workspace/2026-11-30_codex_rereview_micro_recorder_r8e.md`)

**Oprava `verify`: nové řádky knihy musí prokazatelně přibýt během ověřovaného běhu.** Čas v knize je burzovní
(`E`) a neříká, kdo řádek zapsal.
- `book_end()` = (nejnovější denní soubor knihy, počet čitelných řádků v něm), čteno postupně.
- `verify`:
  1. ověří identitu a nejnovější značku `start`;
  2. vezme `book_end`, čeká `GROWTH_WAIT` = 75 s, tedy víc než jeden flush sběrače (60 s);
  3. ověří stejnou instanci a znovu vezme `book_end`;
  4. projde jen tehdy, když ve stejném souboru přibyly řádky, nebo vznikl novější denní soubor s ≥ 1 řádkem
     (přechod přes půlnoc).
  - Kontrola času v knize vůči značce je zrušená.
- **Identita jedním voláním:** `systemctl show -p ActiveState -p MainPID -p ExecMainStartTimestamp
  --timestamp=us+utc`, parsování nezávislé na pořadí. Vyžaduje `ActiveState=active`. Selhání `systemctl` =
  neúspěch.
- `du` se spouští **před** poslední kontrolou identity, ta je posledním příkazem před `VERIFY_OK`.
- `GROWTH_WAIT` lze přepsat jen v test režimu (`OVERRIDABLE`).
- **Živá zkouška** (jen čtení, 2026-11-30, rev. 6): systemd vypisuje vlastnosti v pořadí MainPID,
  ExecMainStartTimestamp, ActiveState. Identita `2041483 2026-11-27 13:51:53.126890`, kniha
  `2026-11-30.csv.gz` 197 919 → 198 339 řádků za 75 s (+420 = 7 symbolů × 60 s). `LIVE_DRY_RUN_OK`.
- **Regrese (8 případů `verify`):**
  - OK;
  - půlnoc (nový denní soubor);
  - start jiného PID;
  - novější start jiného PID;
  - značka téhož PID starší než start podle systemd;
  - **kniha předchozí instance s burzovním časem po značce, ale bez přírůstku** (Codexova tabulka);
  - změna PID během čekání;
  - **stejný PID, ale jiný `ExecMainStartTimestamp`**.
  - Stub `sleep` nasimuluje zápis gzip členu, stub `systemctl show` čte PID a start z front.

**Soubory:**

| Soubor | SHA-256 |
|---|---|
| `scripts/research/micro_recorder.py` = release kopie (beze změny) | `2c899fec29461f50285ac041e29b57d10293456e0a83f04333e9f8c9a96923ea` |
| `deploy_micro_recorder.sh` | `be42361975849695ee4db13a42f2044650992027c6388c34b4cb4fadfd72a38f` |
| `rev6_fallback/deploy_micro_recorder.sh` | `ed10bcad20556135b5e99fc7c7747445811d9d1948b974a2cdb435c31f6728d9` |
| `rev5_fallback/deploy_micro_recorder.sh` | `c31a1e9b59d2da774a7d5f252010c40ff3852e12712e8f165c5917ded4192174` |
| `tests/test_micro_recorder.py` (beze změny) | `0bc3f19431dd5ea356e8f9d29434e2f7b50c047edbd1dd0e0d5ad62ee62e850b` |
| `tests/test_deploy_micro_recorder_script.py` | `3c7bfb19b8f5649132d4f31be208e0aa5fe7e0a70aea20837f99d7c9a5a4777f` |

V postupu platí: sběrač `2c899fec…`, skript `be423619…`, fallback skript `ed10bcad…`. `verify` teď trvá ~80 s.

**Testy:** server (dočasný adresář, `nobody`, smazán) **76 passed**; lokálně 66 passed / 10 skipped
(symlinky), `PROTECTED_SAME`.
**Mutace 30/30 zabity:** předchozích 26 bez dvou zastaralých + `same_instance` vždy pravda, identita bez
`ActiveState`, identita bez času spuštění, bez kontroly přírůstku, bez kontroly po čekání, bez závěrečné
kontroly.

### Rev. 8 po re-review R8f (Codex CHANGES_REQUIRED, `_workspace/2026-11-30_codex_rereview_micro_recorder_r8f.md`)

Codex potvrdil opravu R8e (přírůstek knihy). Blokující byla jen **chybějící regrese pro závěrečnou kontrolu
identity**. Moje dřívější mutace „bez závěrečné kontroly“ ve skutečnosti zachytil jen statický test bajtové
shody s fallbacky, žádný test chování.

**Změny (jen testy, skripty beze změny: deploy `be423619…`, fallback `ed10bcad…`, sběrač `2c899fec…`):**
- Stub `du` umí při svém běhu změnit čas spuštění služby (stejný PID) nebo `ActiveState`.
- Nové případy `verify`:
  - `restart_during_du` (stejný PID, nový `ExecMainStartTimestamp`);
  - `stopped_during_du` (`ActiveState=inactive`).
  - Oba skončí `recorder instance changed during verify` bez `VERIFY_OK`. Celkem 10 případů `verify`.
- **Mutační běh jen s testy chování:** statické testy shody (`fallback_scripts_differ`, `pins_match`) jsou
  vyloučené a u každé mutace je vypsán test, který ji zachytil.
  - Zabito 30 z 31, například:
    - `verify_no_final_recheck` → `restart_during_du`, `stopped_during_du`;
    - nová `verify_final_recheck_before_du` → oba případy;
    - `identity_ignores_active_state` → `stopped_during_du`;
    - `verify_no_growth_check` → `book_of_previous_instance`.
  - **Přežila `verify_no_recheck_after_wait`, ekvivalentní mutace.** Identita služby je po změně
    nevratná (restart = nový čas spuštění), takže každou změnu během čekání zachytí i závěrečná kontrola.
    Kontrola po čekání zůstává, aby se selhalo dřív.
- `tests/test_deploy_micro_recorder_script.py` sha `4a4514c5dec7a524d05e31e7c9cf02f2c16e60c63e4656b1d764d88b68c38015`.
- Server (dočasný adresář, `nobody`, smazán) **78 passed**.

### Rev. 8 po re-review R8g (Codex CHANGES_REQUIRED, `_workspace/2026-11-30_codex_rereview_micro_recorder_r8g.md`)

Codex správně ukázal, že `verify_no_recheck_after_wait` **není ekvivalentní**. Když `systemctl show` po
čekání dočasně selže a služba je dál stejná, HEAD skončí chybou, ale mutace by vydala `VERIFY_OK`.

- Nový případ `identity_unreadable_after_wait`: stub `sleep` zapne selhání dotazu na identitu, stub `du` ho
  zruší a kniha roste. Na HEAD skončí odmítnutím bez `VERIFY_OK` a zachytí tuto mutaci. Selhání je vázané na
  fázi (čekání → `du`), ne na číslo volání.
- Skripty jsou beze změny (deploy `be423619…`, fallbacky `ed10bcad…`/`c31a1e9b…`, sběrač `2c899fec…`).
  `tests/test_deploy_micro_recorder_script.py` sha `2b64dc9f3a5d92ecd02597b1a0fd85e8abc33fd961d566ac425d93a198cc761d`.
- **Úplný výpis serverového běhu** (hashe, 79 passed, všech 31 mutací s názvem testu, který je zachytil, úklid):
  `_workspace/2026-11-30_micro_recorder_r8_mutation_run.txt`. **31/31 zabito, žádná nepřežila.**

### Nasazení rev. 8 (2026-11-30, Codex APPROVE_TO_DEPLOY R8h)

Upgrade-check proběhl v 08:23:39, zastavení rev. 6 v 08:23:49.33 a start rev. 8 v 08:23:51.03 UTC (pid 3912385).
`VERIFY_OK` v 08:33. Podrobnosti jsou v `docs/OPERATING_STATE.md`. **Nález: chybí flush při SIGTERM**, takže
mezera v knize při přechodu byla 44 s, přestože služba stála 2 s. Kandidát pro další revizi: obsluha SIGTERM,
která před ukončením zavolá `rec.flush()`.
