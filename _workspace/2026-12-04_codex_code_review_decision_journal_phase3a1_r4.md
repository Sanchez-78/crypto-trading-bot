# Codex code review — decision journal phase 3a-1 (round 4)

- Date: 2026-12-04
- Commit reviewed: HEAD after 52b8ef1
- Tokens: 24 687
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Poznámka |
|---|---|---|
| 1. Kopie TRAIN | OK | Při shodném `boot_id` přijme `fit` rovnost `t1_mono == freeze.mono_ns`. Překročení o 1 ns vyvolá `train_copy_after_freeze` a pokrývá ho regrese. |
| Zápis výsledku | VADA | `mkstemp` vytvoří každému běhu vlastní soubor a `os.link` zachová existující cíl. Úklid v `finally` ale chrání jen `os.link`. Selhání `json.dump`, `fsync` nebo `os.replace` zanechá `.pdj_result.*`. Úklid musí zahrnout celý zápis od vytvoření souboru. |
| Zveřejnění fitu | VADA | `completed_wall` se měří po výpočtu a vstupuje do otisku. Závěrečná kontrola zůstala. Pokud však `done ≤ deadline`, zápis překročí termín a proces spadne po `os.link` před kontrolou, zveřejněné parametry projdou kontrolou času v `evaluate`. Přidaný test pokrývá pouze `completed_wall > deadline`. K přijetí je potřeba doložit i včasné zveřejnění. |
| `ref.run_id` | OK | `is_int` předchází vyhledání v `by_run`. Pole i objekt vedou k `origin_anomaly`. |

**Nová blokující vada**

`evaluate` volá `params_fingerprint` před kontrolou přítomnosti `completed_wall`. Parametry z předchozí verze tento klíč postrádají. Přímý přístup `params[k]` vyvolá `KeyError`, zatímco `run_safely` zachytává pouze `Insufficient`. Ověřit přítomnost a platnost času před výpočtem otisku, aby CLI vydalo `INSUFFICIENT_DATA`.

**NIT — OK.** Builder TRAIN odvozuje start před prvním otevřením a stejný okamžik používá pro `runs` i `systemctl`.

Testy `NOT_RUN` podle zadání.