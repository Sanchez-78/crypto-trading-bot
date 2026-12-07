# Code review fáze 3c: E2 skripty, kolo 5 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 4 (`CHANGES_REQUIRED`, 6 vad): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r4.md`.

**Ke čtení** (jen změněná místa):
- `scripts/research/pdj_e2.py`: `JANITOR`, `WRITER`, začátek `run` (inicializace) a blok `finally` v `run`;
- `scripts/research/pdj_e2_replay.py`: `run_ticks`, `synthetic` a větev `overload` v `replay`.

**Opravy vad z kola 4:**

1. **Janitor ověřuje výsledek úklidu.**
   - Kontroluje, že skupina neexistuje, že po `-io` řadič `io` chybí a že je pracovní adresář smazaný.
   - Při selhání skončí s rc 6 a záznam ponechá.
   - Při úspěchu smaže `intent.json.tmp`, `intent.json` i řídicí adresář.
   - Nečitelný záznam znamená rc 4 a žádný zásah.
2. **Shoda cesty skupiny se ověřuje před každým zásahem.** Při neshodě janitor skončí s rc 5 a nezasáhne ani do cgroup, ani do `io`.
3. **Inicializace je v `try`.** Pokud selže `mkdtemp`, `Orchestrator` nebo spuštění janitoru, řídicí adresář se smaže, zámek uvolní a výsledek je `NOT_RUN`. Na hostiteli se do té doby nic nemění.
4. **Zpoždění** se měří u každého ticku těsně před `_dispatch`, tedy až po čekání i po kontrole heartbeatu.
5. **Zahlcení.**
   - Počítají se ticky v každé sekundě.
   - `rate_ok` vyžaduje, aby každá sekunda měla ≥ 0,5 × mediánu (a nenulový medián).
   - `input_ok` vyžaduje celkem ≥ 2 × `TICK_CAP` (40 000).
6. **Kopie pozic.** Writer zapisuje atomicky vždy původní bajty `positions.json`, takže formát i velikost zůstávají stejné.

**Úkol:** ověř opravy 1–6 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~450 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–6 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
