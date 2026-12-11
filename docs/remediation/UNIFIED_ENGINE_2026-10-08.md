# Společný PAPER rozhodovací a učicí mechanismus

Kanonický runtime zůstává `/opt/cryptomaster`, `start.py` → `bot2/main.py`,
jediná `cryptomaster.service`. Tato změna nemění REAL guardy, výstupy z pozic,
nákladový model, sizing ani předepsané P0 prahy. Nevytváří dalšího executora.

## Tok a vlastnictví

```text
Binance → existující market event bus → quote/candle cache
  → jediný P0.8+ PAPER scheduler → strategie → signal_router
                                          → cost → P0 → evidence budget → risk
                                          → existující paper_trade_executor
                                          → durable close journal → canonical closed_trades
                                          → paper_adaptive_learning
                                          → stejný Firebase outbox + quota
  → Stonkfly bounded worker → stejný signal_router (REJECT_SHADOW_ONLY)
                          → samostatné research segmenty v existující evidence DB
  → souhrn decision_engine + stonkfly → existující v5_dashboard/current publisher
```

`PAPER_UNIFIED_ENGINE_ENABLED=true` potlačí druhý shadow scheduler, pouze pokud
je současně aktivní `PAPER_P0_8_PLUS_LIVE_ENABLED`. Při vypnutém PAPER scheduleru
zůstává dostupný stávající shadow monitoring. Nový příznak má výchozí `false`.
Stonkfly dostává vstupy ze stejného `evaluate_symbol`, nevytváří vlastní feed.

`PAPER_EVIDENCE_STOP_RULE_ENABLED=true` zapojí výsledky uzavřených obchodů
do příštích rozhodnutí: jen pro evidence collection, podle learning_source
a aktuální performance epoch. Po 40 obchodech zastaví zdroj s horní mezí
post-cost průměru pod nulou; po 150 zastaví zdroj, jehož dolní mez není nad nulou.
Výpočet, meze a aproximace jsou popsány v `src/services/LOGIC.md` a modulu
`evidence_budget.py`. Chybějící/neplatná historie blokuje vstup. Cache trvá nejvýše
60 sekund. Překročení testovacího rozpočtu ani pozitivní reward nepovoluje strict EV.

## Učení a Firebase

Výsledek uzavření zachovává identitu rozhodnutí a původní admission metadata.
Evidence/research obchody zůstávají použitelné pro PAPER analýzu; nezvyšují
qualification/readiness. Readiness vyžaduje explicitní platná vstupní metadata.
Neprovádí se zpětné přepsání historických obchodů ani reset learning state.

`decision_engine` obsahuje omezené souhrny centrálního routeru: počty vyhodnocení,
povolení, zamítnutí, shadow zamítnutí, poslední decision code a dostupný stav
evidence budget. Počítadla jsou označena `since_start`; nejsou počtem obchodů.
Maximum je 16 zdrojů včetně agregace ostatních. Decision ID, raw neural arrays
a secrets se neposílají. Používá se stávající koaleskovaný publish interval,
quota guard a outbox; žádné nové dokumenty ani per-tick cloud zápisy.

## Stonkfly a ukládání

Nasazovaný experiment zůstává `stonkfly_frozen_v1`, BTCUSDT,
`hetzner_4gb_v1`, `shadow`, `observation_only`, reward `disabled`.
Plastic má oddělené ID/checkpoint a zůstává výzkumnou možností; live reward
attribution není zapnutá. Změna sama nedokazuje, že synaptické učení funguje.
SELL se automaticky nemění na futures SHORT. Neprokázaný zdroj neotevírá pozice.

Stonkfly recorder požaduje WAL + synchronous FULL ve stejné SQLite DB.
To umožní souběh analytického čtení a atomického zápisu observation/path/crossings.
Nedostupný WAL nebo neobnovitelná chyba evidence vypne Stonkfly, nikoli core.
Retry zůstává omezený na rollbacknuté BUSY/LOCKED transakce se stejnými IDs.
Historické řádky se nemažou. Offline loader čte pouze cesty vybraných observations
přes jejich klíče; neprovádí globální scan celé tabulky price paths.

Vypnutí: `STONKFLY_ENABLED=false` v existující službě. Návrat starého scheduleru:
`PAPER_UNIFIED_ENGINE_ENABLED=false`. Stop rule lze samostatně vypnout příznakem,
ale ztrátové důkazy tím nezmizí. Restart musí zachovat epoch, pozice a close journal.

## Meze závěrů

Zelené testy ověřují propojení, ochrany a trvanlivost. Neprokazují WR > 50 %
ani kladné P/L. Stonkfly observations nejsou closed hypothetical trades a nejsou
připraveností k tradingu. Dosavadní frozen output má výrazný BUY bias; prediktivní
post-cost edge a plastic-vs-frozen přínos zůstávají neprokázané.
