**1. PRICINA**

Běh 6 skončil `E2_FAIL` v kroku `off_x3`. Pořadí kroků a oba uložené výsledky ×1 určují krok selhání. Přesné místo alokace JSON nezachycuje. Nejpravděpodobnější příčinou je `load_prefix`: pro 1 800 sekund drží současně 1 200 892 Python n-tic, každou s časovým posunem, symbolem a čtyřmi čísly `float`. Během přehrávání navíc roste seznam latencí. V tomto kroku je žurnál vypnutý. Paměťový problém proto přisuzuji měřicímu skriptu. Hlídač správně zastavil při 477 409 280 B, z toho 472 514 560 B anonymní paměti. `oom` i `oom_kill` byly nulové, `max=709` je pouze evidovaný čítač. [Načtení prefixu](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2_replay.py:144) · [Pořadí kroků](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:72)

**2. PROJEKCE**

6,45 GB za 60 dní odpovídá 6,01 GiB při limitu 3 GiB. Jde o samostatný důvod k zamítnutí. Samotná tabulka `path_parts` zabrala 446 464 B pro dvě dokončené cesty BTC. Při schválených 300 cestách denně vychází jen tato tabulka na 4,02 GB za 60 dní. Po započtení 20 000 pokusů denně a tabulky `health` zbývá přibližně **60,5 kB na cestu** proti naměřeným **240 kB**. Dvě cesty dávají nejistý odhad dlouhodobého průměru, ale jejich objem je skutečně změřený. Pro pouhou opravu vzorce chybí důkaz. [Výpočet projekce](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2_replay.py:247) · [Limit verdiktu](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:987)

**3. ROZHODNUTÍ**

**Běh 7 nyní neschvaluji.** V replay doporučuji zachovat validaci před měřením a uložit prefix do kompaktního binárního pole s indexem symbolu. Stejně kompaktně ukládat latence dispatch a zámku, včetně výpočtu přesných percentilů. Regresní test má ověřit shodu pořadí, hodnot, časování a percentilů, přijetí posledního záznamu přesně na hranici a odmítnutí vadné sekvence či počtu. Izolovaně ověřit ×3 s alespoň 1 200 892 řádky pod stávajícím paměťovým limitem.

Před dalším E2 offline změřit přírůstek SQLite proti prázdnému schématu a délku uložených dat podle segmentu a cesty na předem určeném širším vzorku včetně hustého provozu BTC. Pokud projekce dál přesáhne 3 GiB, ukončit opakování E2 a vrátit formát `path_parts` k návrhu a review. Běh 7 připadá v úvahu po review paměťové opravy a doložení projekce ≤ 3 GiB při schválených denních počtech. Změna metodiky odhadu rovněž vyžaduje review.

**4. BASELINE_MEZERY**

Závažné zpoždění baseline neukazuje. Patnáct ze 100 intervalů trvalo 0,75–7,60 s. Každý spolu s následujícím intervalem pokryl 56,0–64,8 s, což odpovídá dodatečnému dokončení ticku uvnitř přibližně minutového cyklu. P99 byl 65,74 s, maximum 65,75 s, PID zůstal 1464589 a baseline byla bez zaznamenaných chyb. Příčinu pravidelnosti ani souvislost s nasazením A–C samotná časová razítka neurčují. [Výsledek běhu 6](C:/Projects/CryptoMaster_srv/_workspace/2026-12-10_pdj_e2_run6_result.json)