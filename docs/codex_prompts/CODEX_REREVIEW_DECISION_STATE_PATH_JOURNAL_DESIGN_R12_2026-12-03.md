# Re-review R12: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-03)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r12.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_*review_decision_state_path_journal*.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r9.md`;
- `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md` a `..._r11.md`.

**Návrh rev. 12:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Změny jsou v seznamu „Změny rev. 12“,
mapování R11 v §M. Princip §0 (V1–V4) zůstává.

**Podstata rev. 12:**
- **Čas hranice:** `research_ref.boundary_mono_ns` z vytvoření značky. Doložená akce vyžaduje
  `TEST_start_mono ≤ boundary ≤ open < T_end_mono`, jinak `disputed`.
- **Řada otevření:** čísla `1 … H` (skutečný čítač `paper_open_seq` z `health` mezi `t1` a R2) musí mít v R1 ∪ R2
  právě jedno `trade_id`. Inode kontrola cizího zápisu JSON (`foreign_json_writes`). Detekce místo procesního zámku
  (zdůvodnění v P4).
- **`research`:** vyjmuto z `closed_trade` (běžný close i `TIMEOUT_NO_PRICE`) a ze vstupu následných účinků
  včetně recovery. E1 porovná argumenty Firebase `.add()` a `learner.record_close()`.
- **Kopie DB:**
  - držené deskriptory (`O_DIRECTORY`, `openat`);
  - `inotify` na `/proc/self/fd`, `pread` z drženého fd;
  - `(st_dev, st_ino)` na obou koncích, fronta do `EAGAIN`;
  - E4: knihovna Pythonu bota bez atomického zápisu, `mmap_size = 0`, `ext4`, `delete`.

## Úkol

1. Ke každé připomínce R11 urči **vyřešeno / částečně / nevyřešeno**.
2. Ověř podmínku doložené akce s `boundary_mono_ns`: vylučuje použití modelu na hranici před `freeze` a look-ahead?
3. Ověř řadu `1 … H` a `foreign_json_writes` proti kódu (`paper_trade_executor.py` uložení JSON `:790–808`,
   `:2465–2470`):
   - Odhalí ztrátu kteréhokoli otevření hlavního procesu?
   - Stačí detekce místo zámku pro platnost populace definované jako rozhodnutí `MainPID`?
4. Ověř, že vyjmutí `research` na uvedených místech (`:3657`, `:2653`, `:3382`, recovery) pokrývá všechny cesty do
   Firebase, outboxu, `closed_trades` a učení.
5. Ověř kopii přes držené deskriptory a předpoklady E4. Zbývá cesta k nepotvrzenému P/L?
6. Najdi nové chyby rev. 12. Je předregistrace B dost pevná ke zmrazení před `T0`?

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
