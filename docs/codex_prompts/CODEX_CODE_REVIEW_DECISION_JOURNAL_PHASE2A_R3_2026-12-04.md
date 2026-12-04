# Code review fáze 2a, kolo 3 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 2: `_workspace/2026-12-04_codex_code_review_decision_journal_phase2a_r2.md`;
- změny od kola 2: `git diff c37db90 -- _workspace/decision_journal_20261204/build_artifact.py src/services/paper_decision_journal_v1.py tests/pdj_hook_scenarios.py tests/test_paper_decision_journal_hooks.py`.

**Mapování:**
- **Bod 2:** `activate_runtime` po spuštění žurnálu ověří připravenost executoru:
  - import se podařil;
  - `_PDJ_ON is True`;
  - `_PDJ_NONCE is not None`.

  Bez toho volá `shutdown("executor_not_ready")`. Neregistruje čtečku, nenapojí tickový hook ani SIGTERM. PAPER obchodování pokračuje. Pořadí je připravenost → SIGTERM → čtečka a hook. Test `executor_nonce_fails` simuluje selhání `os.urandom` při importu executoru.
- **Bod 6:** `_pdj_ref` čte každé pole jednou do lokálního slovníku. `run_id`, `attempt_seq` a `boundary_mono_ns` musí být typu `int` (ne `bool`) v rozsahu `[0, 2**63)`. Jinak se uloží `ref=None`. Test pokrývá `10**5000`: otevření projde a `ref` je `None`.

Výsledek: 103 testů prošlo, 1 přeskočen. Hash lokálního outboxu se nezměnil.

**Úkol:** ověř body 2 a 6 a to, že změna nezavádí novou vadu podle kritérií kola 1:
- chování nebo bajty s vypnutým flagem;
- výjimka z hooku;
- blokování vlákna;
- look-ahead;
- doklady pro B.

Mimo rozsah: fáze 2b a 3 a NIT o porovnání bajtů z kol 1–2.

**Formát** (nejvýš ~300 slov):
1. První řádek: `APPROVE_PHASE2A` nebo `CHANGES_REQUIRED`.
2. Body 2 a 6: `OK` nebo `VADA` s poznámkou.
3. Nové blokující vady: soubor:řádek, protipříklad a oprava.
4. `NIT`: nejvýš 2.
