# Codex: nové rozhodnutí k `trades_paper` (odběratelé nalezeni) + způsob zálohy SQLite

Odpovídej česky, max. ~450 slov. Nic neměň. Tvoje předchozí rozhodnutí: `_workspace/firebase_learning_review_20261210/codex_review.md` (bod 2 = varianta b, „před nasazením ověřit odběratele“).

## Nová fakta (server, jen čtení)
- `firebase_client.load_history()` (ř. 945–1022) v PAPER režimu čte **`trades_paper`**: paměťová cache → perzistentní SQLite cache → Firestore (TTL 86 400 s, `HISTORY_LIMIT=20`, PERF_MODE False). Firestore se čte cca 2×/den (`[CACHE_WARM] populated caches with 20/500 trades`: 12-09 4×, 12-08 6×).
- Čtenáři `load_history`: `learning_monitor.py:918` (canonical_closed_trades), `auto_walkforward.py:21`, `firebase_recovery.py:75`, `realtime_decision_engine.py:910` (cached history), `firebase_client.py:837/1323/1474/2050`, `pre_live_audit.py:683`, `bot2/strategy_weights.py:19`, `bot2/main.py:516/1455`.
- Zápisy do `trades_paper` přes `trade_executor._save_paper_trade_closed` (`db.collection(...).add`) **neaktualizují** `_HISTORY_CACHE` (to dělá jen `save_batch`).
- Co dnes v `trades_paper` je: 12-09 uloženo 70 zavření, všechna `bucket=P0_8_PLUS_EVIDENCE_COLLECTION`, všechno P0.8+ **bez** `TrendFeatures` (jiné strategie než `trend_cost_aware`); selhalo 223–279/den = všechna `trend_cost_aware` (`TrendFeatures` z `strategy_trend_cost_aware_v1.py:185`). Starý tok přispívá 0.
- Historie, kterou čtou RDE/learning_monitor/bot2, je tedy **systematicky zkreslený výběr** P0.8+ (chybí celá trend strategie). RDE log: `bootstrap active (global_trades=3<100 | p20_pair_n=3<15)`.

## Otázky
1. `trades_paper` pro P0.8+: (a) sanitizovat a psát vše (čtenáři uvidí úplnou historii → změní se vstupy RDE/auditoru/strategy_weights, tj. chování), (b) přestat psát P0.8+ (čtenáři uvidí jen starý tok ≈ nic → také změna vstupů), (c) nechat chování beze změny, jen přejmenovat log a zachovat `[PAPER_EXIT]`, zkreslení zapsat jako známý nález k samostatnému rozhodnutí. Platí pravidlo „obchodní parametry neměň“. Rozhodni a uveď přesnou podmínku.
2. Záloha SQLite učení mimo server: navrhuji skript (Python `sqlite3` backup API ze zdroje `mode=ro`, `PRAGMA integrity_check` kopie, porovnání počtu řádků a výsledku `read_outcomes` nad kopií vs. zdrojem, sha256), spouštěný mnou (Claude) ze session: stáhnout kopii na lokální PC uživatele mimo repozitář (`C:\Projects\_backups\cryptomaster_learning\YYYYMMDD\`), držet posledních 7. Bez systemd timeru (žádná změna jednotek). Které soubory zálohovat (close journal, paper_source_learning epocha, learning.db, legacy JSON)? Stačí to, nebo jinak?

Formát: `ROZHODNUTÍ_1: a|b|c` + podmínky; `ROZHODNUTÍ_2:` + seznam souborů a kontroly; rizika.
