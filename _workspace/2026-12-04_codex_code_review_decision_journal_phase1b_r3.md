# Codex code review fáze 1b, kolo 3

- Datum: 2026-12-04
- Commit: 8243dd9
- Tokeny: 25 888
- Verdikt: CHANGES_REQUIRED (1 vada schématu) → opraveno v kole 4

---

CHANGES_REQUIRED

| Bod z kola 2 | Stav | Zjištění |
|---|---|---|
| 1. Pokrytí a dotyky | vyřešeno | Diff zachovává vyhodnocení dotyků od `m0`. |
| 2. Validace kotvy a nález `bool` | vyřešeno | `_finite` odmítá `True` i `False`. |
| 3. Expirace neúplné kotvy | vyřešeno | Čas založení cesty pochází z `cfg.mono_ns()`. |
| 4. Ořez při close a chybějící `close_mono_ns` | vyřešeno | Pozdní close odstraní pozdější překročení a celé následné buckety. `close_late` označí neplatnost i při neznámém čase close. |
| 5. `exec_60s` | vyřešeno | Diff zachovává výběr prvního platného WS ticku v `(60 s, 65 s]`. |
| 6. Trvalost po selhání zápisu části | vyřešeno | Writer ve stejné transakci ověří každý očekávaný klíč části nebo odpovídající doklad o zahození. |
| 7. Raw buffer | vyřešeno | Zabalené záznamy zůstávají v `bytearray`. |
| Nedoložený začátek okna | vyřešeno | Chybějící `first_mono` i první pozorování po `m0−5 s` vedou k `start_lost`. |
| Neomezené `pending` | vyřešeno | `pending_total` omezuje počet odložených ticků napříč cestami. |
| Dřívější NIT | vyřešeno | Ořez ringu platný souhrn neznehodnocuje. Nový test kontroluje hranici bucketů v uložených `path_parts`. |

**Nová blokující vada**

- `src/services/paper_decision_journal_v1.py:509` — Při otevření DB ze `3251739` ponechá `CREATE TABLE IF NOT EXISTS` tabulku `path_complete` bez sloupce `pending_overflow`. Zápis na ř. 1233 tento sloupec vždy předá, takže SQLite odmítne celý batch a záznam dokončení se ztratí. Před spuštěním writeru doplnit chybějící sloupec migrací a ověřit zápis nad předchozím schématem.

**NIT**

- Test selhání zápisu části připouští i chybějící řádek `path_complete`. Po obnovení writeru má vyžadovat `(0,)`, aby zachytil také ztrátu samotného záznamu dokončení.
- Na ř. 1140 se `pending_overflow` nastaví i při běžné expiraci nejstaršího ticku, pokud přidání nového dočasně překročí strop. Příznak nastavit jen při předčasném odebrání.

Testy `NOT_RUN`.