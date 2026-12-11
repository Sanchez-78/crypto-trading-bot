# CryptoMaster × Stonkfly — implementační a provozní report

Stav k 30. 9. 2026. Integrace je nasazená přímo v `/opt/cryptomaster`.
Skutečný connectome zůstává **vypnutý**: server má 3,73 GiB RAM a chybí
ověřený neural package, pyarrow a MaleCNS dataset. Není nahrazen syntetickými
signály. Provozní integrace a bezpečnostní testy jsou dokončené; aktivní
neuronální inference a její ekonomický přínos zatím ověřené nejsou.

Podrobnosti rozhraní a konfigurace jsou v [technické dokumentaci](STONKFLY_2026-09-25.md).

## A. Stav před změnou

| Položka | Zjištěná hodnota |
|---|---|
| Kanonický checkout | `/opt/cryptomaster` |
| Větev / HEAD | `main` / `f3967fe8701e683347d34fe6accd511e055e1414` |
| Trading služba | existující `cryptomaster.service` |
| Entrypoint | `/usr/bin/python3 -u /opt/cryptomaster/start.py` → `bot2/main.py` |
| Python | 3.12.3; bot nepoužívá projektový venv |
| Režim | `TRADING_MODE=paper_train` |
| Reálné objednávky | `ENABLE_REAL_ORDERS=false`, `LIVE_TRADING_CONFIRMED=false` |
| Prostředky | 2 CPU, 3,73 GiB RAM, před nasazením 8,2 GB volného disku |
| Původní proces | PID 2458835, běžel od 25. 9., bez automatických restartů |

Pracovní strom už obsahoval předchozí auditní změny. Nebyl proveden reset,
checkout jiné větve ani commit vydávaný za čistý deployment. Nové vydání je
identifikováno manifestem SHA-256 jednotlivých souborů. Záloha předchozího
vydání i všechny runtime databáze byly zachovány.

Aktuální architektura:

```text
start.py → bot2/main.py
  market_stream.py / Binance bookTicker + existující aggTrade pipeline
    → event_bus / live_quote_cache_v1 / sdílený candle_cache_v1
    → p0_8_plus_shadow_evaluator / stávající regime_classifier_v1
    → strategy_registry / StrategySignal
    → signal_router / cost_model
    → p0_segment_ev_gate / p0_risk_guard_v1
    → paper_trade_executor
    → stávající exit profily / paper_close_pipeline / paper_close_journal
    → learning / lokální cache / v5_legacy_bridge / outbox / Firebase
```

Finální paper broker má dva rodiny volajících: `trade_executor.py` a
`p0_8_plus_live_pipeline.py`. Obě končí v centrálním admission gate.
Stonkfly nemá přímého volajícího brokeru, vlastního executora ani market feed.
Stávající dashboard je samostatný HTTP proces; nevznikla další trading služba.
Existující autodeploy a quota-reset timery nebyly přidávány ani přenastavovány.

## B. Nálezy a jejich význam

