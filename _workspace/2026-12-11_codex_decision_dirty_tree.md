## 1. `NIKDY_NECOMMITOVAT`

**`git rm --cached` ano.** Index obsahuje i `local_learning_storage/learning_database.sqlite`, přestože tato DB není v seznamu změněných souborů. Claude provede z kořene repozitáře:

```powershell
git rm --cached -- .claude/settings.local.json local_learning_storage/learning_database.sqlite runtime/v5_quota_usage.sqlite runtime/v5_trade_outbox.sqlite src/runtime/v5_quota_usage.sqlite
git rm -r --cached -- server_local_backups/
```

Do `.gitignore` přidat přesně tyto řádky:

```gitignore
.env*
!/.env.example
/.claude/settings.local.json*
/runtime/
/src/runtime/
/local_learning_storage/
*.sqlite-wal
*.sqlite-shm
/_workspace/**/*.sqlite*
/_workspace/*.tar.gz
/_workspace/decision-rollback-*/
/audit_pytest/
/audit_tmp/
/audit_k10_cache_20260901/
.pytest_cache/
```

Výjimka `/.env.example` platí pro šablonu se zástupnými hodnotami. Existující pravidla pro `firebase_key.json` a `data/paper_open_positions.json` ponechat. DB, WAL, SHM i místní zálohy zachovat na disku. Odsledování ponechává starší blob v historii.

## 2. `SMAZAT`

| Cesta nebo výběr | Rozhodnutí pro Claude |
|---|---|
| `audit_pytest/` | Smazat po ověření, že strom obsahuje pouze instalované balíčky podle `*.dist-info/RECORD` a jejich generované cache. Při vlastním souboru nebo chybě čtení ponechat celý adresář ignorovaný. |
| `_workspace/decision-rollback-*/` | Smazat pouze adresáře z inventáře `2026-12-11_git_status.txt`, jejichž obsah odpovídá generátoru `_workspace/decision_rollback_fixture_20261015.py`. Řádky 23–35 dokládají vznik dočasného stromu a hodnoty `artifact`, `old`, `new`. Inventář obsahuje 17 adresářů. Sandbox jejich obsah nezpřístupnil. |
| `_workspace/*-before/`, `_workspace/before_entry_consolidation_20260921/`, `_workspace/server_code_20260921/` | Ponechat. U `learning-cadence-20261022-before` jsem dohledal historický Git blob se stejnými bajty jen u 138 ze 453 nesledovaných souborů. U `server_code_20260921` u žádného z 15. |
| `audit_tmp/`, `audit_k10_cache_20260901/`, `_workspace/*.tar.gz`, `_workspace/cache_isolation_repair_20261118/cache.sqlite.pre_direct_run` | Ponechat mimo Git. Obnovitelnost konkrétních dat, manifestů a archivů není ověřena. |

Před každým fyzickým smazáním ověřit úplný výpis včetně skrytých souborů, nulový počet sledovaných cest a skutečnou cestu pod příslušným adresářem repozitáře. Při odkazu, junction nebo chybě čtení daný adresář přeskočit.

## 3. `SROVNAT_SE_SERVEREM`

TSV obsahuje **144 `same`, 10 `differs`, 8 `server_missing`**. Pro deset rozdílů platí:

| Cesta | Rozhodnutí |
|---|---|
| `src/services/trade_executor.py` | Převzít bajty nasazené opravy Firebase. Lokálu chybí oprava zápisu `[PAPER_EXIT]`. |
| `src/services/v5_legacy_bridge/metrics_publisher.py` | Převzít bajty nasazené opravy Firebase. Lokálu chybí `learning_metrics_scope`. |
| `src/services/dashboard_read_model.py`, `src/services/dashboard_web.py` | Použít serverové bajty po porovnání s `exit_taxonomy_release_20261125/postimage/`. Lokál se s postimage po náhradě CRLF za LF shoduje. |
| `src/services/paper_trade_executor.py` | Použít serverové bajty po porovnání s `decision_journal_20261204/server_copy/`. Lokál se s touto kopií po náhradě CRLF za LF shoduje. |
| `src/core/runtime_mode.py` | Ponechat lokál. Po sjednocení EOL odpovídá `HEAD`. Případný obsahový rozdíl vůči serveru předat samostatně k revizi režimu. |
| `src/services/LOGIC.md` | Ponechat lokální dokumentaci. |
| `tests/test_completed_candle_cache.py`, `tests/test_completed_strategy_pipeline.py`, `tests/test_p0_8_plus_live_pipeline.py` | Ponechat lokál včetně regresí obnovy svíček a fixture `isolate_trade_outbox`. |

