# Izolace testů – důkazy (Claude, 2026-12-15)

## Metoda

Spuštění: celá sada `pytest tests` na Windows.

Hlídač: dočasný pytest plugin. Po každém testu porovnal velikost a mtime souborů:
- `src/runtime/*.sqlite*`
- `local_learning_storage/*.sqlite*`
- `data/*.json`

Výstup:
- `watch.log`: id testu → změněné soubory
- `suite_tail.log`: konec výstupu pytestu

## Výsledek sady

14 failed, 4700 passed, 30 skipped (783 s).

## Zápis do skutečných runtime souborů (lokální repo)

115 testů změnilo `src/runtime/v5_trade_outbox.sqlite`. Z nich 10 změnilo i `data/paper_open_positions.json`.

| Soubor testů | Počet testů |
|---|---|
| test_paper_mode | 59 |
| test_p1_paper_exploration | 20 |
| test_timeout_revert_600s | 8 |
| test_paper_mode_p1_1ai | 7 |
| test_p11ab_stale_position_quarantine | 5 |
| test_learning_hook_evidence_collection | 4 |
| test_p0_3_paper_integration | 4 |
| test_p0_8_plus_document_invariants | 2 |
| test_v5_legacy_bridge_hooks | 2 |
| test_broker_segment_admission | 1 |
| test_dynamic_trend_exit_wiring | 1 |
| test_tp_sl_cost_floor_invariant | 1 |
| test_v5_legacy_bridge_learning_metrics | 1 |

`data/paper_open_positions.json` měnily:
- test_timeout_revert_600s (8 testů)
- test_dynamic_trend_exit_wiring (1)
- test_tp_sl_cost_floor_invariant (1)

Mechanismus:
- `src/services/v5_legacy_bridge/outbox.py:53` čte cestu jako `self.db_path = config.V5_OUTBOX_DB_PATH`.
- `tests/conftest.py:32` má `data/paper_open_positions.json` jen v seznamu chráněných souborů. Cestu nepřesměrovává.

Jednotlivě spuštěné testové soubory, které outbox zmiňují (`test_conftest_runtime_db_isolation`, `test_phase4d…`, `test_v5_outbox…` atd.), outbox neměnily.

## 14 selhání

### 7 dřívějších

Selhávaly už před úklidem:
- test_p11ap_o1a_completion ×6
- test_paper_mode::test_strict_take_disabled_for_training

### 7 dalších

Selhávají i izolovaně: 7 failed / 72 passed. Projevy:

- **test_dashboard_read_model ×3**
  - Chyba: `UnicodeDecodeError: 'charmap'`.
  - Test čte zdrojové soubory bez `encoding='utf-8'`. Selhává jen na Windows.
- **test_deploy_integrity::test_blacklist_validator_rejects_injection_on_every_action**
  - Chyba: `assert 1 == 0` u akce `('revert', '')`.
- **test_firebase_learning_persistence_schema::…restart_cycle_preserves_qualification**
  - Chyba: `qualification_n 0 == 20`.
- **test_p11ap_o2_scoped_bootstrap ×2**
  - Chyby: `6 == 4` a `100 == 0`.
  - Deque obsahuje skutečná data: `paper_evidence_collection`, `C_WEAK_EV_TRAIN`, ts 1787898214…
  - Test tedy **čte skutečný lokální stav učení**. To je únik izolace i při čtení.

## Výsledek po opravě (Claude, 2026-12-15)

Pravidla oprav:
- Oprava podle Codexu r1 a r2.
- Gemini souhlasil se všemi body (`gemini_opinion.md`).
- Finální diff Codex schválil (`codex_review_final.md`).

| Běh | Změna | Výsledek | Zápisy hlídače |
|---|---|---|---|
| 3 | Fixture přes `tmp_path_factory` | 4713 passed, 0 failed | 0 |
| 4 | Conftest r2: SHA + mtime, `data/*`; hlídač i nad `data/*` | 2 failed | 0 |
| 5 | Pevné vstupy nečinnosti v testech prahů | **rc 0, 4715 passed, 0 failed, 30 skipped** | **0** |

Poznámky:
- Běh 3: fixture přes `tmp_path_factory` místo `tmp_path`, protože 4 testy kontrolují obsah svého `tmp_path`.
- Běh 4: obě selhání způsobila časová závislost v `test_v10_13u_patches`. Po 15 a více minutách běhu sady bez obchodu se zapne `unblock mode`.
- Běh 5: chráněné hashe se nezměnily. Conftest má sha `671a54e0436e5944…`.

Plugin hlídače je v `watch_plugin.py`.
