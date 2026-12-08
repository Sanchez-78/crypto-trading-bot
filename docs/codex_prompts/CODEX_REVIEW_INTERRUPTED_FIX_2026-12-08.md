# Review: oprava chyby `OperationalError('interrupted')` v rozpočtu sond (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Ke čtení:**
- `_workspace/interrupted_fix_20261208/forensics.md` (důkazy a měření);
- `git diff src/services/paper_learning_budget.py` (5 řádků);
- `tests/test_paper_learning_budget_deadline.py`;
- pro kontext `src/services/paper_learning_budget.py`, funkce `read_entries`.

**Úkol:**
1. Potvrď, nebo vyvrať příčinu: callback hlídající čas čeká na GIL zhruba 220× za dotaz.
2. Posuď opravu `PROGRESS_STEPS = 100_000`. Zůstává limit 1 s účinný? Neotevírá oprava nové riziko pro bota (zablokování ticku, delší držení čtecí transakce, změnu chování rozpočtu)?
3. Rozhodni o `paper_source_learning.read_outcomes`, který má stejný vzor (0,5 s, 1000 kroků):
   - opravit teď (soubor je připnutý v artefaktu decision journalu `pre=e0d4ae6d…`, takže by se musel přepočítat manifest);
   - nebo až spolu s nasazením artefaktu;
   - nebo vůbec.
4. Nasazení: až po skončení E2 běhu 2, jako samostatný gated krok (kopie jednoho souboru a restart bota). Je potřeba něco navíc?

**Formát** (nejvýš ~350 slov):
1. První řádek: `FIX_APPROVED` nebo `CHANGES_REQUIRED`.
2. Body 1–4, ke každému krátce.
3. Blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
