# Codex code review — decision journal phase 3a-2 (round 4)

- Date: 2026-12-07
- Tokens: 23 597
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Zjištění |
|---|---|---|
| 5 | OK | `finalize()` výhradně vytvoří sourozenecký zámek před ověřením manifestu. Druhé volání při drženém zámku vrátí `finalize_in_progress`. Při návratu i výjimce se zámek uvolní ve `finally`. |
| 6 | OK | `verify_manifest()` odmítne druhý výskyt cesty před přepsáním původního hashe. Test ověřuje přesný důvod `manifest_duplicate_path:meta.json`. |
| 9 | OK | Pro celočíselný `entry_wall` se `math.isfinite()` nevolá. Shodné časy `10**400` projdou kontrolou kotvy bez převodu na `float`. |
| Nová vada z R3 | VADA | `remove_copy()` uklízí kopii i všechny tři přípony při selhání zálohy, zapečetění DB a následných kontrol. Pokud ale po úspěšném zápisu `meta.json` selže `write_manifest()`, kopie zůstane, metadata už uvádějí `archived` a další pokus skončí na `manifest_file_set_mismatch`. Oprava musí obnovit konzistentní rozpracovaný archiv i při tomto selhání. |
| NIT z R3 | OK | Test volá `check()` nad databází a ověřuje štítek `1` a stav `ok` pro běžný i 401místný celočíselný čas. |

**Nová blokující vada**

Při násilném ukončení procesu ihned po vytvoření zámku se `finally` neprovede. I dosud nedotčený archiv pak při každém opakování vrací `finalize_in_progress`. Zámek potřebuje vazbu na životnost držitele nebo bezpečný postup převzetí po jeho zániku.

Testy `NOT_RUN` podle zadání. Údaj o 95 průchozích testech pochází ze zadání.