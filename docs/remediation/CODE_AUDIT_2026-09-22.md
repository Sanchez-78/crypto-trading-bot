# Audit a sjednocení CryptoMaster — 22. 9. 2026

Stav: lokální pracovní změny, bez nasazení na server. Výkonnostní cíl **WR > 50 % a kladné čisté P/L zatím není prokázán**. Testy kódu nejsou důkaz ziskovosti.

## Změřené výsledky

Read-only SSH audit serveru `78.47.2.198`, snapshot z 21. 9. 2026 přibližně 07:01 UTC. Server běžel v `paper_train`, `ENABLE_REAL_ORDERS=false`, `LIVE_TRADING_CONFIRMED=false`. Serverový commit `f3967fe8`; lokální základ `d14bddb` s dřívějšími necommitnutými změnami. Běžící služba používá `/opt/cryptomaster/start.py`.

| Období | Uzavřené obchody | WR včetně FLAT ve jmenovateli | Čisté P/L USD | Profit factor |
|---|---:|---:|---:|---:|
| Celá serverová historie | 25 876 | 28,76 % | −67,461629 | 0,8053 |
| Posledních 7 dní | 4 369 | 31,63 % | −17,163945 | 0,7783 |
| Posledních 24 hodin | 627 | 29,03 % | −5,014543 | 0,5157 |
| Posledních 100 obchodů | 100 | 25,00 % | −1,114955 | 0,3005 |

Za 7 dní bylo 3 361 TIMEOUT, 722 SL a 286 TP. SL přinesly −54,2174 USD, TP +21,83944 USD a TIMEOUT +15,214015 USD. Větev `PAPER_STARVATION_DISCOVERY` vytvořila 3 382 obchodů s WR 29,69 % a P/L −8,939175 USD. Ani `A_STRICT_TAKE` nebyla zisková: 635 obchodů, WR 38,58 %, P/L −2,874813 USD. Samotné vypnutí discovery proto není důkaz dosažení cíle.

Průměrný hrubý pohyb za 7 dní byl přibližně 0,00666 procentního bodu na obchod, zatímco modelované náklady 0,04000 procentního bodu. Jde o nevážené průměry; dolarové P/L zahrnuje rozdílné velikosti pozic. Všechny tři hlavní symboly ADA/SOL/ETH měly v tomto okně záporné čisté P/L.

Lokální `cache.sqlite` obsahovala syntetické časy z roku 1970 a neúplné částky USD. Nesmí sloužit jako doklad ziskovosti. Serverový sloupec `source` byl prázdný; atribuce byla provedena přes `paper_source`, `learning_source` a bucket.

Zdrojová evidence: `_workspace/server_audit_20260921.json`, `_workspace/server_forensics_20260921.json`, read-only skript `_workspace/read_server_audit_20260921.py`. Tyto soubory obsahují agregace a vybraná provozní nastavení, nikoli obchodní klíče.

## Provedené opravy

- Odstraněny náhradní vstupy z odmítacích větví RDE a exekutoru. `signal_created` dostává přijaté rozhodnutí; zamítnutí jde do `signal_rejected` pro pozorování. Handler paper exekutoru už signál znovu neotevírá. `paper_train` i `paper_live` používají stejný vstup pro přijatý signál.
- Odstraněny nepoužívané vstupní API `maybe_open_training_sample`, `paper_exploration_override`, `maybe_open_paper_exploration_from_reject` a jejich interní routovací protějšky. Historická metrika bucketů a aktivní persistence zůstaly zachované.
- Nákladový model odmítá NaN/nekonečna a záporné náklady, uplatňuje minimální rezervu nad náklady a počítá více funding settlementů během horizontu. Výhodný funding se nepoužívá jako záporný rizikový náklad. Nedošlo ke změně serverových poplatkových parametrů.
- `MetricsEngine`, `canonical_metrics` a kanonické počítání uzavření používají společný kontrakt výsledků. Opraveno čtení USD polí, započtení FLAT do WR, očekávané P/L na obchod, drawdown od počáteční nuly, PF bez ztrát a jednoprvková historie. Prázdná historie už neznamená 50% úspěšnost. Starší formáty mají explicitní adaptér; procentní P/L vyžaduje velikost pozice pro převod do USD.
- Profit factor je sjednocen také pro segmenty, rolling okna adaptivního učení a agregace bucketů včetně sub-bucketů. Započítává částky všech obchodů včetně FLAT. Bucketový PF dříve četl nikdy neplněný seznam `_closed_trades`; nahrazují jej průběžné součty bez růstu paměti. Šest z osmi nových bucketových regresí před opravou selhalo, po opravě všech osm prošlo. Nové testy učení ověřují FLAT částky i po restartu a odmítnutí neplatných čísel před zápisem do historie/deduplikace. PF bez ztrát používá společnou konečnou reprezentaci 999, prázdný vzorek 0.
- Učení ukládá `profit_factor_basis`. Nově vzniklá historie používá `all_net_pnl`; starší agregáty zůstávají označeny `legacy_outcome_totals`. Historické vynechané FLAT částky nelze přesně dopočítat z posledních 100 obchodů. Learning/bucket PF je nad procentním P/L, finanční report serveru nad USD; při rozdílných velikostech pozic se tyto hodnoty mohou lišit.
- Cache historie je oddělena podle paper/live kolekce a jejího prefixu. Při nedostupné kvótě nesmí vracet historii jiného režimu.
- Uzavření kontroluje platnost cen, velikosti, strany a času; souběžní volající znovu atomicky ověřují deduplikaci. Karanténovaný obchod se odebere z aktivních pozic. Přijaté `strict_take` obchody dosáhnou obou learning hooků; shadow-only obchody ani jednoho. FLAT se započte jako FLAT i při malém kladném dolarovém výsledku.
- Tick handler a timeout scanner používají stejný výpočet délky držení. Opakované použití poslední ceny už neobnovuje její timestamp; stará nebo neplatná cena nesmí získat status čerstvého kotování. Tick handler také znovu nenačítá surový JSON mimo kontrolovanou inicializaci.
- Inicializace stavu je explicitní a opakovatelná po chybě. READY se publikuje až po načtení a přihlášení obou observer událostí. Start botu při selhání inicializace skončí chybou; přímé vstupy bez READY jsou blokované.
- Zápis pozic používá unikátní dočasný soubor, flush/fsync a atomické nahrazení pod zámkem. Chyba zápisu blokuje nové vstupy. Otevření je potvrzeno a odesláno do metrik/bridge až po úspěšném zápisu; při chybě se neuložená pozice odstraní z paměti. Odstraněny duplicitní zápisy při otevření a zápis starého stavu před odebráním uzavřené pozice.
- Dashboard ověřuje skutečné umístění souborů i adresáře assets, odmítá traversal, kódované cesty, Windows device names a symlinky mimo povolený strom. SPA podává pevný index. Odpovědi klientovi už neobsahují interní výjimky; přímý Flask start používá společnou kontrolu bind adresy.

