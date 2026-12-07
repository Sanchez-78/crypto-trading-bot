# Codex code review — decision journal phase 3a-2 (round 6)

- Date: 2026-12-07
- Tokens: 23 918
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Zjištění |
|---|---|---|
| Původní bajty `meta.json` | OK | `_finalize` načte `old_meta` před vytvořením kopie a ze stejných bajtů parsuje metadata. |
| Rollback zápisu | OK | Nejdřív se odstraní kopie. Původní bajty se obnovují jen po úspěšném nahrazení metadat. Chyba jejich obnovy vrátí `finalize_rollback_incomplete`. |
| Regresní test `ENOSPC` | VADA | Test ověřuje manifest, odstranění kopie i úspěšné opakování. Prošel by ale i s kódem kola 5, protože selže pouze `write_json_replace` a zbytečný obnovovací `mkstemp` může uspět. Po simulovaném `ENOSPC` má test zakázat i tento druhý zápis. |
| Zámek | VADA | Na Linuxu otevření FIFO bez čtenáře s `O_WRONLY \| O_NONBLOCK` ihned vyvolá `ENXIO`. `os.open` je před `try`, takže `finalize` skončí výjimkou dřív, než může vrátit `finalize_lock_not_a_regular_file`. [pdj_export.py](C:/Projects/CryptoMaster_srv/scripts/research/pdj_export.py:423) |

**Nová blokující vada:** Pokud při rollbacku selže `remove_copy(dst)`, výjimka přeskočí obnovu již nahrazených metadat i návrat `finalize_rollback_incomplete`. [pdj_export.py](C:/Projects/CryptoMaster_srv/scripts/research/pdj_export.py:505)

Testy `NOT_RUN` podle zadání.