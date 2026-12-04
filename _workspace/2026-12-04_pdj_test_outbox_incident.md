# Incident 2026-12-04: lokální testy hooků zapsaly do `src/runtime/v5_trade_outbox.sqlite`

**Co se stalo.** Spouštěl jsem testy fáze 2a a předtím průzkumný běh executoru z artefaktu (cwd = dočasný adresář). Executor
při otevření a uzavření pozice volá V5 bridge. Bridge si odvozuje cestu k outboxu z umístění vlastního modulu
(`src/services/v5_legacy_bridge/config.py:64-66` → `src/runtime/`), ne z cwd. Firebase lokálně není dostupný, takže
bridge události zařadil do lokálního outboxu repa. `tests/conftest.py` změnu zachytil a test zastavil.

**Rozsah.**
- Soubor: `src/runtime/v5_trade_outbox.sqlite`. Lokální vývojová kopie, Git ji nesleduje, server ji nepoužívá.
- Přibyly řádky `paper_open` / `paper_close` s `idempotency_key = paper_decision_79cc3b7b…` (id 198, 199) z průzkumného
  běhu. `sqlite_sequence` je 207, takže při testovém běhu přibyly a zase zmizely další pokusy.
- Starší řádky (do id 197) pocházejí z dřívějších testů z 18. 11. 2026 a souvisejí s tehdejší opravou izolace cache.
- Hash před incidentem: `c42133d5…`. Po incidentu: `909db9e3…`.
- Prohlídka proběhla jen přes `mode=ro` a `PRAGMA query_only=ON`.

**Co jsem neudělal.** Soubor jsem neobnovil, nesmazal ani nepřepsal. Neudělal jsem ani slepé `DELETE` v outboxu (pravidla
AGENTS.md). Lokálně neběží žádný flush do Firebase, protože klient je nedostupný. Rozhodnutí o vyčištění je na
uživateli.

**Oprava.** `tests/pdj_hook_scenarios.py` před načtením modulů přesměruje `v5_legacy_bridge.config.RUNTIME_DIR`,
`V5_QUOTA_DB_PATH` a `V5_OUTBOX_DB_PATH` do dočasného adresáře. Spouštěč také odmítne běžet, když by cesta vedla mimo
dočasný adresář nebo když je cwd uvnitř repa. Po opravě je hash outboxu před každým testovým během i po něm stejný
(`909db9e3…`).
