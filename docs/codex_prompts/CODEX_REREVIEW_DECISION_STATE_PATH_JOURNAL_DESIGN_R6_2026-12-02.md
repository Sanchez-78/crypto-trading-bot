# Re-review R6: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r6.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED): `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`,
`_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`, `..._r3.md`,
`_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md`, `..._r5.md`.

**Návrh rev. 6:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Mapování R5 je v §G.

**Hlavní změny:**
- monotónní `invalid_before_mono` s ostrou nerovností;
- chyba hooku nebo timeout zámku (5 ms) zneplatní celý běh;
- štítek z průběžného souhrnu pro obě polohy kotvy;
- skaláry signálu ve značce;
- export dvěma shodnými průchody;
- nečistý konec běhu ponechá žurnál zastavený;
- `pre_t0` deadline;
- meze paměti a bajtů cest.

## Úkol

1. Ke každé připomínce R5 urči **vyřešeno / částečně / nevyřešeno**. U nevyřešených uveď konkrétní opravu.
2. Je důkaz úplnosti A0 nyní správný? Existuje ještě případ, kdy ztracený tick neoznačí dotčené okno a změní
   tréninkový štítek nebo `scoreable`?
3. Je protokol dvou shodných průchodů (B) dostatečný pro reprodukovatelné `pnl_known` a pravidlo 2 %?
4. Najdi nové chyby nebo rizika rev. 6.
5. Je předregistrace B nyní dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E, implementace až po vyhodnocení okna 2. 12.) /
`CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu. Drobnosti řešitelné v review kódu označ
`NIT` a nepodmiňuj jimi schválení. `CHANGES_REQUIRED` použij jen pro vady, které by při dodržení textu návrhu
mohly změnit výsledek B, ohrozit bota nebo runtime data. Konzervativní vyřazení (štítek `unknown`, `scoreable=0`),
které výsledek B nezkresluje, není důvodem k `CHANGES_REQUIRED`.
