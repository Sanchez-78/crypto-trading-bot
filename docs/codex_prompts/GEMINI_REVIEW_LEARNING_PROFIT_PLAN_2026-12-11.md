# Gemini: nezávislá oponentura plánu učení a ziskovosti (2026-12-11)

Česky, max. ~1 000 slov. Máš sdílenou paměť (výše) a přílohy: report epochy, rozhodnutí Codexu o ziskovosti, analýzu velikosti výher, revizi učení + Stonkfly, preregistraci momentum testu. Nevidíš repo; co nelze rozhodnout z příloh, označ `NEJISTE`.

## Kontext
PAPER bot na Binance USDⓈ-M futures, 7 symbolů, krátké obchody (4–15 min), ~300/den, −7,4 bps/obchod, gross +1,5 bps vs náklad ~9 bps. Uživatel: ztráta je imaginární, chce maximum obchodů, aby se bot učil, a zapojit Stonkfly (spiking-neural síť, nyní konstantní BUY, jen BTC, kontext jako výzkumný tag). Codex plán: učení v CONTROL, offline momentum test 1h/4h/1d, test recorderu order booku ~2027-01-11, objem zvyšovat po krocích.

## Otázky
1. `SLEPÁ_MÍSTA`: co Codex a Claude přehlížejí? Kde je plán metodicky slabý (statistika, look-ahead, multiple testing, survivorship, mikrostruktura, náklady)?
2. `NEJVĚTŠÍ_PÁKY`: 3–5 konkrétních změn/experimentů s nejvyšší očekávanou hodnotou pro (a) skutečné zlepšování učení, (b) šanci na kladný čistý výsledek. U každé: proč, jak otestovat offline s daty, která máme (uzavřené obchody s MFE/MAE a kontexty, 1m svíčky, recorder order book depth20 + likvidace od 2026-11-30, Stonkfly predikce), kritérium GO/STOP.
3. `STONKFLY`: jak ho realisticky využít (nebo proč ne), když dává konstantní BUY; co by z něj mohlo být informativní.
4. `OBJEM_A_UCENI`: je „víc obchodů = lepší učení“ pravda při CONTROL=1 a nulové prediktivní síle? Co by mělo být cílovou metrikou učení?
5. `CO_NEDĚLAT`: 3 věci, které by byly ztrátou času.

Na konci sekce `ZÁPIS_DO_SDÍLENÉ_PAMĚTI`.
