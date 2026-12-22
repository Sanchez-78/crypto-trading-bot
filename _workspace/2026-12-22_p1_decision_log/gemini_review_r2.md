**Kontrola oprav z r1:**
1. **`_revalidate_paper_probe` a `final_cost`:** Přidán volitelný `edge_out`; při vypnutém příznaku je volání identické bez `edge_out`. Zachycení `edge` přes `finally` zapisuje `final_cost` i při zamítnutí probe. Mrtvé pole `cost_breakdown` zmizelo, `final_cost` obsahuje rozklad poplatků, spreadu, skluzu, latence a `funding_bps=null`.
2. **`_ROUTER_PLACEHOLDER_CODES`:** Heuristika `0.0/0.0` je nahrazena explicitní sadou konstant ze `strategy_contracts`. `NEJISTE`: bez přiložených `strategy_contracts.py` a `signal_router.py` nelze přímo ověřit názvy konstant ani úplnost pokrytí větví `_reject`.
3. **Determinismus a `quote_age_ms`:** Společný `probe_now_ms` se používá pro probe i `quote_age_ms`; podmínka `type(received) in (float, int) and math.isfinite(received)` bezpečně vylučuje i `bool`, `NaN` a `inf`. Emise používá `_record_clock_ms()`, replay test odstraňuje už jen `processing_time_ms`.
4. **Testy:** Doplněny testy pro `final_cost` při zamítnutí probe, volání bez `edge_out` při OFF, výjimku ve fázi `map`, zachování stavu po `open_paper_position` i rozlišení `REJECT_NEGATIVE_NET_EDGE` vs zástupný kód.

**Nové nálezy (neblokující):**
- Parametr `final` v `_decision_record(original, final, state, ...)` se v těle funkce nepoužívá (kosmetické).
- `NEJISTE`: horní část `_revalidate_paper_probe` před řádkem 269, `evaluate_symbol` ani běh `pytest` (65 passed) nejsou přímo v přílohách.
- Extrémní konečný `received` by při `int(received * 1000)` teoreticky vyvolal `OverflowError` před `open_paper_position`; pro reálné timestamp hodnoty bezpředmětné.

**Verdikt: `APPROVE_CODE`**

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
2026-12-22 · Gemini · Review P1 krok 1 r2 (`p0_8_plus_live_pipeline.py`): `APPROVE_CODE` – opraven `final_cost`, sada `_ROUTER_PLACEHOLDER_CODES`, společný `probe_now_ms` pro replay i chybějící testy (kosmeticky nevyužitý parametr `final`).