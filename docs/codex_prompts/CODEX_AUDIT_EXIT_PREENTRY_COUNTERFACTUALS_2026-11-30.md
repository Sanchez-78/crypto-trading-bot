# Audit: shadow_excursion + kontrafaktuály vstupu a výstupu (Codex, 2026-11-30)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory, nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-11-30_codex_audit_exit_preentry_counterfactuals.md`.

**Cíl operátora:** aspoň kladné P/L, jen PAPER. Parametry bota se do 2. 12. 09:00 UTC nemění.

Claude provedl kroky 2–4 tvé rady (`_workspace/2026-11-30_codex_advice_wr_pl_next_steps.md`, plán
`_workspace/2026-11-30_wr_pl_plan.md`). Výsledek je v `_workspace/2026-11-30_shadow_audit_and_exit_counterfactuals.md`.

Skripty (stdlib, jen čtení, streamované na server):
- `scripts/research/shadow_excursion_coverage_audit.py`
- `scripts/research/preentry_filter_train.py`
- `scripts/research/lower_tp_counterfactual_train.py`
- `scripts/research/tighter_stop_bounds_train.py`

Výstupy jsou JSON soubory `_workspace/2026-11-30_*.json` se stejnými názvy.

## Otázky

1. **Správnost kontrafaktuálů.** Platí, že jednostranná změna (jen nižší TP, nebo jen užší stop) je přesná až na
   plnění, protože MFE a MAE jsou extrémy viděné během skutečného držení? Ověř v kódu:
   - zdroj a vzorkování ceny pro `max_seen`/`min_seen` proti ceně, na kterou reaguje exit smyčka
     (`src/services/trade_excursion.py`, `paper_trade_executor.py`, `dynamic_trend_exit_v1.py`);
   - zda `entry_price` je cena plnění;
   - zda `cost_i = gross − net` dává smysl (vyšlo všude 9,0 bps).
   Je kombinovaná mez „TP vždy dřív“ opravdu horní mezí? Chybí nějaký zdroj optimismu nebo pesimismu, například
   dynamické výstupy, které by s jinou geometrií nastaly jindy?
2. **Filtr před vstupem.** Je metrika „ponechaný průměr minus výchozí“ správná? Je závěr „bez kandidáta“ obhajitelný?
   Je rozdělení FIT/VALIDATE a výběr rodiny pravidel v pořádku? Je nějaký ukládaný příznak, který jsem vynechal?
3. **Závěr.** Souhlasíš, že kladné P/L se nedá získat laděním současné cesty (vstupní filtr z ukládaných
   příznaků, TP/SL) a že horní mez −4,8 bps znamená, že je potřeba nová hrubá výhoda nebo náklad pod ~4 bps?
4. **Další krok s nejvyšší šancí na kladné P/L.** Seřaď nejvýš 3 kroky. Pro každý uveď:
   - co přesně změnit nebo zaznamenat (soubory/řádky);
   - jak to předregistrovat;
   - kdy, tedy před 2. 12., nebo až po něm.
   Konkrétně posuď návrh: po okně začít ukládat k PAPER obchodu příznaky v okamžiku vstupu (spread, krátkodobá
   volatilita a návrat, případně stav knihy ze sběrače) a 1s cestu pozice, a to bez vlivu na obchodování.
   Je to správná investice, nebo je lepší něco jiného, například hledat nový signál přímo nad daty sběrače,
   nebo maker exekuci?
5. Je v analýze chyba, kvůli které by závěr neplatil?

Verdikt na začátek: `CONFIRMED` / `CHANGES_REQUIRED` (u každé chyby soubor:řádek).
