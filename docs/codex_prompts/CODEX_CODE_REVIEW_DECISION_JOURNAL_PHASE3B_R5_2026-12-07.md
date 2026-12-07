# Code review fáze 3b, kolo 5 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 4: `_workspace/2026-12-07_codex_code_review_decision_journal_phase3b_r4.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_dbwatch.py tests/pdj_linux_selftest.py`.

**Mapování:**
- **4. Mount.** `mount_of` otevře cestu (`O_PATH`), z `/proc/self/fdinfo/<fd>` přečte `mnt_id` a záznam v `mountinfo` vybere podle tohoto ID. Skrytý (překrytý) mount se tak nikdy nevybere. Test připojí celý tmpfs na `hidden/db` a pak přes `hidden` bind podadresáře. Viditelné `hidden/db` musí dát `partial_tree_mount`.
- **Protokol.** `takeover` se v testu změny `MainPID` zaznamená skutečně po vytvoření watcheru (po jeho `start`) a před uvolněním zapisovatele.

Výsledek: self-test na serveru zatím neběžel.

**Formát** (nejvýš ~200 slov):
1. První řádek: `APPROVE_PHASE3B` nebo `CHANGES_REQUIRED`. Druhý řádek: `PROTOCOL_APPROVED` nebo `PROTOCOL_CHANGES`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
