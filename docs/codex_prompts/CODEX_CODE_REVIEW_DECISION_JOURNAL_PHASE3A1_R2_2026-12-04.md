# Code review fáze 3a-1, kolo 2 (úsporné): evaluátor B

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 1: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a1.md`;
- změny od kola 1: `git diff df83dd5 -- scripts/research/pdj_evaluate.py tests/pdj_archive_builder.py tests/test_pdj_evaluate.py`.

`scripts/research/pdj_labels.py` je jen napojený ve `fit` CLI. Jeho review proběhne v 3a-2 a teď ho nehodnoť.

**Mapování bodů 1–13:**
1. **Archiv a termín fitu.** `load_archive(path, kind)` vyžaduje `meta.kind`. `fit` vyžaduje archiv `train` a R1 v okně `[T0+21 d+1 h, T0+21 d+1 h 30 min]`; obě hranice platí pro start i konec. Termín se kontroluje i po dokončení fitu. Test fitu staví archiv `train`.
2. **Původ v TRAIN.** Trojice `(boot, pid, proc_nonce)` výzkumných polí musí patřit k identitě dokladované řádky `health`. `health.proc_nonce` je nonce executoru; `runs.proc_nonce` je nonce žurnálu. Jinak `origin_anomaly`: vyřazení a vykázání.
3. **Manifest a parametry.** Manifest musí obsahovat každý čtený soubor (`REQUIRED[kind]`) a všechny uvedené soubory musí sedět. `evaluate` vyžaduje otisk parametrů `params_fingerprint` (`T0`, `freeze`, okno TEST, model) uložený před TEST (CLI `--params-sha256`), shodu `model_sha256` a znovu odvozené okno TEST.
4. **Okno konečného exportu.** Musí platit `T_end + 2 h + 5 min ≤ R1.start_wall ≤ R2.end_wall ≤ T_end + 2 h + 35 min` a R2 smí začít nejdřív 3 min po `R1.end_mono`.
5. **Řada `open_seq`.** Dokládá ji jen autoritativní sjednocení: JSON R1/R2, a `research_close` jen pro ID v JSON nebo close žurnálu R1/R2.
6. **Vlastník a close člena.** Vlastník se kontroluje v každé kopii před deduplikací (`copies_research`). Člen s řádkem close žurnálu musí mít `research_close` hlavního běhu i bez projekce.
7. **Vlákno a čítač.** Vlákno musí být doložené, tedy jediná celočíselná identita. `foreign_json_writes` musí být přesně 0, `NULL` neprojde.
8. **`journal_only`** vyžaduje otevřený pokus se stejným `run_id`.
9. **Nedostupnost.** Nejdřív se ze všech řádků bootu sestaví celé intervaly: před prvním řádkem, celá mezera nad 5 min, od řádku `stopped`/`fault` po další řádek, a po posledním řádku (po 5 min, nebo hned, je-li `stopped`/`fault`). Pak se sečte jejich průnik s TEST.
10. **Způsobilost snímku.** `raw_features` vyžaduje shodu hodnoty s `null_kind`, kotaci s konečnými `bid` a `ask`, `learning_source` ze tří zdrojů a neprázdný `regime`. Kotace hranice je vždy `binance_ws`, protože jinou `compute_boundary_features` nepřijme.
11. **Vazba snímku.** `snapshot_for` vrací `ok`, `absent` nebo `conflict`. `stopped_before` platí jen při `absent`; `conflict` vede na `disputed`.
12. **Minima** se počítají bez sporných obchodů: doložené `pnl_known` ≥ 1000 a dny s doloženým obchodem ≥ 20. V Δ sporné obchody zůstávají.
13. **URI DB** vzniká přes `Path.resolve().as_uri() + "?mode=ro"`. Test pokrývá cestu se znakem `#`.

**NIT:** doplněny denní počty tříd, počty `stage`, přítomnost v JSON R1 a nesoulad UTC/mono.

Výsledek: 36 testů prošlo.

**Úkol:** ověř body 1–13 a že změny nezavádějí novou vadu podle kritérií kola 1:
- zkreslený verdikt;
- populace nebo Δ v rozporu s §B;
- look-ahead;
- plovoucí čárka místo přesné aritmetiky;
- zápis do živé DB.

**Formát** (nejvýš ~500 slov):
1. První řádek: `APPROVE_PHASE3A1` nebo `CHANGES_REQUIRED`.
2. Tabulka bodů 1–13 se sloupci bod / stav (`OK` / `VADA`) / poznámka.
3. Nové blokující vady: soubor:řádek, protipříklad a oprava.
4. `NIT`: nejvýš 3.
