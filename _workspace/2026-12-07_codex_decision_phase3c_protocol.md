# Codex decision — decision journal phase 3c protocol (E2 / E4)

- Date: 2026-12-07
- Tokens: 25 690
- Verdict: PROTOCOL_DECIDED

---

PROTOCOL_DECIDED

1. **E2 na produkčním serveru.** Použít zachycené ticky se symboly, pořadím a časovými rozestupy. Pro ×1 i ×3 měřit deset minut skutečného času, při ×3 přehrát 30 minut záznamu. Syntetické vstupy použít pro řízené zahlcení. Z ověřené konzistentní kopie produkčního close žurnálu spočítat maximum unikátních dokončených close v klouzavém okně 3 600 s za posledních 30 dní. Doložit pokrytí, hranice okna a počet. Chybějící historii ani záznam ticků nenahrazovat odhadem.

   Přehrávat v izolovaném procesu podle 3b, bez produkčních cest, s testovací kopií schváleného kódu. Nad totožným vstupem párově měřit skutečnou `_dispatch` s flagem vypnutým a zapnutým, včetně aktivního workeru, writeru a souběžných značek. `perf_counter_ns` měří celou `_dispatch` i samostatně čekání na zámek. Uložit p50/p99, dosaženou četnost, ztráty a `worker_lag_s`. Samotný mikrobenchmark hooku přehrávku nenahradí.

   Navržené limity pro celou testovací skupinu jsou `nice +19`, CPU 50 % jednoho jádra, RAM 512 MiB, čtení i zápis po 10 MiB/s, testovací prostor nejvýše 4 GiB, čas dvě hodiny. Předem ověřit vynutitelnost a místo včetně exportů. Zachovat rezervu `6 GiB + 4U + 256 MiB` podle A5. Z desetiminutové základny v journald určit p99 rozestupu pravidelného průchodu pipeline. `PAPER_ENTRY` závisí na signálech. Bez doloženého pravidelného indikátoru zátěž nespouštět. Ukončit vlastní procesy ihned při mezeře nad 2× základní p99, nové chybě pipeline/close, změně aktivity, PID či času startu služby, ztrátě monitoringu nebo dosažení zdrojového limitu.

2. **E4 jen čtením.** V instalovaném stromu ověřit jediné otevření s důvodem `P0_8_PLUS_EVIDENCE_COLLECTION` z `run_live_tick`, jediné příslušné vlákno včetně synchronní větve plánovače a jediné spuštění vlákna. První příkaz se značkou ověřit ve schváleném postimage, po instalaci znovu. Prověřit všechny `sqlite3.connect` k oběma DB, jejich konstanty, absenci přepnutí VFS a nastavení `mmap_size`. Přes `/proc/MainPID` doložit interpret a mapovanou knihovnu. Shodným Pythonem zjistit `sqlite_version`, `compile_options` bez obou voleb `ENABLE_[BATCH_]ATOMIC_WRITE`, na novém souborovém spojení nad kopií `mmap_size=0` a výchozí unixový VFS (`SQLITE_FCNTL_VFSNAME`).

   Pro obě DB ověřit lokální ext4, kanonické komponenty včetně `WorkingDirectory` a `data/`, běžný soubor a `st_nlink=1`. Režim `delete` doložit konzistentní kopií a nastavením všech provozních spojení. Hlavička sama nerozliší DELETE/TRUNCATE/PERSIST. Ověřit root přístup exportéru k `/proc/*/fd`, `CONFIG_FANOTIFY` a doklad 3b o `fanotify_init` a `FAN_MODIFY` se správným PID na témže ext4 a jádře. Nedoložená položka znamená `NOT_VERIFIED` a blokuje přijetí E4. Dry run P3/P4 patří do fáze 4 před `T0`.

3. **Dva skripty** `pdj_e2.py` a `pdj_e4.py`. Do `_workspace/` uložit protokol, hashe vstupů a kódu, limity, časové řady, počty pokusů, doklady E4 a verdikt. `E2_PASS` vyžaduje obě rychlosti, p99 `_dispatch` ≤ příslušná základna + 5 ms, běžný provoz bez poruch a správné ochrany při zpomalení, zastavení workeru/writeru a zahlcení. Změřit bajty na pokus, otevření a cestu, projekci ≤ 3 GiB/60 dní a přírůstek DB+WAL+SHM ≤ `4U + 256 MiB` při checkpointu s téměř 256MiB WAL pro dávku 2 MiB i 500 rozptýlených řádků. Na dvojnásobných kopiích při 3× špičce close musí ≥95 ze 100 předem určených exportů uspět do pěti pokusů, s nulou `FAILED` u souběžných close. Zaznamenat délky kopií a důvody opakování. Překročení nebo bezpečnostní stop znamená `E2_FAIL`, chybějící předpoklad před startem `NOT_RUN`.

**Rizika**

- `/tmp` a `/opt` sdílejí disk i latenci I/O.
- Krátká retence journald může znemožnit průkaznou základnu.