# Code review fáze 3a-1, kolo 3 (úsporné): evaluátor B

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 2: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a1_r2.md`;
- změny od kola 2: `git diff 6ea44a4 -- scripts/research/pdj_evaluate.py tests/pdj_archive_builder.py tests/test_pdj_evaluate.py`.

`pdj_export.py` a `pdj_labels.py` jsou předmětem 3a-2 a teď je nehodnoť.

**Mapování vad kola 2:**
- **1 (TRAIN).**
  - Pokud je snímek ze stejného bootu jako R1, musí platit `boundary_mono_ns < R1.t1_mono`, jinak `snapshot_after_train_copy`.
  - Builder archivu `train` skládá časovou osu TRAIN: otevření i kopie leží před `freeze` ve stejném bootu a `t1` je v okně TRAIN.
  - Termín se kontroluje i po zápisu parametrů. Zápis jde přes dočasný soubor s `fsync`; při zmeškání se výsledek přepíše na `INSUFFICIENT_DATA`. Bez zmeškání vzniká `os.link`, takže cizí soubor se nepřepíše.
- **2.** Identita `(boot, pid, proc_nonce)` musí odpovídat řádkům `health` téhož `ref.run_id`.
- **3.** Archivní DB se otevírají `mode=ro&immutable=1`, takže SQLite nečte WAL ani `-journal`. Přítomnost `-wal`/`-shm`/`-journal` vedle archivní DB znamená `INSUFFICIENT_DATA`. Exportér své kopie zapečetí v `journal_mode=DELETE` (3a-2).
- **4.** Platí i `t1_mono ≤ R1.end_mono`.
- **8.** Události `open` se drží per `(run_id, trade_id)`. Páruje se s otevřeným pokusem téhož běhu a deduplikuje až poté.
- **11.** Snímek musí mít vlastní `attempt_seq` a `run_id` shodné s `ref`, jinak `conflict` → `disputed`.
- **NIT:** ukázka CLI obsahuje `--params-sha256`.

Výsledek: 42 testů evaluátoru prošlo.

**Úkol:** ověř tyto opravy a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~350 slov):
1. První řádek: `APPROVE_PHASE3A1` nebo `CHANGES_REQUIRED`.
2. Body 1, 2, 3, 4, 8 a 11: `OK` nebo `VADA` s poznámkou.
3. Nové blokující vady.
4. `NIT`: nejvýš 2.
