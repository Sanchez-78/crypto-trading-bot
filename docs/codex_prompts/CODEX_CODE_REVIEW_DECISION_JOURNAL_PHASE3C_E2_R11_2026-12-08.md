# Code review fáze 3c: E2 watcher, kolo 11 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 10 (`CHANGES_REQUIRED`, 4 vady): `_workspace/2026-12-08_codex_code_review_decision_journal_phase3c_e2_r10.md`.

**Ke čtení:** celá třída `Watcher` v `scripts/research/pdj_e2.py` (přepsaná).

**Opravy:**

1. **Značky jen z aktuálního `MainPID`.** Značka platí, jen když řádek projde `LINE_RE` a jeho PID odpovídá `identity[1]`. Neparsovatelné nebo cizí značky se zahazují. Identita se načte už v `__init__` a v `baseline` se mění pod zámkem.
2. **Jeden zámek.** Přijetí značky, kontrola mezery, uložení chyby, posouzení chyby i zmrazení (výběr značek, počty, `p99`) probíhají pod `self.lock`.
3. **Pořadí čtení.**
   - Každý řádek dostane `seq` v pořadí čtení.
   - Do základny patří chyby s `seq` mezi první a poslední značkou základny.
   - Každá chyba s `seq` za poslední značkou se při zmrazení posoudí hned, i když má stejný čas.
4. **Čas.**
   - Pro `N` se počítá okno `lo <= t <= ts`.
   - Když čas tolerované chyby jde zpět, `error_time_went_back` měření zneplatní (stop).
   - Když jde zpět čas značky, nastane `mark_time_went_back`. Záporný rozestup v základně znamená `NOT_RUN`.

**Lokální simulace** (`BASELINE_MIN=5`):
- 10 značek z PID 99 → 0 přijato;
- `CloseDeliveryUncertain` se stejným časem jako poslední značka → `new_error_line`;
- návrat času → `error_time_went_back`;
- mezera → `pipeline_gap_over_2x_p99`;
- dvě tolerované chyby při `r` ze základny → bez stopu.

**Úkol:** ověř opravy 1–4 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí nový běh začít.

**Formát** (nejvýš ~350 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–4 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
