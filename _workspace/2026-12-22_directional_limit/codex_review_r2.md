**`APPROVE_CODE`**

1. Výjimka vyžaduje, aby `training_bucket or explore_bucket` odpovídal P0.8+, stejně jako při kontrole pozičních stropů. Regresní test s konfliktními buckety ověřuje, že vstup skončí s `buy_enforcement`. [Podmínka](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:1716) · [Test](/C:/Projects/CryptoMaster_srv/tests/test_paper_directional_limit.py:127)
2. Test v samostatném procesu po skutečném importu ověřuje přepnutí na `paper_live`, uložení `_PAPER_SAFETY_OVERRIDDEN=True` a zamítnutí výjimky i po vynulování živého indikátoru. [Test](/C:/Projects/CryptoMaster_srv/tests/test_paper_directional_limit.py:138)

Oba SHA-256 souhlasí. Aplikace diffu v paměti reprodukovala výsledný soubor bajt po bajtu a ten odpovídá pracovnímu stromu. [Manifest](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_directional_limit/MANIFEST.sha256) · [Diff](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_directional_limit/artifact.diff)

Zadání uvádí 20 úspěšných cílených testů. Celá sada R2 skončila s 4 769 úspěšnými, 9 přeskočenými a 2 selháními. Obě selhání se týkají nasazovacího skriptu micro recorderu a jeho práce se symlinkem `StateDirectory`. [Výsledek R2](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-22_directional_limit/full_suite_r2.txt)

### ZÁPIS_DO_SDÍLENÉ_PAMĚTI
`APPROVE_CODE` pro R2. Oba nálezy R1 jsou opravené, artefakt bajtově ověřený. Celá sada má dvě selhání v testech nasazení micro recorderu.