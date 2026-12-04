# Code review fáze 3a-1 (úsporné): evaluátor B

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

Fáze 3 jde podle tvého rozhodnutí `_workspace/2026-12-04_codex_decision_phase3_plan.md`. Část 3a-1 je evaluátor. Štítky (`pdj_labels.py`) a export (`pdj_export.py`) přijdou v 3a-2.

**Ke čtení:**
- `scripts/research/pdj_evaluate.py` celý;
- `tests/pdj_archive_builder.py` a `tests/test_pdj_evaluate.py`;
- návrh `_workspace/2026-12-01_decision_state_path_journal_design.md` 856–1172 (§B od výzkumných polí po verdikt).

**Poznámky k implementaci** (napiš, pokud je některá v rozporu s návrhem):
- Formát archivu je adresář:
  - `meta.json` se čteními R1/R2 (`boot_id`, `t1_mono` / `start_mono`, `systemctl`);
  - `R1/` s JSON, close žurnálem a `cache.sqlite`;
  - `R2/` s JSON a close žurnálem;
  - `decision_journal.sqlite` a `manifest.sha256`.

  Pořizuje ho `pdj_export` (3a-2). Všechny DB se otevírají `mode=ro` s `query_only`.
- Potvrzující řádek `health` pro P3 je **poslední** řádek s `t1 < last_pipeline_tick_mono < R2_start`. Jeho `H` je nejpřísnější.
- Přirozený `NULL` u neimputovatelného modelového sloupce znamená `scoreable=0`, tedy v TEST ponechat a v TRAIN vyřadit.
- Nedostupnost se počítá z řádků `health` téhož bootu. Úsek mezi řádky je nedostupný při mezeře nad 5 min nebo když je dřívější řádek `stopped`/`fault`; okraje se počítají stejně.
- Bootstrap: `default_rng(7).integers(0, 28, size=(2000, 28))`. Citlivost na bloky používá nový `default_rng(7)` nad 14 bloky.
- `journal_only` = událost `open` se zdrojem ze tří zdrojů, během téhož bootu, a otevřený pokus s kotvou `m0` v TEST.
- `K_r = 0` nad 1 % nastaví `positive_pl_status = INSUFFICIENT_DATA`, takže verdikt nemůže být `POSITIVE_PL`.

**Úkol:** najdi chyby, které by mohly:
- zkreslit verdikt;
- pustit do populace nebo do Δ něco, co tam podle §B nepatří;
- vytvořit look-ahead;
- nahradit přesnou aritmetiku plovoucí čárkou;
- otevřít živou DB pro zápis.

Ostatní označ `NIT`.

**Formát** (nejvýš ~700 slov):
1. První řádek: `APPROVE_PHASE3A1` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
3. `NIT`: nejvýš 5.
