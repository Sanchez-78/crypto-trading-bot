# Codex code review fáze 1, kolo 7

- Datum: 2026-12-04
- Commit: d66f6dc
- Tokeny: 17 739
- Verdikt: CHANGES_REQUIRED (1 vada v `_freeze_row`) → opraveno v kole 8
- Pozn.: zadání R7 bylo zkráceno výstupem nástroje rtk (`head`); R8 je úplné

---

CHANGES_REQUIRED

| Bod z kola 6 | Stav | Zjištění |
|---|---|---|
| 1. Kolize `research_close` při ukončení | Vyřešeno | Producent se zaregistruje před kontrolou `closed` a registraci uvolní až po zaznamenání výsledku. Dokud je příjem rozpracovaný, finalizátor nemůže potvrdit `clean`. |
| 2. Limit zápisu 2 MiB | Částečně vyřešeno | `memoryview` brání zvětšení zachyceného bufferu. Druhý průchod přes `row.items()` ale může převzít nově dosazený `bytearray` bez kopie. |

**Blokující vada.** Na řádku 849 jsem mezi oběma průchody nahradil hodnotu `None` jednobajtovým `bytearray`. `_freeze_row()` vrátil přímo tento objekt. `_row_bytes()` naměřil 1 bajt, po zvětšení původního bufferu měl tentýž řádek 3 145 729 bajtů. Taková změna mezi měřením a zápisem obejde limit 2 MiB. Zachyťte dvojice klíč–hodnota jednou a ze stejné sady proveďte kontrolu i kopii. Regresní test má vynutit výměnu hodnoty mezi průchody. [Implementace](/C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:849)

**Ověření.** Reprodukce proběhla v paměti. Pytest `NOT_RUN`. Zadání R7 v pracovním stromu i v `HEAD` končí doslovným `// ... 18 more lines (total: 30)`, takže přesný výstupní formát z chybějících řádků nelze ověřit.