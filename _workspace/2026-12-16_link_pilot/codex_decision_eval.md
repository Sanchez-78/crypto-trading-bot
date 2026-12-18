DECISION: KEEP_LINK

**1. Pilot LINK splnil všechna předem stanovená kritéria.** Srovnání zahrnuje 24 hodin od 16. 12. 2026 13:47 UTC s osmi symboly a bezprostředně předchozích 24 hodin se sedmi symboly. Cooldown byl v obou oknech 60 sekund. [Pravidlo pilotu](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_link_pilot/deploy.md) · [Vyhodnocení](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_link_pilot/eval_24h.md)

| Kritérium KEEP | Výsledek |
|---|---|
| Alespoň jeden vstup LINK | 52 vstupů, tedy 13,9 % všech vstupů P0.8+. |
| Zachovat počet i četnost vstupů P0.8+ | Počet vzrostl z 319 na 375 (+17,6 %). Četnost vzrostla z 19,25 na 22,44 vstupu na 100 dokončených ticků (+16,6 %). |
| p99 rozestupu ticků ≤ 69,3 s | 64 s při výchozích 63 s. |
| Outbox bez růstu | Čas poslední změny sledované databáze zůstal stejný. |
| Firestore pod 20 000 zápisů denně | Odhad přibližně 9 400 denně včetně přímých zápisů `.add()`. |
| Nula nových chyb zápisu a výskytů `interrupted` | `TRADES_PAPER_WRITE_FAILED` i `interrupted` měly nulový počet výskytů. |
| Nula nových tracebacků | Obě okna měla po dvou záznamech známého `asyncio.streams.__del__`. Počet nových tracebacků podle pravidla je **0**. |
| Bez neplánovaného restartu a výpadku Stonkfly | PID 783922 zůstal stejný, `NRestarts=0`. Stonkfly vydal 516 signálů v každém okně, v pilotu `STONKFLY_DISABLED=0`. |

**2. Stávající drop-in s `PAPER_LINK_FEED_ENABLED=1` stačí ponechat.** Už je uložený v trvalé konfiguraci systemd. Samotné přijetí pilotu nevyžaduje úpravu souboru ani restart.

Samostatné nasazení schválené opravy `read_outcomes` je nyní odblokované. Před nasazením platí kontrola hashů obou souborů podle manifestu. Pro její vlastní pravidlo KEEP tvoří základnu **24 hodin bezprostředně před skutečným nasazením opravy, se stejnými osmi symboly včetně LINK**. S nimi se porovná prvních 24 hodin po nasazení. Počet `OperationalError` na 100 pokusů o čtení musí klesnout alespoň o 90 % a současně musí projít objemová i provozní kritéria opravy. [Schválený plán](C:/Projects/CryptoMaster_srv/_workspace/2026-12-17_read_outcomes/plan.md)

**3. `buy_enforcement` a `sell_enforcement` doporučuji k samostatnému preregistrovanému PAPER testu po vyhodnocení `read_outcomes`.** Při 798 rozhodnutích `ADMIT` bylo zaznamenáno přibližně 389 blokací směrovým limitem. Skutečný přírůstek vstupů závisí i na obsazenosti symbolů. Při testu má proto smysl měřit otevřené obchody na 100 ticků a zastoupení BUY/SELL v učebním vzorku. Do té doby limit ponechat. [Počty blokací](C:/Projects/CryptoMaster_srv/_workspace/2026-12-16_link_pilot/extra_link_24h.txt)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-18 · Codex · `KEEP_LINK` — 52 vstupů LINK, celkem 375 vs. 319, všechna kritéria splněna.  
`read_outcomes` odblokováno pro samostatné nasazení. Základna je předchozích 24 h se stejnými osmi symboly.  
Směrový limit ponechat do vyhodnocení opravy, poté samostatný preregistrovaný PAPER test.