| Priorita | Nález | Výsledek |
|---|---|---|
| P0 | Samotný příznak `evidence_only` dovoluje existujícím strategiím paper entry; nestačí k izolaci Stonkfly. | Rezervovaná identita Stonkfly a explicitní shadow zákaz v routeru, P0 i brokeru. |
| P1 | Opakovaný entry event neměl stabilní identitu napříč uzavřením a restartem. | Deterministické trade ID z decision identity; kontrola aktivních pozic a durable close journalu. |
| P1 | Neověřený Python bytecode nebo native cache mohl obejít ověřené zdrojové soubory modelu. | Pinned hashes, odmítnutí bytecode/preloadu, vypnutí alternativního pycache prefixu, soukromá kompilace kernelu. |
| P1 | Časově neplatná data a nesouhlasný horizont mohly kontaminovat výzkumný outcome. | Uzavřené svíčky do času pozorování, odmítnutí starých ticků a rozdílného/neurčitého horizontu. |
| P1 | Shutdown mohl závodit s uložením nového pozorování. | Sdílená evidence bariéra, bounded shutdown, jediné vlastnictví workeru a jeho process group. |
| P1 | Dvě outbox flush implementace; background větev nekontrolovala write quota. | Navazující oprava sjednocuje flush přes existující quota-gated writer. Stav nasazení je níže. |
| P2 | Quota snapshot bez Firebase reads zastarával, i když bot běžel. | Lokální heartbeat nejvýše jednou za 300 s, atomický zápis, bez Firebase operací. |
| P2 | Testovací quote cache přetékala mezi testy a maskovala příliš slabý synthetic signal. | Izolace fixtures a korektní vstup testu; produkční cost/edge prahy nezměněny. |
| P2 | 6 191 historických outbox řádků mohlo být zaměněno za aktuální čekající zápisy. | Rozlišeno: všechny retry-exhausted, žádný retry-eligible; evidence ponechána. |
| P3 | Lokální HTTP dashboard nepublikuje nový Stonkfly field; V5 cloud payload jej obsahuje. | Zdokumentováno. Dashboard služba kvůli nové zobrazovací vlastnosti nebyla restartována. |

Nález chyby neznamená prokázaný obchodní edge. P0 prahy ani parametry ostatních
strategií nebyly kvůli Stonkfly změněny.

## C. Změněné soubory

Cesty jsou relativní ke kanonickému rootu. Tabulka popisuje Stonkfly vydání,
nikoli všechny už dříve existující změny v dirty pracovním stromu.

| Soubor | Změna, důvod a bezpečnostní dopad |
|---|---|
| `bot2/main.py` | Inicializace Stonkfly v existujícím procesu a heartbeat quota snapshotu. |
| `src/services/strategy_safety.py` | Společný zákaz execution pro shadow/reserved Stonkfly identitu. |
| `src/services/strategy_contracts.py` | Additivní `shadow_only`, HOLD pouze v shadow kontraktu. |
| `src/services/strategy_registry.py` | Registrace oddělených experimentů s bezpečným disabled stavem. |
| `src/services/signal_router.py` | Shadow odmítnutí před cost/risk/P0 admission. |
| `src/services/p0_segment_ev_gate.py` | Stonkfly nemůže získat strict-EV nebo bypass podle příznaků. |
| `src/services/paper_trade_executor.py` | Finální shadow zákaz a stabilní decision/trade idempotence. |
| `src/services/p0_8_plus_shadow_evaluator.py` | Levné předání už existujících candles/quote/regime do bounded fronty. |
| `src/services/shadow_excursion_recorder.py` | Deduplicated scalar predictions, neutral OBSERVE paths, persist-before-pop, ochrana časového pořadí a ztráty ticků. |
| `src/services/firebase_client.py` | Atomický lokální quota heartbeat bez resetu nebo cloudových write. |
| `src/services/v5_legacy_bridge/metrics_publisher.py` | Bounded Stonkfly souhrn uvnitř existujícího dashboard payloadu. |
| `src/services/stonkfly/__init__.py` | Experimentální strategy package uvnitř stávající aplikace. |
| `src/services/stonkfly/config.py` | Typed safe defaults, paper assertions, allowlist, resource budget a podpis konfigurace. |
| `src/services/stonkfly/frame.py` | Deterministický RGB renderer bez budoucích dat; offline mirror/gray control. |
| `src/services/stonkfly/signals.py` | Stávající signal kontrakt, raw measurements, provenance a stale detection. |
| `src/services/stonkfly/backend.py` | Skutečný upstream controller za dependency/data/source/resource kontrolami; žádný fake model. |
| `src/services/stonkfly/upstream_pins.py` | SHA-256 neural zdrojů konkrétního audited upstream commitu. |
| `src/services/stonkfly/runtime.py` | Jeden vlastník modelu, queue 1, izolovaný proces, circuit breaker, cleanup a evidence lifecycle. |
| `src/services/stonkfly/checkpoint.py` | Atomický content-addressed checkpoint a kontrola identity/integrity. |
| `src/services/stonkfly/research.py` | Čisté offline reward/outcome/control/statistické funkce se společným cost/exit modelem. |
| `scripts/e1_e4_counterfactual.py` | Explicitní oddělení source a zachování skutečného recorded horizon. |
| `scripts/stonkfly_research.py` | Read-only preflight a výpis skutečné evidence; žádná vymyšlená výkonnost. |
| `tests/test_stonkfly_integration.py` | Safety, renderer, runtime, storage, source/checkpoint/shutdown a leakage regrese. |
| `tests/test_stonkfly_research.py` | Reward attribution, frozen/plastic, controls, cost/exit parity, chronology a source/horizon izolace. |
| `tests/test_paper_decision_idempotency.py` | Duplicitní decision, restart, durable close a fail-closed storage. |
| `tests/test_quota_snapshot_heartbeat.py` | Throttle, atomic snapshot, souběh a nulové Firebase operace. |
| `tests/test_e1_e4_counterfactual.py` | Fixture používá explicitní legacy source. |
| `tests/test_p0_8_plus_shadow_evaluator.py` | Izolace quote cache a ukončení testovacích vláken. |
| `tests/test_p0_8_plus_shadow_evaluator_bypass.py` | Izolace globálního quote state. |
| `docs/remediation/STONKFLY_2026-09-25.md` | Skutečná architektura, konfigurace, experiment a limity. |
| `docs/remediation/DEPLOYMENT_2026-09-25.md` | Dokumentace předchozí auditní konsolidace a zachované P/L epochy. |

