Nezávislý druhý názor Gemini (bez přístupu k repu; neověřitelné detaily kódu jsou označeny `NEJISTE`).

## 1. `STONKFLY_OBNOVA`

**Shoda s Codexem: po read-only diagnostice provést jeden řízený restart `cryptomaster` v režimu PAPER při 0 otevřených pozicích.**

- **(a) Obnova a dopad:** Protože `src/services/stonkfly/` nelze upravovat a pojistka drží `circuit=open` bez automatického resetu, je jediným čistým způsobem obnovy restart služby `cryptomaster` v PAPER. Restart vytvoří krátkou mezeru v ticích a vstupech. Dopad na učební data minimalizujete vyčkáním na **0 otevřených PAPER pozic** (zabrání uzavření zestárlých pozic při startu – přesná logika obnovy pozic v kódu je bez přístupu k repu `NEJISTE`).
- **(b) Diagnostika příčiny timeoutu (před restartem):**
  1. Read-only projít syslog (včetně `.gz` rotací) a kernel/dmesg logy kolem **2026-12-11 17:40–17:50 UTC** (OOM, CPU throttling, I/O čekání, chyby SQLite).
  2. Zkontrolovat velikost `-wal`/`-shm` u `shadow_excursion.sqlite` a přes `mode=ro` + `query_only` ověřit poslední záznamy.
  3. **Souvislost s 12,5 GB DB:** `NEJISTE`. Dle `verify_24h.md` roste DB jen o ~13 MB/den (~54 kB/pozorování), nejde tedy o náhlý nárůst dat. Pokud však worker před odpovědí synchronně dělá i checkpoint (`NEJISTE`, dle Codexu `runtime.py:101`), může občasný WAL checkpoint/I/O špička na 12,5GB souboru timeout spustit.
- **(c) Samoobnova mimo hashovaný adresář:** Konceptuálně souhlas (omezený počet pokusů s odstupem např. 15 min, pak alarm a ruční zásah). Bez znalosti rozhraní mimo `src/services/stonkfly/` je však `NEJISTE`, zda lze bezpečně odpojit starý worker a obnovit `initialize()` zvenčí, aniž by vznikly duplicitní odběry ticků nebo visící vlákna. Nutné samostatné review kódu.

## 2. `OBJEM`

**Shoda na jediném samostatném kroku po stabilizaci Stonkfly: `PAPER_PROBE_SYMBOL_COOLDOWN_S=60` (CONTROL=1).**

- **Proč ne ostatní páky:** Limity `HOURLY=30`, `DAILY=480` ani `MAX_OPEN=100` podle `verify_24h.md` nebrzdí (304 obchodů/den < 480, bez hlášek `max_open`). Jejich zvýšení objem nezvedne.
- **Rozdíl oproti snížení `PAPER_PROBE_MIN_NET_BPS`:** Nižší práh čisté hodnoty **mění složení vzorku** (pouští kandidáty s horší očekávanou kvalitou/EV). Navíc z příloh nelze určit, kolik kandidátů padá přímo na `MIN_NET_BPS` vs. `weak_ev/weak_score` (`NEJISTE`). Naproti tomu snížení cooldownu 180→60 s nemění vstupní kvalitu signálu, ale **zvyšuje časovou autokorelaci** (opakované vstupy na témže symbolu po 1–3 min).
- **Kritérium ověření:** Srovnat 24 h při 180 s s 24 h při 60 s. Úspěch = **≥ +10 % unikátních vstupů P0.8+ na 100 dokončených ticků**, `interrupted=0`, p99 latence ticku nejvýše +10 % a povinně vykázat **koncentraci podle symbolů** (pro korekci efektivní velikosti vzorku). Při nesplnění vrátit `180`.

## 3. `FIRESTORE_TYPEERROR`

Přesné umístění zápisu v `src/services/trade_executor.py` nemohu bez repa ověřit (`NEJISTE`), návrh Codexu izolovat rekurzivní převod `dataclass` / `dict` / `list` / `tuple` / `np.bool_` / `np.integer` / `np.floating` výhradně na hranici `.add(_firestore_value(paper_record))` je ale architektonicky správný (neovlivní lokální SQLite ani učení).

- **Doplňující připomínka ke kódu:** Pokud by `TrendFeatures` nebo jiný vnořený záznam někdy obsahoval `np.ndarray` nebo ne-primitivní typ (`NEJISTE`), je vhodné ošetřit i `np.ndarray` → `value.tolist()`.
- **Test a kvóta:** Souhlas s testem s mockem Firestore (ověřit přesné vestavěné Python typy a zachování lokálních objektů). Nárůst **+180 zápisů/den** představuje **0,9 %** z limitu 20 000/den – nízké riziko za předpokladu, že neexistují skryté opakovací smyčky zápisů. Celkovou denní spotřebu všech kolekcí ve Firestore z příloh neznám (`NEJISTE`), proto před nasazením zkontrolovat rezervu a 24 h po nasazení ověřit kvótu i nulový počet `TRADES_PAPER_WRITE_FAILED`.

## 4. `STONKFLY_TEST`

**Ano, preregistraci uzamknout už nyní** (před sběrem nových dat po restartu, aby nedošlo k dodatečné úpravě parametrů).

- Při ~2,2 tagovaných BTC obchodech/h (08:05–17:47: 21 obchodů za ~9,7 h) se hranice 500 obchodů a 100 párů naplní dříve (~10 dnů), takže omezujícím prahem správně zůstává **≥20 UTC dnů** (chrání před vyhodnocením z mála tržních režimů).
- Protože 18 z 21 tagovaných obchodů mělo stáří páru >60 s (medián 240 s), je povinné rozdělení podle pásem stáří (`≤10`, `>10–60`, `>60–1800 s`) klíčové.
- **Drobný návrh zpřesnění do textu Codexu:** Uvést pravidlo pro dny s extrémně nízkým počtem uzavřených BTC obchodů (např. minimum obchodů v testovacím UTC dnu, aby denní Spearmanova korelace nebyla nedefinovaná při konstantní predikci nebo <3 obchodech) a jednoznačné číselné kritérium `GO` vs `STOP` (např. dolní mez 95% CI ΔIC > 0).

## 5. `LOGY`

**Do logování v kódu teď nezasahovat.** Denní `.gz` archivy mají jen **109–165 MB** (3 GB/den je nekomprimovaný tok před rotací) a volných je **14 GB** (61 % využito).

- **Minimální krok dnes:** Read-only ověřit konfiguraci a stav `logrotate` (zda rotace a komprese běží včas, jaká je retence a zda nekomprimovaný syslog před rotací nepřekročí volné místo). Pokud `logrotate` funguje a drží rozumnou retenci, stačí monitoring volného místa. Při jakémkoli zásahu zachovat logy z **2026-12-11 17:40–17:50 UTC** pro diagnostiku Stonkfly.

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI
2026-12-14 · Gemini · Shoda s Codexem: read-only diagnostika timeoutu 17:47 a řízený PAPER restart při 0 pozicích, pak samostatně `PAPER_PROBE_SYMBOL_COOLDOWN_S=60` (sledovat koncentraci symbolů).
2026-12-14 · Gemini · Souhlas s izolací `_firestore_value` u `.add()` (+0,9 % kvóty, ověřit celkovou spotřebu) a uzamčením preregistrace Stonkfly ≥500/≥100/≥20 d (upřesnit min. obchodů/den a práh GO).
2026-12-14 · Gemini · Do logování v kódu nezasahovat (`.gz` jen 109–165 MB/den, 14 GB volných); ověřit funkci `logrotate` a zachovat logy z 11. 12. 17:40–17:50 UTC.