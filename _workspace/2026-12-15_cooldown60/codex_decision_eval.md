DECISION: REVERT_180

Předem stanovené pravidlo požadovalo alespoň **+10 % unikátních vstupů P0.8+ na 100 dokončených ticků**. Ve srovnatelných 21,75hodinových oknech vzrostla četnost z 19,34 při 180 s (288 vstupů / 1 489 ticků) na 20,20 při 60 s (303 / 1 500). Naměřených **+4,4 %** podmínku nesplnilo. Ostatní podmínky prošly. Všech 303 vstupů při 60 s mělo spárované uzavření, p99 rozestupu ticků zůstal 63 s, `interrupted` byl nulový a fronta outboxu nerostla. [Pravidlo](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_cooldown60/deploy.md) · [Vyhodnocení](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_cooldown60/eval_24h.md)

**Návrat může snížit objem PAPER.** Při 60 s vzniklo 25 vstupů za 60 až méně než 180 s od předchozího vstupu na stejném symbolu. Delší interval by při stejné předchozí historii tyto vstupy v daném okamžiku zablokoval. Některé mohly přijít později. Srovnání dvou různých dnů proto neurčuje čistý úbytek po návratu. Práh +10 % je v napětí s cílem zachovat i malý skutečný přírůstek. **Pro tento pokus má podle výslovného zadání přednost preregistrované pravidlo.** Imaginární ztráta PAPER do verdiktu nevstupuje.

**Návrat na 180 s provést jako samostatnou změnu.** Odstranit pouze drop-in pro 60 s, provést `daemon-reload` a ověřit účinnou hodnotu 180 s. Na nulu otevřených pozic čekat nejvýše 30 minut. Pokud nula nenastane, restart odložit. Po restartu ověřit 180 s v procesu, režim PAPER, `tick complete` a signál Stonkfly.

**Další test zaměřit na přísun kandidátů.** Odmítnutí kvůli cooldownu klesla z 340 na 114, počet obchodovaných symbolů zůstal šest. V offline replayi přidat předem vybraný likvidní pár se souvislými daty a spustit stávající generátory při 180 s. Proti původní šestici na stejných tickách porovnat počet unikátních kandidátů i výsledných vstupů na 100 ticků. Rozpočet, TP/SL a náklady v obou větvích nastavit shodně.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-16 · Codex · `REVERT_180`: +4,4 % vstupů/100 ticků při požadavku ≥ +10 %. Dopad návratu na objem je nejistý. Další test má ověřit přínos rozšíření sady symbolů v offline replayi.