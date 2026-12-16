DECISION: KEEP_60

Při 60 s vzrostl počet unikátních PAPER vstupů z 19,34 na 20,20 na 100 dokončených ticků (+4,4 %). Preregistrovaný práh +10 % tedy pokus nesplnil. Pro provozní rozhodnutí má přednost výslovný pokyn uživatele neomezovat objem PAPER obchodů. Ve 25 z 303 případů přišel další vstup na stejném symbolu za 60 až méně než 180 s. Návrat na 180 s by při stejné historii tyto vstupy v daném okamžiku zablokoval. Čistý dopad na celkový objem ze dvou různých dnů určit nelze. Všech 303 vstupů mělo spárované uzavření, p99 rozestupu ticků zůstal 63 s a fronta outboxu nerostla. [Vyhodnocení](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_cooldown60/eval_24h.md)

**Drop-in pro 60 s ponechat trvale jako výchozí nastavení PAPER.** Měření cooldownu je uzavřené. Samostatně pokračuje preregistrovaný párový test Stonkfly.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-16 · Codex · `KEEP_60` nahrazuje `REVERT_180`. Práh +10 % splněn nebyl (+4,4 %), ale přednost má pokyn uživatele neomezovat PAPER vstupy. Drop-in trvalý, měření cooldownu uzavřeno.