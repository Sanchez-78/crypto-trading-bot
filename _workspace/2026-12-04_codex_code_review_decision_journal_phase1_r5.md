# Codex code review fáze 1, kolo 5

- Datum: 2026-12-04
- Commit: 9a7150c
- Tokeny: 31 352
- Verdikt: CHANGES_REQUIRED (4 vady) → opraveno v kole 6

---

CHANGES_REQUIRED

| Bod z kola 4 | Stav | Zjištění |
|---|---|---|
| 2, R3/1 – trvalé potvrzení zastavení | Vyřešeno pro Linux | Značka vyžaduje úspěšný `fsync` souboru i adresáře. |
| 3, R4/1 – ukončení do 2 s | Částečně | Čekání na zápisový zámek má limit. Samotný `COMMIT` může dokončit zápis `clean` po lhůtě. |
| 4, R3/2, R3/3 – validace stavu | Vyřešeno | Start odmítá `null`, neplatné časy i obrácený interval sběru. |
| 9, R3/5, R4/4 – limit 2 MiB | Vyřešeno | Writer měří a zapisuje stejnou neměnnou kopii binární hodnoty. |
| R2/1 – selhání posledního zápisu | Vyřešeno | Chyba zápisu nastaví `data_loss` před vyhodnocením konce. |
| R2/2, R4/3 – souběh příjmu s ukončením | Částečně | Události, tick, značky a `research_close` respektují uzavření příjmu. `health` je obchází. |
| R3/4, R4/2 – přetečení a pořadí událostí | Vyřešeno | Writer zachová pořadí událostí předaných workerem. Test ověřuje `ORDER BY id`. |
| R2/3, R4/5 – status bez DB | Vyřešeno | `lexists` odhalí i visící odkaz. |
| R2/4 – průběžná kontrola | Vyřešeno | Watchdog používá společnou validaci. |

**Blokující vady v diffu**

- `src/services/paper_decision_journal_v1.py:675` — `put_research_close()` může na vlákně exekutoru čekat 5 ms. Při obsazení zámku vrátí `False` bez nastavení `data_loss` a běh může skončit jako `clean`. Použít nečekající získání zámku a při kolizi za otevřeného příjmu zaznamenat ztrátu a vyžádat zastavení.
- `src/services/paper_decision_journal_v1.py:673` — Externí `put_priority("health", …)` může vrátit `True` i po návratu `shutdown()`. Potvrzený běh pak přijatý řádek neobsahuje. Uzavřít pod společným zámkem i příjem `health` a po uzavření vracet `False`.
- `src/services/paper_decision_journal_v1.py:527` — Mezi poslední kontrolou času a dokončením `COMMIT` může vypršet lhůta. Pro přijetí dalšího startu vyžadovat také potvrzení, že se `COMMIT` vrátil včas.
- `src/services/paper_decision_journal_v1.py:835` — `bytes(v)` alokuje celý buffer před kontrolou 2 MiB. Nadlimitní vstup tak může vyčerpat paměť procesu bota. Podržet `memoryview`, ověřit `nbytes` proti zbývajícímu limitu řádku a teprve poté kopírovat.

**NIT**

`tests/test_paper_decision_journal_v1.py:612` nastaví `stopped=True` ještě před zavoláním producentů. Test projde i po odstranění vnitřních kontrol. Bariérou pozastavit producenta mezi první kontrolou a získáním zámku. Testy v tomto auditu `NOT_RUN`.