# Review návrhu: záznam stavu při rozhodnutí + 1s cesta PAPER pozic (Codex, 2026-12-01)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`.

**Kontext:**
- Tvoje doporučení č. 1 a 3 z `_workspace/2026-11-30_codex_audit_exit_preentry_counterfactuals.md`.
- Výsledky `_workspace/2026-11-30_shadow_audit_and_exit_counterfactuals.md` (rev. 2).
- Cíl: aspoň kladné P/L, jen PAPER.
- Měřicí okno do 2. 12. 09:00 UTC se nenarušuje a předregistrované vyhodnocení proběhne ≥ 09:30 UTC.
- Implementace až potom.

**Návrh:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Přečti ho a ověř proti kódu:
- `src/services/p0_8_plus_live_pipeline.py` (`run_live_tick`, `_revalidate_paper_probe`, `_map_to_legacy_signal`);
- `src/services/market_stream.py` (`_dispatch`, `price_tick`);
- `src/services/live_quote_cache_v1.py`;
- `src/services/paper_trade_executor.py` (`open_paper_position`, `update_paper_positions`, `close_paper_position`,
  trailing stop ~2821);
- `src/services/shadow_excursion_recorder.py` (vzor writeru);
- `src/core/event_bus.py`;
- `tests/conftest.py`.

## Otázky

Odpověz na otázky D1–D6 z návrhu. Dále:
1. Je to správná investice pro cíl kladného P/L vzhledem k výsledkům rev. 2? Pokud ne, co místo toho?
2. Chybí v A2 příznak, který je v okamžiku rozhodnutí levně dostupný a mohl by nést informaci? Je naopak některý
   zbytečný?
3. Je statistický návrh B/C správně? Zejména:
   - logistická regrese s pevným C;
   - práh q80 z TRAIN;
   - 21 + 28 dní;
   - párový bootstrap přes dny;
   - kritéria `FILTER_HELPS` / `POSITIVE_PL`;
   - reprodukce základu ≥ 95 % v 0,5 bps.
4. Nasazovací riziko: co musí obsahovat review kódu a nasazovací krok (flag, testy, ochrana runtime DB, rollback)?

Verdikt na začátek: `APPROVE_DESIGN` / `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.
