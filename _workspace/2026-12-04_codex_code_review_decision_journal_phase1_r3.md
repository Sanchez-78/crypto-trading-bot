# Codex code review fáze 1, kolo 3

- Datum: 2026-12-04
- Commit: ede904a
- Tokeny: 35 591
- Verdikt: CHANGES_REQUIRED → opraveno v kole 4

---

CHANGES_REQUIRED

| Vada | Stav | Zjištění |
|---|---|---|
| 2 – trvalé potvrzení zastavení | Částečně | Existující značka nově vyžaduje `fsync` souboru. Chyba synchronizace adresáře stále dovolí potvrdit konec. |
| 3 – ukončení do 2 s | Částečně | Kontrola lhůty před závěrečným SQL pomáhá, ale synchronní odčerpání, `fsync` i samotný `UPDATE` mohou zablokovat volajícího přes limit. |
| 4 – validace stavu | Částečně | Start a watchdog sdílejí validaci. Status `null` a neplatné časové hodnoty stále mohou projít. |
| 9 – limit 2 MiB | Částečně | Nadlimitní text a `bytes` writer odmítne i samostatně. `bytearray` však započítá jako 8 bajtů. |
| R2/1 – selhání posledního zápisu | Vyřešeno | Chyba dávky nastaví `data_loss` před výpočtem `clean`. |
| R2/2 – přijaté události při ukončení | Částečně | Interní předání po zastavení funguje. Pořadí odčerpání ale může zahodit přijatou událost. |
| R2/3 – status bez DB | Částečně | Existující objekt vyvolá `state_conflict`. Soubor obsahující `null` dovolí založit DB. |
| R2/4 – průběžná kontrola | Vyřešeno | Watchdog zastaví příjem při uloženém `stopped_reason` i při `collecting` bez `T_end`. |

**Nové blokující vady**  
Odkazy míří do `src/services/paper_decision_journal_v1.py`.

- `:507–523` — `marker_ok` se nastaví před synchronizací adresáře. Větev pro existující značku adresář přeskočí. Potvrdit persistenci až po úspěšném `fsync` souboru i adresáře.
- `:375–383` — JSON `null` splývá s chybějícím souborem. Zpracovat nepřítomnost výhradně ve větvi `FileNotFoundError` a každý načtený status ověřit jako objekt.
- `:313–319` — `T_end=+inf` dovolí start a nikdy nevyvolá `period_end`. Vyžadovat konečná číselná razítka a při `collecting` ověřit pořadí `T0` a `T_end`.
- `:459–463,619–624` — Při plné prioritní frontě worker odebere přijatou událost, předání selže a writer uvolní místo až potom. Během ukončení ponechat nepředanou položku k opakování a odčerpat writer.
- `:734–737,753` — SQLite přijme `bytearray` jako BLOB. Třímebibajtový řádek tak projde limitem i podhodnocenou diskovou kontrolou. Počítat bajty všech podporovaných bufferů nebo ostatní typy odmítnout.

**NIT**

`NOT_RUN` — statické review podle zadání bez zápisu.