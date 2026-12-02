# Re-review R5: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r5.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED): `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`,
`_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`, `..._r3.md`,
`_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md`.

**Návrh rev. 5:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Mapování R4 je v §F.

**Hlavní změny:**
- úplnost přes `proof_since_mono` a uzavřené mezery, `_FAULT` → `stopped` a zneplatnění;
- kotva vstupu `m0/entry_wall/m1` kolem téhož `time.time()`;
- raw cesta jako komprimované bloky segmentů, mez místa z bajtů dávky;
- trvalé `stopped` se značkou mimo DB;
- termín fitu, pravidlo 2 %, zastavení v TEST.

## Úkol

1. Ke každé připomínce R4 (pět ověření, tabulka A0, „Co musí být pevné“, „Provozní podmínky“, NIT) urči
   **vyřešeno / částečně / nevyřešeno**. U nevyřešených uveď konkrétní opravu.
2. Ověř proti kódu nová tvrzení rev. 5:
   - kotva na `p0_8_plus_live_pipeline.py:349` nemění hodnotu předanou executoru a `position["entry_ts"]` je přesně
     tato hodnota;
   - `action_before_budget` po `paper_source_learning.py:434` a hook před `return` nemění chování;
   - čítače v `p0_8_plus_shadow_evaluator.py:338/376/417` lze přidat pasivně a omezit na živé volání;
   - `paper_close_journal.stage == 'done'` dokládá dokončení vedlejších účinků.
3. Je důkaz úplnosti A0 nyní správný? Existuje ještě případ, kdy ztracený tick neoznačí dotčené okno?
4. Najdi nové chyby nebo rizika rev. 5.
5. Je předregistrace B nyní dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E, implementace až po vyhodnocení okna 2. 12.) /
`CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu. Drobnosti řešitelné v review kódu označ
`NIT` a nepodmiňuj jimi schválení návrhu. `CHANGES_REQUIRED` použij jen pro vady, které by při dodržení textu
návrhu mohly změnit výsledek B, ohrozit bota nebo runtime data.
