# Re-review R11: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-03)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r11.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md` a `..._r3.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r9.md`;
- `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md`.

**Návrh rev. 11:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Změny jsou v seznamu „Změny rev. 11“,
mapování R10 v §L. Princip §0 (V1–V4) zůstává.

**Podstata rev. 11:**
- **`POSITIVE_PL`:** dolní mez průměru ponechaných přes přípustná přiřazení sporných obchodů. Replika bez
  doloženě ponechaného obchodu = neúspěch a počítá se do meze 1 %. Minima jen z doložených akcí.
- **`stopped_before`:** jen z `collecting_at_boundary`, přečteného ve vlákně pipeline na hranici a uloženého
  executorem s pozicí.
- **Výzkumná pole executoru** (jen při zapnutém flagu): `research.{boot_id, pid, open_mono_ns, open_seq, ref}`
  a `research_close`. Nepřenášejí se do `closed_trades`, outboxu, Firebase ani učení.
- **TEST monotónně:** od `freeze` (boot, mono, wall) z kroku fitu na serveru. Člen = `open_mono_ns` v
  `[TEST_start_mono, T_end_mono)`. P3 = `t1_mono < last_pipeline_tick_mono < R2_start_mono` + druhé čtení.
- **P4:** vlastník (`pid == MainPID` u otevření i close) a souvislá řada `open_seq`.
- **Kopie DB hlídaná přes `inotify`:**
  - kopie se zahodí při jakékoli události `IN_MODIFY` na DB nebo vytvoření `-journal` během kopírování;
  - `-journal` nesmí existovat na začátku ani na konci;
  - `mmap_size = 0`;
  - `quick_check`;
  - samostatný proces bez SQLite na živých DB.

## Úkol

1. Ke každé připomínce R10 urči **vyřešeno / částečně / nevyřešeno**.
2. **Ověř dolní mez průměru přes přípustná přiřazení:**
   - Je to skutečné minimum průměru ponechaných přes všechna přiřazení sporných obchodů v každé replice?
   - Může pozdější událost zvýšit kterékoli z kritérií `FILTER_HELPS` nebo `POSITIVE_PL`?
3. **Ověř výzkumná pole a monotónní TEST proti kódu:**
   - umístění odečtů v `paper_trade_executor.py`;
   - vrácení `_OPEN_SEQ` při `OSError` na `:2469`;
   - `prepare` na `:3411`;
   - Odhalí řada `open_seq` a PID ztrátu otevření nebo druhou instanci?
   - Uniká `research` do `closed_trades`, outboxu nebo Firebase přes stávající kód?
4. **Ověř kopii hlídanou `inotify`:**
   - Je bajtová kopie bez události `IN_MODIFY` a bez `-journal` na začátku i konci konzistentní potvrzený stav
     v `journal_mode=delete`?
   - Existuje cesta, kterou SQLite změní soubor DB bez `write()` nebo bez `-journal`?
5. Najdi nové chyby rev. 11. Je předregistrace B dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E; vyhodnocení okna 2. 12. proběhlo s `KEEP_CURRENT`)
/ `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.

- `CHANGES_REQUIRED` použij **jen** pro vady, které by při dodržení textu návrhu mohly:
  - vytvořit look-ahead;
  - zkreslit Δ nebo úplnost populace TEST směrem k falešně kladnému verdiktu;
  - ohrozit bota nebo runtime data.
- Šum v příznacích či štítcích, konzervativní vyřazení (`unknown`, `scoreable=0`, `disputed`, `pnl_known=0`,
  `INSUFFICIENT_DATA`) ani teoretické stavy, které jen zhorší přesnost modelu nebo sílu testu, důvodem nejsou. Takové
  věci označ `NIT`.
