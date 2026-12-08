# Code review fáze 3c: E2 watcher podle pravidla pro existující chyby (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé rozhodnutí `_workspace/2026-12-08_codex_decision_phase3c_e2_preexisting_errors.md` (`E2_ERROR_RULE_DECIDED`). Běh ze 7. 12. je uzavřen jako `E2_FAIL`.

**Ke čtení** (`scripts/research/pdj_e2.py`):
- blok konstant `SYM_RE`, `LINE_RE`, `TOLERATED_RE`, `error_signature`, `tolerated_limit` (nad `LOCK`);
- celá třída `Watcher` (`__init__`, `_judge_error`, `_read`, `baseline`).

**Realizace:**
- Chybové řádky se ukládají od začátku jako `(ts, pid, podpis)`.
- Podpis je zpráva za `proc[pid]: `, v níž jsou symboly nahrazené `<SYM>`. Čas a PID jsou mimo zprávu.
- **Při zmrazení:**
  - pod zámkem se spočítají podpisy z řádků se stejným `MainPID` v okně `[první, poslední]` značky základny;
  - zaznamená se délka okna v hodinách;
  - podpisy chyb, které přišly po poslední značce, se posoudí okamžitě.
- **Po zmrazení:**
  - jiný PID nebo neparsovatelný řádek → `error_line_unrecognised`;
  - podpis, který není tolerovaný (jediný tolerovaný je `[P0_8_PLUS_LIVE] open_paper_position failed for <SYM>/<strategie>: OperationalError('interrupted')`) nebo v základně chyběl → `new_error_line`;
  - jinak se spočte `N` v okně `[max(freeze, ts−3600), ts]` a zastaví se při `N > 2·r·t + 3` (`r` je počet v základně na hodinu, `t` délka okna v hodinách) → `tolerated_error_rate_exceeded`.
- Chyby uzavření (`CloseDeliveryUncertain` aj.) nejsou tolerované a zastaví hned.
- Základnu zneplatní změna identity (počítání začne znovu od nové řady) a ztráta sledování (`NOT_RUN`).
- **Lokální simulace:** `r = 7/1,67 h`, výskyty po 100 s → stop při 4. výskytu. `tick failed` → `new_error_line`.

**Úkol:** ověř shodu s tvým rozhodnutím a najdi blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí nový běh začít.

**Formát** (nejvýš ~350 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Blokující vady: soubor:řádek a oprava.
3. `NIT`: nejvýš 3.
