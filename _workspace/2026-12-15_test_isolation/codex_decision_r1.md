<!-- Obnoveno Claudem 2026-12-15: původní codex_decision.md (r1) přepsalo paralelní sezení; obsah zachycen z kontextu Clauda, kód a verdikt beze změny. Pozdější posudek je codex_decision_r2.md. -->

**Verdikt: `CHANGES_REQUIRED`.** Izolaci a testovací vstupy je třeba opravit.

`watch.log` obsahuje 115 řádků se změnou souboru:
- outbox v 109 řádcích,
- otevřené pozice v 11,
- databáze kvót v jednom.

Některé řádky obsahují dva soubory. Samotné přesměrování outboxu proto nestačí.

### 1. Izolace před kolekcí a pro každý test

Do `tests/conftest.py` vložit blok hned za volání `_isolate_local_cache_module()`:
- `_redirect_paper_paths(patch, root)` přesměruje cesty `config.RUNTIME_DIR`, `V5_OUTBOX_DB_PATH`, `V5_QUOTA_DB_PATH`, `paper_trade_executor._STATE_FILE`, `paper_adaptive_learning._STATE_FILE` a `firebase_learning_persistence._persistence.state_file`.
- Aplikuje se jednou na úrovni modulu kvůli kolekci a pak autouse fixture `isolated_paper_state` pro každý test.
- Fixture také nuluje singletony `_learner`, `_global_learning_instance`, `executor._V5_BRIDGE` a `bridge._v5_bridge` a po testu zastaví `flush_worker`.
- Dosavadní kontrola SHA-256 zůstává.

Zdůvodnění:
- `config.py:64–66` odvozuje cesty už při importu.
- `outbox.py:53` a `quota.py:44` je kopírují do instance.

Proto se nastavují všechny tři konstanty a obnovují oba bridge singletony.

### 2. Sedm nových selhání

**Dashboard ×3: opravit testy.**
- Všechna čtyři volání `read_text()` dostanou `encoding="utf-8"`.

**Blacklist ×1: opravit test i samostatnou chybu validátoru.**
- Validátor `("revert", "")` přijal. Při zápisu zdroje v CP1252 ale vznikne bajt `0x97` a Python skončí `SyntaxError`, takže záporné případy zdánlivě projdou.
- Oprava testu: `NamedTemporaryFile(..., encoding="utf-8")`.
- Nové aserce: `run("revert", " ") != 0` a `run("status", "\t") != 0`.
- Workflow: `symbols.strip()` se mění na `symbols`. Neprázdný vstup z bílých znaků porušoval přesný allowlist.

**Firebase restart ×1: opravit test.**
- `entry_ts` se nastaví na `learner.qualification_started_at` a přidají se oba příznaky `readiness_eligible` a `real_readiness_eligible` = True.
- Restart se načte z dosud neexistující záložní cesty.

**Scoped bootstrap ×2: opravit fixture.**
- `clean_learner_state(tmp_path)` vrací `PaperAdaptiveLearning(state_file=tmp_path/...)`.

### 3. Sedm dřívějších selhání

- **O1A č. 11, 17, 20, 21, 22 a 23: opravit.**
  - Doplnit `entry_ts` z epochy learneru a oba příznaky.
  - U č. 17 zopakovat `record_close(trade)`, aby test ověřil započtení právě jednou.
- **`test_strict_take_disabled_for_training`: odstranit.** Kontroluje jen vlastní výraz `os.getenv(...)` a nevolá produkční kód.

### 4. Ověření

1. Celá sada na Windows se stejným hlídačem.
2. Podmínky přijetí: rc 0, prázdný nový log, shodné chráněné SHA-256.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-15 · Codex · `CHANGES_REQUIRED`:
- izolovat outbox, kvóty, pozice a oba zdroje učení před kolekcí i pro každý test;
- opravit kódování, kvalifikační vstupy a mezeru v allowlistu;
- odstranit zastaralý test.
