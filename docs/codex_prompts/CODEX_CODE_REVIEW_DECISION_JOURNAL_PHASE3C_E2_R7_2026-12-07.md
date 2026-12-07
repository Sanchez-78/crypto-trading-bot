# Code review fáze 3c: E2 skripty, kolo 7 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 6 (`CHANGES_REQUIRED`, 4 vady): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r6.md`.

**Ke čtení** (jen změněná místa v `scripts/research/pdj_e2.py`):
- `JANITOR`;
- konstanta `LOCK`;
- začátek `run` až po `try:` s manifestem;
- v bloku `finally` funkce `run` jen větev pro nepotvrzený úklid.

**Opravy:**

1. **Čtení záznamu.** Janitor otevírá záznam přímo, bez `lexists`. Jen `FileNotFoundError` znamená „bez změn“. Každá jiná chyba čtení nebo neplatný obsah vrátí rc 4 ještě před úklidem.
2. **Selhání janitoru při startu.** Vše od úspěšného `mkdtemp()` až po `flush()` předaného JSON je v `try/except BaseException`. Při výjimce (včetně `BrokenPipeError` a selhání `mkdir work/`) janitor smaže řídicí adresář a skončí s rc 3, nebo s rc 7, pokud adresář smazat nešlo.
3. **Zámek.** `LOCK = "/tmp"` je existující stabilní adresář otevřený `O_RDONLY|O_DIRECTORY|O_NOFOLLOW` a `flock` na něm nic nevytváří. Když ho nejde otevřít, výsledek je `NOT_RUN`.
4. **Čekání na janitor.**
   - Při selhání inicializace orchestrátor zavře stdin (EOF) a čeká až 300 s, nikdy nevolá `kill`.
   - Report uvádí skutečné `janitor_rc` (nebo `still_running_pid_*`), `control_dir` a `control_dir_removed`.
   - Totéž platí ve `finally` pro nepotvrzený úklid.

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
