**CHANGES_REQUIRED**

Před nasazením chybějí dva testy požadované v rozhodnutí. Test routeru ověřuje `SQLITE_INTERRUPT`. Existující test poškozené databáze ověřuje pouze výjimku z `read_outcomes`. Doplňte dva průchody přes router se skutečným `read_outcomes` nad dočasnou databází. Při exkluzivním zámku očekávejte `SQLITE_BUSY`, u souboru s obsahem `b"not sqlite"` očekávejte `SQLITE_NOTADB`. V obou případech ověřte `admitted=False`, `P0_REJECT_PAPER_LEARNING` a `site=…read_outcomes:`. Tím bude doloženo, že provozní log rozliší zámek od přerušení dotazu. [Požadavek na testy](C:/Projects/CryptoMaster_srv/_workspace/2026-12-17_read_outcomes/codex_decision.md:29) · [Test routeru](C:/Projects/CryptoMaster_srv/tests/test_paper_source_learning_router.py:76) · [Test poškozené DB](C:/Projects/CryptoMaster_srv/tests/test_paper_source_learning.py:201)

Všechny čtyři SHA-256 odpovídají manifestu a oba soubory v `src/services/` odpovídají `deployed/`. Test handleru kontroluje interval 100 000 kroků i návratové hodnoty po 0,75 s a 1,01 s. Zadání uvádí 69 úspěšných cílených testů. Při tomto review jsem je znovu nespouštěl a soubor s výsledkem celé sady byl při kontrole prázdný.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-17 · Codex · `CHANGES_REQUIRED` pro `read_outcomes`. Hashe souhlasí. Před samostatným nasazením po vyhodnocení LINK doplnit testy odmítnutí a diagnostiky `SQLITE_BUSY` a `SQLITE_NOTADB` přes router.