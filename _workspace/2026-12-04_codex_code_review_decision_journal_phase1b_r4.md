# Codex code review fáze 1b, kolo 4

- Datum: 2026-12-04
- Commit: c71d913
- Tokeny: 23 283
- Verdikt: CHANGES_REQUIRED (DDL před kontrolou schématu) → opraveno v kole 5

---

CHANGES_REQUIRED

| Bod z kola 3 | Stav | Zjištění |
|---|---|---|
| Staré `path_complete` | Vyřešeno pro původní nález | Chybějící `pending_overflow` vede při startu k `schema_mismatch`. |
| NIT `pending_overflow` | Vyřešeno v kódu | Příznak se nastaví jen při odebrání ticku před uplynutím `HOLDBACK_NS`. |
| NIT selhání zápisu části | Vyřešeno | Test vyžaduje přesně `(0,)`. Chybějící řádek už neprojde. |

**Nová blokující vada**

- `src/services/paper_decision_journal_v1.py:656` — `conn.executescript(SCHEMA)` předchází kontrole. V přidaném testu tak start před odmítnutím vytvoří v existující DB další tabulky. Test kontroluje pouze sloupce `path_complete`. Existující žurnál ověřit před prvním DDL, `SCHEMA` použít k inicializaci nového žurnálu. V testu porovnat obsah `sqlite_master` před odmítnutým startem a po něm.

**NIT**

- `test_pending_overflow_only_on_early_removal` při intervalu 1 s a holdbacku 30 s dosáhne před odebráním nejvýše 31 ticků. S `PENDING_MAX=31` tedy projde i původní podmínka `pending_total > PENDING_MAX`. Při limitu 30 se překročení limitu sejde s řádnou expirací a test obě verze rozliší.

Testy `NOT_RUN`, posouzen pouze zadaný diff.