# Codex: review opravy Firestore TypeError před nasazením (2026-12-14)

Česky, max. ~500 slov, read-only. Nejdřív `docs/agents/SHARED_STATE.md`. Tvůj návrh: `_workspace/2026-12-14_codex_decision_verify_24h.md` sekce 3.
Artefakt `_workspace/2026-12-14_firestore_fix/`: `server_copy/trade_executor.py` (= bajty serveru, pre 1216afb5…), `deployed/trade_executor.py` (post 8551ffac…), `artifact.diff`, `MANIFEST.sha256`. Test `tests/test_firestore_value_conversion.py` (3 passed lokálně; převod vnořeného dataclassu s numpy, průchod prostých hodnot, AST kontrola, že `trades_paper .add()` volá `_firestore_value(paper_record)`). Soubor je CRLF, zachováno.

Zkontroluj: správnost a úplnost (jiné zápisy `trades_paper`/Firestore s `paper_record` nebo s dataclassy, např. outbox nebo `firebase_writer`; NaN/inf; `datetime`; `set`; enum), zda převod nemění lokální záznam, chování při výjimce (stávající `try`), dopad na kvótu (~+180 zápisů/den) a import numpy v horké cestě. Smí se `_firestore_value` volat i pro jiné kolekce? (Teď ne, jen tato.)

Verdikt: `APPROVE_TO_DEPLOY` / `CHANGES_REQUIRED` (s přesnou změnou celé funkce jako ```python``` blok `### FUNC: ...`). Na konci `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (1 řádek).
