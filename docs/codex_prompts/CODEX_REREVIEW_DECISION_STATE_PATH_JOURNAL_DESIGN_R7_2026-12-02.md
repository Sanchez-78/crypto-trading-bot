# Re-review R7: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r7.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`;
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r3.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r5.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r6.md`.

**Návrh rev. 7:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Mapování R6 je v §H.

**Hlavní změny:**
- první položka symbolu se ztrátou: předchůdce je `−∞`;
- štítek na jádru `[m1, m0 + 60 s]`, dotyk v pásmech kotvy = `anchor_ambiguous`;
- mapa `_INFLIGHT` a čisté ukončení; běh bez `end_kind='clean'` = pravidlo `_FAULT` pro celý běh;
- vypořádání snímku TRAIN přes `health.settled_mono`;
- export:
  - populace = sjednocení tří zdrojů s důkazem pokrytí z pořadí zápisů executoru;
  - `pnl_known` z jediné transakce `closed_trades` s `created_at` ≤ pevné uzávěrky;
- mez 5 ms pro všechny producenty na cestě bota.

## Úkol

1. Ke každé připomínce R6 urči **vyřešeno / částečně / nevyřešeno**. U nevyřešených uveď konkrétní opravu.
2. Ověř proti kódu důkaz pokrytí populace v §B:
   - pořadí `_require_paper_state_save` (`paper_trade_executor.py:2467`), `prepare` (`:3411`), projekce (`:3366`)
     a odebrání z JSON (`:3368–3370`);
   - close žurnál nemá `DELETE`;
   - `created_at` v `closed_trades` (`local_persistent_cache.py:66`, `INSERT OR REPLACE` na `:341`) je použitelná
     a konzervativní pevná uzávěrka.

   Existuje cesta, kterou otevřená TEST pozice zmizí ze všech tří zdrojů?
3. Je argument `settled_mono` (hook mimo `_INFLIGHT` už chybu zapsal; ztracený tick nemá čas před vstupem do
   hooku) správný? Platí i pro výjimku před zámkem?
4. Najdi nové chyby nebo rizika rev. 7.
5. Je předregistrace B nyní dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E; vyhodnocení okna 2. 12. proběhlo s `KEEP_CURRENT`)
/ `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.

- Drobnosti řešitelné v review kódu označ `NIT` a nepodmiňuj jimi schválení.
- `CHANGES_REQUIRED` použij jen pro vady, které by při dodržení textu návrhu mohly změnit výsledek B, ohrozit bota
  nebo runtime data.
- Konzervativní vyřazení (štítek `unknown`, `scoreable=0`, `pnl_known=0`), které výsledek B nezkresluje, není
  důvodem k `CHANGES_REQUIRED`.
