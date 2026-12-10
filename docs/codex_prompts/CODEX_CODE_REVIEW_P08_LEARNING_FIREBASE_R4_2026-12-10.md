# Codex: code review P2/P3 „učení P0.8+ a Firebase“ – kolo 4

Odpovídej česky, max. ~250 slov. Nic neměň. Tvoje kolo 3: `_workspace/firebase_fixes_20261210/codex_code_review_p08_r3.md`.
Čti jen: `_workspace/firebase_fixes_20261210/p08/src/services/p08_learning_firebase.py` ř. 195–290 (`write_outcome`, `Exporter`), testy podle potřeby.

## Opravy vad z kola 3
1. **Rozpočet přežije reset**: poškozený stav → `watermark=0`, `day=dnes`, `attempts_today=EXPORT_PER_DAY` → dnes `daily_cap`, od 0 až příští den UTC. Test.
2. **Poškození**: čte se `read_bytes()` a dekóduje uvnitř `try` (`UnicodeDecodeError` = poškozený obsah, ne opakovaná chyba I/O); ověřeno `watermark ≥ 0`, `attempts_today ≥ 0`, `day` je `None` nebo řetězec délky 10; jinak reset podle bodu 1. Testy: `\xff\xfe`, záporný čítač s dnešním datem, záporný watermark, `day` jako číslo. Skutečná chyba I/O (`PermissionError`) dál vyhodí výjimku a soubor zůstane.
3. **Rezervace pokusu**: `write_outcome(doc, row_id, reserve)` volá `reserve()` až po `_fc()` (dostupnost + kvóta), těsně před `create()`; `Exporter._reserve` zvýší a uloží `attempts_today`. Odmítnutí kvótou pokus nespotřebuje (test: 3 odeslání = 3 pokusy; `QuotaStop` → `reserve` nevolán); odeslaný, ale síťově neúspěšný `create` pokus spotřebuje.

Testy: 30 passed.

`VERDIKT: APPROVE_TO_DEPLOY|CHANGES_REQUIRED`, jen nové nebo neopravené vady s řádky.
