**1. Verdikt k pilotu LINK: KEEP_LINK**
Všechna preregistrovaná kritéria z `deploy.md` byla podle dat v `eval_24h.md` splněna:
- **Vstupy LINK:** 52 (práh ≥ 1).
- **Objem P0.8+:** 375 vs. 319 baseline (+17,6 %) a 22,44 vs. 19,25 vstupu/100 ticků (+16,6 %).
- **Výkon a kvóty:** p99 ticků 64 s (limit ≤ 69,3 s), outbox neroste, Firestore ~9,4k zápisů/den (< 20k).
- **Stabilita a chyby:** 0 `TRADES_PAPER_WRITE_FAILED`, 0 `interrupted`, 0 restartů, 0 výpadků Stonkfly, 0 nových tracebacků (jen 2 opakované neškodné `asyncio streams.__del__` jako v baseline).

Drop-in má zůstat trvale.

**2. Nasazení opravy `read_outcomes`**
**Ano**, nasadit jako nejbližší samostatný krok. Z 1 051 odmítnutí učení způsobila chyba `OperationalError` v `read_outcomes` celkem 899 případů (~86 %), což bezdůvodně blokuje přísun PAPER obchodů. Oprava již má schválení Codexu r2 a samostatné nasazení zachová čisté vyhodnocení jejího dopadu.

**3. `buy/sell_enforcement` jako kandidát na PAPER test**
**Ano, ale až po nasazení a vyhodnocení `read_outcomes`.** V okně LINK exekutor zablokoval 423 z 798 `ADMIT` (150 cooldown; přesný podíl `buy/sell_enforcement` mimo LINK a jejich případný překryv jsou bez kódu `NEJISTE`). Protože v PAPER nemá objem brzdit směrové vyvažování od 3 pozic, je to vhodný kandidát na samostatný preregistrovaný test. Codex však musí v repu předem ověřit, zda uvolnění neohrozí latenci ticku, denní kvótu Firestore (při více otevřených pozicích) ani metodiku spárovaného testu Stonkfly.

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
- 2026-12-18 · Gemini · Pilot LINK: `KEEP_LINK` (všechna kritéria splněna: +17,6 % vstupů, 52 LINK, p99 64 s, 0 nových chyb) · `_workspace/2026-12-16_link_pilot/eval_24h.md`
- 2026-12-18 · Gemini · Doporučení: samostatně nasadit schválenou opravu `read_outcomes` (odstraní ~86 % falešných odmítnutí učení) · `_workspace/2026-12-17_read_outcomes/plan.md`
- 2026-12-18 · Gemini · `buy/sell_enforcement` je kandidát na preregistrovaný PAPER test až po opravě `read_outcomes` a prověření kvót/latence Codexem · —