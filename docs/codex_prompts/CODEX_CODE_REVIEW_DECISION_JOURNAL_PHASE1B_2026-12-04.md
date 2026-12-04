# Code review fáze 1b (úsporný): kotva, štítek `fast_bad`, cesta pozice

Jsi auditor, ne implementátor. Nic nezapisuj a nespouštěj SSH. Odpovídej česky.

**Šetři tokeny.** Čti jen to, co je uvedeno níže. Starší review nečti a repo neprohledávej.

**Vstupy:**
- změny fáze 1b: `git diff b4cf6d2 -- src/services/paper_decision_journal_v1.py tests/test_paper_decision_journal_v1.py`.
  Fáze 1 (jádro) už má `APPROVE_PHASE1`, proto hodnoť jen nový kód;
- návrh `_workspace/2026-12-01_decision_state_path_journal_design.md`:
  - 337–390: značky, aktivní štítek;
  - 392–398: cestová fronta a paměť;
  - 515–530: kotva A3;
  - 589–600: kopie otevření a spojování;
  - 602–636: A4;
  - 692–699: restart;
  - 1035–1053: definice štítku.

**Rozsah fáze 1b:** spojení pokusu (kotva `m0`/`m1`/`entry_wall`) s kopií otevření podle `trade_id`, průběžný
souhrn štítku, značky `label_end` a konec segmentů, segmenty `raw0` / `buckets` / `buckets10` v komprimovaných částech,
první překročení, `exec_60s`, cestová fronta s mezemi, osiřelé cesty při ukončení.

**Mimo rozsah:** hooky do bota (fáze 2) a offline kontrola štítku, export a evaluátor (fáze 3). Ty nehlas.

**Úkol:** najdi odchylky od návrhu a chyby, které by mohly:
- vytvořit look-ahead ve štítku nebo v příznacích;
- označit štítek jako známý tam, kde návrh předepisuje `unknown`;
- spojit cestu s cizím pokusem nebo `trade_id`;
- zablokovat bota nebo poškodit data.

Ostatní označ `NIT`.

**Formát** (nejvýš ~500 slov):
1. První řádek: `APPROVE_PHASE1B` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek, protipříklad a oprava, každá nejvýš 5 řádků.
3. `NIT`: nejvýš 5 položek.
