# Codex code review — decision journal phase 3a-2 (round 5)

- Date: 2026-12-07
- Tokens: 24 237
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Zjištění |
|---|---|---|
| Zámek `finalize` | OK | U běžného souboru druhé volání při drženém zámku vrátí `finalize_in_progress`. Zavření deskriptoru i zánik procesu zámek uvolní. Testy pokrývají souběh, opakování po uvolnění i soubor bez držitele. |
| Selhání zápisu po kopii | VADA | Při trvajícím `ENOSPC` může po selhání `write_json_replace()` selhat i `mkstemp()` pro obnovu. Původní `meta.json` je v této větvi dosud platný, přesto se kvůli výjimce neprovede `remove_copy(dst)`. Další pokus skončí na `manifest_file_set_mismatch`. Test simuluje pouze selhání `write_manifest()` při funkčním zápisu obnovy. [pdj_export.py](C:/Projects/CryptoMaster_srv/scripts/research/pdj_export.py:498) |

**Nové blokující vady**

- Dodatečné čtení původních bajtů `meta.json` probíhá až po vytvoření kopie a mimo obsluhu chyb. Jediná chyba čtení ponechá kopii mimo manifest a znemožní opakování. Původní bajty lze načíst při prvním čtení metadat před vytvořením kopie. [pdj_export.py](C:/Projects/CryptoMaster_srv/scripts/research/pdj_export.py:490)
- Na Linuxu může otevření existujícího FIFO na cestě zámku s `O_WRONLY` čekat na čtenáře ještě před `LOCK_NB`. Otevření musí být neblokující a deskriptor má patřit běžnému souboru. [pdj_export.py](C:/Projects/CryptoMaster_srv/scripts/research/pdj_export.py:423)

Testy `NOT_RUN` podle zadání.