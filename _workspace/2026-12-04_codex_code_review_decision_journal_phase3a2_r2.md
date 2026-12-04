# Codex code review — decision journal phase 3a-2 (round 2)

- Date: 2026-12-04
- Tokens: 74 902
- Verdict: CHANGES_REQUIRED

---

CHANGES_REQUIRED

| bod | stav | poznámka |
|---|---|---|
| 1 | VADA | `pdj_export.py:137–142` kontroluje u času nálezu pouze typ. Záporné `mono` proto projde jako čas před převzetím a nález se přeskočí. Neplatný čas má dát `INSUFFICIENT_DATA`. |
| 2 | OK | Mezery se počítají jen ze skutečných heartbeatů stejné instance. Přijatý `drained` splňuje pořadí časů, mez `now_mono` i pětiminutovou lhůtu. |
| 3 | OK | TRAIN zaznamenává `journal_backup` jako samostatný krok a kontroluje obě požadované hranice pro R1 i zálohu. |
| 4 | VADA | Výpočet zahrnuje všechny kopie a `finalize` rezervu přepočítá. `pdj_export.py:319–338` ale vytvoří kořen a `attempt.started` před kontrolou místa. Nedostatek místa tak spotřebuje jediný pokus. |
| 5 | VADA | `pdj_export.py:293–295,359–364,399–405` předává kopírovacím funkcím cestu bez výhradního vytvoření cíle. `lexists` výhradnost nezaručuje. Dvě souběžné finalizace mohou začít zapisovat stejnou zálohu. |
| 6 | VADA | `pdj_export.py:181–189` ověřuje pouze uvedené řádky. Prázdný manifest projde a manifest bez `meta.json` ponechá `T0` neověřené. Závěrečný přepis pak posvětí aktuální obsah. Vyžadovat přesnou sadu souborů původního archivu. |
| 7 | VADA | `pdj_labels.py:115–132` odvozuje chybějící díly pouze z `expected_parts`. Pokud seznam i uložené díly začínají číslem 1, absence dílu 0 nevyžaduje poznámku. Ověřit souvislé číslování od nuly a jedinečnost položek. |
| 8 | VADA | `pdj_labels.py:89–92,183–188` vrátí `coverage` před vyhodnocením prokázaného dotyku v pásmu. Při `raw_truncated` tak může zůstat známý štítek. Dotyk musí vyvolat `conflict` i při mezeře v pokrytí. |
| 9 | VADA | Šířka kotvy a cena se kontrolují správně. `pdj_labels.py:170–174` ale odmítne i shodné číselné `entry_wall` a `entry_ts`, pokud JSON zapíše `entry_wall` jako celé číslo. |

**Nové blokující vady**

- `pdj_export.py:404–419` může u strukturálně platné SQLite kopie bez tabulky `runs` skončit výjimkou při `SELECT`. Kopie zůstane na disku a další finalizace skončí `journal_copy_exists`. Chybu čtení schématu převést na `INSUFFICIENT_DATA` a odstranit vlastní neplatnou kopii.

**NIT**

- Test `test_train_backup_after_window_refused` začíná jen 0,05 s před koncem okna. Simulované hodiny překročí hranici už během R1, takže test projde i po odstranění kontroly konce zálohy. Zpozdit pouze `backup_journal`.