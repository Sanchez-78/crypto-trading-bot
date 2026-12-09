E2_RUN_APPROVED

**Blokující vady:** Žádné. Běh 4 smí začít. Pro pokračování do replay musí jeho vlastní základna obsahovat alespoň 100 intervalů `tick complete` a 0 výskytů `interrupted`.

- `unshare` vytvoří mount namespace s privátní propagací před spuštěním shellu. `umount -l /proc` proto odpojí původní `/proc` i s podmounty pouze uvnitř tohoto namespace. Nový `/proc` se připojí jen pro čtení. Selhání kteréhokoli kroku ukončí shell díky `set -e`. [pdj_e2.py:714](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:714) · [pdj_e2.py:688](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:688)
- `TMPDIR` i `SQLITE_TMPDIR` míří do adresáře běhu. `isolation_ok()` odmítne každý zapisovatelný mount mimo něj i neprázdný `/opt`. Nenulový návratový kód nebo chybějící výsledek ukončí replay chybou. [pdj_e2.py:701](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:701) · [pdj_e2_replay.py:50](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2_replay.py:50) · [pdj_e2.py:718](C:/Projects/CryptoMaster_srv/scripts/research/pdj_e2.py:718)
- Podle dodaného serverového ověření po testu zůstal hostitelský `/proc` zapisovatelný, oba mounty `binfmt_misc` zůstaly přítomné a dočasný adresář byl odstraněn.

**NIT:** Žádné.