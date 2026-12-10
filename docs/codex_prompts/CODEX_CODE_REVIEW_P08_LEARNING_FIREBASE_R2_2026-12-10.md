# Codex: code review P2/P3 „učení P0.8+ a Firebase“ – kolo 2

Odpovídej česky, max. ~400 slov. Nic neměň. Tvoje kolo 1: `_workspace/firebase_fixes_20261210/codex_code_review_p08_r1.md`.
Čti jen: `_workspace/firebase_fixes_20261210/p08/src/services/p08_learning_firebase.py` (celý, ~370 ř.), testy `tests/test_p08_learning_firebase.py` podle potřeby. Háček v `paper_source_learning.diff` beze změny.

## Opravy vad z kola 1
1. **Konflikt**: nic se nepřepisuje. Hlavní dokument `<trade_id>` + při změněném obsahu revize `<trade_id>~r<row_id>` (`row_id`, `revision_of`); pravidlo obnovy: pro `trade_id` vyhrává dokument s nejvyšším `row_id`. Shoda (`same`) se posuzuje přepočtem otisku z uložených polí, ne z uloženého `digest`. Revize se stejným `row_id`, ale jiným obsahem → `ExportConflict` → export se zastaví bez posunu watermarku. Každá operace kontroluje kvótu (`_fc()` i před revizí).
2. **Základna**: per okno `(learning_source, cohort)` – první čtení každého okna je základna (`baselines`), další čtení téhož okna počítají nová ID i před prvním snímkem. Test se dvěma evaluacemi před snímkem + nové okno.
3. **Neúspěšná publikace**: `close_interval()` uzavře živý interval; dokud `ack_interval(seq)` nepotvrdí zápis, další uzavření se do něj sloučí (stejné `seq`, `merged_intervals`), nic se neztratí. Průběžný záznam každého intervalu = řádek journalu `[P08_LEARNING_FIREBASE] seq=… merged=… new_ids=… evaluations=… baselines=… budget_holds=… export=… published=…` (dokument `current` drží poslední). Test selhání a sloučení.
4. **Worker**: inicializace (`_db_path`, `Exporter`) uvnitř chráněné smyčky, opakuje se každý cyklus; `_load` přijme jen dict s int poli, jinak výchozí stav + `[P08_OUTCOME_EXPORT_STATE_RESET]`; `_ensure_thread` restartuje mrtvé vlákno (`is_alive`). Testy.
5. **Strop**: `attempts_today` se zvýší a uloží před odesláním; strop 3 000 počítá pokusy; selhání odeslání neposune watermark. Testy.
6. **Watermark**: test – počáteční watermark, pak nový, pozdní (starší `exit_ts`) a nahrazený řádek a druhý zdroj; export do konce, obnova do temp SQLite (nejvyšší `row_id` vyhrává) a pro 7 hodnot `as_of` ≥ začátku a oba zdroje je okno SQL `read_outcomes` (ID i všechna pole) shodné. Okna před začátkem exportu (`as_of` < čas inicializace) se neobnovují – živé evaluace mají `as_of` ≈ teď.

Testy: 27 passed; existující testy učení nad overlay 213 passed.

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