## D. Rozhodování a učení

```text
existující Binance data + closed candles + současný regime
  → Stonkfly offer → fronta maximálně jednoho pozorování
  → deterministic frame → skutečný neural worker, jen pokud preflight projde
  → StrategySignal BUY/SELL/HOLD + raw neural measurements + provenance
  → central router: REJECT_SHADOW_ONLY
  → existující research SQLite: prediction + neutral cenová cesta
  → explicitní offline outcome/reward/A-B analýza

runtime scalar health → existující metrics publisher → writer/outbox/quota
```

`stonkfly_frozen_v1` a `stonkfly_plastic_v1` mají samostatnou identitu, evidence
i checkpoint. Současně běží nejvýše jedna vybraná varianta a pouze BTCUSDT.
SELL zůstává prediction label. Futures SHORT z něj automaticky nevzniká.

Plasticity je parametr skutečného modelu; live reward injection zůstává vypnuté.
Outcome cizí strategie se nepřipisuje BTC connectomu. Nejednoznačný reward je
`None`. Reward adapter je zatím offline a žádný reward neumožňuje obejít P0.
Neurální features se nepřidávají automaticky do hlavního ML tréninku.

Produkční `frame_profile=stonkfly_clean_v1` znamená explicitní deterministický
baseline, nikoli kopii originálního grafu pixel po pixelu. Raw neural arrays,
RGB frames a váhy nejdou do Firestore. Malá metadata obsahují input hash,
source/config/model/checkpoint identity, časy a dostupná skalární měření.

## E. Execution a obnova stavu

Jedno explicitní decision ID vytváří nejvýše jeden paper trade v kanonickém
procesu. Broker zkontroluje aktivní stav a durable close journal pod zámkem;
nedostupná evidence znamená odmítnutí. Legacy volající bez decision ID stále
používají UUID — nepředstíráme globální exactly-once garanci pro libovolný vstup.

Předchozí durable close journal, retryable cache projection a fail-closed
obnova nejistých learning hooks zůstaly zachované. Při restartu se obnovily dvě
otevřené pozice a žádné nedokončené close nebylo ztraceno. Crash mezi uložením
open pozice a oznámením stále může ztratit open telemetry; nemůže tím vzniknout
druhý trade se stejným explicitním decision ID.

