# Re-review R4: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md` (rev. 1);
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md` (rev. 2);
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r3.md` (rev. 3).

**Návrh rev. 4:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Mapování R3 je v §F.

**Hlavní změny:**
- modelová kotace hranice se bere z ringu žurnálu (`seq`, `src`), `LastQuote` je jen auditní;
- úplnost se dokazuje per-symbolovým čítačem zahozených ticků v každé položce a značkami `boundary` / `label_end`
  ve stejném uspořádaném toku s vyhrazenou kapacitou;
- štítek a příznaky počítá worker v paměti a ukládá je s digestem;
- důvod učení se zachytí přes `ContextVar` kolem `evaluate_symbol`;
- hooky close jsou u obou volajících `_finalize_journal_close` s `delivery`.

## Úkol

1. Ke každé připomínce R3 (úvod, pět ověření, tabulka, „Co zmrazit“, „Provozní podmínky“) urči **vyřešeno /
   částečně / nevyřešeno**. U nevyřešených uveď konkrétní opravu.
2. Ověř proti kódu nová tvrzení rev. 4:
   - `paper_source_learning.evaluate` se volá synchronně jen uvnitř `evaluate_symbol` (`p0_8_plus_shadow_evaluator.py:348`)
     a `ContextVar` nastavený v `run_live_tick` kolem `:295` ho spolehlivě odliší od stínové smyčky (`:443`);
   - hook před `return decision` (`paper_source_learning.py:444`) nemění chování;
   - `qty_present` lze zjistit před dosazením nul (`market_stream.py:238`, `:289`) bez změny hodnot pro bota;
   - hooky close u `:3399` a `:3412` s obalem celého hooku nemohou spustit blokaci;
   - kopie po `:2467` s dvojicí hodin a převodem `entry_ts`.
3. Je důkaz úplnosti (A0: `drops_before`, značky, mezery se ztrátou, `unusable_until`) správný? Existuje případ,
   kdy ztracený tick neoznačí dotčené okno jako neúplné?
4. Najdi nové chyby nebo rizika rev. 4 (výkon zámku v `_dispatch`, look-ahead, statistika, provoz).
5. Je předregistrace B nyní dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E, implementace až po 2. 12. ≥ 09:30 UTC a po vyhodnocení
okna) / `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu. Drobnosti, které lze vyřešit
v review kódu, označ jako `NIT` a nepodmiňuj jimi schválení návrhu.
