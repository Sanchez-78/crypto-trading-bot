# Code review fáze 3c: E2 skripty, kolo 4 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 3 (`CHANGES_REQUIRED`, 7 nálezů): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r3.md`.

**Ke čtení** (jen změněná místa):
- `scripts/research/pdj_e2.py`:
  - `JANITOR`;
  - `TestCgroup._intent`;
  - `Orchestrator.tick`;
  - `WRITER`;
  - `verdict`;
  - `run` (nastavení na začátku a celý blok `finally`);
- `scripts/research/pdj_e2_replay.py`:
  - `valid`, `load_prefix`, `projection`;
  - výpočet `rate_ok` v `replay`;
  - konec `checkpoint_case`.

**Opravy nálezů z kola 3:**

1. **Úklid.**
   - Záznam se smaže a janitor dostane `done` až po potvrzení, že skupina neexistuje, řadiče se rovnají stavu před během a pracovní adresář je smazaný.
   - Jinak dostane EOF a uklidí podle záznamu. Orchestrátor na něj počká a potom znovu ověří skupinu, řadiče, adresář, záznam i řídicí adresář.
   - Cokoli nepotvrzeného je ve verdiktu.
2. **Umístění záznamu.**
   - Řídicí adresář `/tmp/pdj_e2_*` má práva 0700 a obsahuje `work/` i `intent.json`.
   - Dočasný soubor se otevírá s `O_CREAT|O_EXCL|O_NOFOLLOW`.
   - Janitor dostane přesnou cestu ke skupině v argv a jedná, jen když se shoduje se záznamem.
3. **Měření velikosti adresáře** ignoruje `FileNotFoundError` u položky zmizelé mezi výčtem a `lstat`.
4. **Validace vstupu a tempo.**
   - Validace odmítne záporná množství i čas jdoucí zpět.
   - `rate_ok` navíc vyžaduje, aby žádný tick nezaostal za plánem o víc než 1 s.
5. **Úplnost zápisů a checkpoint.**
   - Projekce vyžaduje, aby počet uložených `attempt` i `snapshots` (každá hranice) odpovídal `counts["attempts"]`.
   - Checkpoint vyžaduje `TRUNCATE busy=0` a WAL o velikosti 0.
6. **Ochranné běhy.** Zahlcení vyžaduje `faults == 0` a každý ochranný běh `input_ok` i `rate_ok`.
7. **Kopie pozic.** Writer zachová strukturu a velikost `positions.json`: aktualizuje jen jeden klíč (`_e2_writer_n`) a pokud nejde o objekt, zapíše původní bajty.

**Úkol:** ověř opravy 1–7 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~500 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav nálezů 1–7 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