Stonkfly checkpoint používá temp file, fsync a atomic manifest commit. Poškozený
nebo cizí checkpoint deaktivuje experiment. Nevynuluje hlavní learning state.
Worker failure nevrací poslední starý signal. Staré pozorování nebo cenový drift
se označí stale a nevytváří execution eligibility.

## F. Testy a nasazení

| Kontrola | Výsledek |
|---|---|
| Celá lokální sada před nasazením Stonkfly | **2 546 PASS, 16 SKIP, 0 FAIL** |
| Cílená sada na Hetzneru, skutečný Python 3.12.3 | **491 PASS, 0 SKIP, 0 FAIL** |
| Syntax všech nasazovaných Python souborů | PASS |
| Whitespace/diff kontrola | PASS |
| Nezávislé review runtime/backend/deployment | APPROVE po opravách |
| Souhlas 31 nasazených souborů s SHA-256 manifestem | PASS |
| Start gate: stabilní nový PID, paper-only, disabled marker, epoch, close journal | PASS |
| Web `/`, `/healthz`, `/api/dashboard/metrics`, enhanced, recent trades | HTTP 200 bez přihlášení |

Linux sada zahrnuje P0, final broker, idempotenci, close recovery, cost model,
shadow recorder, Stonkfly, Firebase quota a bridge metrics. Testy běžely v
dočasném adresáři obsahujícím pouze kód, s blokovanou sítí a zápisy mimo tento
adresář. Nebyl spuštěn další trading runtime ani přístup k produkční DB testy.

Release `stonkfly-20260929` byl aktivován **30. 9. 2026 v 07:24 UTC**.
Záloha: `/opt/cryptomaster_deploy_backups/stonkfly-20260929`.
Počáteční PID 1350901 zůstal stejný i při kontrole v 12:23 UTC, `NRestarts=0`.
Původní epoch hash `876f98bcb6e34a1825e3a346c73d6512b524d1a172fb4c919cb08601539c231e`
se nezměnil. Historie, Firebase a learning state nebyly resetovány.

## G. Prostředky a tržní data

| Měření | Před nasazením | Po startu s modelem disabled |
|---|---:|---:|
| CPU, jeden pětisekundový vzorek v % jednoho jádra | 55,4 % | 98,8 % |
| RSS procesu | 250 732 KiB | 132 404 KiB |
| Počet vláken | 21 | 20 |
| Řádky logu za předchozí minutu | 8 884 | 17 031 |

Tyto krátké vzorky v různých tržních okamžicích nejsou kauzální benchmark.
Dokládají prostředky běžícího core, nikoli nároky connectomu. V logu bylo
ověřeno připojení Binance bookTicker. Samostatný market feed nebyl přidán.
Přesný WS throughput a event-loop lag touto aplikací nejsou v auditním výstupu
měřeny; neodvozujeme je z počtu logových řádků.

Native inference latency, aktivní model CPU/RAM a dopad na WS nebyly změřeny,
protože model neběží. Queue overflow, stale drop a worker failure jsou ověřené
testy. Aktivaci nelze schválit na základě benchmarku disabled rozhraní.

## H. Bezpečnost a cloudová evidence

```text
TRADING_MODE = paper_train
ENABLE_REAL_ORDERS = false
LIVE_TRADING_CONFIRMED = false
STONKFLY_ENABLED = false
STONKFLY_MODE = shadow
STONKFLY_EXECUTION = OFF (vynucené v kódu, není přepínačem)
P0 = zachovaný centrální gate
RISK = zachovaný p0_risk_guard_v1 + finální broker admission
```

P0 strict podmínky zůstávají `n >= 30`, průměrné post-cost PnL `> 0`,
`PF >= 1.2`, timeout fraction `<= 0.60`. Stonkfly namespace zůstává shadow
i při splnění samotného počtu vzorků. Není bootstrap výjimka.

