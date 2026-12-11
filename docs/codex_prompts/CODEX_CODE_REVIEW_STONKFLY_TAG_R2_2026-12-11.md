# Codex: review výzkumného tagu Stonkfly – kolo 2 (2026-12-11)

Česky, max. ~200 slov. Nic neměň. Kolo 1: `_workspace/2026-12-11_stonkfly_tag/codex_review_r1.md` (bod 1 blokující).

Čti jen: `_workspace/2026-12-11_stonkfly_tag/artifact.diff` (nový), `tests/test_stonkfly_research_tag.py` (konec, nový test), konec `tests/test_p0_8_plus_live_pipeline.py` (fixture `isolate_trade_outbox`).

Změny: blok po `_accept_prediction` v `try/except Exception` s `_log.warning`, `signal_id` přes `getattr` (None → beze změny receipt). Regresní test: platný pár, pak `SimpleNamespace(strategy_id=PLASTIC)` → bez výjimky, `_research_receipt` zachován. Fixture outboxu vložen beze změn. Testy: 5 souborů 91 passed; hash skutečného lokálního outboxu před/po stejný (53509699).

`APPROVE_TO_DEPLOY` nebo `CHANGES_REQUIRED` + seznam.
