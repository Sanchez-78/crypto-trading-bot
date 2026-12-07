CHANGES_REQUIRED

**Stav vad 1–8**

1. Částečně
2. Částečně
3. Částečně
4. Částečně
5. Částečně
6. Částečně
7. Částečně
8. Neopraveno

**Blokující nálezy**

1. `pdj_e2.py:127–134,198,647–650,702–713` — Pád po `+io` před spuštěním janitoru ponechá změněný kořen. Při pozdějším pádu se zámek uvolní před úklidem a janitor může vypnout `io` dalšímu běhu. Ani zjištěné selhání úklidu nezmění `E2_PASS`. Spustit janitor před první mutací, sdílet s ním zámek až do potvrzeného úklidu skupiny, řadiče a pracovního adresáře. Verdikt uzavřít až potom.

2. `pdj_e2.py:319–321,74–76,401–402` — Orchestrátor při chybě načte celý log mimo paměťový limit, přestože potřebuje posledních 600 znaků. Hashování celé 40minutové nahrávky zase může vyčerpat 512MiB limit kroku. Konec logu číst omezeným rozsahem a SHA-256 počítat po blocích.

3. `pdj_e2.py:147–152,288–315,688` — Nečitelné `memory.events` se vyhodnotí jako nulové čítače. Událost v závěru posledního kroku může projít, protože po jeho ukončení se kontroluje jen watcher. Vyžadovat všechny čítače při startu i během běhu a provést úplnou kontrolu před každým krokem i po něm.

4. `pdj_e2.py:454–460,657–662` — Přemontování `/` pouze pro čtení ponechá samostatné podřízené mounty včetně `/sys/fs/cgroup` s původními právy. Hash se navíc ověřuje před dalším otevřením manifestu ke kopírování. Ověřit soukromou kopii manifestu a před importem ověřit izolaci všech mountů, s jedinou zapisovatelnou hostitelskou cestou v adresáři běhu.

5. `pdj_e2_replay.py:53–65,201–205`, `pdj_e2.py:319–321,673–676` — Replay zahazuje neplatné kotace, ignoruje `seq` a očekávaný počet odvodí až po filtraci. Zkrácený vstup projde jednostrannou kontrolou času. Ověřit souvislou sekvenci, hodnoty, délku a počet zpráv každého prefixu přímo proti capture. Výpadek capture bez porušení stop pravidla vrátit jako `NOT_RUN`.

6. `pdj_e2.py:503–510,545–553,586–595` — Stav vzniká i po neúspěšném prvním close. Close dokončený po posledním exportu se započítá do frekvence a návratový kód writeru se ignoruje. Vyžadovat první potvrzený close, počítat potvrzení podle monotónních časů uvnitř exportního okna a ověřit čisté ukončení writeru.

7. `pdj_e2_replay.py:108–124,141–149,267–282` — Při ×1 vznikne první otevření přibližně v 540. sekundě a plánovaný close až po konci 600sekundového běhu. Projekce tak může použít nedokončenou cestu. Vyžadovat dokončené reprezentativní cesty a zahrnout jejich indexy. Checkpoint měří velikost až po `TRUNCATE`, kdy už špička souběžné DB a WAL pominula. Změřit velikost po dokončeném checkpointu ještě před zkrácením WAL a ověřit skutečně změněné stránky místo počtu ID.

8. `pdj_e2.py:461–464,624–627,722–725`, `pdj_e2_replay.py:203–225` — Žádný režim nevytváří `dispatch_bounded`, takže všechny tři ochranné zkoušky vždy selžou. Samotný drop přitom může zakrýt chybějící očekávané zastavení workeru či writeru. Vyhodnotit latenci podle schválené meze a pro každý režim ověřit očekávanou reakci a důvod. Nenulový návratový kód vnitřního replay nebo chybějící výsledek musí ihned ukončit krok.