# Code review fáze 2a, kolo 2 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky.

**Šetři tokeny:** neprohledávej repo.

**Ke čtení:**
- tvé kolo 1: `_workspace/2026-12-04_codex_code_review_decision_journal_phase2a.md`;
- změny od kola 1: `git diff e81b513 -- _workspace/decision_journal_20261204/build_artifact.py src/services/paper_decision_journal_v1.py tests/pdj_hook_scenarios.py tests/test_paper_decision_journal_hooks.py`;
- kontext jen kolem změněných kotev, podle potřeby v `_workspace/decision_journal_20261204/server_copy/*.py`.

**Mapování nálezů kola 1:**
1. Klíč `research` se z provozních kopií odebírá vždy, bez ohledu na flag: `pos.pop` u obou close cest, list getter a getter jedné pozice přes `_pdj_strip`. Mapový getter vrací původní objekty a kopii bez `research` vytvoří jen tam, kde klíč existuje. Při vypnutém flagu a stavu bez `research` se tak sémantika nemění.
2. Import žurnálu v pipeline i executoru je v `try`; při selhání platí `_pdj = None`, resp. `_PDJ_ON = False`. Identita včetně `os.urandom` se počítá uvnitř chráněného bloku a `_PDJ_ON = True` se nastaví až nakonec. Cesty `except` volají `_pdj_fault()`, který nevyhazuje výjimku.
3. Pod zámkem se pozici přiřadí kandidátní `open_seq = _OPEN_SEQ + 1`. Čítač čtený hlídačem se zvýší až po úspěšném uložení.
4. `_pdj_check_foreign_json` vrací inode dočasného souboru. `_PDJ_LAST_STATE_INO` se nastaví v `_pdj_note_ino` až po úspěšném `os.replace`.
5. Značka i pokus nesou `decision_id`, `decision_namespace` a `decision_trade_id` z `_paper_decision_identity(signal_dict, extra)` executoru. Je to stejné pravidlo jako v executoru; při `ValueError` jsou pole `None` a executor otevření zablokuje.
6. `_pdj_ref` zkopíruje jen `run_id`, `attempt_seq` a `boundary_mono_ns` jako `int` bez `bool` a `collecting` jako `bool`. Jinak uloží `None`.
7. `_install_sigterm` mimo hlavní vlákno vrací `False`. `activate_runtime` instaluje obsluhu před registrací čtečky a napojením `market_stream._J`. Při neúspěchu volá `shutdown("sigterm_handler_missing")` a hook ticků nenapojí. Opakovaný SIGTERM během ukončení se vrátí bez druhého `shutdown` a první obsluha předá signál původní obsluze jednou.

**Nové testy:** stará `research` s flagem i bez něj; selhání importu žurnálu; vadný `research_ref`; selhání `replace`; aktivace mimo hlavní vlákno; opakovaný SIGTERM; identita v pipeline; hlídač během selhaného uložení. Výsledek: 102 testů prošlo, 1 přeskočen.

**NIT kola 1 (porovnání bajtů):** zatím neřešeno. Bajty se liší hodinovým šumem a test porovnává objekty bez proměnlivých klíčů zjištěných ze dvou běhů s vypnutým flagem. Pokud to považuješ za blokující, napiš proč.

**Úkol:** ověř, že opravy 1–7 jsou úplné a nezavádějí novou vadu podle kritérií kola 1:
- chování nebo bajty s vypnutým flagem;
- výjimka z hooku;
- blokování vlákna;
- look-ahead;
- doklady pro B.

Mimo rozsah zůstávají fáze 2b a 3.

**Formát** (nejvýš ~500 slov):
1. První řádek: `APPROVE_PHASE2A` nebo `CHANGES_REQUIRED`.
2. Tabulka bodů 1–7 se sloupci bod / stav (`OK` / `VADA`) / poznámka.
3. Nové blokující vady: soubor:řádek, protipříklad a oprava.
4. `NIT`: nejvýš 3.
