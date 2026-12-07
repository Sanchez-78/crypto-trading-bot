# Codex code review — decision journal phase 3a-2 (round 3)

- Date: 2026-12-07
- Tokens: 45 376
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| Bod | Stav | Poznámka |
|---|---|---|
| 1 | OK | `_int` vyžaduje nezáporný `int`. Záporný čas nálezu vyvolá `dbwatch_finding_time_invalid` ještě před porovnáním s časem převzetí. |
| 4 | OK | `run()` kontroluje místo v rodiči před `mkdir`. Při nedostatku vrátí `INSUFFICIENT_DATA` bez zápisu a pokus zůstane k dispozici. |
| 5 | VADA | Cíle vznikají výhradně a kontrakt kopírky odpovídá zadání. Pokud ale druhý `finalize` ověřuje manifest během první zálohy, uvidí nový `decision_journal.sqlite` a vrátí `manifest_file_set_mismatch` ještě před `O_EXCL`. Požadovaný `journal_copy_exists` tedy závisí na načasování. |
| 6 | VADA | Přesná sada cest i povinné soubory se kontrolují. `listed[rel] = digest` ale přepíše předchozí řádek pro stejnou cestu. Manifest s chybným a následně správným hashem `meta.json` projde. Duplicitní cestu je třeba odmítnout. |
| 7 | OK | Čísla dílů `raw0` musí tvořit přesně `0..k-1`. Uložený díl mimo seznam nastaví `corrupt` a štítek se nepoužije. |
| 8 | OK | Dotyk v pásmu má přednost před kontrolou pokrytí. Test drží ticky workeru stejné a ověřuje, že přidání dotyku do neúplného `raw0` změní výsledek na `conflict`. |
| 9 | VADA | Běžné shodné `int` a `float` projdou. Pro shodná celá čísla `10**400` však `math.isfinite(wall)` vyvolá `OverflowError` a ukončí kontrolu všech štítků. Konečnost stačí testovat u `float`. |
| Nová vada z R2 | OK | `finalize` odstraní hlavní kopii a vrátí `INSUFFICIENT_DATA` s důvodem `journal_copy_schema` nebo `journal_copy_failed`. |
| NIT z R2 | OK | Test zpozdí pouze zálohu a přímo ověří `konec R1 ≤ konec okna < konec zálohy`. |

**Nová blokující vada**

- Pokud `seal_db()` ohlásí zbylý `-wal`, `-shm` nebo `-journal`, `finalize` odstraní pouze hlavní kopii. Vedlejší soubor pak při dalším pokusu způsobí `manifest_file_set_mismatch`. Úklid musí zahrnout i soubory vytvořené vlastní zálohou.

**NIT**

- `test_integer_entry_wall_accepted` volá pouze `recompute([])`. Návrat původní chyby v `check()` by test nezachytil.

Testy `NOT_RUN` podle zadání. Údaj o 92 průchozích testech pochází ze zadání.