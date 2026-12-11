Níže je nezávislá revize vycházející výhradně z přiložených souborů. Položky vyžadující inspekci obsahu nebo `diff` jsou označeny jako `NEJISTE`.

---

## 1. `NIKDY_NECOMMITOVAT`

Nikdy necommitovat lokální nastavení, tajemství, runtime SQLite databáze, historické datové archivy ani vendorované nástroje:
- `.claude/settings.local.json`, `.claude/settings.local.json.bak-doctor-20261130`, `.claude/settings.local.json.bak-doctor2-20261130`
- `runtime/v5_quota_usage.sqlite`, `runtime/v5_trade_outbox.sqlite`, `src/runtime/v5_quota_usage.sqlite`
- `local_learning_storage/learning_database.sqlite-shm`, `local_learning_storage/learning_database.sqlite-wal`
- `_workspace/cache_isolation_repair_20261118/cache.sqlite.pre_direct_run`
- `audit_k10_cache_20260901/` (zip archivy tržních dat)
- `audit_pytest/` (vendorované balíčky a `.exe`)
- `audit_tmp/`
- `_workspace/*.tar.gz`

**Sledované runtime DB a lokální nastavení – `git rm --cached`: ANO:**
- `git rm --cached .claude/settings.local.json`
- `git rm --cached runtime/v5_quota_usage.sqlite`
- `git rm --cached runtime/v5_trade_outbox.sqlite` (soubor na serveru existuje, odsledování v gitu jej na serveru nesmaže)
- `git rm --cached src/runtime/v5_quota_usage.sqlite`

**Přidat do `.gitignore` (přesné řádky):**
```gitignore
.env.*
.claude/settings.local.json*
runtime/*.sqlite*
src/runtime/*.sqlite*
local_learning_storage/*.sqlite*
audit_k10_cache_20260901/
audit_pytest/
audit_tmp/
_workspace/*.tar.gz
_workspace/*.sqlite*
```
*(Pozn.: pokud má být ignorováno celé `_workspace/`, je nutné nejprve odsledovat `_workspace/cache_isolation_repair_20261118/mutation_conftest_results.json` přes `git rm --cached`.)*

---

## 2. `SMAZAT`

Bezpečně smazatelné netrackované artefakty a dočasné výstupy:
- `audit_pytest/` – lokálně vendorovaný `pytest`, `pygments`, `colorama`, `packaging`, `pluggy`, `iniconfig` vč. `bin/*.exe`.
- `audit_tmp/` – dočasné adresáře `state02_harness_*`.
- `audit_k10_cache_20260901/` – stažené Binance `.zip` archivy + `_manifest_k10_20260901.json` (velké binárky).
- `.claude/settings.local.json.bak-doctor-20261130`, `.claude/settings.local.json.bak-doctor2-20261130` – staré zálohy lokální konfigurace.
- `local_learning_storage/learning_database.sqlite-shm`, `local_learning_storage/learning_database.sqlite-wal` – dočasné SQLite WAL/SHM soubory.
- `_workspace/decision-rollback-*/` (všech 17 adresářů, např. `_workspace/decision-rollback-01ontgjg/` až `umh1qyte/`) – dočasné rollback test fixtury.
- `_workspace/code_audit_20260921_*_results.xml` a `_workspace/code_audit_20260921_runner.py` – jednorázové XML výsledky testů z 2026-09-21.
- `_workspace/*.tar.gz` (14 archivů) a `_workspace/cache_isolation_repair_20261118/cache.sqlite.pre_direct_run` – balíky z minulých deployů a starý sqlite snapshot.
- `_workspace/*-before/` (`dashboard-decision-20261014-before/`, `decision-deploy-20261015-before/`, `decision-status-20261014-before/`, `engine-20261008-before/`, `learning-cadence-20261022-before/`, `learning-eval-20261026-before/`, `paired-20261012-before/`, `paper-learning-20261016-before/`, `paper-probes-operator-20261023-before/`, `stonkfly-context-20261020-before/`, `before_entry_consolidation_20260921/`, `server_code_20260921/`):
  - `NEJISTE` – bez `git log` nelze ověřit, zda je každá verze v `*-before/` a zejména `server_code_20260921/` (obsahuje např. `paper_exploration_agent.py`, `signal_admission_contract.py`) zachována v git historii; před `rm -rf` ověřit proti `git log`.
- Ostatní položky `NEJISTE` (bez obsahu nelze určit, zda smazat nebo archivovat/commitnout):
  - Rootové `CLAUDE_*.md`, `EXTERNAL_AUDIT_*.md`, `WR_TARGET_ANALYSIS_2026-09-14.md`, `audit_state02_run_20260902*.md`.
  - `_workspace/*.py`, `*.md`, `*.json`, `*.jsonl`, `*.patch`, `2026-12-10_win_size/`, `pinned-neural-20261012/`, `post_c1_remediation_20261118/`, `stonkfly_eval_20261123/`, `external_audit_20261109/`.
  - `_workspace/2026-12-11_git_status.txt` – smazat až po dokončení úklidu.

---

## 3. `SROVNAT_SE_SERVEREM`

