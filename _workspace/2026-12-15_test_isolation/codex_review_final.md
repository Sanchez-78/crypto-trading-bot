**APPROVE ke commitu po úspěšném dokončení běhu 5.** Konečný diff odpovídá pracovnímu stromu. Obě odchylky od r1 schvaluji.

- `tmp_path_factory.mktemp("cm_isolation")` vytvoří pro každý test vlastní adresář a ponechá testu jeho `tmp_path` pro kontroly obsahu. Izolace platí už při kolekci. Kontrola při ukončení porovnává SHA-256 i `st_mtime_ns` a zahrnuje přímé soubory v `data/` včetně doprovodných souborů SQLite. [Izolace](C:/Projects/CryptoMaster_srv/tests/conftest.py:109) · [Kontrola souborů](C:/Projects/CryptoMaster_srv/tests/conftest.py:41)
- `no_trades_sec=0.0, no_signals=0` v obou testech přesně vyjadřuje scénář bez neaktivity. Testy dál ověřují původní hodnoty prahů pro `GOOD` i `BAD`. Jejich výsledek už nezávisí na délce běhu sady. [Testy prahů](C:/Projects/CryptoMaster_srv/tests/test_v10_13u_patches.py:614) · [Podmínka režimu `unblock`](C:/Projects/CryptoMaster_srv/src/services/realtime_decision_engine.py:2633)

Ověřený SHA-256 souboru `conftest.py` začíná `671a54e0436e5944` a odpovídá běhu 4. Podle zadání hlídač v bězích 3 a 4 zaznamenal nula zápisů. Výsledek běhu 5 je `NOT_VERIFIED`. Pro commit platí podmínky z r2: návratový kód `0`, žádný zápis zachycený hlídačem a shodné SHA-256 chráněných souborů před během a po něm.

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI

2026-12-15 · Codex · `APPROVE` konečného diffu testů a workflow. Commit po doložení úspěšného běhu 5 s nulovým počtem zachycených zápisů a shodnými hashi.