Starých 6 191 outbox řádků vzniklo mezi 2. 6. a 29. 8. 2026; retry 3/4 při
limitu `<3` znamená nula retry-eligible. Historické příčiny: 14 chyb adapteru,
640 neplatných document paths, 1 631 quota429, 3 906 obecných chyb bez zachované
příčiny. Nejsou mazány ani hromadně replayovány. Současný `writes_used` roste
po úspěšných bridge zápisech. Nepoužívaný sloupec `writes_recorded=0` není
důkaz výpadku. Lokální `firebase_quota` sleduje jiný tracker než V5 bridge;
součet cloudové spotřeby nelze vydávat za tuto jedinou metriku.

## I. Výsledky a otevřené limity

Poslední kontrola 12:23 UTC: **58** epochových closed trades, **21 WIN,
36 LOSS, 1 FLAT**, WR **36,2069 %**, čisté P/L **−0,4309425 USD**, PF **0,4945**.
Výchozí cíl WR > 50 % a P/L > 0 **není splněn**. Epocha začala 25. 9.;
nejde o výsledek Stonkfly, které nemá žádná produkční pozorování.

Detailní dřívější rozklad 55 trades měl nejvýše 13 trades v jednom úplném P0
segmentu. Kladné drobné skupiny měly jen 1–3 trades. Všech 55 mělo
`readiness_eligible=0`. Není důvod podle těchto vzorků vybírat symbol či
optimalizovat threshold. Ztráty byly hlavně SL (29 případů), nikoli pouze
timeout (8 případů). WR samotné nezaručuje kladné post-cost P/L.

Zbývá ověřit skutečnou inference na ověřeném MaleCNS datasetu, plný checkpoint
restore, frozen/plastic replay a jeho kreditní přiřazení, aktivní resource
budget, OOS výsledky a neural bias/control analýzy. Offline helpery a fixture
testy nejsou důkazem, že connectome poskytuje obchodní informaci. Platný závěr
nyní je **NO DATA / NOT EVALUATED**, nikoli „funguje“ nebo „NO EDGE“.

Další známé limity: silně upovídané legacy logování; diagnostický starý 18bps
cost floor v enhanced dashboardu (autorita výpočtu fees/slippage se nezměnila);
oddělené quota trackery; vyčerpaná historická outbox evidence; lokální HTTP
endpoint zatím nezobrazuje Stonkfly health. Nejsou vydávány za opravené.

## J. Další evidence target

Nejdříve splnit preflight a změřit skutečnou inference při zachování rezervy
pro core. Upstream [Stonkfly](https://github.com/nftechie/stonkfly) doporučuje
16 GB RAM; naše politika vyžaduje 16 GiB total / 6 GiB available. Není to
měřený důkaz, že model nikdy nemůže běžet na menším stroji. Aktuální server
politiku nesplňuje a potřebná data chybí.

Pak pořídit stejnou chronologickou sekvenci pro frozen/plastic, oddělit
train/validation/OOS a získat nejméně **30 úplných hypotetických post-cost
outcomes na každý source/symbol/side/regime/exit-profile segment**. Třicet je
dolní P0 hranice, nikoli garance statistické síly nebo povolení obchodovat.
Počet potřebných observations závisí na HOLD/stale/drop frekvenci; nelze jej
poctivě předem převést na 30 outcomes.

Vyhodnotit matched-frequency random, HOLD, buy-and-hold, mirror a shuffled
reward controls, raw neural buckets, latency, přechody labelů a režimy. První
analýza má umět skončit bez edge. Žádná optimalizace na reportovaném holdoutu.
Použití [MaleCNS dat](https://male-cns.janelia.org/download/) vyžaduje jejich
attribution/licenci; upstream source licence MIT zůstává zachovaná.
