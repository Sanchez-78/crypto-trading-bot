# Code review fáze 3c: E2 skripty, kolo 9 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 8 (`CHANGES_REQUIRED`, 2 nové vady; vady 1–3 opravené): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r8.md`.

**Ke čtení:** `scripts/research/pdj_e2.py`, jen blok `finally` ve funkci `run` (od `host_clean` po konec).

**Opravy:**
1. **Signál `done` až po smazání řídicího adresáře.**
   - `done` odchází, jen když `gone(priv)` potvrdí, že řídicí adresář zmizel.
   - Jinak dostane janitor EOF a uklidí sám. Při smazaném záznamu bere stav jako „bez změn“ a smaže `work/` i řídicí adresář.
   - Orchestrátor na něj čeká až 300 s a pak výsledek znovu ověří.
   - Chyby `os.remove` se zachycují jako `OSError`.
2. **Nečitelné `root_controllers()`.** V `host_clean` se `OSError` převede na `controllers_restored=False`. Při první kontrole to vede k předání janitoru, při závěrečné k označení úklidu jako nepotvrzeného.

**Úkol:** ověř opravy 1–2 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~300 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–2 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
