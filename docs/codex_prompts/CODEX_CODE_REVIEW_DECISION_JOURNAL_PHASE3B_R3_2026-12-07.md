# Code review fáze 3b, kolo 3 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 2: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3b_r2.md`;
- změny: `git diff HEAD~1 -- scripts/research/ tests/pdj_linux_selftest.py tests/pdj_linux_run.sh`.

**Mapování vad kola 2:**
- **2.** Změna identity služby v dávce se zápisy zapíše `mainpid_change` a navíc `ambiguous_writer`. `ambiguous_writer` je v `HOT_KINDS` exportu, takže export zablokuje.
- **3.** `Log._check` ověřuje i to, že cesta k adresáři logu stále jmenuje držený adresář (identita `fstat(dfd)` vůči `stat(dir)`). Po přejmenování adresáře dohled skončí.
- **4.** Každý kořen skenu horkých žurnálů musí být kořenem svého souborového systému (`mount_point(r) == r`). Kořen souborového systému každé DB musí být mezi kořeny. Test na vlastním tmpfs pokrývá žurnál v sourozeneckém adresáři i odmítnutí podadresáře.
- **5.** Záloha jde do čerstvého soukromého adresáře 0700 (`mkdtemp` v archivu), tam se zapečetí a zveřejní přes `os.link`. Nic se nepřepíše; při obsazeném jméně nastane `FileExistsError`. Adresář se pak smaže. SQLite tak nikdy neotevírá podstrčené jméno v archivu.
- **7.** Nečitelný závěrečný stav hostitele zachová exit 4.
- **8.** Ve WAL testu hlásí zapisovatel `ready` až po potvrzeném commitu. Vyžaduje se jeho exit 0. Po úspěšné záloze se ověří 500 původních řádků a aspoň jeden potvrzený řádek `w`.
- **Nová vada.** `takeover_ready(records, since_mono, boot_id)` vyžaduje:
  - poslední `start` z aktuálního bootu;
  - žádný nález od něj;
  - `drained` téže instance s `drain_start_mono > since_mono`, kde `since_mono` je začátek kontroly.

  CLI `check-ready` čeká na takový záznam nejvýš 15 s.
- **NIT.** Selhání nebo timeout `findmnt` vrací exit 2.

Výsledek: 35 testů exportu prošlo. Self-test na serveru zatím neběžel.

**Formát** (nejvýš ~350 slov):
1. První řádek: `APPROVE_PHASE3B` nebo `CHANGES_REQUIRED`. Druhý řádek: `PROTOCOL_APPROVED` nebo `PROTOCOL_CHANGES`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
4. `NIT`: nejvýš 2.
