# Code review fáze 3a-1, kolo 5 (úsporné): evaluátor B

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 4: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a1_r4.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_evaluate.py tests/test_pdj_evaluate.py`.

**Mapování:**
- **Zápis výsledku.** `try/finally` obaluje celý zápis od `mkstemp`, tedy `json.dump`, `fsync`, `link` i `replace`. Dočasný soubor nikdy nezůstane; pokrývá to test se selháním `json.dump`.
- **Doklad včasného zveřejnění.** Fit postupuje takto:
  1. vyrobí parametry;
  2. zapíše je přes `link`;
  3. udělá `fsync` adresáře;
  4. změří `published_wall`;
  5. teprve při `published_wall ≤ T0+22 d−1 h` připíše do append-only `--published-log` záznam `{params_sha256, published_wall}` s `fsync`. Jinak parametry přepíše na `INSUFFICIENT_DATA` a záznam nepřipíše.

  `evaluate` (CLI `--published-log`) vyžaduje záznam se shodným otiskem a včasným `published_wall`. Pád kdykoli před připsáním záznamu znamená, že fit není zveřejněný (`fit_publication_not_documented`). Testy pokrývají chybějící, opožděný i cizí záznam.
- **Stará verze parametrů.** `params_fingerprint` nejdřív ověří přítomnost všech klíčů otisku, jinak `params_incomplete` (`Insufficient`, ne `KeyError`). Pokrývá to test.

Výsledek: 69 testů 3a prošlo.

**Úkol:** ověř tyto body a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~250 slov):
1. První řádek: `APPROVE_PHASE3A1` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA` s poznámkou.
3. Nové blokující vady.
4. `NIT`: nejvýš 2.
