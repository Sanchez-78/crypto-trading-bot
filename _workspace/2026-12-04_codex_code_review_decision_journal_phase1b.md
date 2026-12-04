# Codex code review fáze 1b — kotva, štítek, cesta

- Datum: 2026-12-04
- Commit: 096d341
- Tokeny: 33 432
- Verdikt: CHANGES_REQUIRED (7 vad) → opraveno v kole 2

---

CHANGES_REQUIRED

**Blokující vady**

1. [paper_decision_journal_v1.py:348](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:348) — Platné ticky v `m0−5 s` a `m0+4 s` dělí 9 s. Při dalších ticích každou sekundu může vyjít známý štítek, protože první tick se do `max_gap` nezapočte. Pokrytí a počet počítat v celém okně, dotyky vyhodnocovat až od `m0`.

2. [paper_decision_journal_v1.py:1032](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1032) — Chybějící `entry_wall` i `entry_ts` projdou přes `None == None`. Projde také obrácený interval `m1 < m0`. Vyžadovat konečné časové údaje, přesnou shodu nástěnných časů a `0 ≤ m1−m0 ≤ 50 ms`, jinak `unknown`.

3. [paper_decision_journal_v1.py:1059](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1059) — Při chybějícím `m0` a přítomném `m1` další tick vyvolá `TypeError` při `None − PRE_NS`. Při chybějícím `m1` se navíc nenaplánuje expirace. Neúplnou kotvu uložit jako `start_lost/unknown` bez závislosti na další značce.

4. [paper_decision_journal_v1.py:1041](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1041) — Při již přijatém close v `+305 s` zpětné čtení ringu zahrne do `buckets10` i tick v `+311 s`. `close_mono` se přiřadí až potom. Použít známý close před průchodem ringem a při pozdním close oříznout i dříve zpracovaná pozorování.

5. [paper_decision_journal_v1.py:1071](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1071) — Close v `+30 s` vyřadí i první platný WS tick v `+61 s`, takže `exec_60s` závisí na pořadí doručení close. Vybrat jej z intervalu `(60 s, 65 s]` před kontrolou konce pozice.

6. [paper_decision_journal_v1.py:1155](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1155) — Pád po zápisu prioritního `completed=1` může zanechat chybějící části bez poznámky. Pád před close naopak ztratí i štítek potvrzený u `label_end`. Při otevření uložit `completed=0`, u značky uložit štítek a dokončení potvrdit atomicky až po uložení částí či dokladů o zahození.

7. [paper_decision_journal_v1.py:1065](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:1065) — Za Pythonovou n-tici se účtuje pouze 33 B zabaleného záznamu. Při 64 plných cestách tak raw buffery několikanásobně překročí 64 MiB a mohou vyčerpat paměť procesu bota. Ukládat přímo zabalené záznamy do velikostně omezených bufferů.

**NIT**

- [paper_decision_journal_v1.py:371](C:/Projects/CryptoMaster_srv/src/services/paper_decision_journal_v1.py:371) — Ořez ringu po založení úplného souhrnu může změnit výsledek na `unknown` i bez ztraceného ticku. Při `label_end` použít ověřený začátek a průběžně zaznamenané ztráty.
- `NOT_RUN` — statické review předepsaného diffu a výřezů návrhu.