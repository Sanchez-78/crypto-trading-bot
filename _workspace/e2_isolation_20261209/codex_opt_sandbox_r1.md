`CHANGES_REQUIRED`

1. **Únik zápisu mimo adresář běhu nebo do hostitelského `/opt`.** V posuzovaném rozsahu jsem únik nezjistil. `pdj_e2.py:750–755` vytvoří nový `$D/opt_sandbox` a připojí jej na `/opt`. Selhání `mkdir` nebo bindu ukončí skript díky `set -e` na ř. 741.

2. **Falešné přijetí izolace — blokující.** `pdj_e2_replay.py:60–69` ověřuje pouze minimum šesti polí. Záznam cizího mountu zkrácený za šestým polem s hodnotou `ro` tedy projde, přestože mu chybí povinný oddělovač `-` i údaje za ním. Projde také cizí mount s neznámým režimem, protože ř. 68 hledá pouze `rw`. `tests/test_pdj_e2_isolation.py:78–80` pokrývá jen jednoslovný vstup. Před vyhodnocením izolace ověřit povinná pole záznamu a jednoznačný režim `ro`/`rw`. Přidat regresní test pro oba případy.

3. **Vliv na verdikt E2.** `pdj_e2_replay.py:94–99,489–494` volá `getsize()` ještě před uložením výsledku. Pokud soubor mezi výpisem a měřením zmizí nebo jde o neplatný symlink, výjimka `OSError` obejde obsluhu `Abort` a dokončený replay zůstane bez výsledného JSON. Chybu inventury explicitně zachytit a zapsat její důvod k výsledku replaye.

Posouzení je statické. Uvedených 31 průchodů testů a serverový `import_probe` přebírám ze zadání.