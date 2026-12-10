# Codex: jak zlepšit proces učení s využitím Firebase (návrh, 2026-12-10)

Odpovídej česky, max. ~650 slov. Nic neměň. Rozhoduješ ty; já implementuji.

## Výchozí stav (ověřený, nečti znovu)
- `_workspace/firebase_learning_review_20261210/findings.md` (31 ř.) a tvé rozhodnutí `codex_review.md` (17 ř.) – přečti obě celé.
- Schválené opravy čekající na nasazení po E2 (commit 0a385b1): `[PAPER_EXIT]` 1×/close, `[TRADES_PAPER_WRITE_FAILED]`, `LEARNING_STALL` jen starého toku, štítek `legacy_paper_adaptive`, záloha stavu starého učení jedním dokumentem, ruční ověřená záloha SQLite mimo server (`scripts/ops/learning_backup.py`).
- P0.8+ (~300 zavření/den) se učí lokálně: `paper_source_learning.read_outcomes` (SQLite `local_learning_storage/cache.sqlite`, tabulka `closed_trades`) → `decide()` (warmup 5, half-life 16 zavření, admission p 0,1–0,9, control 20 %, MAX_HISTORY 500) + `paper_learning_budget`. Firebase v této smyčce není.
- `trades_paper` (čte `load_history`: RDE, bot2 strategy_weights/main, auto_walkforward, learning_monitor, firebase_recovery, pre_live_audit) dostává jen ~20–25 % zavření – chybí všechna `trend_cost_aware` (TrendFeatures nejde do Firestore). Readers tedy vidí zkreslenou podmnožinu.
- Kvóta: 20 k zápisů / 50 k čtení denně (reset 07:00 UTC); dnes ~11,6 k zápisů (V5 bridge ~8,9 k, většinou telemetrie ~6/min), čtení ~0.
- Ekonomika: epocha 2026-11-23 WR 23,6 %, PF 0,43; E1/E2 NO_EDGE; MFE ~7,8 bps vs TP 35–47. Učení samo edge nevytvoří – může jen rychleji škrtat špatné kontexty a dát důkaz.
- Pozn.: server běží z manifestů mimo git; lokální `src` se může lišit (trade_executor/metrics_publisher jsou shodné se serverem).

## Kód (čti jen tyto rozsahy, je-li třeba)
- `src/services/paper_source_learning.py` 281–444 (`decide`, `read_outcomes`, `evaluate`).
- `src/services/paper_learning_budget.py` 38–135.
- `src/services/v5_legacy_bridge/learning_bridge.py` 72–200 (co nese `v5_trades` close metadata).
- `src/services/firebase_client.py` 946–1000 (`load_history`), `bot2/strategy_weights.py` (celý, 58 ř.), `src/services/realtime_decision_engine.py` 900–915.

## Moje kandidáty (posuď, vyřaď, přidej)
A. **Mimo-serverová kopie kanonických výsledků P0.8+ ve Firestore**: přesně projekce, kterou čte `read_outcomes` (+ `learning_source`, `tags_json`), dávkově – např. 1 dokument / hodinu s řádky té hodiny (~24 zápisů/den) nebo 1/trade (~300/den). Nástroj obnovy porovná otisk s lokální DB. Smysl: přežití ztráty disku bez ruční zálohy, offline analýza bez SSH.
B. **Telemetrie skutečného učení P0.8+**: 1 dokument / 15 min (`learning_p08/current`, ~96 zápisů/den): kontexty, n, váhovaný průměr net bps, admission p, warmup/control, počet nových výsledků od minula; a skutečný marker zdraví (`read_outcomes` vidí nový `trade_id`) pro monitor místo starého toku. Dashboard/Android pak ukáže reálné učení.
C. **Zkreslení `load_history`**: buď sanitizovat záznam (`_sanitize_doc`/projekce bez `features`, +~230 zápisů/den), nebo přepnout readers, které ovlivňují rozhodování, na lokální kanonický zdroj. Nejdřív zjistit, zda některý reader dnes mění vstupy P0.8+ (RDE bootstrap ukazuje `global_trades=3<100`).
D. **Uvolnit kvótu**: snížit frekvenci V5 telemetrie (~6/min) pro A/B.
E. Návrat starého `PaperAdaptiveLearning` do živého toku – podle N4/F5 nechci; potvrď.

## Otázky
1. Které z A–E skutečně zlepší učení (rychlost/správnost rozhodnutí `decide`, odolnost, důkaznost) a které jsou jen viditelnost? Pořadí a ROZHODNUTÍ ke každému.
2. Pro vybrané: přesný rozsah (kolekce, schéma, frekvence, odhad zápisů/čtení), co se NESMÍ změnit (TP/SL, náklady, parametry `decide`, Stonkfly), měřitelné kritérium úspěchu a jak ho ověřit za 24 h.
3. Má cokoli z toho čekat na výsledek E2 / journal fáze 4, nebo jde nasadit hned po schválených opravách?
4. Rizika (kvóta, latence ticku, zápisy z tick vlákna, konzistence).

Formát: `ROZHODNUTÍ_A…E`, pak `PLÁN` (P1–P3 s kritérii), `RIZIKA`.
