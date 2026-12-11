# Codex: proč se kontext Stonkfly téměř nedostane do obchodů – oprava (2026-12-11)

Česky, max. ~600 slov. Nic neměň; read-only Python smíš. Šetříme kredity Claude: rozhodni a napiš kód, Claude ho vloží beze změn. Navazuje na `_workspace/2026-12-11_codex_review_learning_stonkfly.md` (tvůj plán bod 3).

## Měření (server, read-only, posledních 7 dní)
- `shadow_strategy_predictions` (`/opt/cryptomaster/local_learning_storage/shadow_excursion.sqlite`): frozen 465 párů (414 čerstvých, 51 stale), plastic stejně → ~66 párů/den, tj. ~1 pár / 22 min. Důvody stale (frozen): `signal_age_seconds > 10` 50×, pohyb > 10 bps 1×. Příklad čerstvého: `signal_age_seconds` 6,8, `history_age_seconds` 56, pohyb 6,7 bps.
- Uzavřené P0.8+ obchody: BTC 453, z toho s kontextem Stonkfly jen 5 (1,1 %); ostatní symboly 1 888.
- Syslog dne: `[STONKFLY_SIGNAL]` 154×, `[STONKFLY_CONTEXT] rejected type=ValueError` 28×.
- Od 07:50 UTC běží `PAPER_PROBE_SYMBOL_COOLDOWN_S=180` (tvůj krok 1, `symbol_cooldown` doložen 203×; hodinový/denní limit nedosažen).

## Kód (cíleně)
`src/services/paper_neural_context.py` (celý), `src/services/stonkfly/signals.py` ř. 25–60, `src/services/stonkfly/config.py` (meze, podpis – **needitovat**, jen číst), místo, kde pár „probouzí“ plánovač (`bot2/main.py` ~1718, `p0_8_plus_live_pipeline.py`).

## Otázky
1. `PRICINA`: proč jen 1 % BTC obchodů nese kontext (časové okno platnosti páru vs okamžik rozhodnutí BTC kandidáta, probouzení plánovače, cooldown, ValueError)? Čísla/řádky.
2. `OPRAVA`: minimální změna **mimo** `src/services/stonkfly/` (např. v `paper_neural_context.py`: platnost posledního čerstvého páru pro rozhodnutí BTC do N s se zachováním no-look-ahead, nebo probuzení plánovače párem, nebo log kódu důvodu odmítnutí), tak aby velká část BTC obchodů nesla kontext a šlo pak spárovaně porovnat bez/frozen/plastic. Rozhodni N a pravidla. Pokud je potřeba změnit meze Stonkfly (podpis/checkpoint), řekni proč a co to stojí.
3. `KOD`: náhradní celé funkce v ```python blocích, první řádek bloku `### FUNC: <cesta>::<funkce>` (nové funkce `::NEW`), plus testy (`### FILE: tests/<nazev>.py`). Max rozumný rozsah.
4. `OVERENI`: co Claude ověří po nasazení (podíl BTC obchodů s kontextem za 24 h, žádné nové chyby, PAPER).
