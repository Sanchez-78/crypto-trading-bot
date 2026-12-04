# Codex code review fáze 1b, kolo 2

- Datum: 2026-12-04
- Commit: 3251739
- Tokeny: 44 505
- Verdikt: CHANGES_REQUIRED → opraveno v kole 3

---

CHANGES_REQUIRED

| Bod | Stav | Zjištění |
|---|---|---|
| 1. Pokrytí a dotyky | vyřešeno | Mezera z `m0−5 s` do `m0+4 s` se započte jako 9 s. Dotyky se hodnotí od `m0`. |
| 2. Validace kotvy | částečně | Chybějící časy a obrácený interval se odmítnou. `entry_wall=True` a `entry_ts=1` stále projdou. |
| 3. Neúplná kotva | částečně | Štítek je `unknown` a další tick nespadne. Na ř. 1065 může starý `prev_mono` způsobit okamžitou expiraci. Použít čas založení cesty. |
| 4. Ořez při close | částečně | Známý close ořízne i zpětně načtené ticky. Na ř. 1049 pozdní close pouze nastaví `close_late`. Již zapsaná překročení a buckety po close je třeba odstranit nebo zneplatnit. |
| 5. `exec_60s` | vyřešeno | Výběr prvního platného WS ticku v `(60 s, 65 s]` předchází kontrole close. |
| 6. Trvalost | částečně | Štítek se předává k zápisu u `label_end`. FIFO zachová pořadí částí, ale nezaručí úspěch jejich zápisu. |
| 7. Raw buffer | vyřešeno | `bytearray` uchovává přímo zabalené záznamy. |
| Původní NIT | vyřešeno | Samotný pozdější ořez ringu již platný souhrn neznehodnotí. |

**Nové blokující vady**

- `paper_decision_journal_v1.py:1072` — U dosud neviděného symbolu projde kontrola začátku nad prázdným ringem. První tick v `m0+1 s` s evidovaným dropem nevytvoří interval mezery. Při dalších sekundových ticích může vzniknout známý štítek. Vyžadovat doložený začátek okna.
- `paper_decision_journal_v1.py:331` — `_finite` přijímá `bool`. Neplatný nástěnný čas tak může potvrdit kotvu a dát známý štítek. Odmítnout `bool` u obou časů před porovnáním.
- `paper_decision_journal_v1.py:1046` — Close bez platného `close_mono_ns` dovolí dokončit cestu s `close_late=0` a zahrnout pozorování po uzavření. Označit úseky a překročení závislé na close jako neplatné.
- `paper_decision_journal_v1.py:1201` — Selže-li zápis dávky s částí, writer ji zahodí. Po obnovení zápisu může další dávka uložit `completed=1`. V transakci dokončení ověřit každou očekávanou část nebo její doklad o zahození.
- `paper_decision_journal_v1.py:1113` — `pending` drží odkazy na všechny platné ticky za 30 s pro každou cestu bez paměťového stropu. Špička může vyčerpat paměť bota. Zavést společný limit a evidovat neúplnost při jeho dosažení.

**NIT**

- `test_paper_decision_journal_v1.py` — Test zpětného ořezu kontroluje bucket `31` ještě během 30s odkladu. Ověřit jeho absenci po dokončení cesty v uložených `path_parts`.

Testy `NOT_RUN`.