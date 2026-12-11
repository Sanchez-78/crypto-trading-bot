# Průběžná PAPER adaptace

## Důvod a rozsah

K 19. 10. 2026 06:08 UTC měl kanonický bot 113 uzavřených obchodů,
P/L −1,009755 USD a žádnou otevřenou pozici. Poslední close byl 13. 10.
Obě obchodující strategie zastavil trvalý evidence budget `STOP_NO_EDGE`.
Dosavadní policy tak neměla další portfolio outcomes, ze kterých by se mohla
adaptovat. Uživatel výslovně požaduje pokračující virtuální obchodování i při
ztrátě. Nová politika je experiment s adaptací výběru vstupů, nikoli důkaz edge.

## Jedna stávající cesta

`market_stream → candle/quote cache → existing strategies → signal_router`
`→ cost → P0 evidence admission → paper_source_learning → risk → live quote`
`→ PaperTradeExecutor → durable close journal → canonical closed_trades`
`→ následující rozhodnutí + existující Firebase/outbox learning payload`.

Nový modul nemá executor, market feed ani vlastní thread. Výpočet se provede
jen u kandidáta, kterého již připustila centrální P0 evidence větev. Neovlivní
strict EV, P0 prahy, velikost pozice, TP/SL, maximální počet pozic ani cost model.
Stonkfly frozen/plastic zůstávají oddělené shadow experimenty; adaptivní filtr
nepřijímá jejich výstup do execution a nemění jejich checkpointy.

## Verze politiky a data

`paper_source_learning_v1` čte nejvýše 500 posledních canonical closes daného
zdroje. Zdroj, verze strategie, exit profile a explicitní cost/exit konfigurace
tvoří kohortu; symbol, režim a strana tvoří kontext. Čte pouze read-only SQLite,
s krátkým timeoutem a časovým rozpočtem dotazu. Chyba DB/konfigurace/atribuce
znamená odmítnutí kandidáta, nikoli prázdnou historii.

Outcome je kanonické `pnl_pct × 100` v bps po nákladech. Budoucí closes se
nepoužijí. Historie se řadí podle exit timestamp a trade ID; opakovaný close ani
restart nepřidá vzorek. Staré obchody bez provenance nové politiky se nepřeznačují.
Zůstávají v celkovém P/L a slouží jako historická baseline. Žádná DB, P/L,
performance epoch ani neural state se neresetuje.

Kontextový odhad používá exponenciální váhy s poločasem 16 closes a slabý prior
z ostatních kontextů stejné kohorty (síla 5). Logistická transformace se škálou
10 bps převádí odhad na pravděpodobnost přijetí omezenou na 10–90 %. Ztráty ji
snižují, zisky zvyšují. Jde o předem stanovené experimentální konstanty; nebyly
optimalizovány na historických 113 obchodech.

20 % kandidátů tvoří předem nezávisle přiřazenou kontrolní kohortu. Prvních
5 uzavřených vzorků daného zdroje/profilu je warmup. Po 4 hodinách bez nového
close umožní `PROBE` sběr čerstvých dat. Všechny tyto kandidáty dále omezují
stejné cost/P0/risk/quote kontroly. Maximální expozici stále řídí existující risk.
Pokud není platný tržní kandidát, samotný čas obchod nevytvoří.

Losování je reprodukovatelné z verze, kohorty, kontextu a původního signal ID;
opakované zpracování stejného kandidáta nemění los. Metadata zahrnují použitý
počet closes, poslední close, hash historie, pravděpodobnost, los a akci.
Přenášejí se existujícími `extra.tags → position → close → tags_json`.
Firebase dostává jen omezená skalární pole ve stávajícím close/learning zápisu.
Nezavádí se nový writer ani zápis za každý kandidát.

## Konfigurace a vypnutí

Výchozí `PAPER_ADAPTIVE_EXPLORATION_ENABLED=false` zachovává původní chování.
Explicitní experiment používá `true` a `PAPER_EVIDENCE_STOP_RULE_ENABLED=false`.
Současné zapnutí obou politik je chyba startup konfigurace. Vyžadovány jsou
`TRADING_MODE=paper_train`, `PAPER_ONLY_MODE=true` a všechny tři REAL guardy false.
TP/SL/max age/fees/slippage musí být výslovně definované a konečné.
Přepnutí politiky nevypíná centrální P0 gate.

Pro návrat k předchozí politice změnit jen tyto dva příznaky a restartovat
existující `cryptomaster.service`. Historii nemažte. Dashboard čte stejnou
omezenou projekci rozhodování a ukazuje stav adaptace, vzorky, poslední výpočet,
odhad po nákladech a pravděpodobnost přijetí. Starý záznam není živé povolení.

## Hodnocení experimentu

Sledovat chronologicky nové uzavřené obchody oddělené podle policy verze,
zdroje/profilu/kontextu a CONTROL versus ADAPTIVE/WARMUP/PROBE. Zaznamenat n,
net P/L, průměrný post-cost výsledek, WR, PF, drawdown a četnost obchodování.
Srovnání vyžaduje společná časová okna a dostatečné počty; samotné P/L přijatých
obchodů neprokazuje přínos filtru. Počet kandidátů nebo inference není počet
uzavřených vzorků. Neprovádět random train/test shuffle ani přeladění podle
stejného reportovaného období.

Adaptace mechanicky reaguje na výsledky, ale negarantuje zmenšování ztráty ani
zisk. Pokud žádný kontext nemá edge, může pokračující virtuální průzkum dál
ztrácet. Strict/readiness pravidla zůstávají autoritou pro jakékoli posouzení edge.

## Stav ověření

Nasazení, testy a měření tohoto release jsou doloženy samostatným provozním
reportem v `_workspace`; tento dokument popisuje mechanismus, nikoli dosaženou
ziskovost. Live přenos první nové ztráty/zisku do dalšího rozhodnutí musí být
potvrzen z canonical close a následných policy metadata.
