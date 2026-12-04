# Code review fáze 2b, kolo 2 (úsporné)

Jsi auditor, ne implementátor. Nic nezapisuj, nespouštěj SSH ani testy. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- tvé kolo 1: `_workspace/2026-12-04_codex_code_review_decision_journal_phase2b.md`;
- změny od kola 1: `git diff 35e3d37 -- _workspace/decision_journal_20261204/build_artifact.py src/services/paper_decision_journal_v1.py tests/pdj_hook_scenarios.py tests/test_paper_decision_journal_hooks.py tests/test_paper_decision_journal_v1.py`.

**Mapování:**
1. **Posun stopu.** V zamčeném úseku je v `try` jen čtení auditní trojice. Při selhání vznikne `_pdj_mv = False` a přiřazení nového `sl` proběhne vždy. Chyba se ohlásí `_pdj_fault()` až po uvolnění zámku. Test: `PDJ_TEST_MONO_FAILS=1`, `sl` = 99,5, fault, žádný `stop_move`.
2. **Učení.** Auditní čtení běží jen v chráněných pomocných funkcích:
   - `_pdj_action(decision)` čte `decision.action` jen při aktivním `EVAL_CTX`, jinak vrací `None`;
   - `_pdj_note(signal, action, budget_reason, decision)` čte `signal.signal_id` a `decision.allowed` uvnitř `try`.

   Na obchodní cestě zůstávají jen přiřazení literálu a lokální proměnné. `return decision` je nezměněné. Test s `signal_id`, jehož druhé čtení selže, vrací nezměněný výsledek s flagem i bez něj.
3. **Záznam otevření.** Sestavení payloadu přesunul `_pdj_audit_open` do chráněné funkce, které se předává jen lokální `result`. Základní záznam 2a (identita, výsledek executoru, kotva) vzniká zvlášť od auditního doplnění. Selhání doplnění nastaví `audit_incomplete`, záznam 2a zůstane. Volání v obchodním `try` nemůže vyhodit výjimku. Test: `result.get("trade_id")` vyhodí výjimku, přesto pipeline vrátí otevření a záznam `open/error` nevznikne.
4. **Volitelná značka.** `mark(..., cap < MARK_CAP)` bere zámek neblokujícím `acquire(blocking=False)`. Při neúspěchu jen zvýší `late_mark_skipped` a nevolá `_fault`. Test drží zámek během `boundary_late`.

**NIT kola 1:**
- Skaláry evaluace se kopírují hned (`_pdj_pre` na začátku kandidáta, `_pdj_post` po úspěšné revalidaci), nezávisle na identitě objektu.
- Výjimka `get_last_quote` vytvoří záznam `quote/error` a pak se znovu vyvolá původní výjimka beze změny chování. Je na to test.

Reason se u routeru čte uvnitř obalu přes `lambda`. Výsledek: 115 testů prošlo, 1 přeskočen.

**Úkol:** ověř body 1–4 a že změny nezavádějí novou vadu podle kritérií kola 1:
- chování nebo bajty s vypnutým flagem;
- výjimka z hooku;
- blokování nebo zastavení žurnálu kvůli auditu;
- doklady pro B.

**Formát** (nejvýš ~400 slov):
1. První řádek: `APPROVE_PHASE2B` nebo `CHANGES_REQUIRED`.
2. Tabulka bodů 1–4 se sloupci bod / stav (`OK` / `VADA`) / poznámka.
3. Nové blokující vady: soubor:řádek, protipříklad a oprava.
4. `NIT`: nejvýš 3.