## Odstraněný a zachovaný kód

Odstraněny nepropojené architektury `src/clean_core` a `src/v5_bot`, jejich vyhrazené testy a validační skripty. Zachován aktivně používaný `src/services/v5_legacy_bridge` pro outbox, kvóty a persistence a používané části `src/optimized`.

Inventář `audit/entry_paths.json` vzniká ze skutečných AST call sites. V produkčních Python modulech jsou dva volající společného paper brokeru: `trade_executor` a `p0_8_plus_live_pipeline`. **Dvě aktivní rodiny strategií zůstávají zachované; nebyly sloučeny jejich rozdílné vstupní podmínky.** Statický inventář není důkaz absence každého možného dynamického volání.

Testy odstraněných API jsou vyjmenovány v `_workspace/retired_reject_apis_20260921.json`; nejde o přeskočené selhávající testy aktivních cest. Nahrazují je kontroly jediné exekuce přijatého signálu a zákazu vstupů při odmítnutí. Existující testy brokeru mají explicitní inicializaci a dočasný stav; testy strategie zůstávají oddělené od fixture s předem schváleným signálem.

Dále odstraněny `_training_quality_gate`, `_log_open_cap_diag` a `_emit_sample_flow_summary`, které po odstranění reject-entry API neměly produkční volající. Jejich 39 vyřazených testů zachycuje `_workspace/retired_training_gate_20260922.json`. Testy aktivního brokeru ověřují odmítnutí nulového/záporného EV i při předání historických exploration metadat. Nejde o snížení vstupních limitů kvůli úspěchu testů.

Bez ztráty commitů byly odstraněny čtyři lokální větve, všechny sloučené do `main` a nepřipojené k worktree:

| Větev | Poslední commit pro případ obnovy |
|---|---|
| `clean-core/mvp-forward-paper` | `e924fa598ef5f39a8fc20178e10137a231538541` |
| `paper-continuous-learning/losing-route-control` | `eaa22814e573b296eac0a353b991c4a0774dfbd2` |
| `paper-continuous-learning/o2r-discovery-fail-closed` | `eaa22814e573b296eac0a353b991c4a0774dfbd2` |
| `v5/integrated-paper-firebase-quota-safe` | `66cfa9e003d21aa1589099e1f9e64ded687ef573` |

Větve s vlastními commity a existující worktrees nebyly násilně odstraněny. Vzdálené větve nebyly měněny. Dřívější uživatelské změny autentizace, dokumentace a provozních databází nebyly vráceny ani zahrnuty do neexistujícího commitu.

## Ověření a omezení

Testy s vedlejšími efekty běží přes `_workspace/code_audit_20260921_runner.py` v dočasné kopii zdrojů bez provozních databází a skutečného `.env`, s blokovanými externími sockety. JUnit výstupy jsou v `_workspace/code_audit_20260921_*_results.xml`. Testovací kopie nemá Git metadata; kontrola skutečného SHA je v ní přeskočena a samostatně prošla v pracovním repozitáři. Syntaxe auditních shell skriptů se ve Windows ověřuje dostupným Git Bash, který runner přidává pouze do svého PATH.

