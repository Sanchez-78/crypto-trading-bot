**Verdikt: CHANGES_REQUIRED**

**(a) Oprava chyby a riziko publikace po 30 s**
Pro `interval_s = 60` je práh `45 s` (`60 - 15`). Po ~30 s se tedy publikace nespustí a při běžném kolísání (<15 s) proběhne v ~60s okně (včetně `59,9 s`) bez skoku na 90 s. Riziko zůstává jen při velkém zrychlení `publish_dashboard_snapshot()` mezi cykly: pokud v publikovaném cyklu trval snapshot např. `16 s` a o minutu později `0,5 s`, odstup `v5_now` klesne na `44,5 s < 45` a publikace se přesto odsune na ~90 s.

**(b) Chování hodnoty 45**
Nepřijatelné. Pro `45` je práh `45 - 15 = 30 s`. Při stabilní smyčce se tak publikuje každých ~30 s, nikoli 45 s; navíc stačí, aby `publish_dashboard_snapshot()` bylo v dalším průchodu o `0,2 s` rychlejší (`29,8 < 30`), a publikace náhodně přeskočí na 60 s. Na 30s mřížce dává smysl omezit povolené hodnoty na `{30, 60}` (např. `<45 → 30`, `>=45 → 60`) a upravit test `("45", 45)`.

**(c) Další chyby, `finally` a výjimky**
1. **Předčasný zápis časové značky:** `last_v5_periodic_publish = v5_now` se nastaví *před* `get_paper_open_positions()` a `publish_metrics()`. Pokud některé z nich selže a spadne do `except`, další pokus se odloží o ~60 s místo příštího 30s průchodu. Posunout až za úspěšné `publish_metrics()`.
2. **Měření `v5_now` až po snapshotu:** Berte `time.monotonic()` před `publish_dashboard_snapshot()`, aby jeho kolísání nerozhazovalo kontrolu intervalu (`NEJISTE`, jaký typ hodin už 30s větev používá před snapshotem).
3. **`finally` a outbox:** Inicializace `v5_bridge = None` a vnitřní `try/except` kolem `flush_outbox(limit=20)` jsou bezpečné, výjimka neutíká a flush běží v každém 30s průchodu. Zda `publish_metrics()` ukládá do outboxu nebo volá Firestore napřímo, z diffu `NEJISTE`.

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
- Gemini · review V5 cadence: `CHANGES_REQUIRED` – posunout `last_v5_periodic_publish` až za `publish_metrics()`, měřit `monotonic()` před snapshotem a omezit clamp na `{30, 60}` (45 s degeneruje na nestabilních 30/60 s). · —