# Codex code review — decision journal phase 3b (round 3)

- Date: 2026-12-07
- Tokens: 35 946
- Verdict: CHANGES_REQUIRED / PROTOCOL_CHANGES

---

CHANGES_REQUIRED  
PROTOCOL_CHANGES

| Bod | Stav | Zjištění |
|---|---|---|
| 1 | OK | Schválení z kola 2 platí. Diff nemění označení inode před zápisem `start`. |
| 2 | OK | Při změně identity služby v dávce se zápisy vzniknou `mainpid_change` i `ambiguous_writer`. Druhý nález je v `HOT_KINDS` a blokuje export. |
| 3 | OK | `Log._check` před zápisem porovnává zařízení a inode drženého adresáře s adresářem na provozní cestě. |
| 4 | VADA | `mount_point` odvozuje kořen pouze ze změny `st_dev`. U bind mountu podadresáře na jiný filesystém tak přijme dílčí strom jako celý filesystém. Sken může vynechat sourozenecký žurnál. Ověřit také kořen připojeného stromu podle `/proc/self/mountinfo`. `pdj_dbwatch.py:221–230`. |
| 5 | VADA | Zapečetění v soukromém adresáři a zveřejnění přes `os.link` jsou v pořádku. Při chybě zálohy před zveřejněním ale `_finalize` volá `remove_copy(dst)` a může smazat mezitím vzniklý cizí soubor nebo jeho SQLite sidecary. Před úspěšným zveřejněním uklízet pouze soukromý adresář. `pdj_export.py:498–505`. |
| 6 | OK | Schválení izolovaných vstupních bodů z kola 2 platí. |
| 7 | OK | Nečitelný závěrečný stav ukončí skript kódem 4 před porovnáním snímků. |
| 8 | OK | WAL test vyžaduje commit před `ready`, exit zapisovatele 0 a při úspěšné záloze přesně 500 původních řádků a alespoň jeden řádek `w`. |
| Převzetí | VADA | Kontrola ověřuje boot, nálezy a čerstvost `drained`. Pokud však v obou záznamech chybí `instance_nonce`, porovnání `None == None` přijme nedoloženou identitu. Vyžadovat platný nonce posledního `start`. `pdj_dbwatch.py:214–217`. |
| NIT z kola 2 | OK | Chyba i timeout `findmnt` vracejí exit 2. |

**Nová blokující vada protokolu.** `test_dbwatch_real_mainpid_change` vyžaduje přesně `["mainpid_change"]`. Po opravě bodu 2 správný výsledek obsahuje také `ambiguous_writer`, takže povinný self-test selže. Aktualizovat očekávanou dvojici a ověřit odmítnutí exportu. `tests/pdj_linux_selftest.py:353`.

**NIT.** Kontrola označená `dead/old drained` probíhá před prvním `one_pass()`. Doplnit případ se skutečným starým `drained`. `tests/pdj_linux_selftest.py:451`.

Testy v tomto review `NOT_RUN`. Zadání uvádí 35 úspěšných testů exportu. Serverový self-test dosud neproběhl.