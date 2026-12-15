# Codex: finální kontrola izolace testů (APPROVE / CHANGES_REQUIRED)

Odpověz česky, nejvýš ~400 slov.

## Podklady

V `_workspace/2026-12-15_test_isolation/`:

| Soubor | Obsah |
|---|---|
| `codex_decision_r1.md` | Tvé původní rozhodnutí. |
| `codex_decision_r2.md` | Doplněk: snapshot `data/*` a mtime. |
| `gemini_opinion.md` | Gemini souhlasí se všemi 4 body. |
| `applied.diff` | Konečný diff. |

## Odchylky od r1

1. Fixture používá `tmp_path_factory.mktemp("cm_isolation")` místo `tmp_path`.
   - Důvod: 4 testy kontrolují obsah svého `tmp_path` a selhávaly na přidaném adresáři `runtime`.
   - Dotčené testy: `test_p0_8_plus_epoch_report`, `test_paper_learning_budget`, `test_pdj_evaluate`, `test_stonkfly_artifacts`.
2. `tests/test_v10_13u_patches.py`: dva testy předávají `no_trades_sec=0.0, no_signals=0`.
   - `current_ev_threshold` a `current_score_threshold` jinak závisí na `_last_trade_ts`.
   - Po 15 a více minutách sady se zapne `unblock mode` (0,015 místo 0,025). Reprodukováno a ověřeno.

## Výsledky běhů na Windows

Všechny běhy používaly hlídač souborů.

| Běh | Konfigurace | Výsledek | Zápisy hlídače |
|---|---|---|---|
| 3 | conftest r1 + `tmp_path_factory` | 4713 passed, 0 failed | 0 |
| 4 | conftest r2 (sha `671a54e0436e5944`, hlídač i nad `data/*`) | 2 failed (výše uvedená časová závislost), 4713 passed | 0 |
| 5 | po opravě | běží | — |

## Otázka

Schvaluješ konečný diff ke commitu (jen testy a workflow, server se nemění)? Pokud ne, uveď přesné změny.

Zakonči sekcí `ZÁPIS_DO_SDÍLENÉ_PAMĚTI`.
