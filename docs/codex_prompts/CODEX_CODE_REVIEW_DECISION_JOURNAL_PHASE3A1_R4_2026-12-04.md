# Code review fáze 3a-1, kolo 4 (úsporné): evaluátor B

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 3: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a1_r3.md`;
- změny: `git diff 52b8ef1 -- scripts/research/pdj_evaluate.py tests/pdj_archive_builder.py tests/test_pdj_evaluate.py`.

`pdj_export.py` a `pdj_labels.py` jsou ve 3a-2, teď je nehodnoť.

**Mapování:**
- **1.** Platí-li `R1.boot_id == freeze.boot_id`, musí být `t1_mono ≤ freeze.mono_ns`, jinak `train_copy_after_freeze`.
- **Zápis výsledku.** Dočasný soubor vzniká přes `tempfile.mkstemp`, výhradně pro každý běh. Pak `fsync` a `os.link`, takže nic nepřepíše. Dočasný soubor se smaže i při selhání.
- **Zveřejnění fitu.**
  - Parametry nesou `completed_wall`, změřený po dokončení fitu a před zápisem.
  - `completed_wall` je součástí otisku `params_fingerprint`, který se ukládá před TEST.
  - `evaluate` přijme jen `completed_wall ≤ T0+22 d−1 h`.
  - Opožděný fit, zveřejněný i po pádu mezi zápisem a závěrečnou kontrolou, proto evaluátor nikdy nepoužije.
  - Závěrečná kontrola po zápisu zůstává.
- **`ref.run_id`** se ověří přes `is_int` před vyhledáním. Pole nebo objekt dává `origin_anomaly`, ne pád.
- **NIT:** builder TRAIN posouvá start procesu (`runs` i `systemctl`) před první otevření.

Výsledek: 46 testů evaluátoru a 66 testů celé 3a prošlo.

**Úkol:** ověř tyto opravy a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~300 slov):
1. První řádek: `APPROVE_PHASE3A1` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA` s poznámkou.
3. Nové blokující vady.
4. `NIT`: nejvýš 2.
