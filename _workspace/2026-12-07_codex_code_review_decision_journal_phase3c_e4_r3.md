# Codex code review — decision journal phase 3c E4 (round 3)

- Date: 2026-12-07
- Tokens: 36 815
- Verdict: E4_REJECTED (decisions: dbwatch rule (b); _r4 events not blocking)

---

E4_REJECTED

**Blokující vady**

- **E4.4b** — `scripts/research/pdj_e4.py:627` započítá každou událost `MainPID` včetně samotného `FAN_CLOSE_WRITE`. Řádek 630 pak jedinou událostí připíše zápis všem cyklům téže DB dokončeným v dané dávce. Čtení dvou samostatných front neurčuje vzájemné pořadí jejich událostí. Údaje `_r6` 27/27 a 36/36 proto nedokládají zápis uvnitř jednotlivých cyklů. Počítat pouze `mask & FAN_MODIFY` od `MainPID` na odpovídajícím inode a doložit pořadí vytvoření žurnálu → zápis DB → smazání žurnálu. Nejednoznačné dávky označit `NOT_VERIFIED`. Na řádku 649 ověřit každý cyklus vykázaný jako potvrzený. Opakovat celé okno.
- **E4.4a** — `scripts/research/pdj_e4.py:511` přijme kandidáta s `<dir>/`, pokud hledání podle jména pod `cwd` nenajde konflikt. Dva takové názvy jsou přímo v `_r6`. Případný symlink mimo prohledaný strom tak unikne kontrole. Doložit skutečné adresáře z konfigurace procesu a ověřit cílové soubory vůči oběma DB. Neurčený adresář ponechat jako `NOT_VERIFIED`.
- **E4.2** — `scripts/research/pdj_e4.py:203` spočítá volání v celém podstromu `_loop`. Stejný výsledek dostane i při umístění obou volání do jediné větve. Ověřit každé volání v příslušné větvi a u volání plánovače vyloučit přepsání `run_tick` také přes `**kwargs`.

**Rozhodnutí 2 — varianta (b).** Cizí `mask & FAN_MODIFY` zneplatní TEST jako `foreign_db_write`, včetně kombinované masky `0xa`. Sloučení událostí zachová bit modifikace, jejich počet ale neurčuje počet zápisů. Samotné `0x8` evidovat jako neblokující `foreign_rw_close`. Přetečení fronty nebo ztráta dohledu zneplatní měření. Jediná cizí událost v `_r6` tedy sama E4 neblokuje. Později přečtené `comm` nedokládá identitu původce.

**Rozhodnutí 3.** Tři události z `_r4` mají stav `NOT_VERIFIED` ohledně modifikace. Samy neblokují nové měření E4. Při převzetí ve fázi 4 ověřit pravidlo (b) také v době běhu podezřelého časovače. Časová shoda jeho původcovství nedokládá.

**NIT** — žádné.