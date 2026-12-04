# Codex code review fáze 1, kolo 2

- Datum: 2026-12-04
- Commit: aba171d
- Tokeny: 51 883
- Verdikt: CHANGES_REQUIRED (vady 2, 3, 4, 9 částečně vyřešené; 4 nové) → opraveno v kole 3

---

CHANGES_REQUIRED

| Vada | Stav | Zjištění |
|---|---|---|
| 1 | Vyřešeno | Timeout zámku i přetečení fronty včetně `research_close` volají pouze `request_stop()` bez I/O. |
| 2 | Částečně | `hook_fault()` předá důvod k zápisu, ale ř. 462 uzná pouhou existenci značky i po selhání `fsync`. |
| 3 | Částečně | Živé vlákno brání potvrzení konce a `period_end` nastaví `_halt`, ale synchronní odčerpání, persistence a závěrečné SQL mohou překročit 2 s (ř. 455–469). |
| 4 | Částečně | Chybějící `control`, neúplné `collecting` při startu, chyba čtení i rovnost na časové mezi jsou ošetřené, ale kontrola statusu a průběžná validace mají mezery uvedené níže. |
| 5 | Vyřešeno | Kontrola neukončeného běhu a registrace nového probíhají v jedné transakci `BEGIN IMMEDIATE` při `synchronous=FULL`. |
| 6 | Vyřešeno | Pro skalární `ref` značka zachytí kopii pod zámkem, `collecting` odpovídá vložení a identita používá skutečné `j.run_id`. |
| 7 | Vyřešeno | REST tick po WS kotaci ji zneplatní a počet ticků v úplném čistém okně se počítá nezávisle na stáří kotace. |
| 8 | Vyřešeno | Nefinitní množství se v ukládané kotaci převede na `NULL`, OBI má přirozený `NULL` a digest zachová vstup. |
| 9 | Částečně | Chyba měření dávku odmítne a text se počítá v UTF‑8, ale podmínka `if batch` na ř. 735 propustí samostatný řádek nad 2 MiB. |
| 10 | Vyřešeno | `mkstemp()` vytvoří unikátní soubor v cílovém adresáři a `os.replace()` jej atomicky přejmenuje. |

**Nové blokující vady**

- `paper_decision_journal_v1.py:444,459,746,752` — Selhání zápisu poslední dávky ji odstraní z fronty. Předem vypočtené `clean` pak dovolí `end_kind='clean'`. Potvrdit konec až po úspěšném commitu všech odebraných dávek a novém ověření důvodu zastavení.
- `paper_decision_journal_v1.py:445,599,669` — Při shutdownu worker odebere již přijatou událost, ale `put_priority()` ji kvůli `stopped` odmítne. Oddělit zastavení příjmu od dopsání přijatých událostí a kontrolovat výsledek před potvrzením konce.
- `paper_decision_journal_v1.py:355,359` — Při chybějící DB se přeskočí i existující status s důvodem zastavení. Ověřit status před založením DB a odmítnout rozporný stav.
- `paper_decision_journal_v1.py:419,813,819` — Druhý start může zapsat `unclean_previous_run`, zatímco aktivní hlídač načtený `stopped_reason` ignoruje a pokračuje i při `collecting` bez `T_end`. Při každém načtení použít stejnou validaci jako při startu a zastavit příjem.

**NIT**

- `paper_decision_journal_v1.py:865` — Writer může zapsat více dávek za sekundu. Pro běžný provoz A0 předepisuje jednu.
- `NOT_RUN` — Review je statické. Cílené testy zapisují do `tmp_path` a zadání povoluje pouze čtení.