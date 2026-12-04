# Code review fáze 1, kolo 2 (úsporný): jádro žurnálu rozhodnutí

Jsi auditor, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpověz česky.

**Šetři tokeny:**
- čti jen soubory a rozsahy uvedené níže;
- starší review ani repo nečti.

**Vstupy:**
- tvoje kolo 1 (10 vad, NIT): `_workspace/2026-12-04_codex_code_review_decision_journal_phase1.md:11-40`;
- změny proti kolu 1: `git diff 68cf34f -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.
  Úplný soubor otevírej jen kvůli kontextu konkrétního místa.

**Návrh** pro ověření (`_workspace/2026-12-01_decision_state_path_journal_design.md`):
- 298–432: A0;
- 638–699: A5.

Rozsah fáze 1 je stejný jako v kole 1 (jádro bez hooků). Štítek, cesta, kotva a export do fáze 1 nepatří.

**Úkol:**
1. U každé vady 1–10 z kola 1 urči stav: vyřešeno / částečně / nevyřešeno.
2. Uveď nové blokující vady v diffu, pokud nějaké jsou.

Blokující jsou vady typu look-ahead, blokace bota, poškození dat a chybné přijetí startu nebo konce. Ostatní je `NIT`.

**Formát odpovědi**, nejvýš ~500 slov:
1. První řádek: `APPROVE_PHASE1` nebo `CHANGES_REQUIRED`.
2. Tabulka vad 1–10: stav a jedna věta.
3. Nové blokující vady: soubor:řádek a oprava, každá nejvýš 4 řádky.
4. `NIT`: nejvýš 5.
