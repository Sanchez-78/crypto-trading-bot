**Verdikt: `KEEP_60` (nesouhlasím s `REVERT_180`).**

Podle `SHARED_STATE.md` má slovo uživatele přednost. Požadavek nikdy nesnižovat PAPER objem a maximalizovat učební vzorek stojí výš než preregistrovaný práh +10 %, který měl chránit před škodou či zbytečnou složitostí. Zde však 60 s nezpůsobilo žádnou újmu: p99 ticku zůstalo 63 s, `interrupted` 0, outbox neroste, párování je 100 % a Firestore (~9,3k/den) má rezervu pod limitem 20k.

Naopak návrat na 180 s by zablokoval vstupy v okně 60–<180 s (25 z 303, tj. 8,3 %) a vyžádal si další restart. Ponechání 60 s je objemově neutrální až mírně kladné a neriskuje pokles dat. Rozpor nicméně dle protokolu rozhoduje Codex, případně uživatel.

**Další páky objemu (úzké hrdlo = přísun kandidátů, jen 6 symbolů):**
1. **Rozšíření sady symbolů (shoda s Codexem):** v offline replayi otestovat přidání likvidních párů nad stávající šestici při shodném TP/SL a nákladech. Měřit nárůst vstupů/100 ticků a hlídat strop Firestore (20k/den) i p99 ticku.
2. **Rozpad odmítnutí mimo `symbol_cooldown` (`NEJISTE` složení filtrů v repu):** vytěžit z logů nejčastější důvody zamítnutí kandidátů (např. kvalifikační prahy signálu či limity souběhu) a v offline replayi ověřit jejich uvolnění bez zásahu do TP/SL.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI
2026-12-16 · Gemini · `KEEP_60` (rozpor s Codexem): 60 s neškodí (p99 63 s, Firestore ~9,3k<20k) a návrat riskuje ztrátu objemu proti prioritě uživatele. Další páky: přidat likvidní symboly v replayi a auditovat ne-cooldown odmítnutí kandidátů.