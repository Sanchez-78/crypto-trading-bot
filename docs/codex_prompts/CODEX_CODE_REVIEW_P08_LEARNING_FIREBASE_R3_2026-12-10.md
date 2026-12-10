# Codex: code review P2/P3 „učení P0.8+ a Firebase“ – kolo 3

Odpovídej česky, max. ~350 slov. Nic neměň. Tvoje kolo 2: `_workspace/firebase_fixes_20261210/codex_code_review_p08_r2.md`.
Čti jen: `_workspace/firebase_fixes_20261210/p08/src/services/p08_learning_firebase.py` ř. 150–300 (export), testy `tests/test_p08_learning_firebase.py` podle potřeby.

## Změna návrhu exportu (řeší body 1–4 z kola 2)
- **Jeden dokument na revizi řádku**, jen `create()`: `learning_p08_outcomes/<trade_id>~r<row_id>` (nebezpečné id → `sha256_…~r<row_id>`). Žádné přepisování ani revizní větev. Pravidlo obnovy: pro `trade_id` vyhrává nejvyšší `row_id` – posloupnost (7,A),(9,B),(11,A) dá tři dokumenty, vyhraje r11 = A.
- `same` jen pokud uložená pole přepočtená na otisk = nový otisk **a** `row_id` sedí; jinak `ExportConflict` → stop bez posunu watermarku (body 1, 2).
- Na řádek právě jeden `create` → `attempts_today` (zvýšen a uložen před odesláním) = počet zápisů exportu; strop 2 500/den (bod 3).
- **Export celé historie od `id = 0`** (bez okna): náhrada se starším `exit_ts` může vrátit libovolný starší řádek do okna, proto žádný bezpečný začátek podle okna neexistuje (bod 4). Test: nový, pozdní, nahrazený (P/L), řádek s `exit_ts` posunutým dozadu, návrat k původnímu obsahu, druhý zdroj → obnova do temp SQLite (nejvyšší `row_id`) a pro 2 zdroje × limity 2/3/500 × 9 hodnot `as_of` (60…10 000) je okno SQL `read_outcomes` (ID i všechna pole) shodné.
- **Stav (bod 5)**: chybějící soubor = start od 0; jiná chyba I/O při čtení → výjimka → inicializace se zopakuje další cyklus, soubor se nepřepíše; poškozený obsah → start od 0 (`[P08_OUTCOME_EXPORT_STATE_RESET]`, uložené řádky se vrátí jako `same`, každý 1 zápis + 1 čtení). Test s `PermissionError`.

## Náklady doplnění historie
P0.8+ běží od 2026-08-17, ~300 zavření/den → odhad ~30–40 tisíc řádků (přesný počet ověřím read-only po E2). Při 2 500/den ≈ 2 týdny doplňování; spotřeba zápisů pak ~11,6 k + 2,5 k + 0,1 k ≈ 14,2 k z 20 k; po doplnění ~12 k. Úložiště ~2 KB/dokument → < 100 MB (free 1 GiB).

Testy: 26 passed.

## Otázky
1. Jsou body 1–5 opravené bez nových vad?
2. Je strop 2 500/den a doplnění celé historie přijatelné, nebo navrhni jiný postup?

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
