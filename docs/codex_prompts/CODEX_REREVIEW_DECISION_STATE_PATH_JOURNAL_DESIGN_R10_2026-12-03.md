# Re-review R10: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-03)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md`.

**Tvoje předchozí review** (všechna CHANGES_REQUIRED):
- `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md` a `..._r3.md`;
- `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md` až `..._r9.md`.

**Návrh rev. 10:** `_workspace/2026-12-01_decision_state_path_journal_design.md`. Změny jsou v seznamu „Změny rev. 10“,
mapování R9 v §K. Princip §0 (V1–V3) zůstává a přibývá V4.

**Podstata rev. 10:**
- **V4 / `keep_i` (R9.1):**
  - `frozen`: trvale uložený snímek hranice má přednost;
  - `stopped_before`: trvalý záznam zastavení ≥ 60 s před vstupem → ponechat;
  - `disputed`: jinak nepříznivé přiřazení `keep_i = (net_i ≤ 0)`;
  - interval nedostupnosti slouží jen pro mez 2 d.
- **Populace TEST bez hodin (R9.2):**
  - P2 a dokladové otevření se ruší;
  - populace = volání executoru zahájená před prvním čtením `t1`;
  - P3 = značka průchodu na začátku `run_live_tick` (`last_pipeline_tick_mono` v `health`) po `t1` a druhé čtení
    R2. Nové TEST otevření v R2 nebo zmizelé ID → `INSUFFICIENT_DATA`;
  - `period_end` = `T_end + 3 h`.
- **Původ (R9.3):**
  - členství vyžaduje `rde_decision == "P0_8_PLUS_EVIDENCE_COLLECTION"`;
  - cizí původ v TEST → `INSUFFICIENT_DATA`;
  - P4: `MainPID`, `bot_pids` v `health`, `st_ino`/`st_size` DB, sken sirotků v celé kopii `closed_trades`.
- **Export bez zámků (R9.4):** samostatný proces kopíruje bajty DB v režimu `delete` bez SQLite. Kopie je platná,
  jen když `-journal` chybí před i po kopii a čítač na offsetu 24 se nezměnil. Pak následuje `quick_check` kopie.
  Bot na exportér nikdy nečeká.

## Úkol

1. Ke každé připomínce R9 (R9.1–R9.4 a uzávěrka) urči **vyřešeno / částečně / nevyřešeno**.
2. **Ověř V4:**
   - Může pozdější událost zvýšit Δ, průměr ponechaných nebo USD součet ponechaných proti akci určené na hranici?
   - Je nepříznivé přiřazení skutečně minimum v každé denní replice bootstrapu?
   - Je hranice 60 s u `stopped_before` rozumná?
3. **Ověř P3 proti kódu:**
   - Dokládá začátek `run_live_tick` po `t1` (jediné vlákno `p0-8-plus-live-pipeline`, `p0_8_plus_live_pipeline.py:461`)
     návrat všech volání `open_paper_position` zahájených před `t1`?
   - Je druhé čtení R2 dostatečný důkaz úplnosti populace definované „zahájeno před `t1`“?
   - Je správné vyloučit otevření zahájená po `t1` s `entry_ts` v TEST?
4. **Ověř kopii bez zámků:**
   - Je pravidlo `-journal` + čítač změn (offset 24) dostatečné pro konzistentní kopii DB v `journal_mode=delete`
     bez jakéhokoli zámku, včetně horkého journalu?
   - Hrozí botovi něco, když exportér běží jako samostatný proces a živou DB přes SQLite nikdy neotevře?
5. Najdi nové chyby rev. 10. Je předregistrace B dost pevná ke zmrazení před `T0`?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E; vyhodnocení okna 2. 12. proběhlo s `KEEP_CURRENT`)
/ `CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.

- `CHANGES_REQUIRED` použij **jen** pro vady, které by při dodržení textu návrhu mohly:
  - vytvořit look-ahead;
  - zkreslit Δ nebo úplnost populace TEST směrem k falešně kladnému verdiktu;
  - ohrozit bota nebo runtime data.
- Šum v příznacích či štítcích, konzervativní vyřazení (`unknown`, `scoreable=0`, `disputed`, `pnl_known=0`,
  `INSUFFICIENT_DATA`) ani teoretické stavy, které jen zhorší přesnost modelu nebo sílu testu, důvodem nejsou. Takové
  věci označ `NIT`.
