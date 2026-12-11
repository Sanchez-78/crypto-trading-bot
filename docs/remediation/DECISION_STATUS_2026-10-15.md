# Rozhodovací telemetry a audit posledních ztrát

## Doložený problém

Hlavní bot drží source-specific rozhodnutí v paměti `signal_router` a posílá
je stávajícím V5 publisherem do Firebase. Samostatný web proces k této paměti
nemá přístup. Jeho označení learning konfigurace jako ACTIVE neprokazovalo
nové aktualizace learneru ani povolené vstupy. Ztrátové zdroje přitom již
měly `STOP_NO_EDGE` ve skutečném hlavním procesu.

Oprava přidává bounded lokální projekci těchto rozhodnutí. Nemění obchodní
pravidla, TP/SL, sizing, P0, risk, cost model, checkpoint ani historii.

## Výsledná cesta

```text
existující signal_router + Stonkfly runtime metrics
    → existující V5MetricsPublisher.prepare_publish_payload
        → existující quota/outbox/Firebase payload
        → volitelný atomický lokální snapshot (nejvýše 1 pokus / 60 s)
            → dashboard_read_model (pouze čtení)
            → stávající regular/enhanced API: decision_status
            → web: poslední rozhodnutí každého zdroje
```

Snapshot nic neautorizuje a žádná strategie jej nečte. Nepřidává cloudové
operace, signal loop, službu ani executor. Zachovává pouze explicitně
povolené scalars; žádné RGB frames, neuron arrays, model weights nebo secrets.

## Soubory

| Soubor | Účel |
|---|---|
| `src/services/decision_metrics_snapshot.py` | Bounded validace, atomický writer a read-only reader |
| `src/services/v5_legacy_bridge/metrics_publisher.py` | Opt-in zápis již sestaveného souhrnu; disková chyba neblokuje cloud payload |
| `src/services/dashboard_read_model.py` | Připojení `decision_status` v běžném, enhanced i degraded výsledku |
| `src/services/dashboard_web.py` | Časované poslední verdikty, shadow stav, konfigurace učení místo ACTIVE |
| `tests/test_decision_metrics_snapshot.py` | Integrita, limity, selhání, throttle, default OFF, kompatibilita publisheru |
| `tests/test_dashboard_decision_status.py` | API/UI kontrakt, stáří, source/budget čas, bezpečné vkládání textu |

## Konfigurace a obnova

- `PAPER_DECISION_SNAPSHOT_ENABLED=false` je default; povolují pouze `1/true/yes/on`.
- `PAPER_DECISION_SNAPSHOT_GROUP` je volitelná Linux skupina nového souboru.
  Hlavní služba na Hetzneru běží jako root a existující web jako
  `cryptomaster-dashboard`; pro jejich komunikaci je určena tato skupina.
- Soubor `local_learning_storage/decision_engine_snapshot.json` má na Linuxu
  režim 0640. Nepřepisují se oprávnění adresářů, SQLite ani jiných runtime dat.
- Writer omezuje pokusy, včetně neúspěšných, na jednou za 60 sekund. Nový
  soubor se nejprve flush/fsync zapíše, atomicky nahradí předchozí a fsyncne se
  adresář. Před nahrazením je starý soubor zachován i při chybě.
- Chyba writeru loguje pouze `[DECISION_SNAPSHOT_ERROR] type=...`, žádný
  libovolný text výjimky. Firebase payload pokračuje beze změny.
- Reader čte nejvýše 32 KiB + 1 bajt, připouští nejvýše 16 zdrojů, odmítá
  neplatný schema/type, NaN/Infinity, budoucí capture/source čas a data starší
  než 900 sekund. Vrací `known=false`, nikoli implicitní povolení vstupu.
- Vypnutí příznaku zastaví nové zápisy. Existující snapshot zůstává označen
  jako **poslední záznam** a za nejvýše 900 sekund přejde do neověřeného stavu.
- Čas posledního rozhodnutí a poslední kontroly evidence jsou různé hodnoty.
  Stáří Stonkfly pozorování přičítá čas od pořízení snapshotu.
