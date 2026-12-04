# Codex code review — decision journal phase 3a-1 (round 3)

- Date: 2026-12-04
- Commit reviewed: 52b8ef1
- Tokens: 40 319
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Poznámka |
|---|---|---|
| 1 | VADA | `fit` vyloučí snímek při `boundary_mono_ns >= t1`. Samotné `t1_mono` ale ověří jen jako celé číslo. Při shodném bootu může R1 uvést čas UTC v povoleném okně a `t1_mono` až po `freeze`. Snímek z TEST s `boundary_mono_ns < t1` pak může vstoupit do TRAIN. V tomto případě vyžadovat také `t1_mono <= freeze["mono_ns"]`. |
| 2 | OK | Trojice `(boot_id, pid, proc_nonce)` se porovnává s řádky `health` pro konkrétní `ref.run_id`. |
| 3 | OK | Archivní DB se otevírají s `mode=ro&immutable=1`. Přítomný `-wal`, `-shm` nebo `-journal` vyvolá `INSUFFICIENT_DATA`. |
| 4 | OK | Platí `t1_mono <= R1.end_mono` a odstup alespoň tří minut od konce R1 do začátku R2. |
| 8 | OK | Každý `open` se páruje s pokusem stejného běhu. `trade_id` se deduplikuje až po nalezení platné kotvy. |
| 11 | OK | Rozpor vlastního `attempt_seq` nebo `run_id` snímku s referencí vede ke `conflict`. |

**Nové blokující vady**

- `pdj_evaluate.py`, `write_result` — pevná cesta `path + ".tmp"` se otevírá režimem `"w"`. Tím se zkrátí již existující soubor. Dva souběžné běhy navíc mohou zapisovat do stejného souboru i po jeho zveřejnění přes `os.link`. Každý běh potřebuje vlastní výhradně vytvořený dočasný soubor.
- `pdj_evaluate.py`, `main` — parametry jsou dostupné na `--out` před závěrečnou kontrolou termínu. Pád po `os.link` může ponechat opožděný fit jako platný výsledek. Zveřejnění musí zaručit, že čtenář přijme pouze včas dokončený fit.
- `pdj_evaluate.py`, `fit` — `ref.run_id` z JSON vstupuje do `by_run.get()` před kontrolou typu. Pole nebo objekt vyvolá nezachycený `TypeError` a CLI nevydá verdikt. Před vyhledáním ověřit `is_int`.

**NIT** — V regresi `_train` předcházejí otevření deklarovanému startu jejich procesu (`FREEZE − 1 den`). Posunout start před první otevření.

Testy `NOT_RUN` podle zadání.