# Code review fáze 3b, kolo 4 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 3: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3b_r3.md`;
- změny: `git diff HEAD~1 -- scripts/research/ tests/pdj_linux_selftest.py`.

**Mapování:**
- **4. Kořeny skenu.** `mount_point` se odvozuje z `/proc/self/mountinfo`: nejdelší prefix bodu připojení, pozdější záznam vyhrává. Pole `root` musí být `/`, jinak `partial_tree_mount`. Bind mount podadresáře proto neprojde jako celý souborový systém. Escapované cesty se dekódují.
- **5. `finalize`.** Při chybě zálohy před zveřejněním se uklízí jen soukromý adresář (`_backup_into`, `finally`). Na `dst` se nesahá, protože tam nic našeho není.
- **Převzetí.** Poslední `start` musí mít neprázdný řetězec `instance_nonce`, jinak `start_without_nonce`. Pokrývá to test.
- **Protokol.** `test_dbwatch_real_mainpid_change` očekává `["mainpid_change", "ambiguous_writer"]` a ověří, že verdikt exportu je `dbwatch_ambiguous_writer`.
- **NIT.** Test připravenosti nejdřív vytvoří skutečný starý `drained` a ověří `no_fresh_drained`; po novém průchodu `ready`.

Výsledek: 35 testů exportu prošlo. Self-test na serveru zatím neběžel.

**Formát** (nejvýš ~250 slov):
1. První řádek: `APPROVE_PHASE3B` nebo `CHANGES_REQUIRED`. Druhý řádek: `PROTOCOL_APPROVED` nebo `PROTOCOL_CHANGES`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
