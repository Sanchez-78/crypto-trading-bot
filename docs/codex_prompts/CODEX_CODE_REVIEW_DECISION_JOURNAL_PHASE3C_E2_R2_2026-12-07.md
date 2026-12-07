# Code review fáze 3c: E2 skripty, kolo 2 (úsporné)

Jsi auditor. Nic nezapisuj, nespouštěj SSH. Odpovídej česky. Neprohledávej repo.

**Kontext:**
- tvé kolo 1 (`CHANGES_REQUIRED`, 8 vad): `_workspace/2026-12-07_codex_code_review_decision_journal_phase3c_e2.md`;
- tvé rozhodnutí o návrhu: `_workspace/2026-12-07_codex_decision_phase3c_e2_design.md`;
- uživatel povolil dočasné `+io` v kořeni cgroup.

**Ke čtení:** `scripts/research/pdj_e2.py` a `scripts/research/pdj_e2_replay.py` celé (oba přepsané).

**Co se změnilo podle vad:**
1. **Souběh a cizí skupina.**
   - Exkluzivní `flock` na `/tmp/pdj_e2.lock` se drží po celý běh.
   - Skupina má unikátní jméno `pdj_e2_<random>` a jen vlastní (`owned`) se ruší nebo maže.
   - Janitor (samostatná session) při smrti orchestrátoru udělá `cgroup.kill`, `rmdir` a `-io`, pokud jsme ho zapnuli.
   - Teardown ověří odstranění skupiny i stav řadiče zpětným čtením.
2. **Veškerá zátěž běží v cgroup.**
   - Každý krok (peak, capture, code, replay, stress) je samostatný proces `pdj_e2.py step …`.
   - Wrapper `sh` zapíše svůj PID do `cgroup.procs` a pak `exec nice ionice`. Žádné `preexec_fn`.
   - Orchestrátor jen hlídá, kopíruje 4 skripty a manifest a prochází velikost pracovního adresáře.
3. **Hlídání.**
   - Mezera se posuzuje při příchodu každé značky (pozdější tick ji nezakryje) i průběžně vůči poslední značce.
   - Výjimka čtečky nastaví `alive=False`.
   - Kontrola běží každých 0,5 s během každého kroku: `memory.events` max/oom, společný limit 2 h od zmrazení základny, 4 GiB.
   - Při stopu proběhne `cgroup.kill`. Checkpoint kontroluje heartbeat.
4. **Manifest a cíle zápisu.**
   - Manifest je připnutý přes `--manifest-sha256` a musí obsahovat přesně 6 jmen bez cest.
   - Cíle ani zdroje nesmějí být odkazy.
   - Replay má kořen `/` přemontovaný jen pro čtení, zapisovatelný je jen vlastní adresář běhu (bind).
   - Původ `market_stream` i žurnálu se ověřuje hashem vůči manifestu a cestou uvnitř adresáře běhu.
5. **Předpoklady (jejich nesplnění znamená `NOT_RUN`).**
   - Základna má pevně ≥100 intervalů a parametr pro zkrácení zmizel.
   - Vyžaduje se 30denní pokrytí close a nenulová špička.
   - Capture trvá pevně 2400 s, musí obsahovat všech 7 symbolů a mezera mezi zprávami nesmí přesáhnout 5 s.
   - Párové běhy hlídají shodné počty, dosaženou rychlost a pořadí ze záznamu.
6. **Writer.**
   - Připravenost se pozná podle prvního potvrzeného close.
   - Živost se kontroluje před každým exportem.
   - Ukončuje se řízeně přes SIGTERM a konečné počty se publikují.
   - Hodnotí se skutečná frekvence (≥0,9× cíle 3× špičky) a close během exportů.
   - Limit 5 pokusů platí na celý export včetně JSON.
7. **Projekce a checkpoint.**
   - Projekce počítá skutečné stránky přes `dbstat` na jednotku × návrhové objemy × 60 dní.
   - Každá checkpointová dávka má vlastní čerstvou DB a vlastní téměř 256MiB WAL připnutý čtenářem.
   - Rozptýlená dávka je 500 UPDATE na náhodných z 5000 stránek.
   - Ověřuje se dokončení `TRUNCATE` (busy=0, log=checkpointed) a špičkový přírůstek.
8. **Verdikt.** Funkce `verdict()` vyžaduje všechna měření a prahy. Výjimka replay vrací rc 2, chybějící výsledek je selhání kroku. `E2_PASS` padne jen bez selhaných kontrol, chybějící předpoklad dává `NOT_RUN`.

**Úkol:** ověř opravy 1–8 a najdi nové blokující vady stejných tří tříd jako v kole 1:
- ohrožení bota nebo hostitele;
- změněný stav hostitele po testu;
- falešný výsledek E2.

Rozhodni, zda smí běh začít.

**Formát** (nejvýš ~600 slov):
1. První řádek: `E2_RUN_APPROVED` nebo `CHANGES_REQUIRED`.
2. Stav vad 1–8 jedním slovem.
3. Nové blokující vady: soubor:řádek a oprava.
4. `NIT`: nejvýš 3.
