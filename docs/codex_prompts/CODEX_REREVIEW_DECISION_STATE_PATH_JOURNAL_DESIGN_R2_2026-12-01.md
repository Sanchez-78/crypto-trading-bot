# Re-review R2: návrh žurnálu rozhodnutí a cesty PAPER pozic (Codex, 2026-12-01)

Jsi **auditor a poradce**, ne implementátor. Nezapisuj soubory a nespouštěj SSH. Odpověď vrať česky jako poslední
zprávu. Claude ji uloží do `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`.

Tvoje review rev. 1: `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md` (CHANGES_REQUIRED).

Návrh rev. 2: `_workspace/2026-12-01_decision_state_path_journal_design.md`. V §F je mapování tvých připomínek na
sekce.

## Úkol

1. Ke každé připomínce rev. 1 urči **vyřešeno / částečně / nevyřešeno**. U částečných a nevyřešených uveď konkrétní
   opravu.
2. Ověř proti kódu nová tvrzení rev. 2:
   - `_commit_paper_close_result` je společné místo všech uzavření (`paper_trade_executor.py:3407` a jeho
     volající);
   - hook uvnitř `open_paper_position` před zveřejněním pozice je proveditelný a pasivní;
   - přidání klíčů `src` a `has_qty` do payloadu `price_tick` nerozbije žádného odběratele (projdi všechny
     `subscribe("price_tick"` i `subscribe_once`);
   - `boundary_seq` přes atomický čítač zaručuje, že příznaky nepoužijí pozdější tick;
   - hook vstupů exit vyhodnocení v `update_paper_positions` (parametr volajícího s výchozí hodnotou) nemění
     chování.
3. Najdi nové chyby nebo rizika, která rev. 2 zavedla (výkon, zámky, look-ahead, statistika, nasazení).
4. Jsou předregistrace B/C nyní dost pevné k zmrazení? Co ještě zmrazit?

Verdikt na začátek: `APPROVE_DESIGN` (lze psát kód podle §E, implementace až po 2. 12. ≥ 09:30 UTC) /
`CHANGES_REQUIRED`. U každé chyby uveď soubor:řádek a konkrétní opravu.
