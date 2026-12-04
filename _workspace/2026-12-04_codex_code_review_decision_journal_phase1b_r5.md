# Codex code review fáze 1b, kolo 5

- Datum: 2026-12-04
- Commit: f4974de
- Tokeny: 10 614
- Verdikt: **APPROVE_PHASE1B**

---

APPROVE_PHASE1B

- **DDL před kontrolou schématu — vyřešeno.** U existující DB vede `schema_mismatch` k odmítnutí startu před nastavením WAL i před DDL. `SCHEMA` se provede jen při první aktivaci. Regresní test porovnává definice objektů v `sqlite_master` a prvních 100 bajtů souboru před odmítnutým startem a po něm.
- **NIT k `PENDING_MAX` — vyřešeno.** Při limitu 30 a frekvenci 1 Hz dorazí 31. tick právě při expiraci nejstaršího. Test tak rozliší řádnou expiraci od předčasného odebrání.

**Nové blokující vady v diffu:** žádné.

**NIT:** žádné další. Testy jsem nespouštěl.