# Code review fáze 3b, kolo 2 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 1: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3b.md`;
- změny: `git diff HEAD~1 -- scripts/research/ systemd/research/ tests/pdj_linux_selftest.py tests/pdj_linux_run.sh tests/test_pdj_export.py`.

**Mapování vad kola 1:**
1. **Start dohledu.** Obě DB se otevřou `O_NOFOLLOW` a ověří přes `fstat` proti cestě. Značka se nastaví přes **držený fd** (`fanotify_mark(..., dirfd=fd, pathname=NULL)`). Záznam `start` (s `db_ident` a identitou služby) se zapíše až po úspěchu všech značek. Jakékoli selhání ukončí dohled bez `start` (`WatchError`).
2. **Identita.**
   - Kopírka porovnává držený inode s `db_ident` posledního `start` před převzetím (`takeover_identities` → `copy_once(..., expected_ident)`); chybějící nebo jiný inode → `not_the_inode_marked_at_takeover`.
   - Dohled kontroluje identitu cest v každém průchodu.
   - Identita služby je dvojice `(MainPID, ExecMainStartTimestampMonotonic)`. Průchod s událostmi ji přečte znovu: změna → `mainpid_change`; `MainPID ≤ 0` nebo jiný PID → `foreign_db_write`.
3. **Log.**
   - Log je otevřený vůči ověřenému adresáři (`O_NOFOLLOW`) a drží se.
   - Před každým zápisem se ověří typ, `st_nlink == 1` a shoda identity fd s cestou.
   - Zápis dopíše celý buffer ve smyčce s `fsync`. `drained` vzniká až po úspěšném zápisu nálezů; výjimka průchod ukončí.
4. **Sken.**
   - Horké žurnály: `os.walk(onerror=raise)` a chyby čtení se propagují; toleruje se jen zmizelý žurnál.
   - Kořeny musí pokrýt souborové systémy obou DB. Bez `--root` se berou `findmnt -t ext4,xfs,btrfs,tmpfs`; chyba skenu → exit 2.
   - Držitelé v `/proc`: toleruje se jen zánik procesu nebo fd (`FileNotFoundError`, `ProcessLookupError`), jinak `Fail`.
5. **Cíle.**
   - Exportér předá kopírce držený fd výhradně vytvořeného cíle (kontrakt `copy_db_once(src, fd)`). Kopírka ověří, že jde o prázdný soubor s jediným odkazem, a nic neotevírá s `O_TRUNC`. Exportér po kopii ověří, že cesta stále jmenuje držený inode.
   - Cíl zálohy se drží přes fd a jeho identita se po zálohe ověří (`archive_target_swapped`).
   - Log viz bod 3.
6. **`python3 -I`.** Oba vstupní skripty si samy přidají adresář svého `realpath`. Self-test spouští `python3 -I <skript> --help` a vyžaduje exit 0 a `usage`.
7. **Spouštěč.**
   - Stav hostitele se čte s návratovým kódem `systemctl` a vyžaduje `active`, kladný `MainPID` i čas startu (exit 4).
   - Izolaci ověřují inody namespace: PID a mount namespace se musí lišit od hostitele (inody předané z vnějšku) a `/proc/1` musí patřit vlastnímu PID namespace.
8. **Self-test.**
   - Prochází přesná sada `EXPECTED`; prázdná sada ani chybějící případ neprojdou.
   - Nové případy:
     - commit z jiného procesu;
     - přelití a `ROLLBACK`;
     - obnova horkého žurnálu jiným procesem během kopie;
     - záměna adresáře před sledováním (hook `_libc`) i během kopie;
     - jiný než označený inode;
     - pád zapisovatele pod aliasem (pevný odkaz);
     - skutečná změna `MainPID` (zapisovatel prohlášený za službu);
     - opožděné vyprázdnění fronty s verdiktem exportéru;
     - připravenost k převzetí;
     - záloha WAL přes read-only bind mount se souběžným zapisovatelem.
   - Přetečení `fanotify` je vstříknuté přes zdroj událostí, protože fanotify slučuje události téhož objektu a skutečně ho vyvolat nejde.

**Rozhodnutí:**
- *(1)* Startovní `nlink_changed` blokuje převzetí přes `takeover_ready` (CLI `check-ready`), který vyžaduje nulový počet nálezů od posledního `start`.
- *(2)* Zapisovatelné výjimky pro `-shm`/`-wal` jsou odstraněny. Záloha čte `mode=ro`; pokud SQLite odmítne, vrátí se `INSUFFICIENT_DATA`. Self-test ověřuje oba možné výsledky se souběžným zapisovatelem.
- *(3)* Timer `finalize` ponechán.

Výsledek: 99 přenositelných testů prošlo. Self-test na serveru zatím neběžel.

**Úkol:** ověř body 1–8 a že nevznikla nová vada podle kritérií kola 1.

**Formát** (nejvýš ~500 slov):
1. První řádek: `APPROVE_PHASE3B` nebo `CHANGES_REQUIRED`. Druhý řádek: `PROTOCOL_APPROVED` nebo `PROTOCOL_CHANGES`.
2. Tabulka bodů 1–8 se sloupci bod / stav (`OK` / `VADA`) / poznámka.
3. Nové blokující vady.
4. `NIT`: nejvýš 3.
