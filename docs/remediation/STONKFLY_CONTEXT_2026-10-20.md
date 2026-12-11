# Stonkfly jako kontext společného PAPER rozhodování

Tento dokument popisuje kandidáta připraveného 20.–21. října 2026. Není dokladem
nasazení ani prokázané ziskovosti. Výchozí `PAPER_STONKFLY_CONTEXT_ENABLED=false`
zachovává dosavadní rozhodování bez neurálního kontextu.

## Skutečná cesta rozhodnutí

Stávající Stonkfly worker zpracovává BTC frame ve frozen a plastic stavu. Oba
výstupy nadále procházejí `signal_router` jako research/shadow pozorování:
nejsou samostatným zdrojem objednávek a nepřiznávají strict EV ani readiness.

`ShadowExcursionRecorder.record_prediction` po úspěšném SQLite commitu nového
záznamu a po uvolnění svého zámku publikuje `research_prediction_committed`
s původním `StrategySignal`. Flag musí být výslovně zapnutý. Duplicita,
konfliktní záznam nebo rollback nepublikují událost. Chyba oznámení nezmění
již potvrzenou evidence. Samotný recorder nevolá inference, executor ani Firebase.

`paper_neural_context.on_prediction` přijme nejvýše jeden rozpracovaný pár a
jeden poslední úplný kontext. Vyžaduje frozen následovaný plastic z téže
observace, se shodným vstupem, checkpointem, modelem, datasetem, zdrojovým
kódem, sekvencí, historickým koncem, režimem a referenční cenou. Ověřuje
konfiguraci každé varianty a shadow/readiness/reward příznaky. Neplatný pár
vyřadí dostupný kontext; chyba odběratele se zaznamená jen typem výjimky.

Úplný pár nastaví jeden `threading.Event`. Existující P0.8+ entry scheduler
čeká zároveň na pravidelný termín a na tento signál. Probuzení spustí běžný
`run_live_tick(symbols=("BTCUSDT",))`; nový thread, feed ani executor nevzniká.
Více oznámení se sloučí, mezi neurálními tick pokusy je nejméně jedna sekunda
a pravidelné termíny ostatních symbolů se neposouvají. Zmeškané termíny se
nedohánějí frontou. BTC musí být v nakonfigurovaném seznamu symbolů.

Běžné strategie dál vytvářejí kandidáta, stranu, nákladový odhad a exit profil.
Teprve jejich P0 evidence admission může zavolat `paper_source_learning.evaluate`.
Ta pro BTC připojí dostupný frozen kontext do existující politiky výběru vstupu.
Cost, P0, risk, kvóta a broker admission zůstávají ve stávající cestě. Přímý
Stonkfly signál je stále odmítnut jako `REJECT_SHADOW_ONLY`; strict-EV větev
novou evidence policy nevolá.

## Frozen feature a oddělení plastic větve

Rozhodovací feature používají pouze frozen `difference_hz` a `gate_spikes`.
Pevný bucket obsahuje znaménko rozdílu, pásmo absolutního rozdílu s hranicemi
2/10/20 Hz a pásmo počtu gate spikes s hranicemi 1/5/20. Bucket není pravidlo
BUY/SELL a nepřidává očekávaný zisk. Plastic výstup potvrzuje úplnost páru;
jeho hodnoty neovlivňují tyto feature. Obě varianty si ponechávají vlastní
research identitu a evidence. Externí PnL reward pro model zůstává disabled.

Kohorta poskytovatele zahrnuje frozen zdroj, BTC, paired protokol, connectome
verzi, hash zdroje/modelu/datasetu, frozen konfiguraci a frame profil. Jednotlivý
checkpoint, vstup a prediction/pair ID patří do attribution konkrétního obchodu;
nevytvářejí novou trénovací kohortu při každém pozorování.

## Čerstvost a selhání

Při použití se ověřuje, že inference existovala již v okamžiku vytvoření
kandidáta. Dále se kontroluje skutečný aktuální čas, runtime stav `ready`,
platný checkpoint, nulové worker/evidence chyby a vypnuté execution/readiness.
Výchozí limity z konfigurace Stonkfly jsou 10 s od observace, 90 s stáří historie
a 10 bps pohybu ceny od reference. Quote musí být konečný, kladný a nejvýše 5 s
starý; budoucí časy se nepřijímají.

Chybějící, neúplný, zastaralý nebo nedostupný kontext se při tvorbě kandidáta
nepoužije: pokračuje původní policy bez neurální feature a bez míchání kohort.
Pokud už byl kandidát přijat s neurální attribution, pipeline těsně před
`open_paper_position` zopakuje kontrolu nad čerstvým quote a aktuálním časem.
Selhání tohoto posledního ověření zabrání jeho otevření; kandidát se dodatečně
nepřeklasifikuje na původní větev.

Po restartu je paměť kontextu prázdná. Historické predictions se nepřehrávají
jako nové události; je potřeba nový úplný pár. Neexistuje backlog oznámení ani
náhradní odhad z posledního známého stale výsledku.

## Skutečné učení a provenance

