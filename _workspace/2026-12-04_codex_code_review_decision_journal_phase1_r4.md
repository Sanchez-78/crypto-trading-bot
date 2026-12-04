# Codex code review fáze 1, kolo 4

- Datum: 2026-12-04
- Commit: 074ee66
- Tokeny: 32 331
- Verdikt: CHANGES_REQUIRED (5 nových vad) → opraveno v kole 5

---

CHANGES_REQUIRED

| Vada z kola 3 | Stav | Zjištění |
|---|---|---|
| 2, R3/1 – trvalé potvrzení zastavení | Vyřešeno pro Linux | Nová i existující značka vyžaduje úspěšný `fsync` souboru i adresáře. |
| 3 – ukončení do 2 s | Částečně | Volající čeká jen do lhůty. Finalizační vlákno může potvrdit konec později. |
| 4, R3/2, R3/3 – validace stavu | Vyřešeno | JSON `null` start odmítne. Start i watchdog kontrolují konečnost časů a při `collecting` také `T0 < T_end`. |
| 9, R3/5 – limit 2 MiB | Částečně | `bytearray` a `memoryview` se měří v bajtech. Obsah řádku se po změření může změnit. |
| R2/1 – selhání posledního zápisu | Vyřešeno | Chyba zápisu nastaví `data_loss` před rozhodnutím o čistém konci. |
| R2/2, R3/4 – přijaté události | R2/2 částečně, R3/4 vyřešeno | Plná fronta už předávanou položku nezahodí. Zůstává souběh producenta s ukončením. |
| R2/3 – status bez DB | Částečně | Existující JSON včetně `null` start odmítne. Visící symbolický odkaz projde. |
| R2/4 – průběžná kontrola | Vyřešeno | Watchdog nadále používá společnou validaci. |

**Nové blokující vady v `src/services/paper_decision_journal_v1.py`**

- `:503–509` — Uzamčená SQLite může dokončit závěrečný `UPDATE` až po návratu `shutdown()` a dodatečně uložit `clean`. Získat zápisový zámek s limitem zbývajícího času a při vypršení lhůty před potvrzením transakci vrátit.
- `:652,786–790` — Writer vybírá `_overflow` před staršími položkami v `priority`. Při kapacitě 1 tak událost `close` může dostat nižší `events.id` než předchozí `open`. Zachovat FIFO i při přetečení a v testu ověřit `ORDER BY id` bez třídění výsledku.
- `:480–497,623–633` — Producent může projít kontrolou `stopped`, pozastavit se a vložit událost po poslední kontrole prázdných front. Běh pak dostane `clean` bez této události. Uzavření příjmu a přijetí položky synchronizovat společným zámkem.
- `:793–814` — Writer změří řádek, ale SQLite později dostane původní měnitelný objekt. Zvětšení `bytearray` mezitím obejde limit dávky i diskovou kontrolu. Měřit a zapisovat stejnou neměnnou kopii.
- `:394–402` — `open()` nad visícím odkazem statusu vyvolá `FileNotFoundError`; bez DB pak projde první aktivace. V této větvi ověřit `lexists(status_path)` a existující odkaz odmítnout.

**NIT** — Testy `NOT_RUN`. Review vychází ze statické kontroly.