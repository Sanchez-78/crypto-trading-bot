**(a) Změna chování (OFF/ON):**
Při vypnutém příznaku (`decision_records=None`) je chování funkčně shodné: pořadí, počet i argumenty volání `open_paper_position` a návratová hodnota `opened` se nemění; `continue` uvnitř `try` projde prázdným `finally`. Při zapnutém příznaku přibývá volání `time.time()` pro `quote_age_ms`. Pozn.: neočekávaná výjimka v `get_last_quote` nebo při výpočtu `price` (mimo vnitřní `try/except`) tick stále ukončí bez emise záznamů. `NEJISTE`: plné tělo `_revalidate_paper_probe` a `evaluate_symbol` není v přílohách.

**(b) Blokování ticku selháním logování:**
`_emit_decision_records` běží až po exekuci a každý záznam má vlastní `try/except Exception`. Výpočet `int(time.time() * 1000 - received * 1000)` před `open_paper_position` může vyhodit `OverflowError` pro extrémní `received` (u reálných epoch timestampů nepravděpodobné). Pokud by selhal i `log.debug` v `except`, záleží na nastavení handlerů loggeru.

**(c) Determinismus replaye:**
Narušen. `_decision_record` je deterministický kromě `processing_time_ms`, ale `run_live_tick` počítá `quote_age_ms` přes `time.time()`, nikoli z předaného času před revalidací. Test v `tests.diff` proto musel z porovnání odstranit i `quote_age_ms`, což odporuje `codex_design.md`.

**(d) Testy:**
Nedostatečné: chybí test cesty `_revalidate_paper_probe` (`final_cost_bps`/`final_net_bps`), test výjimky ve fázích `neural_revalidate`/`probe_revalidate`/`map` i test zachování `executor_state` při výjimce až po návratu `open_paper_position`.

**(e) Přijatelnost odchylek:**
Odchylky 1–3 jsou **nepřijatelné** oproti schválenému `codex_design.md`:
1. `cost_breakdown` obsahuje mrtvá pole samých `null`, chybí `latency` i rozklad z probe a při odmítnutí probe se `final_cost_bps` nemusí vyplnit (`NEJISTE` bez těla `_revalidate_paper_probe`).
2. Heuristika `cost==0.0 and net==0.0` je křehká; pokud `_reject` ponechá nenulové `net` nebo `cost` (`NEJISTE` bez `signal_router.py`), zapíše zástupnou nulu jako reálnou hodnotu.
3. Extra `time.time()` v `quote_age_ms` rozbíjí determinismus replaye.

**(f) Objem syslogu:**
30 klíčů bez mezer dává ~0,8–1,1 kB/záznam; při uváděné základně 2 327 kandidátů/den (`NEJISTE` bez přiložených logů) jde o ~1,9–2,6 MB/den (~0,2–0,3 % z 1 GB/den).

**Verdikt: `CHANGES_REQUIRED`**
1. Doplnit zachycení `edge` z `_revalidate_paper_probe` a rozklad `final_cost` dle `codex_design.md` (nebo mrtvá pole `cost_breakdown` zcela odstranit se souhlasem Codexu).
2. Nahradit heuristiku `0.0/0.0` explicitní sadou `decision_code` z `signal_router._reject`.
3. Počítat `quote_age_ms` ze společného `now_ms` před revalidací, aby replay test odstraňoval pouze `processing_time_ms`.
4. Doplnit testy pro `final_cost_bps`/`final_net_bps` a výjimku po `open_paper_position`.

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
2026-12-22 · Gemini · Review P1 krok 1 (`p0_8_plus_live_pipeline.py`): `CHANGES_REQUIRED` – mrtvé `cost_breakdown`, křehká detekce nul routeru, `quote_age_ms` kazí replay, chybí testy probe a post-open výjimky.