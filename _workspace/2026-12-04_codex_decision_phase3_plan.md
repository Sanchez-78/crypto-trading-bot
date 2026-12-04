# Codex decision — decision journal phase 3 plan and server test protocol

- Date: 2026-12-04
- Basis: user delegated open decisions to Codex and allowed Linux-only tests on the server
- Tokens: 37 340
- Verdict: PLAN_DECIDED

---

PLAN_DECIDED

1. **Rozdělení a pořadí fáze 3**
   1. **3a – přenosná logika, review na Windows.** V `scripts/research/` budou tři moduly. `pdj_evaluate.py` zajistí fit, populaci, P1/P3/P4, přesné sesouhlasení projekcí, `keep_i`, bootstrap a verdikt. `pdj_labels.py` nezávisle přepočte `fast_bad` z archivovaných podkladů. `pdj_export.py` určí pořadí R1/R2, časová okna, opakování kopie, podmínky přijetí a pravidla `INSUFFICIENT_DATA`. Hodiny, kopírování, identitu procesu a doklady dohledu dostane jako vstupy. Dva soubory E1, `test_pdj_evaluate.py` a `test_pdj_export.py`, pokryjí štítky, mapování proti skutečné projekci v testovací DB, sporné případy, mez 2 %, přesnou aritmetiku, chyby exportu i opožděné `drained` s nesprávnou nebo správnou `instance_nonce`.
   2. **3b – Linux po schválení 3a.** Dva moduly `pdj_linux_copy.py` a `pdj_dbwatch.py` zajistí hlídanou kopii s `inotify` a kontrolou držitelů, respektive `fanotify`, identitu inode, kontinuitu dohledu a sken horkých žurnálů. Jeden soubor `test_pdj_linux.py` pokryje skutečné události jádra, záměnu adresáře, odkazy, cizího držitele, commit, rollback, obnovu žurnálu, `ftruncate`, přetečení, pád zapisovatele i restart a opožděné vyprázdnění dohledu. Zapisovatel poběží v samostatném procesu. Čtyři soubory systemd budou `cryptomaster-research-dbwatch.service`, `cryptomaster-research-export@.service` a časovače `cryptomaster-research-{train,final}.timer`. V 3b projdou offline validací. Schválené testy fází 1–2b zůstávají dokladem pro jádro a hooky.
   3. **3c – po schválení 3b.** E2 změří desetiminutovou přehrávku ×1/×3, latence, zahlcení a disk. Export nad dvojnásobnými kopiemi při trojnásobku nejrušnější hodinové četnosti close musí uspět alespoň v 95 % případů do pěti pokusů, s nulou `FAILED` u souběžných close. Zápisy patří do testovacího prostoru. Z E4 sem patří ověření cesty P3, knihovny SQLite používané Pythonem bota, VFS, `mmap_size`, režimu `delete`, ext4, kanonických cest a podpory `fanotify`. Skutečný dry run P3/P4 za `pre_t0` vyžaduje aktivní hooky a souvislý dohled. Patří do fáze 4 před potvrzení `T0`.

2. **Protokol 3b na Hetzneru**
   1. Použít `mktemp -d /tmp/pdj_test_XXXX`, režim `0700`, testovací kopii kódu a ověřené lokální ext4. Root test poběží v odděleném PID a mount namespace s vlastním `/proc`, bez připojených produkčních dat, `/opt`, `.env` a řídicího socketu systemd. Nastavit limity CPU, paměti, I/O, prostoru a času. `MainPID` poskytne testovací proces. Značky `fanotify` smějí cílit jen na testovací inody. Signály smějí dostat jen vlastní potomci testu.
   2. Skutečný skener projde celé **testovací** `/proc/*/fd` před kopií i po ní. Ověří povoleného i cizího držitele podle `(st_dev, st_ino)` a odmítnutí při nečitelném adresáři uživatelského procesu. `find -xdev` začne výhradně v testovacím kořeni s připraveným osiřelým, aliasovaným, prázdným a nulovým žurnálem. Celoplošný sken hostitele patří až ke skutečnému převzetí. Chybějící izolace znamená `NOT_RUN`.
   3. Z hostitele před a po testu pouze odečíst `is-active`, `MainPID` a `ExecMainStartTimestampMonotonic`. Hash živé DB vynechat, protože legitimní zápis bota jej může změnit a jeho výpočet by četl zakázanou cestu. Ochranu dokládá izolace cest. Po ukončení potomků a uzavření hlídačů odstranit pouze ověřený vlastní dočasný adresář.

3. **Volby implementace**
   1. Archiv bude adresář v `research_archive/` s původními bajty, metadaty JSON a manifestem SHA-256. Konečný archiv uzavřít až po doplnění zálohy výzkumné WAL DB po `period_end` a `end_kind`. Exportér poběží jako samostatný proces. Platí první automatický pokus v okně včetně předepsaných interních opakování kopie.
   2. `pdj_evaluate.py fit` poběží na serveru nad archivem TRAIN a uloží parametry, `freeze` a hashe do termínu §B. `evaluate` poběží offline pouze nad ověřeným archivem a zmrazenými parametry. Projekce porovnat přesně včetně `NULL`. Pro finanční metriky převádět sesouhlasený `float` přímo na `Fraction`.

**Rizika**

- `-xdev` omezuje přechod mezi souborovými systémy. Rozsah procházení určuje také výchozí adresář.
- Zátěž E2 může ovlivnit latenci bota i při izolovaných cestách. Při dopadu na službu měření ukončit.