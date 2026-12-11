# Codex: dodatek preregistrace – doklad vesmíru (2026-12-11)

Česky, max. ~400 slov. Nic neměň. Data pro test ještě NEBYLA stažena (jen self-testy skriptů prošly).

Protokol `_workspace/2026-12-11_momentum_prereg.md` vyžaduje dobový `exchangeInfo`/přepis oznámení pro každý měsíc 2021–2023. `scripts/research/momentum_data.py` (tvůj kód, ř. 1–20, 95–120, 280–330) bez ručně připravené `evidence/` vrací `INSUFFICIENT`. Binance dobové `exchangeInfo` nearchivuje; ruční rekonstrukce z oznámení pro ~200+ symbolů × 36 měsíců je nereálná a sama chybová.

## Návrh dodatku (posuď/uprav)
Členství k 00:00 UTC prvního dne měsíce = USDT perpetual (`*USDT`, bez `_` dodávek) má v Binance Vision `futures/um` **denní klines pro všech 30 předchozích dnů** s nenulovým objemem a **denní klines i v den výběru** (důkaz obchodovatelnosti bez look-ahead: používá jen data ≤ výběr). Survivorship řeší, že Vision obsahuje i vyřazené symboly (index se stáhne celý). Delisting během držení: pozice se uzavře na posledním dostupném 1h close před mezerou (konzervativně: horší z close a open následující dostupné svíčky, pokud existuje), bez oficiálního settlement souboru. Mark price pro funding: pokud chybí mark klines, použít close posledních 1h klines před vypořádáním a zapsat jako odchylku. Vše ostatní beze změny.

## Otázky
1. `DODATEK`: schválit (případně s úpravami – napiš přesný text dodatku, Claude ho uzamkne commitem před stažením dat) nebo zamítnout s alternativou.
2. `KOD`: přesně které funkce/řádky v `momentum_data.py` a `momentum_test.py` změnit – napiš náhradní kód (celé funkce v ```python blocích s `### FUNC: <soubor>::<funkce>`), Claude je vloží beze změn.
