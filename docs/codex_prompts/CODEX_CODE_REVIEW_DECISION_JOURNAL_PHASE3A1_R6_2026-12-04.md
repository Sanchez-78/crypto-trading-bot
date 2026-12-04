# Code review fáze 3a-1, kolo 6 (úsporné): evaluátor B

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 5: `_workspace/2026-12-04_codex_code_review_decision_journal_phase3a1_r5.md`;
- změny: `git diff HEAD~1 -- scripts/research/pdj_evaluate.py tests/test_pdj_evaluate.py`.

**Mapování:**
- **Chybějící log.** `read_publications` vyvolá u chybějícího souboru `Insufficient("fit_publication_not_documented")`. Čte se uvnitř `run_safely`. Pokrývá to test.
- **Časový rozsah zveřejnění.** `publication_ok` vyžaduje `completed_wall ≤ published_wall ≤ deadline`. Test pokrývá zveřejnění před dokončením. Kontrola `completed_wall ≤ deadline` předchází kontrole záznamu.
- **`fsync` adresáře.** `append_publication` po `fsync` souboru provede i `fsync` jeho adresáře. Na Linuxu přes `O_DIRECTORY`; na Windows se to přeskočí, protože jde jen o testy.

Výsledek: 71 testů 3a prošlo.

**Úkol:** ověř tyto body a že nezavádějí novou vadu podle kritérií kola 1.

**Formát** (nejvýš ~200 slov):
1. První řádek: `APPROVE_PHASE3A1` nebo `CHANGES_REQUIRED`.
2. Každý bod: `OK` nebo `VADA`.
3. Nové blokující vady.