- Numerický kontrakt, náklady a metriky: 125 testů prošlo.
- Rozšířená regresní sada metrik, pipeline a původních V10 kontraktů: 357 prošlo.
- Obnova stavu, uzavírání, dashboard, aktivní P0.8 cesta a learning: 153 prošlo, 9 přeskočeno kvůli nepodporovaným souborovým operacím ve Windows.
- Finanční integrita, selhání zápisu při vstupu a blokování reálné exekuce: 134 prošlo.
- Oddělení cache historie a kvótové kontrakty: 23 prošlo.
- Závěrečný kompletní běh po opravách 22. 9. 2026: **2 265 prošlo, 1 selhal, 14 přeskočeno, 0 chyb přípravy**, 96,33 sekundy. Výsledky dílčích sad se překrývají a nesmějí se sčítat.
- AST inventář: 266 produkčních Python modulů, žádná syntaktická chyba. `git diff --check` pro kód, testy a inventář prošel. AST kontrola není tvrzení, že každý řádek prošel ručním auditem.

Celá sada zatím není zelená. Jediný neúspěch je `tests/test_dashboard_auth.py::test_tracked_base_unit_declares_non_root_and_hardening_directives`. Závěrečnou evidenci obsahuje `_workspace/code_audit_20260921_to6evgkw_results.xml`. Z přeskočených testů je 9 závislých na symlink/FIFO funkcích nepřístupných ve Windows, 1 vyžaduje Git metadata (samostatně ověřen) a 4 již dříve přeskočené testy se týkají historických sampler capů. Nové přeskočení aktivního bezpečnostního testu nebylo přidáno. Běh dále hlásí 1 636 varování, převážně deprecace `datetime.utcnow()` v existujícím kódu.

Nedošlo k restartu, deploymentu, odeslání objednávek ani změně serverových limitů. Atomický JSON zápis a deduplikace v procesu **nejsou zárukou exactly-once zpracování všech close efektů při pádu procesu mezi learning hookem a uložením výsledku**. To vyžaduje transakční close journal/outbox a ověřenou obnovu po pádu. Existující Phase-B close pipeline se tímto auditem automaticky nezapíná.

Otevřený problém dashboardu není jen zastaralý test. `systemd/cryptomaster-dashboard.service` stále předepisuje veřejný bind a implicitního roota; aplikace přitom standardně vynucuje token. Před sjednocením jednotky je nutné ověřit omezeného uživatele `cryptomaster-dashboard`, dostupnost credentialu `dashboard_api_token` bez zveřejnění jeho obsahu, práva ke čtení aplikace/venv/dat a autentizovanou cestu pro klienty přes proxy nebo tunel. Následná jednotka má používat loopback, omezené capability a souborový systém pouze pro čtení. Workflows `hetzner-restore-dashboard.yml` a `hetzner-repair-autodeploy.yml` dnes kopírují základní jednotku a ověřují metrics endpoint bez Bearer tokenu; při přechodu na chráněný provoz se musí změnit i toto ověření. Pouhé přepsání jednotky kvůli zelenému testu by tak mohlo přerušit API. Tato infrastruktura nebyla v tomto kroku změněna ani otestována na hostu.

## Další kroky k výkonnostnímu cíli

1. Uzavřít zbývající release testy a provést Linux ověření symlinků, systemd účtu, credentialu a práv k datům. Současná provozní jednotka nemá požadované plné omezení oprávnění; změna bez provisioningu už v historii způsobila nedostupnost API.
2. Před novou kohortou sjednotit účetní předpoklady skutečného trhu: round-trip poplatky, spread, slippage, funding a velikost pozice. Serverový model měl poplatek 0,0004 a slippage 0; nejde o potvrzené skutečné náklady účtu. Interval funding settlementů musí odpovídat instrumentu; viz [oficiální vysvětlení Binance Funding](https://www.binance.com/en/support/faq/detail/360033525031).
3. Vyhodnotit odstranění reject/discovery vstupů na samostatné nové paper kohortě s identifikátorem verze. Historii nepřepisovat a její ztráty neodfiltrovat z celkového P/L. Pokles počtu obchodů je očekávaný důsledek změny; není sám o sobě závadou.
4. Kalibrovat horizont a TP/SL podle dosažitelných MFE/MAE po nákladech. Sedmidenní převaha TIMEOUT a převaha ztrát ze SL ukazují, že prosté zmenšení TP kvůli vyššímu WR může zhoršit ekonomiku. Ověřovat čistou očekávanou hodnotu a propad účtu současně s WR.
5. Parametry vybírat na starší části dat a hodnotit na časově oddělené části; stejný holdout nepoužívat opakovaně k ladění. Zveřejnit počet obchodů, délku období, WIN/LOSS/FLAT, P/L USD po všech nákladech, PF, drawdown a interval nejistoty WR. Dostatečně dlouhá nová kohorta s WR > 50 % a kladným čistým P/L je akceptační důkaz; upravené definice nebo syntetické testy jím nejsou.
