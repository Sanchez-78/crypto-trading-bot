# Code review fáze 3a-2, kolo 3 (úsporné): export a štítky

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 2: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2_r2.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_export.py scripts/research/pdj_labels.py tests/test_pdj_export.py tests/test_pdj_labels.py`.

**Mapování:**
- **1.** Časy (`_int`) musí být nezáporné celé číslo. Záporný čas nálezu → `dbwatch_finding_time_invalid`.
- **4.** Místo se kontroluje v rodiči archivu **před** vytvořením kořene. Při nedostatku vrací `INSUFFICIENT_DATA` bez jakéhokoli zápisu (E1 řádek 1304), takže se pokus nespotřebuje.
- **5.** Výhradní cíle:
  - exportér vytvoří každý cíl kopie i zálohy prázdný přes `O_EXCL|O_NOFOLLOW` před voláním `copy_db_once` nebo `backup_journal`;
  - kontrakt `Env` říká, že kopírka cíl otevře `O_WRONLY|O_NOFOLLOW` bez `O_CREAT`;
  - souběžná `finalize` selže na `O_EXCL` (`journal_copy_exists`).
- **6.** `verify_manifest(root, required)` vyžaduje, aby manifest uváděl přesně soubory přítomné v archivu a navíc všechny povinné soubory čekajícího finálního archivu. Prázdný manifest nebo manifest bez `meta.json` neprojde.
- **7.** Číslování dílů `raw0` v `expected_parts` musí být `0..k−1`, každé číslo jednou. Uložený díl, který seznam neuvádí, znamená poškození.
- **8.** Dotyk v pásmu kotvy se vyhodnocuje před pokrytím. U neúplných dat je proto `conflict` i při mezeře. Test odděluje ticky workeru od dochovaného `raw0`.
- **9.** `entry_wall` i `entry_ts` smějí být `int` i `float`, pokud jsou konečné a shodné.
- **Nová vada.** Chyba čtení schématu kopie (`sqlite3.Error`) i selhání zálohy smažou vlastní kopii a vrátí `INSUFFICIENT_DATA` (`journal_copy_schema` / `journal_copy_failed`).
- **NIT.** Test zpozdí jen zálohu (`backup_delay`) a ověří, že R1 skončilo v okně a záloha až po něm.

Výsledek: 92 testů 3a prošlo.

**Úkol:** ověř tyto body a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~350 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA` s poznámkou.
3. Nové blokující vady.
4. `NIT`: nejvýš 2.
