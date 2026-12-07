# Code review fáze 3c: E2 skripty, kolo 6 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 5 (`CHANGES_REQUIRED`, 4 vady): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r5.md`.

**Ke čtení** (jen změněná místa):
- `scripts/research/pdj_e2.py`: `JANITOR`, `TestCgroup.__init__` a začátek `run` až po `try:` s manifestem; v bloku `finally` funkce `run` jen řádky s `control_dir`;
- `scripts/research/pdj_e2_replay.py`: `synthetic` a větev `overload` v `replay`.

**Opravy:**

1. **Záznam o změnách.**
   - Janitor rozlišuje chybějící soubor (nic se nezměnilo) od neplatného obsahu. Neplatný obsah je ne-dict, `cgroup` není `str` nebo `io_before` není `bool`, popřípadě soubor nejde přečíst. V tom případě vrátí rc 4, nezasáhne a záznam ponechá.
   - Chyba čtení řadiče při ověření znamená rc 6.
2. **Řídicí adresář vytváří sám janitor.**
   - Janitor vytvoří `/tmp/pdj_e2_*` (0700) s `work/` a vygeneruje cestu skupiny. Pak pošle orchestrátoru jeden řádek JSON a čeká na stdin.
   - Orchestrátor do té doby na hostiteli nic nevytvořil. Pokud zemře, janitor dostane EOF a adresář uklidí.
   - Selhání inicializace pošle janitoru EOF, počká na něj a výsledek je `NOT_RUN` s `janitor_rc`.
   - `TestCgroup` přijme jen cestu `^/sys/fs/cgroup/pdj_e2_[0-9a-f]{12}$`.
   - Report uvádí přesnou cestu `control_dir`.
3. **Medián** se počítá přes `statistics.median`.
4. **Sekundový čítač i celkový počet** vycházejí z jednoho okamžiku po `_dispatch`. Ticky po konci okna se nepočítají. `sent = sum(per_s)` a práh 40 000 se vyhodnocuje z něj.

**Úkol:** ověř opravy 1–4 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~400 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–4 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
