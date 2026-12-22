**Souhlasím** s rozhodnutím `THROTTLE_V5_PERIODIC` na 60 s i s navrženým načasováním nasazení.

1. **Úspora zápisů a outbox:** Snížení kadence publikace `v5_*` z 30 s na 60 s zredukuje periodické zápisy z ~8 300 na ~4 150/den, což bezpečně odlehčí dennímu limitu V5 (10 000) i celkovému limitu Firebase (20 000). Zachování 30s větve pro `dashboard_snapshot` a přesun `flush_outbox(limit=20)` do bloku `finally` zajistí plynulé vyprazdňování fronty i při případné výjimce v přípravě metrik.
2. **Android a limity příloh:** Lokální kód Androidu `v5_*` nečte a 60s interval splňuje kontrakt V5. Skutečné chování nasazeného klienta (`NOT_RUN`) i širší kontext `bot2/main.py` mimo výřez diffu nelze z příloh ověřit (`NEJISTE`), proto je následná provozní kontrola na místě.
3. **Načasování:** Odklad nasazení až po uzavření 24h sběru `read_outcomes` (2026-12-23 po 10:55 UTC) je nezbytný, aby restart neznehodnotil probíhající měření.

Podporuji i přijímací kritéria (nerostoucí outbox, ≤ 6 500 V5 zápisů/den v přepočtu na dvojnásobný objem).

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
- 2026-12-22 · Gemini · Souhlas s `THROTTLE_V5_PERIODIC` (60 s, `finally` flush v 30s větvi, nasadit až po verdiktu `read_outcomes` 2026-12-23) · `_workspace/2026-12-22_v5_cadence/codex_decision.md`