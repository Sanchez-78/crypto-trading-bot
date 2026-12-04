# Code review fáze 3a-2, kolo 2 (úsporné): export a štítky

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 1: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a2.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_export.py scripts/research/pdj_labels.py tests/test_pdj_export.py tests/test_pdj_labels.py`.

**Mapování bodů 1–9:**
1. Posuzují se všechny nálezy zapsané v logu **před** přijatým `drained` (pořadí v logu), od převzetí bez ohledu na vlastní čas. Neznámý druh nálezu nebo neplatný čas → `INSUFFICIENT_DATA`. `mainpid_change` se jen zaznamená. Neznámý typ záznamu znamená poškozený log.
2. Mezery se měří jen mezi skutečnými heartbeaty téže instance v `[převzetí, drain_start]`. Přijaté `drained` musí splnit `t_last < drain_start ≤ drain_end ≤ nyní` (předané `now_mono`) a `drain_end ≤ t_last + 5 min`.
3. Záloha žurnálu v TRAIN je samostatný časovaný krok `journal_backup`. Musí platit `okno_od ≤ R1.start_wall`, `R1.end_wall ≤ okno_do` a totéž pro začátek a konec zálohy.
4. Místo zahrnuje všechny kopie: JSON a close DB × počet čtení, `cache` a žurnál. Kontroluje se před prvním zápisem a znovu ve `finalize` před zálohou.
5. Bezpečné zápisy do archivu:
   - kořen archivu vzniká `os.mkdir(0o700)` v rodiči, který je skutečným adresářem bez odkazů; existující kořen znamená, že nejde o první pokus;
   - každý soubor vzniká výhradně (`O_EXCL|O_NOFOLLOW`);
   - `meta.json` a manifest se píšou přes `mkstemp` a `replace`; cíle kopií a zálohy se kontrolují přes `lexists`;
   - `pdj_labels.ro_connect` odmítne odkaz i cestu, jejíž `realpath` se liší, a otevírá `mode=ro&immutable=1`.
6. `finalize(env, root, T0)`:
   - nejdřív ověří původní manifest;
   - vyžaduje `meta.kind == final` a shodu `T0` s metadaty; `period_end` odvozuje z ověřeného `meta.T0`;
   - `end_kind` čte z pořízené kopie pro poslední běh bootu R1; bez něj kopii smaže a vrátí `INSUFFICIENT_DATA`.
7. Každý chybějící díl `raw0` potřebuje vlastní poznámku writeru (párování podle `part`). Dochované díly se ověřují dekompresí, hashem a `n`. Poškození nebo nedoložená absence → `unknown`.
8. U neúplných dat (chybějící díl nebo `raw_truncated`) znamená průkazný rozpor (cizí zdroj, dotyk v pásmu, jiný známý štítek) `conflict`. U úplných dat je digest povinný; jeho chybění znamená `conflict`.
9. Kotva musí splnit `0 ≤ m1 − m0 ≤ 50 ms` a `entry_wall == entry_ts` kopie otevření. Vstupní cena musí být konečná a kladná. Jinak `unknown`.

**NIT:** testovací log obsahuje jen záznamy dostupné podle simulovaných hodin (heartbeat po 60 s, průchod `drained` po 5 s). Zaseknutý dohled má vlastní test.

Výsledek: 175 testů (3a + jádro) prošlo.

**Úkol:** ověř body 1–9 a že změny nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~450 slov):
1. První řádek: `APPROVE_PHASE3A2` nebo `CHANGES_REQUIRED`.
2. Tabulka bodů 1–9 se sloupci bod / stav (`OK` / `VADA`) / poznámka.
3. Nové blokující vady.
4. `NIT`: nejvýš 3.
