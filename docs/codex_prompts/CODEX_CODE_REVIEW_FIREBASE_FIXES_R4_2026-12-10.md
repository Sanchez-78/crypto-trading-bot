# Codex: code review oprav Firebase/učení – kolo 4

Odpovídej česky, max. ~250 slov. Nic neměň. Tvoje kolo 3: `_workspace/firebase_fixes_20261210/codex_code_review_r3.md`.
Čti jen: `scripts/ops/learning_backup.py` funkce `file_state`, `_workspace/firebase_fixes_20261210/artifact.diff` hunk `trade_executor.py` s `_num`, a konce testů (`tests/test_learning_backup.py` `test_vanishing_journal_does_not_abort`, `tests/test_firebase_learning_fixes_20261210.py` parametrizace `bad`).

## Opravy vad z kola 3
1. `file_state`: jediné `stat()` v `try`, `FileNotFoundError` = cesta nepřítomná; test se zaniklým žurnálem.
2. `_num`: náhradní `str(value)[:40]` ve vlastním `try`, jinak pevný text `"unformattable"`; test `10**5000` (1× `[PAPER_EXIT]`, 1× `.add`).

Testy: nové 52 passed; overlay 36 passed (persist/close/UDE testy). `py_compile` a EOL po řádcích OK.

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
