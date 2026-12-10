# Codex: code review P2/P3 „učení P0.8+ a Firebase“ – kolo 6

Odpovídej česky, max. ~150 slov. Nic neměň. Tvoje kolo 5: `_workspace/firebase_fixes_20261210/codex_code_review_p08_r5.md`.
Čti jen: `_workspace/firebase_fixes_20261210/p08/src/services/p08_learning_firebase.py` ř. 250–270 (`_load`), konec `tests/test_p08_learning_firebase.py`.

## Opravy vad z kola 5
1. Existující soubor musí mít platné `day` (`_valid_day(state.get("day"))`; chybějící i `null` → trvalý reset podle kola 4). Uložený stav `day` vždy nese (`_save` jen z `_reserve` po `_roll_day`, nebo z resetu s `day=dnes`). Testy: chybějící `day` a `null` s vyčerpaným rozpočtem.
2. `json.loads` chytá i `RecursionError` → trvalý reset; test se 100 000 vnořenými poli: dnes `daily_cap` a uložen `watermark=0`, zítra export.

Testy: 38 passed.

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
