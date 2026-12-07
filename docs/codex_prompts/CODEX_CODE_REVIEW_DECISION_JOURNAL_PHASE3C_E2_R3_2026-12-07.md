# Code review fáze 3c: E2 skripty, kolo 3 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:** tvé kolo 2 (`CHANGES_REQUIRED`): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2_r2.md`. Návrh: `..._decision_phase3c_e2_design.md`. Objemy pro projekci jsou z designu rev. 16, řádek 647: 300 cest a ≤ 20 000 pokusů denně.

**Ke čtení:** `scripts/research/pdj_e2.py` a `scripts/research/pdj_e2_replay.py` celé (oba přepsané).

**Opravy nálezů 1–8 z kola 2:**

1. **Úklid a zámek.**
   - Janitor startuje hned po vytvoření pracovního adresáře, ještě před první změnou.
   - Zdědí fd zámku (`pass_fds`), takže zámek drží až do konce.
   - Úklid spustí při EOF na stdin bez `done`.
   - Podle záměrového záznamu `<work>.intent` (fsync, zapsaný před `+io` a před `mkdir`) zabije a odstraní jen `pdj_e2_*`, při `io_before=false` zapíše `-io` a smaže adresář.
   - Orchestrátor udělá teardown, ověří skupinu, řadiče (porovnání se stavem před během) a adresář, pak pošle `done` a zavře zámek.
   - Nepotvrzený úklid změní `E2_PASS` na `E2_FAIL`.
2. **Paměť.** `tail()` čte posledních 600 B přes seek a `sha256` počítá po 1 MiB blocích.
3. **`memory.events`.** Nečitelný soubor nebo chybějící klíč vyvolá výjimku: před startem je to `NOT_RUN`, během běhu `E2_FAIL`. Úplná kontrola (včetně velikosti adresáře) běží před každým krokem i po něm.
4. **Izolace a manifest.**
   - Manifest se nejdřív zkopíruje soukromě a teprve kopie se hashuje i čte.
   - Skript `ISOLATE` přemontuje všechny mounty z `mountinfo` na ro kromě bind mountu adresáře běhu.
   - Driver před importem ověří z `/proc/self/mountinfo`, že žádný mount kromě adresáře běhu není `rw` a `/opt` je prázdný, jinak rc 2.
5. **Vstup.**
   - Capture skončí chybou při neplatné zprávě i při mezeře nad 5 s (timeout `recv`) a počítá řádky pro prefixy 60/360/600/1800 s.
   - Replay ověří souvislé `seq` od 1, platnost každého řádku a počet prefixu proti capture.
   - Rychlost se kontroluje oboustranně.
   - Výpadek capture (`StepFailed`) znamená `NOT_RUN`.
6. **Writer.**
   - Status se publikuje až po potvrzeném close; připravenost vyžaduje `done ≥ 1` a `failed = 0`.
   - Rozvrh je absolutní a monotónní časy potvrzení se počítají jen uvnitř exportního okna (požadavek `floor(okno/interval) − 1`).
   - Vyžaduje se rc 0 a finální status.
7. **Projekce a checkpoint.**
   - Pozice se otevírají jen dokud se do běhu vejde 300 s držení plus dokončení. Vyžadují se ≥ 2 dokončené cesty, 0 nedokončených a shoda opens = closes = completed.
   - Bajty se počítají přes `dbstat` včetně indexů (`tbl_name`).
   - Checkpoint: změněné stránky z rámců WAL od offsetu před dávkou; PASSIVE s `log == checkpointed`; velikost se měří před TRUNCATE.
8. **Ochrany.**
   - Očekávané reakce: worker → `worker_stale`/`worker_lag`, writer → `writer_stale`, syntetické zahlcení → `drops > 0` bez faultu.
   - Mez latence ochranných běhů je p99 `off_x3` + 5 ms.
   - Nenulový rc vnitřního replay nebo chybějící výsledek ukončí krok (`SystemExit`, step rc ≠ 0).

**Úkol:** ověř opravy 1–8 a najdi nové blokující vady stejných tří tříd:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~600 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–8 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
