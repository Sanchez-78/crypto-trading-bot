# Re-review R9: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-02)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r9.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md` a `..._r3.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r8.md`.

**Návrh rev. 9:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Nový **§0** stanoví, na čem stojí
platnost B. Mapování R8 je v §J.

**Podstata rev. 9.** Rev. 9 opouští důkaz úplnosti toku žurnálu jako podmínku platnosti. B je platný při:
- **V1:** žádný look-ahead, příznaky jsou zmrazené na hranici;
- **V2:** pravidlo je zmrazené před TEST;
- **V3:** populace a P/L pocházejí z úložišť executoru, úplnost populace TEST dokládají P1–P3.

Nezjištěná ztráta ticku nebo chyba hooku jen zhorší přesnost skóre či štítku (šum). Δ se počítá ze skutečného P/L
za skutečně učiněná rozhodnutí filtru. Odpadá:
- bariéra;
- zneplatnění běhu;
- sledovač otevření;
- backup API.

Populace TEST se dokládá:
- P1: stejný boot;
- P2: posun hodin z journald;
- P3: pořadí volání v jediném vlákně pipeline doložené pozdějším otevřením.

Export probíhá krátkými transakcemi v pevném okně s archivem.

## Úkol

1. **Posuď §0.**
   - Je pravda, že nezjištěná ztráta ticku, chyba hooku nebo výpadek žurnálu nemohou vytvořit look-ahead ani
     zkreslit Δ jako měření účinku filtru, jak ho tento kód počítá?
   - Pokud ne, uveď konkrétní mechanismus, jak by mohly vést k falešnému `FILTER_HELPS` nebo `POSITIVE_PL`.
2. Ke každé připomínce R8 urči **vyřešeno / částečně / nevyřešeno**.
3. **Ověř proti kódu P3:**
   - jednovláknovost `run_live_tick` (`p0_8_plus_live_pipeline.py:428–456`);
   - pořadí volání a důkaz dokladovým otevřením z `[T_end + 10 min, T_end + 1 h]`;
   - alternativa přes `paper_close_journal.created_at` (`time.time()` při `prepare`, `paper_close_journal.py:102`).

   Postačuje statická kontrola `trade_executor.py:2687` (§E4)?
4. Je blokové čtení (`rowid` vzestupně v close žurnálu, `trade_id IN` v `closed_trades`, `isolation_level=None`,
   okamžitý `fetchall`) bezpečné pro close PAPER pozic při `journal_mode=delete`, pokud E2 doloží blok ≤ 50 ms?
   Je pevné okno s archivem dostatečná uzávěrka?
5. Najdi nové chyby rev. 9. Je předregistrace B dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E; vyhodnocení okna 2. 12. proběhlo s `KEEP_CURRENT`)
/ `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.

- `CHANGES_REQUIRED` použij **jen** pro vady, které by při dodržení textu návrhu mohly:
  - vytvořit look-ahead;
  - zkreslit Δ nebo úplnost populace TEST směrem k falešně kladnému verdiktu;
  - ohrozit bota nebo runtime data.
- Šum v příznacích či štítcích, konzervativní vyřazení (`unknown`, `scoreable=0`, `pnl_known=0`,
  `INSUFFICIENT_DATA`) ani teoretické stavy interpretu, které jen zhorší přesnost modelu, důvodem nejsou. Takové
  věci označ `NIT`.
