# Codex code review — decision journal phase 3a-1 (round 2)

- Date: 2026-12-04
- Commit reviewed: 6ea44a4
- Tokens: 54 993
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| bod | stav | poznámka |
|---|---|---|
| 1 | VADA | CLI vyžaduje `train` a kontroluje obě hranice R1. Fit přesto přijme snímky z TEST. |
| 2 | VADA | Trojice vlastníka může pocházet z jiného běhu než snímek a štítek. |
| 3 | VADA | Otisky parametrů a modelu i odvozené okno se kontrolují. Obsah připojeného SQLite WAL může ověření manifestu obejít. |
| 4 | VADA | Meze UTC platí. Tříminutový odstup může projít s rozporným `R1.end_mono`. |
| 5 | OK | Samotný `research_close` mimo sjednocení R1/R2 mezeru `open_seq` nezaplní. |
| 6 | OK | Kontrola PID předchází deduplikaci. Každý člen s close řádkem vyžaduje potvrzení hlavního běhu i bez projekce. |
| 7 | OK | Vyžaduje se jediná celočíselná identita vlákna. `foreign_json_writes=NULL` neprojde. |
| 8 | VADA | Kotva musí mít stejný `run_id`, ale načtení může odpovídající `open` zahodit. |
| 9 | OK | Celé intervaly nedostupnosti se protínají s TEST v celočíselných nanosekundách. |
| 10 | OK | Kontrolují se `null_kind`, konečné `bid` a `ask`, povolený zdroj a neprázdný režim. |
| 11 | VADA | Rozpor mezi `snapshots.attempt_seq` a `run_ref` projde jako `ok`. |
| 12 | OK | Obě minima používají doložené obchody. Sporné zůstávají v Δ. |
| 13 | OK | `as_uri()` ošetří `#` před připojením `?mode=ro`. |

**Blokující vady**  
Odkazy bez adresáře míří do `scripts/research/pdj_evaluate.py`.

- **1 — `pdj_evaluate.py:687`, `tests/pdj_archive_builder.py:48,136`.** I archiv `train` má v regresi otevření v TEST a `t1_mono` po TEST. Přepsané `entry_ts` stačí k zařazení do fitu. Pro stejný boot odmítnout snímek po R1 a sestavit časově platnou TRAIN regresi. Na ř. 953 se navíc kontroluje termín před zápisem parametrů na ř. 963. Ověřit jej i po dokončení zápisu.
- **2 — `pdj_evaluate.py:689`.** `research` s identitou běhu A a `ref.run_id` běhu B projde, pokud A má kdekoli řádek `health`. Ověřit trojici proti `health` příslušného `ref.run_id`.
- **3 — `pdj_evaluate.py:71,215`.** Platný neuvedený `cache.sqlite-wal` může změnit čtené projekce při shodném hashi hlavní DB. Vyžadovat samostatnou archivní SQLite kopii a odmítnout přítomný WAL.
- **4 — `pdj_evaluate.py:313`.** `end_mono=t1−3 min` a `R2.start_mono=t1+1 min` projdou i s potvrzujícím tickem mezi čteními. Vyžadovat také `t1_mono <= end_mono`.
- **8 — `pdj_evaluate.py:154,479`.** První `open` starého bootu zakryje pozdější `open` stejného ID s platnou kotvou v TEST. Tím může klesnout podíl chybějících projekcí pod 2 %. Uchovat otevření podle běhu a ID, deduplikovat až po spárování.
- **11 — `pdj_evaluate.py:523`.** Snímek s `run_ref="1:7"` a `attempt_seq=8` projde pro pokus 7 při shodném čase. Porovnat také vlastní `attempt_seq` snímku. Rozpor klasifikovat jako `disputed`.

**NIT** — Ukázce CLI na `pdj_evaluate.py:7` chybí povinný `--params-sha256`.

Testy `NOT_RUN` podle zadání.