# Codex: code review P2/P3 „učení P0.8+ a Firebase“ – kolo 5

Odpovídej česky, max. ~200 slov. Nic neměň. Tvoje kolo 4: `_workspace/firebase_fixes_20261210/codex_code_review_p08_r4.md`.
Čti jen: `_workspace/firebase_fixes_20261210/p08/src/services/p08_learning_firebase.py` ř. 225–310 (`_valid_day`, `Exporter`), testy podle potřeby (konec `tests/test_p08_learning_firebase.py`).

## Opravy vad z kola 4
1. Reset poškozeného stavu se hned atomicky uloží (`__init__` → `_save()`), restart ho nezopakuje; test: reset dnes, druhý exportér zítra exportuje.
2. `day` se ověřuje `strptime("%Y-%m-%d")` + zpětné formátování (`xxxxxxxxxx`, `2026-13-45` → reset); testy.
3. `_reserve()` před každým `create()` znovu určí den UTC (`_roll_day`), ověří zbývající rozpočet (`>= EXPORT_PER_DAY` → `QuotaStop("daily_cap")`), pak zvýší a uloží; test půlnoci uvnitř dávky (1 pokus na d1, 3 na d2) a odmítnutí nad stropem.

Testy: 35 passed.

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
