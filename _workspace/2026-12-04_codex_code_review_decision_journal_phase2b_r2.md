# Codex code review — decision journal phase 2b (round 2)

- Date: 2026-12-04
- Commit reviewed: 243ca88
- Tokens: 35 241
- Verdict: APPROVE_PHASE2B

---

APPROVE_PHASE2B

| bod | stav | poznámka |
|---|---|---|
| 1. Posun stopu | OK | Výjimka při čtení auditní trojice nastaví `_pdj_mv = False`. Přiřazení `sl` proběhne ještě pod zámkem. Po jeho uvolnění se ohlásí chyba a zápis `stop_move` se přeskočí. Regresní test vyžaduje `sl == 99.5`. |
| 2. Učení | OK | `_pdj_action` čte `decision.action` jen při aktivním `EVAL_CTX`. `_pdj_note` chrání čtení `signal.signal_id` i `decision.allowed`. Původní `return decision` zůstává dosažitelný i při výjimce z druhého čtení `signal_id`. |
| 3. Záznam otevření | OK | Výjimka z `result.get("trade_id")` zůstane uvnitř hooku. Pipeline vrátí otevřenou pozici bez falešného `open/error`. Pokud selže až auditní doplnění, hook předá k zápisu základ 2a včetně identity a kotvy s příznakem `audit_incomplete`. |
| 4. Volitelná značka | OK | Při `cap < MARK_CAP` používá `mark` neblokující `acquire(blocking=False)`. Obsazený zámek zvýší `late_mark_skipped` a žurnál pokračuje bez `_fault`. |

**Nové blokující vady**  
V posuzovaném diffu jsem žádnou nenašel. S vypnutým příznakem se snímky evaluace nepořizují a důvod zamítnutí routeru se nečte. Oba NIT z kola 1 jsou opravené. Skaláry se kopírují před revalidací a po jejím úspěchu. Větev `quote/error` po auditu znovu vyvolá původní výjimku pomocí `raise`.

**NIT**

- Test s vadným `trade_id` ověřuje návrat otevřené pozice. Pro zachování dokladu B by byl přesnější samostatný test, který vyvolá výjimku až v `_pdj_quote` a ověří identitu, kotvu a `audit_incomplete` v uloženém záznamu.

Testy `NOT_RUN` podle zadání.