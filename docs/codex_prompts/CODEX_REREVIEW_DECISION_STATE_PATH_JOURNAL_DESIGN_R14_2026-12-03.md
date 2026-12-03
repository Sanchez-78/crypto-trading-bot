# Re-review R14: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-03)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r14.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_*review_decision_state_path_journal*.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r9.md`;
- `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md` až `..._r13.md`.

**Návrh rev. 14:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Změny jsou v seznamu „Změny rev. 14“,
mapování R13 v §O. Princip §0 (V1–V4) zůstává.

**Podstata rev. 14:**
- **Výzkumný zápis:**
  - `SAVEPOINT research` až po provozním `INSERT`. Chyba vrátí jen savepoint a provozní close se commitne;
  - tabulku zakládá aktivace;
  - chybějící doklad člena → `INSUFFICIENT_DATA`.
- **Hlídač** čte `_LAST_PIPELINE_TICK` **před** `paper_open_seq` a obojí zapíše do jednoho řádku `health`.
- **Přesnost:**
  - sesouhlasení přesnou rovností po skutečném mapování projekce;
  - Δ, průměry a bootstrap ve `fractions.Fraction`.
- **Dohled DB přes `fanotify`:**
  - `FAN_MODIFY` s PID na inodech obou DB, od převzetí do konce exportu;
  - každý zápis musí být od `MainPID`;
  - kontroluje se identita `(st_dev, st_ino)` / `st_nlink`;
  - heartbeat; každý další start dohledu = `gap`;
  - sken horkých žurnálů při převzetí.

## Úkol

1. Ke každé připomínce R13 urči **vyřešeno / částečně / nevyřešeno**.
2. Ověř izolaci výzkumného zápisu proti `paper_close_journal.py:95–115` a obsluze chyb executoru
   (`paper_trade_executor.py:3405–3420`, `:1735`). Je stav bota s flagem při chybě výzkumného zápisu shodný se stavem
   bez flagu?
3. Ověř pořadí odečtů hlídače: zahrnuje `H` každé otevření dokončené před potvrzujícím průchodem?
4. Ověř přesné sesouhlasení a aritmetiku ve zlomcích proti mapování `local_persistent_cache.py:300–360`.
5. Ověř dohled `fanotify`: vylučuje spolu s kroky 0–5 kopie přijetí nepotvrzeného P/L? Jsou předpoklady
   (PID u `FAN_MODIFY`, značka na inodu, kontinuita) splnitelné a ověřené v E1/E2/E4?
6. Najdi nové chyby rev. 14. Je předregistrace B dost pevná ke zmrazení před `T0`?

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
