VERDIKT: CHANGES_REQUIRED

Ne. Monitor už ignoruje `[PAPER_EXIT]` bez pole `bucket` nebo `reason`. Obnova kontroluje povinné soubory, SHA-256 obnovených kopií, počty řádků a otisk výsledků učení. Zůstávají tyto vady.

1. **P1 – počítání řádků může držet čtecí zámek přes 2 s.** `SELECT COUNT(*)` může projít strom tabulky uvnitř jediné instrukce SQLite. Při kontrole v paměti nad 20 000 řádky se progress handler nezavolal ani jednou. Na pomalém disku tak může čekající zápis bota překročit svůj timeout dřív, než záloha dostane příležitost skončit. Použít přerušitelné počítání a kontrolovat termín i mezi dotazy. [learning_backup.py, ř. 79](/C:/Projects/CryptoMaster_srv/scripts/ops/learning_backup.py:79) [ř. 106](/C:/Projects/CryptoMaster_srv/scripts/ops/learning_backup.py:106)

2. **P2 – obsazená databáze ukončí celou zálohu.** Zdrojové spojení čeká na zámek až 5 s. Při `SQLITE_BUSY` se `OperationalError` propaguje ze `snapshot` už při prvním pokusu. Omezit čekání zbývajícím rozpočtem a při dočasné kolizi zopakovat sadu. [learning_backup.py, ř. 71](/C:/Projects/CryptoMaster_srv/scripts/ops/learning_backup.py:71) [ř. 123](/C:/Projects/CryptoMaster_srv/scripts/ops/learning_backup.py:123) [ř. 156](/C:/Projects/CryptoMaster_srv/scripts/ops/learning_backup.py:156)

3. **P2 – `verify` přijme chybný `source`.** Pro položku `local_learning_storage__cache.sqlite` projde i stejnojmenný `source` bez lomítka. Porovnat `source` přímo s přesnou relativní cestou z `SQLITE_FILES` nebo `PLAIN_FILES`. [learning_backup.py, ř. 199](/C:/Projects/CryptoMaster_srv/scripts/ops/learning_backup.py:199)

4. **P2 – formátování může stále přeskočit `[PAPER_EXIT]` i `.add()`.** Například `net_pnl_pct=10**400` vyvolá při `float(value)` nezachycený `OverflowError`. Doplnit jej do obsluhy a tento vstup přidat k testu jednoho logu a jednoho pokusu o zápis. [artifact.diff, ř. 112](/C:/Projects/CryptoMaster_srv/_workspace/firebase_fixes_20261210/artifact.diff:112)

5. **P2 – nadlimitní snímek se při vyčerpané kvótě vrací do fronty.** Kontrola kvóty vyhodí `RuntimeError` před kontrolou velikosti. Worker pak snímek znovu zařadí každých pět minut. Změřit velikost před kontrolou dostupnosti Firebase a kvóty. [artifact.diff, ř. 194](/C:/Projects/CryptoMaster_srv/_workspace/firebase_fixes_20261210/artifact.diff:194) [ř. 222](/C:/Projects/CryptoMaster_srv/_workspace/firebase_fixes_20261210/artifact.diff:222)

Projektové testy `NOT_RUN`. Bajtová shoda EOL se serverem `NOT_VERIFIED` v povoleném rozsahu.