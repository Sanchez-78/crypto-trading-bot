Druhé kolo review. Ve tvém r1 (gemini_review_r1.md) byl verdikt CHANGES_REQUIRED. Opravy:
1. `_revalidate_paper_probe` má volitelný `edge_out` (návratový typ se nemění). Volá se jen při zapnutém příznaku, při vypnutém je volání identické s dřívějším. Spočtený `edge` se uloží i při zamítnutí probe (`finally`). Záznam má `final_cost` = {total, net, fee, spread, slippage, latency, funding=null}. Mrtvé pole `cost_breakdown` je odstraněné.
2. Zástupné nuly jsou určené explicitní sadou `_ROUTER_PLACEHOLDER_CODES` ze všech volání `signal_router._reject`: SHADOW_ONLY, UNKNOWN_STRATEGY, STRATEGY_DISABLED, SIGNAL_SCHEMA, STALE_MARKET_DATA a COST_UNAVAILABLE. Ověřil jsem to grepem na signal_router.py:197-260.
3. `quote_age_ms = probe_now_ms - received*1000` používá stejný `now_ms`, jaký dostane probe. Žádné volání hodin navíc. Emise má vlastní `_record_clock_ms()`. Replay test mění jen hodiny emise a porovnává vše kromě `processing_time_ms`.
4. Nové testy: final_cost při zamítnutí probe; výjimka ve fázi map; zachování stavu při výjimce po `open_paper_position`; probe bez `edge_out` při vypnutém příznaku; skutečný REJECT_NEGATIVE_NET_EDGE si ponechá čísla. 65 passed (pipeline + cost_exploration).

Přílohy: aktuální artifact_lf.diff a tests.diff.

Zkontroluj opravy a hledej nové chyby. Česky, nejvýš 300 slov. Verdikt APPROVE_CODE nebo CHANGES_REQUIRED. Co nelze ověřit, označ NEJISTE. Na konci ZAPIS_DO_SDILENE_PAMETI.