Z 10 souborů označených `differs` v `_workspace/2026-12-11_local_vs_server.tsv`:
- `src/services/trade_executor.py` – `NEJISTE` (bez prohlédnutí `diff`), ale dle podkladů je na serveru nasazena verze z `_workspace/firebase_fixes_20261210/artifact/` (2026-12-10). Pokud lokál neobsahuje novější necommitnuté opravy, **vzít serverovou verzi** a normalizovat EOL na LF.
- `src/services/v5_legacy_bridge/metrics_publisher.py` – `NEJISTE` (stejný důvod: na serveru verze z 2026-12-10; po kontrole diffu pravděpodobně **vzít serverovou verzi** + normalizovat EOL).
- `src/core/runtime_mode.py` – `NEJISTE` (ověřit, zda jde jen o CRLF/LF nebo obsahový diff vs. `HEAD` a server).
- `src/services/LOGIC.md` – `NEJISTE` (ověřit diff a EOL).
- `src/services/dashboard_read_model.py` – `NEJISTE` (ověřit diff a EOL).
- `src/services/dashboard_web.py` – `NEJISTE` (ověřit diff a EOL).
- `src/services/paper_trade_executor.py` – `NEJISTE` (ověřit diff a EOL).
- `tests/test_completed_candle_cache.py` – `NEJISTE` (ověřit diff a EOL).
- `tests/test_completed_strategy_pipeline.py` – `NEJISTE` (ověřit diff a EOL).
- `tests/test_p0_8_plus_live_pipeline.py` – `NEJISTE` (ověřit diff a EOL).

U všech 10 souborů musí agent nejprve porovnat serverovou a lokální verzi s ignorováním CRLF/LF (`diff --strip-trailing-cr` / `git diff`). Pokud se liší jen EOL, ponechat/normalizovat na LF dle repa; pokud obsahem, převzít serverovou verzi všude, kde nemá lokál záměrný novější patch.

---

## 4. `SMAZANE_SLEDOVANE`

Z 93 `D` souborů v `_workspace/2026-12-11_deleted_vs_server.txt`:
- `runtime/v5_trade_outbox.sqlite` (`server_has`): **NEOBNOVOVAT**, provést `git rm --cached runtime/v5_trade_outbox.sqlite` a ignorovat v `.gitignore`.
- 92 souborů (`server_absent`): **potvrdit smazání (`git rm`)**:
  - `RUNTIME_VALIDATION.sh`
  - `step6a_firebase_validation.py`
  - `src/clean_core/**` (26 souborů)
  - `src/v5_bot/**` (37 souborů)
  - `tests/clean_core/**` (14 souborů)
  - `tests/v5_bot/**` (10 souborů)
  - `tests/test_p0_4_rde_routing.py`, `tests/test_paper_training_sampler_segment_skip.py`, `tests/test_phase4a_implementation.py`, `tests/test_rde_discovery_admission_extraction.py`

*(Bez spuštění `pytest` je `NEJISTE`, zda zbývající testy neimportují žádný z těchto odstraněných modulů – ověřit před commitem.)*

---

## 5. `COMMIT`

Pořadí kroků a rozdělení do commitů (po vyřešení sekcí 1–4):

1. **Commit 1 – `.gitignore` a odsledování runtime/lokálních souborů**
   - `git add .gitignore` + `git rm --cached` pro `.claude/settings.local.json`, `runtime/v5_quota_usage.sqlite`, `runtime/v5_trade_outbox.sqlite`, `src/runtime/v5_quota_usage.sqlite` (příp. `_workspace/cache_isolation_repair_20261118/mutation_conftest_results.json`).
   - Zpráva: `chore: stop tracking local settings and runtime sqlite state`
2. **Commit 2 – Odstranění mrtvých modulů a starých testů**
   - `git rm` pro 92 `server_absent` souborů (`src/clean_core/`, `src/v5_bot/`, `tests/clean_core/`, `tests/v5_bot/`, `RUNTIME_VALIDATION.sh`, `step6a_firebase_validation.py`, 4 odstraněné testy).
   - Zpráva: `chore: remove obsolete clean_core, v5_bot, and retired validation scripts`
3. **Commit 3 – Aplikační kód, skripty a deploy konfigurace (srovnané se serverem)**
   - `git add` `bot2/main.py`, `start.py`, `start_flask_dashboard.py`, `src/core/`, `src/services/`, `scripts/`, `tools/audit_metrics_snapshot.py`, `.github/workflows/`, `systemd/cryptomaster-dashboard.service`, `audit/entry_paths.json`.
   - Zpráva: `feat: sync services, stonkfly, scripts, and deploy configs with production`
4. **Commit 4 – Testy**
   - `git add` `tests/`.
   - Zpráva: `test: update and add test suite for current runtime`
5. **Commit 5 – Dokumentace**
   - `git add` `CLAUDE.md`, `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`, `docs/remediation/`, `docs/codex_prompts/` (případně auditní `.md` z rootu po ověření).
   - Zpráva: `docs: update remediation reports, status docs, and prompts`

**Kontroly před `git push`:**
- Spustit `pytest` na čisté `tests/`.
- Kontrola velikosti: ověřit `git diff --cached --stat` a že v commitech nejsou žádné `.sqlite*`, `.zip`, `.tar.gz`, `.exe` ani soubory > 1 MB.
- Kontrola tajemství: grep v staged diffu na vzory `AIza`, `BEGIN PRIVATE KEY`, `api_key`, `secret`, `password`, `token`, `firebase_key`.
- Kontrola `git diff --check` (whitespace/EOL) a `git status` (žádné nechtěné necommitnuté soubory).