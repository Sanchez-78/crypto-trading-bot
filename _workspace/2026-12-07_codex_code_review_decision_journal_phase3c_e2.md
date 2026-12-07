CHANGES_REQUIRED

**Blokující vady**

1. `pdj_e2.py:81,105,523,531` — Pokud `mkdir` selže, protože skupina již existuje, obsluha chyby zavolá `cgroup.kill` nad cizí skupinou a pokusí se ji odstranit. Zamknout souběžné běhy před změnou `+io`, evidovat vlastnictví skupiny a uklízet pouze vlastní prostředky. Nezávisle zajistit úklid při pádu orchestrátoru a ověřit odstranění skupiny i návrat řadiče do původního stavu.

2. `pdj_e2.py:305,358,417,431,459,511` — Kopie živých DB, jejich zdvojení, exporty, čtení capture i kopírování kódu zatěžují disk přímo z neomezeného orchestrátoru. Přesunout všechnu zátěž do ověřené cgroup. Ze `spawn` odstranit Python `preexec_fn` ve vícevláknovém rodiči (`:141`), kde uváznutí před `exec` zablokuje i dohled.

3. `pdj_e2.py:167,202,287,445,494,530` — Čtecí vlákno pouze sbírá řádky. Během dlouhé kopie se stop nekontroluje a pozdější tick může před kontrolou zakrýt překročenou mezeru. Výjimka čtečky může ponechat `alive=True`. Chybí společný dvouhodinový limit, průběžná kontrola paměťových událostí a vynucení 4 GiB během zápisu. Oddělit hlídač od zátěže, zachytit každé překročení a při ztrátě dohledu ukončit celou skupinu. Checkpoint heartbeat vůbec nekontroluje (`pdj_e2_replay.py:232`).

4. `pdj_e2.py:333,344,360` — Absolutní jméno či `..` v manifestu dovolí rootovi otevřít cíl mimo pracovní adresář. Projde i prázdný manifest. Ověřit připnutý manifest, přesnou sadu běžných souborů a cíle bez odkazů. Replay zpřístupnit k zápisu jen pracovní adresář. Ověřit původ skutečné `_dispatch` proti schválenému souboru, pouhé zaznamenání `ms.__file__` nestačí (`pdj_e2_replay.py:106`).

5. `pdj_e2.py:265,306,435,551` — Chybějící 30denní pokrytí neblokuje běh, nulovou špičku nahradí jednička a parametry dovolují zkrátit základnu i capture. Vynutit ≥100 intervalů při platné aktivní identitě, doložené pokrytí close a souvislý 40minutový vstup pro všech sedm symbolů. U párových běhů ověřit pořadí, shodné počty zpráv a dosaženou rychlost.

6. `pdj_e2.py:441,445,472,479` — Writer může skončit před exporty nebo během nich. Prázdný výstup se vyhodnotí jako nula `FAILED` i bez jediného potvrzeného close. Vyžadovat připravenost, průběžnou živost, skutečnou frekvenci 3× špička a potvrzené close během exportů. Writer ukončit řízeně s konečnými počty. Limit pěti pokusů uplatnit na celý export včetně JSON.

7. `pdj_e2_replay.py:168,206,214` — Součty payloadů nedokládají projekci skutečné velikosti na 60 dní. Obě checkpointové dávky sdílejí jedinou přípravu WAL a 500 po sobě vložených řádků nedokládá rozptýlené zápisy. Pro každou dávku samostatně připravit téměř 256MiB WAL, ověřit rozptyl stránek, dokončení checkpointu a maximální přírůstek DB+WAL+SHM.

8. `pdj_e2_replay.py:233`, `pdj_e2.py:368,520,557` — Výjimka replay se uloží jako JSON a proces může skončit kódem 0. I chybějící výsledek, překročené p99 nebo neúspěšné exporty dovolí `completed`. Vyhodnotit povinná měření před verdiktem: párové p99 ≤ základna + 5 ms, běžný provoz i očekávané reakce ochran, projekci ≤3 GiB/60 dní, oba checkpointy, ≥95/100 exportů a nulu `FAILED`. Chybějící předpoklad před startem znamená `NOT_RUN`, selhání za běhu `E2_FAIL`.