Nová policy verze je `paper_source_learning_stonkfly_v1`. Původní
`paper_source_learning_v1` zůstává samostatná. Source/profile kohorta nové verze
zahrnuje identitu neurálního poskytovatele; kontext dále obsahuje symbol,
režim, stranu a frozen bucket. Adaptace čte pouze canonical `closed_trades`
přes SQLite `mode=ro` a počítá post-cost výsledky odpovídající kohorty.
`pnl_pct` jsou procentní body, převod na bps je násobení 100. Budoucí uzavření
se nezapočítají; `neural_decision_ms` nesmí být pozdější než vstup obchodu.

Výběr používá stávající EWMA a source/profile prior, warmup, kontrolní kohortu
a periodické probe. Neurální bucket může přes vlastní realizované výsledky
změnit odhad a pravděpodobnost přijetí. Žádná historie znamená warmup, nikoli
edge. Deterministický admission i control draw používá původní identitu
kandidáta: nové inference nebo změna bucketu nedají stejnému kandidátovi nový
náhodný pokus. Oddělené kohorty nedovolují připsat starší native výsledky
novému poskytovateli.

Attribution prochází `SignalEvaluation.learning_metadata` → `extra.tags` →
pozice → canonical close/`tags_json` → další rozhodnutí a stávající learning
payload. Jeden validovaný tag má nejvýše 4096 UTF-8 bajtů; metadata jsou
explicitní skalární allowlist, nikoli raw arrays, váhy nebo credentials.
Obsahují policy/context/training hash a neurální identitu, čas, reference a
změřené hodnoty. Neplatné nebo neúplné tagy nemohou přiznat readiness.
Uzavření obchodu se kvůli ztrátě volitelné telemetry nezahodí. Historické
P/L, epochy, predictions ani checkpointy se nemažou či nepřepisují touto změnou.

## Konfigurace a vypnutí

Zapnutí vyžaduje společně:

```text
PAPER_STONKFLY_CONTEXT_ENABLED=true
PAPER_ADAPTIVE_EXPLORATION_ENABLED=true
PAPER_EVIDENCE_STOP_RULE_ENABLED=false
STONKFLY_ENABLED=true
STONKFLY_PAIRED_ENABLED=true
STONKFLY_VARIANT=frozen
TRADING_MODE=paper_train
PAPER_ONLY_MODE=true
ENABLE_REAL_ORDERS=false
REAL_ORDERS_ALLOWED=false
LIVE_TRADING_CONFIRMED=false
```

Platí také dosavadní Stonkfly shadow/reward guardy a explicitní cost/exit profil
PAPER learneru. Konfigurační validace odmítne rozpory. Tyto hodnoty popisují
předpoklady kandidáta; tento dokument žádnou službu nepřepíná.

Vypnutí kontextu provede operátor nastavením
`PAPER_STONKFLY_CONTEXT_ENABLED=false` a restartem stejné existující služby.
PAPER learner může dál používat původní native kohortu, research Stonkfly
může dál sbírat paired evidence. Již otevřené pozice a jejich attribution
zůstávají zachovány; vypnutí nevyžaduje reset dat.

## Dashboard, Firebase a ověření

Stávající publisher přenáší pouze souhrn `neural_context` a u posledního
rozhodnutí zdroje `neural_source`/`neural_bucket`. Počty použití jsou počty
vyhodnocení, nikoli počty otevřených či ziskových obchodů. Konfigurační enabled
ani čerstvý snapshot negarantuje právě dostupný neurální kontext. UI nadále
zobrazuje čas posledního záznamu a při unknown/stale vyprázdní předchozí stav.
Dynamické labely vkládá přes `textContent`.

Learning close používá existující writer, trade ID, quota guard a durable
outbox; nový cloud dokument, writer ani publish loop nevzniká. Zvýšení počtu
obchodů může zvýšit počet stávajících lifecycle zápisů v mezích kvóty.
Lokální snapshot dál používá stávající throttling a atomický zápis.

Ověřovací sady: `test_neural_decision_wakeup.py` (skutečný commit/rollback a
viditelnost z druhého readonly spojení), `test_neural_scheduler.py`,
`test_paper_neural_context.py` (paired validace, čerstvost, oddělení kohort,
deterministický draw, durable close/replay, gate před otevřením a UI) a
dosavadní bridge/router/recorder regrese. Syntetické testy dokazují chování
kontraktu; nejsou výsledkem obchodování reálného modelu ani důkazem WR > 50 %
nebo kladného P/L.

Windows UI proof vytváří `_workspace/stonkfly_context_ui_proof_20261020.py`
z explicitního `--junit` a `--snapshot`. Vyžaduje přesně 10 skutečně prošlých
JS případů, bez selhání či skipů, a shodu sedmi UI source/test souborů mezi
testovaným snapshotem a kandidátem. JUnit musí být byte-for-byte totožný se
snapshotovým `results.xml`. Linux stage může vynechat pouze těchto 10 přesných
nodeIDs, když manifest ověří tentýž důkaz a source SHA; JS se pak označuje
`VERIFIED_ON_WINDOWS`, nikoli jako spuštěný na Linuxu.

Předchozí lokální a serverová verze `tests/test_shadow_excursion_recorder.py`
se podle rodičovského read-only auditu liší už před tímto patchem. Lokální
změny jsou zachované; při nasazení se musí použít zachycený serverový expected
hash a explicitně zkontrolovaný celý testovací soubor, ne předpoklad shody.
