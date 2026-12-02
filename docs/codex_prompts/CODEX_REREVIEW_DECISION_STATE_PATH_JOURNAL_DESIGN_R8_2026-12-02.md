# Re-review R8: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r8.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED): `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`,
`_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`, `..._r3.md`,
`_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r7.md`.

**Návrh rev. 8:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Mapování R7 je v §I.

**Hlavní změny:**
- **bariéra** přes `sys._current_frames()` a rozsahy řádků obalů (`DJ_HOOK_BEGIN/END`). `_FAULT` se čte po
  průchozí bariéře. Na serveru je CPython 3.12.3.
- **výjimka pro TRAIN zrušena**: běh bez `clean` → B `INSUFFICIENT_DATA`.
- **uzavření běhu** i při `period_end` za běžícího bota.
- **export ze snímků**:
  - JSON kopie, jednokrokový `backup()` obou SQLite;
  - obě DB jsou podle read-only kontroly 2026-12-02 v `journal_mode=delete`, cache má 20,8 MB, close žurnál
    58,9 MB;
  - `pnl_known` = projekce ve snímku cache.
- **podmínky důkazu pokrytí**:
  - sledovač probíhajících otevření v bariérovém záznamu;
  - `btime` < začátek období;
  - jediné místo otevření.

## Úkol

1. Ke každé připomínce R7 urči **vyřešeno / částečně / nevyřešeno**. U nevyřešených uveď konkrétní opravu.
2. Je bariéra přes zásobníky vláken správný důkaz, že každý hook, který začal před bariérou, má případnou chybu
   zapsanou? Zvaž:
   - selhání první instrukce obalu;
   - obsluhu `except`;
   - vnořené volání;
   - hook v modulu žurnálu;
   - nativní kód;
   - vlákna vytvořená po snímku.
3. Uzavírá sledovač probíhajících otevření s bariérovým záznamem případ opožděného otevření? Jsou podmínky
   `btime` a jediné místo otevření dostatečné pro úplnost populace?
4. Nemůže jednokrokový `backup()` nad `journal_mode=delete` ohrozit close PAPER pozic (`busy_timeout` 2 s / 10 s),
   pokud E2 doloží kopii ≤ 0,5 s?
5. Najdi nové chyby nebo rizika rev. 8. Je předregistrace B nyní dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E; vyhodnocení okna 2. 12. proběhlo s `KEEP_CURRENT`)
/ `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.

- Drobnosti řešitelné v review kódu označ `NIT` a nepodmiňuj jimi schválení.
- `CHANGES_REQUIRED` použij jen pro vady, které by při dodržení textu návrhu mohly změnit výsledek B, ohrozit bota
  nebo runtime data.
- Konzervativní vyřazení (`unknown`, `scoreable=0`, `pnl_known=0`, `INSUFFICIENT_DATA`), které výsledek B
  nezkresluje, není důvodem k `CHANGES_REQUIRED`.
