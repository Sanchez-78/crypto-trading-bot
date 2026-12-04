# Code review fáze 3a-2 (úsporné): export a offline kontrola štítků

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

Evaluátor B je schválený: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a1_r6.md`. Dělení fáze 3 plyne z tvého rozhodnutí `_workspace/2026-12-04_codex_decision_phase3_plan.md`.

**Ke čtení:**
- `scripts/research/pdj_export.py` a `scripts/research/pdj_labels.py` celé;
- `tests/test_pdj_export.py` a `tests/test_pdj_labels.py`;
- návrh `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 717–855: kopie, dohled, okna, R1/R2, archiv;
  - 1035–1053: štítek;
  - 1262–1312: E1 export.
- v `src/services/paper_decision_journal_v1.py` jen `_Label` (346–413) a `_path_tick` / `_finish_path` (1148–1270) kvůli formátu `raw0` a `expected_parts`.

**Rozsah 3a-2:**
- **Export** je přenositelná orchestrace. Linuxové kroky 0–5 kopie, sken `/proc`, `inotify` a `fanotify` přijdou v 3b přes `Env.copy_db_once` a `read_dbwatch_log`. Export rozhoduje o:
  - pořadí R1 → R2 a odstupu nejméně 3 min;
  - oknech a pravidle prvního automatického pokusu (značka `O_EXCL`);
  - nejvýš 30 pokusech kopie s `quick_check` a odstranění zahozených pokusů;
  - pravidle místa: 6 GiB + 3× velikost;
  - pravidlech logu dohledu: start před převzetím, žádný restart po něm, mezery heartbeatu, `drained` téže `instance_nonce` s `drain_start_mono > t_last_read_mono`, nálezy → `INSUFFICIENT_DATA`;
  - zapečetění kopie DB žurnálu v `journal_mode=DELETE`;
  - `finalize` po `period_end` s `end_kind`.
- **Formát `dbwatch.log`** (JSONL) určuje tento modul. Dohled ho bude psát v 3b.
- **Štítky:** nezávislý přepočet `fast_bad` z `raw0`. Kontrola smí štítek jen ponížit na `unknown`. Doložená absence (poznámka writeru, `raw_truncated`) štítek ponechá; nevysvětlená absence nebo rozpor ho ponižují. Testy porovnávají přepočet se štítkem skutečné třídy `_Label`.

**Úkol:** najdi chyby, které by mohly:
- přijmout kopii nebo archiv, který podle §B přijmout nelze;
- pustit cizí zápis přes pravidla dohledu;
- nechat štítek známý tam, kde podle §B / A4 patří `unknown`;
- blokovat bota;
- zapisovat mimo archiv;
- otevřít živou DB přes SQLite.

Ostatní označ `NIT`.

**Formát** (nejvýš ~600 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
3. `NIT`: nejvýš 4.
