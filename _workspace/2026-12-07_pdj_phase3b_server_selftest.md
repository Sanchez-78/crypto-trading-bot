# Fáze 3b: self-test na serveru (2026-12-07)

**Základ:** Codex `APPROVE_PHASE3B` + `PROTOCOL_APPROVED` (kolo 5, `_workspace/2026-12-07_codex_code_review_decision_journal_phase3b_r5.md`). Uživatel 2026-12-04 povolil linuxové testy na serveru a sporné body svěřil Codexu.

**Jak to běželo:**
1. Na serveru vznikl dočasný adresář `/tmp/pdj_stage_rZLb` (0700) a do něj se nakopírovalo pět souborů z repa:
   - `pdj_export.py`, `pdj_linux_copy.py`, `pdj_dbwatch.py`;
   - `pdj_linux_selftest.py`, `pdj_linux_run.sh`.
2. `sh pdj_linux_run.sh` vytvořil `/tmp/pdj_test_XXXX` a self-test spustil v izolovaném prostředí:
   - `unshare` s vlastním PID a mount namespace a vlastním `/proc`;
   - `/opt` a `/run/systemd` zakryté prázdným tmpfs;
   - omezení `nice 19`, `ionice -c3`, `prlimit` a `timeout 900`.
3. Po běhu se smazal adresář testu i staging. Následná kontrola našla 0 souborů `/tmp/pdj_*`, žádný zbylý mount a `cryptomaster` `active`.

**Výsledek:**
- 24 z 24 případů `ok`, sada přesně podle `EXPECTED` (žádný chybějící ani navíc), `EXIT=0`.
- Záloha WAL přes read-only bind se souběžným zapisovatelem skončila jako `copied`. `quick_check` prošel, kopie obsahuje 500 původních řádků a potvrzený řádek `w`.
- Hostitel (jen čtení) před i po běhu:
  - `ActiveState=active`;
  - `MainPID=3840326`;
  - `ExecMainStartTimestampMonotonic=18420971775194`.

  Stav se nezměnil.

**Pokryté případy:**
- vstupní body pod `python3 -I`;
- čistá kopie;
- zahozené kopie:
  - commit z jiného procesu;
  - přelití a `ROLLBACK`;
  - obnova horkého žurnálu během kopie;
  - `ftruncate`;
  - záměna adresáře před sledováním i během kopie;
  - přetečení `inotify`;
- odmítnuté kopie:
  - otevřená transakce zapisovatele;
  - cizí držitel (povolený držitel projde);
  - symbolický a pevný odkaz;
  - jiný než označený inode;
  - neprázdný cíl;
- dohled:
  - cizí zápis;
  - skutečná změna `MainPID` (`mainpid_change` + `ambiguous_writer` → export odmítne);
  - pád zapisovatele pod aliasem;
  - náhrada DB a pevný odkaz;
  - přetečení (vstříknuté);
  - opožděné vyprázdnění fronty → verdikt exportu;
  - restart dohledu → odmítnutí;
  - připravenost k převzetí;
- sken horkých žurnálů: celý souborový systém, odmítnutí podadresáře a skrytého mountu;
- záloha WAL jen pro čtení se souběžným zapisovatelem.