- Po restartu jsou router counters `since_start`; nezaměňovat je za lifetime
  statistiky. Zdroj se v mapě objeví až po skutečném novém vyhodnocení.
- Rollback obnoví pouze manifestové soubory a tento konfigurační dropin.
  Neobnovuje runtime databáze, learning state ani checkpoint ze staré kopie.

## Výsledek auditu a rozhodnutí o resetu

Read-only ověření 2026-10-15 06:04 UTC: hlavní PID 526352, bez restartů,
PAPER aktivní, REAL vypnutý. Epocha má 113 obchodů (35 WIN / 73 LOSS / 5 FLAT),
WR 30,9735 %, net P/L −1,009755 USD, PF 0,40796. Poslední uzavření je
2026-10-13 07:17:07 UTC. Žádná otevřená pozice ani nedokončený close journal.

| Learning source | n | Čisté P/L USD | Průměr bps | Horní mez stop pravidla bps | Verdikt |
|---|---:|---:|---:|---:|---|
| `sideways_mean_reversion_v1` | 73 | −0,733425 | −13,39589 | −8,18817 | STOP_NO_EDGE |
| `volatility_breakout_v1` | 40 | −0,276330 | −9,21100 | −1,71703 | STOP_NO_EDGE |

Všechny IDs jsou unikátní, P/L je finite a odpovídá uloženým cenám a
notionalu 7,5 USD po modelovaných 9 bps nákladů v rámci zaokrouhlení.
Není doložena účetní závada ani poškození dat, které by reset opravoval.
Historie a epocha proto zůstávají zachovány. Nová epocha by zároveň změnila
vstup stop pravidla; není to čistě kosmetické vynulování dashboardu.

Všech 113 obchodů používá `paper_source=p0_8_plus_evidence_collection`.
To není položka `paper_close_pipeline.ELIGIBLE_PAPER_SOURCES`, proto starý
`PaperAdaptiveLearning.record_close` tyto obchody nepřebírá. Ověřené persistentní
JSON jsou syntakticky platné a žádný z těchto 113 IDs v nich není. Evidence
budget naproti tomu čte canonical closes správně. Firebase learning metadata
a readiness status samy o sobě neprokazují trénink modelu.

Tato mezera je již N4 v původním zadání strategie/učení, kde byla výslovně
vyčleněna z úkolů 1–4. Slepé rozšíření eligibility by smíchalo strategie ve
staré segmentaci `symbol:regime:side` a změnilo adaptivní politiku bez kontrolní
skupiny. Reset tuto návaznost neopraví. Současná adaptace dovoluje odmítnout
ztrátový zdroj; nedokládá se automaticky trénink nového ziskového signálu.

Stonkfly má 552 párů frozen/plastic, BUY u všech dosavadních výsledků,
KC spikes 0 a changed edges 0. Checkpoint je platný, worker/evidence errors 0,
žádné Stonkfly portfolio obchody. Externí PnL reward zůstává vypnutý:
upstream jej přisuzuje následujícímu frame, nemá per-decision eligibility
buffer. Připsat opožděné P/L libovolnému dalšímu frame by nebylo kauzální učení.

## Ověření a zbývající omezení

Windows izolované code-only sady: 64 PASS snapshot/publisher/unified a
74 PASS dashboard/readmodel/epoch; žádný FAIL ani SKIP. Osm záměrných mutací
(stale, future, throttle, default enable, ztracené API pole, budget timestamp,
neural age, vynechaná skupina čtenáře) zachyceno odpovídajícími regresními testy. Šest chráněných runtime
souborů před/po SHA-256 shodných. Detailní Linux stage/deploy výsledky jsou
součástí manifestového operator reportu, nikoli důkazem prediktivního edge.

Aktuální P0 ani stop prahy se nemění. Žádné vyřazení proher, threshold tuning,
nové zdroje obchodů ani reset evidence. Výsledky nesplňují cíl WR > 50 % a
kladné P/L. Pro další pokrok chybí doložená prediktivní informace, kauzální
reward experiment a source/profile oddělený learner; zelené testy tyto
statistické a ekonomické podmínky nenahrazují.
