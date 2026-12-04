# Codex code review fáze 1 — jádro žurnálu rozhodnutí

- Datum: 2026-12-04
- Commit: 68cf34f
- Spuštění: `codex exec -s read-only -c model_reasoning_effort="high" -c agents.enabled=false` (41 753 tokenů)
- Prompt: `docs/codex_prompts/CODEX_CODE_REVIEW_DECISION_JOURNAL_PHASE1_2026-12-04.md`
- Verdikt: CHANGES_REQUIRED (10 vad) → opraveno v kole 2

---

CHANGES_REQUIRED

**Blokující vady**

1. `paper_decision_journal_v1.py:465,506,524,534` — Timeout zámku i přetečení fronty volají `stop()` ve vlákně bota. Po 5 ms tak může následovat `fsync`, SQL, zápis statusu a log, také při `research_close`. Producent má pouze nastavit příznaky a důvod. Zápisy musí převzít vlákno žurnálu.

2. `paper_decision_journal_v1.py:856,415,365` — Po `hook_fault()` už `stop()` přeskočí persistenci. Následný `shutdown()` uloží `end_kind='fault'` a další start projde bez ručního zásahu. Oddělit zastavení příjmu od potvrzení trvalého zastavení a do potvrzení ponechat běh neukončený.

3. `paper_decision_journal_v1.py:396–405,768` — Po vypršení `join` se zapíše `end_kind` i při živém writeru. Při dokončeném `join` se odbaví jen jedna dávka workeru a závěrečný zápis nemá časovou mez. Také samotný `period_end` neaktivuje `_halt`. Sjednotit ukončení pod dvousekundovou lhůtu a potvrdit konec až po odčerpání front.

4. `paper_decision_journal_v1.py:345–369,691–695,731–739` — Start přijme status se `stopped_reason`, chybějící řádek `control` ve staré DB i `collecting` bez `T_end`. Hlídač po chybě čtení pokračuje se starými hodnotami. Rozlišit první aktivaci, ověřit úplnost a shodu stavů a při chybě zastavit. Mez `T_end + 3 h` uplatnit už při rovnosti.

5. `paper_decision_journal_v1.py:365–375` — Dva souběžné starty mohou oba přečíst prázdný výsledek kontroly a následně oba založit běh. Kontrolu předchozího běhu a registraci provést v jedné transakci `BEGIN IMMEDIATE` při `synchronous=FULL`.

6. `paper_decision_journal_v1.py:501,833–836` — Při plné frontě značek vrátí `boundary()` `collecting=True` bez značky. Navíc změna `ref["reference_price"]` po návratu změní budoucí snímek. Pod zámkem zachytit neměnné skaláry, čas a výsledek vložení. Identitu odvodit z `j.run_id` a `attempt_seq`.

7. `paper_decision_journal_v1.py:194,238–244` — WS kotace následovaná REST tickem před hranicí stále dá číselný spread, OBI a drift. Naopak úplné čisté 60s okno s posledním tickem před 6 s ztratí i známý počet ticků. Ověřit zdroje mezi kotací a hranicí a počítat `ticks_60s` nezávisle na stáří kotace.

8. `paper_decision_journal_v1.py:199,587` — Platná cena s `bq=NaN` má dát přirozený `NULL` pro OBI. Syrové `NaN` v kotaci ale shodí serializaci celého snímku a zastaví worker. Nekonečné a nedefinované hodnoty převést v ukládané kotaci na `NULL`, digest ponechat nad vstupem.

9. `paper_decision_journal_v1.py:622–624,648–657` — Chyba měření WAL se započte jako nula. Poslední řádek může překročit 2 MiB a délka textu se měří ve znacích. Při chybě měření odmítnout dávku kromě chybějícího volitelného souboru. Před přidáním řádku ověřit skutečné bajty.

10. `paper_decision_journal_v1.py:750–755` — Existující symlink `status.json.tmp` způsobí, že `open(...,"w")` přepíše cílový soubor mimo injektovanou cestu. V cílovém adresáři vytvořit unikátní dočasný soubor exkluzivně a poté použít `os.replace`.

**NIT**

- `paper_decision_journal_v1.py:821` — `note_pipeline_tick()` čte hodiny a mění stav i při vypnutém příznaku.
- `paper_decision_journal_v1.py:740–746` — Při pravidelném zápisu statusu chybí minutový log `[DECISION_JOURNAL]`.
- `tests/test_paper_decision_journal_v1.py:53` — `NOT_RUN`. Testy zapisují do `tmp_path`, prostředí dovoluje pouze čtení.