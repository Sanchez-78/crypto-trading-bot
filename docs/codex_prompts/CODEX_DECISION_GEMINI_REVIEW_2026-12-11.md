# Codex: rozhodni o oponentuře Gemini (2026-12-11)

Česky, max. ~800 slov. Nic neměň; read-only příkazy/Python smíš. Nejdřív `docs/agents/SHARED_STATE.md`. Oponentura: `_workspace/2026-12-11_gemini_review_learning_profit_plan.md`.

1. `MOMENTUM_DODATEK_2` (**výsledky zatím nikdo neviděl**, stahují se data): má preregistrace doplnit potvrzovací OOS období 2024-01 → 2026-11 (stejná pravidla, jeden předem daný výběr politiky z 2022–2023 nebo nový vnořený výběr?) a/nebo variantu hold-until-flip (poplatek jen při změně směru) – a jak bez navýšení vícenásobného testování? Napiš přesný text dodatku 2 k uzamčení a změny kódu `scripts/research/momentum_data.py`/`momentum_test.py` (celé funkce v ```python blocích, první řádek `### FUNC: <soubor>::<funkce>`), nebo zamítni s důvodem.
2. `UCENI_ODHAD`: navrhni offline kauzální test variant odhadu (`paper_source_learning` – okno 500, váhy, shrinkage, cíl gross vs net) nad `_workspace/2026-12-10_win_size/trades.csv` + tagy z `C:/Projects/_backups/cryptomaster_learning/20261210_1209/local_learning_storage__cache.sqlite` (kopie; jen mode=ro). Metrika OOS IC (Spearman po dnech) + přínos selekce nad CONTROL. Napiš hotový skript (`### FILE: scripts/research/learning_estimator_offline.py`, stdlib) a GO/STOP.
3. `STONKFLY_SPOJITE`: souhlas s hodnocením jen spojitých výstupů (right_hz/left_hz/gate_spikes) se stářím a driftem? Kdy a jak (počet BTC obchodů s tagem).
4. `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 řádky).