U obou Firebase souborů ověřit celý `post=` SHA-256 podle `_workspace/firebase_fixes_20261210/MANIFEST.sha256`. U všech pěti přebíraných cest zachovat předobraz, porovnat raw SHA-256 i obsah po náhradě pouze `CRLF → LF`. Neočekávaný obsahový rozdíl pozastaví převzetí konkrétního souboru. Pro bajtově přesný Git blob přidat konkrétní cestu s atributem `-text` a ověřit SHA-256 obsahu indexu.

## 4. `SMAZANE_SLEDOVANE`

**92× `server_absent` potvrdit, 1× `server_has` odsledovat** podle `_workspace/2026-12-11_deleted_vs_server.txt`. Pro každý řádek `server_absent` použít `git rm -- <přesná_cesta>`. Jediný `server_has` je outbox vyřešený v bodě 1. `git restore` není potřeba.

Vyřazení obou architektur a jejich testů dokládá [zářijový audit](C:/Projects/CryptoMaster_srv/docs/remediation/CODE_AUDIT_2026-09-22.md:41). `run_v5_tests.py` a `test_runner.py` stále spouštějí šest odstraněných testů. Vyřadit oba ve stejném commitu. Šest dodatečných `D` pod `_workspace/futures_flow_20261109/mutations_*` hlásilo `Permission denied`. Vynechat je ze stagingu.

## 5. `COMMIT`

Pro staging použít jednotlivé doslovné cesty z uloženého inventáře, které při provedení stále mají stav `M` nebo `??`. Novější souběžné změny vynechat. Pořadí:

1. `chore: untrack local settings and runtime state` — `git add -- .gitignore` a odsledování z bodu 1.
2. `chore: retire legacy architectures and validation runners` — přesný seznam z bodu 4.
3. `fix: reconcile application sources with deployed PAPER code` — položky inventáře pod `src/`, `bot2/`, `scripts/`, `tools/`, `systemd/`, `.github/workflows/` a soubory `start.py`, `start_flask_dashboard.py`, `audit/entry_paths.json`, `.gitattributes`. Uplatnit body 1 a 3. Osm `server_missing` ponechat jako lokální výzkum a testy.
4. `test: preserve PAPER regression coverage` — zbývající `M/??` pod `tests/` s příponou `.py`.
5. `docs: preserve remediation and research evidence` — `M/??` Markdown v kořeni a pod `docs/`, `_workspace/decision_rollback_fixture_20261015.py`, `_workspace/retired_reject_apis_20260921.json`, `_workspace/retired_training_gate_20260922.json` a změněný `mutation_conftest_results.json`. Ostatní pracovní důkazy zachovat lokálně.

**Před push** zkontrolovat `git diff --cached --name-status`, `git diff --cached --check` a velikost každého přidávaného blobu přes `git cat-file -s`. Binárky, archivy, DB a bloby nad 1 MiB vyřadit z dávky k jednotlivému posouzení. Pro každý odchozí commit prověřit přidaný obsah na `BEGIN .*PRIVATE KEY`, `AIza`, `AKIA`, `gh[pousr]_`, `github_pat_` a přiřazené hodnoty `api_key|secret|password|token`; vypisovat pouze cesty. Při potvrzeném tajemství zastavit push. Testy, commit a push v této read-only revizi mají stav `NOT_RUN`.

## ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-11 · Codex schválil 92 doložených odstranění a odsledování runtime dat. Unikátní snapshoty zachovat.  
Převzít ověřené opravy Firebase, ponechat lokální regrese a vyřadit oba spouštěče odstraněných V5 testů.