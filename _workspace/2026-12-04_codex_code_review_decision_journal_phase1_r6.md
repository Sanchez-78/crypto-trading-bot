# Codex code review fáze 1, kolo 6

- Datum: 2026-12-04
- Commit: 440be9d
- Tokeny: 28 878
- Verdikt: CHANGES_REQUIRED (2 vady) → opraveno v kole 7

---

CHANGES_REQUIRED

| Bod z kola 5 | Stav | Zjištění |
|---|---|---|
| 2, R3/1 – trvalé potvrzení zastavení | Vyřešeno pro Linux | Potvrzení vyžaduje `fsync` souboru i adresáře. |
| 3, R4/1 a vada 3 – limit 2 s | Vyřešeno | Volající čeká jen do lhůty. Opožděný `COMMIT` sám nezpůsobí nepravdivé potvrzení konce. |
| 4, R3/2, R3/3 – validace stavu | Vyřešeno | Kontroly časů a intervalu platí dál. |
| 9, R3/5, R4/4 – limit zápisu 2 MiB | Vyřešeno | Writer před zápisem změří výslednou neměnnou kopii. |
| R2/1 – selhání posledního zápisu | Vyřešeno | Chyba zápisu nastaví `data_loss` před potvrzením konce. |
| R2/2, R4/3 a vada 2 – uzavření příjmu včetně `health` | Vyřešeno | Externí producent pod zámkem znovu kontroluje `closed`. |
| R3/4, R4/2 – pořadí při přetečení | Vyřešeno | Pořadí událostí ověřuje `ORDER BY id`. |
| R2/3, R4/5 – status bez DB | Vyřešeno | `lexists` odhalí i visící odkaz. |
| R2/4 – průběžná kontrola | Vyřešeno | Watchdog používá společnou validaci. |
| Vada 1 – kolize `research_close` | Částečně | Získání zámku nečeká. Ztrátu lze ohlásit až po potvrzení `clean`. |
| Vada 4 – alokace před kontrolou 2 MiB | Částečně | Předběžná kontrola odmítne nadlimitní buffer, ale jeho velikost do kopírování nezajistí. |

**Blokující vady v diffu**

1. `src/services/paper_decision_journal_v1.py:692–694` — Producent při kolizi přečte `closed=False`. Pokud jej vlákno opustí před nastavením `data_loss`, `shutdown()` může potvrdit `clean`. V SQLite v paměti jsem reprodukoval `end_kind='clean'` při následném `data_loss=True` a `intake_collision`. Evidovat rozpracovaný příjem před pokusem o zámek a povolit `clean` až po vypořádání jeho výsledku.
2. `src/services/paper_decision_journal_v1.py:858–861` — Mezi měřením a kopírováním může producent zvětšit `bytearray`. Při ověření prošel kontrolou 1 bajt a `bytes()` následně alokovalo 3 145 729 bajtů. Zachytit hodnoty řádku, držet jejich `memoryview` od měření až po kopii a kopírovat jen z ověřených pohledů.

**NIT**

- V testu kolize ověřit přímo `acquire(blocking=False)`. Hranice 4 ms závisí na plánování vláken.
- Cílená sada pytest `NOT_RUN`. Oba blokující scénáře byly ověřeny samostatně v paměti.