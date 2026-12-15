**Verdikt: `NEEDS_MORE_EVIDENCE`.** Dodané logy prokazují úniky v původním běhu. `runtime_writes_per_test.log` je bajtově totožný s původním `watch.log`. Ve 115 řádcích jsem napočítal 109 změn outboxu, 11 změn pozic a jednu změnu kvóty. Výpis selhání navíc obsahuje test, který už byl odstraněn. Obejití současné fixture ani závislost na pořadí tedy doložené nejsou. [Výpis selhání](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_test_isolation/suite_tail.log:14) · [Odstranění testu](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_test_isolation/applied.diff:272)

### 1. Příčiny zápisů

| Soubor | Ověřená cesta zápisu |
|---|---|
| Outbox | Cesta vzniká při importu v `src/services/v5_legacy_bridge/config.py:66`. Executor vytvoří a uloží bridge v `src/services/paper_trade_executor.py:472`. Outbox zkopíruje cestu při konstrukci a použije ji pro `INSERT`. [outbox.py:53](C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/outbox.py:53) · [outbox.py:122](C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/outbox.py:122) |
| Kvóta | Test přímo vytvoří publisher. Ten vytvoří vlastní quota guard, takže reset singletonu tento případ sám nepokrývá. Guard převezme cestu z konfigurace a může vložit denní řádek. [test:250](C:/Projects/CryptoMaster_srv/tests/test_v5_legacy_bridge_learning_metrics.py:250) · [publisher:37](C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/metrics_publisher.py:37) · [quota.py:44](C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/quota.py:44) · [quota.py:99](C:/Projects/CryptoMaster_srv/src/services/v5_legacy_bridge/quota.py:99) |
| Pozice | `_save_paper_state` při zápisu použije aktuální `_STATE_FILE` jako cíl `os.replace`. [paper_trade_executor.py:189](C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:189) · [paper_trade_executor.py:811](C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:811) |
| `.closes.sqlite` | Executor při volání odvodí cestu z téhož `_STATE_FILE`. SQLite může soubor vytvořit už při připojení. Původní hlídač v `data/` sledoval jen JSON, takže konkrétní test není známý. [executor:3339](C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:3339) · [journal:44](C:/Projects/CryptoMaster_srv/src/services/paper_close_journal.py:44) · [evidence.md:7](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_test_isolation/evidence.md:7) |

### 2. Minimální oprava

Současný strom už přesměrovává obě DB i `_STATE_FILE` před kolekcí a pro každý test. `sessionfinish` už pokrývá JSON pozic i oba runtime adresáře. Porovnává však pouze konečný obsah. Přepis shodnými bajty může uniknout a samotný výpis selhání neobsahuje stderr hlídače. Doplnil bych přímé soubory `data/*` včetně SQLite sidecarů a čas změny. Vznik a smazání mezi snímky nadále vyžaduje průběžné sledování. [conftest.py:30](C:/Projects/CryptoMaster_srv/tests/conftest.py:30) · [conftest.py:91](C:/Projects/CryptoMaster_srv/tests/conftest.py:91) · [conftest.py:126](C:/Projects/CryptoMaster_srv/tests/conftest.py:126)

```diff
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -41,2 +41,5 @@
 def _sha256(path: Path):
-    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
+    if not path.exists():
+        return None
+    digest = hashlib.sha256(path.read_bytes()).hexdigest()
+    return digest, path.stat().st_mtime_ns
@@ -50,1 +53,4 @@
     snap = {str(p.relative_to(project_root)): _sha256(p) for p in _PROTECTED_FILES}
+    for p in (project_root / "data").glob("*"):
+        if p.is_file() and str(p.relative_to(project_root)) not in snap:
+            snap[str(p.relative_to(project_root))] = _sha256(p)
```

```diff
--- a/tests/test_conftest_runtime_db_isolation.py
+++ b/tests/test_conftest_runtime_db_isolation.py
@@ -114,1 +114,3 @@
     ("data/paper_open_positions.json", True),
+    ("data/paper_open_positions.closes.sqlite", False),
+    ("data/paper_open_positions.closes.sqlite-wal", False),
```

### 3. Klasifikace všech 14 selhání

| Původní selhání | Kategorie a důvod |
|---|---|
| Dashboard ×3 | **c** – systémové kódování Windows při čtení zdrojů. Všechna čtyři čtení už určují UTF-8. `tests/test_dashboard_read_model.py:222,256,271,276`. |
| Blacklist ×1 | **c** – kódování dočasného Python skriptu při platném `revert` s prázdným vstupem. Samostatná chyba validace bílých znaků už má opravu. [test:286](C:/Projects/CryptoMaster_srv/tests/test_deploy_integrity.py:286) · [workflow:80](C:/Projects/CryptoMaster_srv/.github/workflows/hetzner-apply-symbol-blacklist.yml:80) |
| Firebase restart ×1 a O1A č. 11, 17, 20, 21, 22, 23 ×6 | **a** – syntetickým obchodům chyběly platné kvalifikační vstupy. Produkt kontroluje kladnou epochu, čas vstupu a oba příznaky způsobilosti. `tests/test_firebase_learning_persistence_schema.py:99`, `tests/test_p11ap_o1a_completion.py:271,435,518,560,678,717`. [Kontrola času](C:/Projects/CryptoMaster_srv/src/services/paper_adaptive_learning.py:728) · [Kontrola příznaků](C:/Projects/CryptoMaster_srv/src/services/paper_adaptive_learning.py:753) |
| Scoped bootstrap, starý záznam a prázdné okno ×2 | **c** – fixture načetla existující primární stav učení ještě před lokálním fallbackem. `tests/test_p11ap_o2_scoped_bootstrap.py:292,336`. [Primární čtení](C:/Projects/CryptoMaster_srv/src/services/paper_adaptive_learning.py:272) |
| Strict take ×1 | **a** – odstraněný test ověřoval vlastní výraz `getenv`, jehož výsledek závisel na prostředí. [Původní aserce](C:/Projects/CryptoMaster_srv/_workspace/2026-12-15_test_isolation/applied.diff:274) |

### 4. Ověření pro Claude

V izolované pracovní kopii na Windows nejprve spustit `python -B -m pytest -q -p no:cacheprovider tests/test_conftest_runtime_db_isolation.py`. Poté se zapnutým hlídačem zopakovat `python -B -m pytest -q -p no:cacheprovider tests`. Uložit hash použitého `conftest.py`, nový log včetně sledování `data/*.closes.sqlite*` a úplný stderr. Přijetí vyžaduje exit `0`, žádný zachycený zápis a shodné SHA-256 před a po běhu. Ověření aktuálního stromu v této relaci: `NOT_RUN`.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-15 · Codex · `NEEDS_MORE_EVIDENCE`. Oba logy zápisů jsou totožné a pocházejí z původního měření.  
Doplnit ochranu `data/*` a ověřit současnou fixture novým izolovaným během na Windows.