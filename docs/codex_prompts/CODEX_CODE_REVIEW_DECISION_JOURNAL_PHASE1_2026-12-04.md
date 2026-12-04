# Code review fáze 1 (úsporný): jádro žurnálu rozhodnutí

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH. Smíš spustit:

`python -m pytest tests/test_paper_decision_journal_v1.py -q -p no:cacheprovider`

Odpověz česky.

**Šetři tokeny:**
- čti jen dva soubory níže a uvedené rozsahy návrhu;
- starší review nečti, repo neprohledávej.

**Rozsah fáze 1:** jádro bez hooků do bota. Patří sem příjem ticků a značek, worker s mezerami a příznaky na hranici
(A0, A1, A2), writer s kontrolou disku, hlídač a zastavení (A5) a `research_close` (A3). Mimo fázi 1 zůstávají
štítek, cesta, kotva, export, dohled DB a evaluátor. Jejich absenci nehlas.

**Soubory:**
- `src/services/paper_decision_journal_v1.py`
- `tests/test_paper_decision_journal_v1.py`

**Návrh** (`_workspace/2026-12-01_decision_state_path_journal_design.md`, schválená rev. 16):
- 284–296: obal hooků;
- 298–432: A0;
- 434–513: A1, A2;
- 540–559: research_close;
- 638–699: A5.

**Úkol:** najdi odchylky kódu od návrhu a chyby, které by mohly:
- vytvořit look-ahead nebo zkreslit zmrazené příznaky;
- zablokovat nebo zpomalit volajícího bota (zámek, výjimka, I/O na horké cestě);
- poškodit nebo přepsat data, nebo zapsat mimo injektované cesty;
- zastavení nebo start (A5) přijmout, kde je návrh odmítá.

Ostatní označ `NIT`.

**Formát** (nejvýš ~600 slov):
1. První řádek: `APPROVE_PHASE1` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
3. `NIT`: nejvýš 6 položek, každá na jeden řádek.
