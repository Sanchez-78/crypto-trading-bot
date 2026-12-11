# Codex: ověř výzkum algoritmů Gemini na webu a rozhodni plán implementace (2026-12-11)

Česky, max. ~1 000 slov. Máš **živé webové vyhledávání** – použij ho. Nic neměň (read-only). Nejdřív `docs/agents/SHARED_STATE.md`.
Vstupy: `_workspace/2026-12-11_gemini_research_crypto_bot_algorithms.md` (výzkum z paměti modelu, zdroje `NEOVĚŘENO`) a `_workspace/2026-12-11_gemini_implementation_recommendations.md` (návrh implementace). Kód repa vidíš (strategie `src/services/strategy_*.py`, `strategy_contracts.py`, `strategy_registry.py`; data `C:/Projects/_data/binance_um/`, recorder depth20/likvidace na serveru).

1. `OVERENI_ZDROJU`: pro 8–12 klíčových tvrzení, na kterých doporučení stojí (edge po nákladech, roky, výnosy funding/carry, momentum v kryptu 2023–2026, order-flow imbalance), dohledej zdroj: `POTVRZENO` (URL) / `NEPOTVRZENO` / `VYVRÁCENO`. Doplň max. 3 důležité novější zdroje, které Gemini nezná.
2. `ROZHODNUTI`: které 1–3 experimenty schválit k offline implementaci, v jakém pořadí, vztah k již uzamčenému momentum testu a dodatku 2 (nezdvojovat). Pro každý: hypotéza, data, GO/STOP, odhad pracnosti.
3. `PRVNI_KROK`: pro experiment č. 1 napiš hotový offline skript `### FILE: scripts/research/<nazev>.py` (stdlib/numpy, kauzální, náklady, blokový bootstrap po dnech, selftest) a text preregistrace k uzamčení před spuštěním.
4. `ZAMITNUTO`: co z návrhu Gemini zamítáš a proč.
5. `ZÁPIS_DO_SDÍLENÉ_PAMĚTI` (max 3 řádky).
