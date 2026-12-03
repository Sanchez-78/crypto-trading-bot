# Re-review R13: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-03)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r13.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_*review_decision_state_path_journal*.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r9.md`;
- `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md` až `..._r12.md`.

**Návrh rev. 13:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Změny jsou v seznamu „Změny rev. 13“,
mapování R12 v §N. Princip §0 (V1–V4) zůstává.

**Podstata rev. 13:**
- **Identita běhu:**
  - `proc_nonce` z `os.urandom` je v `research`, `research_close` a `health`, spolu s `pid`;
  - řada `1 … H` bere jen doklady s `proc_nonce` hlavního běhu a `open_mono_ns ≥ start_ns`
    (`ExecMainStartTimestampMonotonic`, čteno při R1 i R2);
  - `open_seq` ↔ `trade_id` je jednoznačné v obou směrech.
- **Původ P/L:** každá projekce `pnl_known` se sesouhlasí s potvrzeným close hlavního běhu:
  - porovnává se `proc_nonce`, časy, `pnl_pct`, `pnl_usd` a `outcome` podle mapování projekce;
  - projekce u close, který ji vynechává, chybějící close nebo rozpor → `INSUFFICIENT_DATA`.
- **Provozní serializace beze změny:**
  - výzkumná metadata close jsou v tabulce `paper_close_research`, zapsané v téže transakci `prepare`;
  - `position` close žurnálu je stejné jako s vypnutým flagem;
  - `get_open_positions()` vrací kopie bez `research`;
  - E1 ověří `current_reason()` na hranici 131 072.
- **Jedno jméno DB:**
  - cesta bota bez symbolických odkazů, `O_NOFOLLOW`, `st_nlink = 1`;
  - sken `/proc/*/fd`: jediný držitel inodu DB je `MainPID`;
  - E1 obsahuje odkaz s přelitou stránkou.

## Úkol

1. Ke každé připomínce R12 urči **vyřešeno / částečně / nevyřešeno**.
2. Ověř řadu `1 … H` s `proc_nonce` a `start_ns`: odhalí ztrátu kteréhokoli otevření hlavního běhu i při opakovaném PID?
3. Ověř sesouhlasení `pnl_known` proti kódu:
   - mapování projekce `local_persistent_cache.py:340–380`;
   - větve bez projekce `paper_trade_executor.py:2650–2662` a `:3349–3354`.

   Zbývá cesta, kterou by do Δ vstoupilo P/L, které hlavní běh nepotvrdil?
4. Ověř, že `paper_close_research` a kopie v `get_open_positions()` nemění žádné rozhodnutí živého PAPER bota
   (`paper_learning_budget.py:100–135`, `paper_close_journal.py:95–115`).
5. Ověř kroky 0, 1, 3a a 5 kopie DB. Zbývá cesta k nepotvrzenému P/L?
6. Najdi nové chyby rev. 13. Je předregistrace B dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E; vyhodnocení okna 2. 12. proběhlo s `KEEP_CURRENT`)
/ `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.

- `CHANGES_REQUIRED` použij **jen** pro vady, které by při dodržení textu návrhu mohly:
  - vytvořit look-ahead;
  - zkreslit Δ nebo úplnost populace TEST směrem k falešně kladnému verdiktu;
  - ohrozit bota nebo runtime data.
- Šum v příznacích či štítcích, konzervativní vyřazení (`unknown`, `scoreable=0`, `disputed`, `pnl_known=0`,
  `INSUFFICIENT_DATA`) ani teoretické stavy, které jen zhorší přesnost modelu nebo sílu testu, důvodem nejsou. Takové
  věci označ `NIT`.
- Body, které závisí na implementaci a jsou v návrhu pokryté testem E1, E2 nebo kontrolou E4, označ `NIT`, pokud test
  vadu spolehlivě odhalí před `T0`.
