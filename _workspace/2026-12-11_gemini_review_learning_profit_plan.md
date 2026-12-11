### 1. SLEPÁ_MÍSTA

1. **Zastaralé okno a umělý obrat v preregistraci momenta:** Preregistrovaný test (`2026-12-11_momentum_prereg.md`) hodnotí OOS období **leden 2022 – prosinec 2023**, přičemž aktuální datum v paměti je **prosinec 2026**. Vynechání tří let (2024–2026, éra ETF a vyšší arbitrání efektivity) vytváří zásadní riziko falešného `GO` na historickém režimu, který již nemusel přežít. Druhá vada je účtování: při držení jediné svíčky a „každém obnovení účtovaném jako celý obchod“ platí 1h strategie plných 9–15 bps round-trip *každou hodinu* i při neměnném směru, což uměle násobí náklady oproti prostému držení do změny signálu. Navíc vstup přesně na `open[t+1]` ignoruje skluz při současném rebalanci 30 symbolů přesně v 00:00 UTC.
2. **Nevyšetřený rozpor v učení (`p = 0,011` vs `ρ = -0,01`):** V `report.md` existuje mezi 33 kontexty statisticky významná heterogenita (`p = 0,0106`) i půlroční stálost (`Spearman = 0,318`), přesto má odhad `paper_source_learning_v1` nulovou prediktivní sílu (`ρ = -0,0116`). Plán tento rozpor neřeší a jen konstatuje selhání odhadu. Příčinou může být krátké okno nejvýše **500 předchozích uzavření zdroje** (~2 dny u `trend`, což na 33 kontextů dává extrémní šum), učení na hlučném `net bps` (ovlivněném binárními exity typu `HARD_STOP_VOLATILITY` −39,7 bps) místo hrubého směrového pohybu, nebo chybná kombinace kohorty a kontextu (přesný vzorec v `paper_source_learning.py` bez přístupu k repu je `NEJISTE`).
3. **Konfundovaný SBĚR pro Stonkfly:** Výzkumný tag povoluje stáří až **1 800 s (30 min)** bez omezení cenového pohybu od pozorování, přičemž reálné obchody trvají 4–15 min. Navíc probuzení BTC ticku při příchodu páru mění načasování vstupu oproti běžnému 60s cyklu (výběrové zkreslení, pokud se při analýze nebude kontrolovat).
4. **Matematický strop 4–15m horizontu a iluze `n`:** Při 9–15 bps nákladech a mediánu MFE jen **14,6 bps** nemá současný horizont dostatečnou amplitudu pohybu. Zvyšování frekvence zkrácením cooldownu (300 → 180 s) vytváří časově překryté obchody na stejném pohybu – roste `n`, nikoli však úměrně efektivní počet nezávislých pozorování (`N_eff`). (Příčina mediánové odchylky `7,7 bps` mezi vstupem a prvním 1m open v `codex_win_size.md` je `NEJISTE`, ale naznačuje značný časový/cenový nesoulad simulace 1m svíček.)

---

### 2. NEJVĚTŠÍ_PÁKY

1. **Oprava učícího odhadu offline (okno + empirický Bayes + cíl bez exitového šumu)**
   - *Proč:* Kontexty nesou měřitelnou stálost (`ρ = 0,318`), současný odhad ji ale ničí (`ρ = -0,01`).
   - *Offline test:* Na 5 359 uzavřených obchodech (přísně kauzálně den po dni) porovnat stávající algoritmus proti: (a) neomezené historii s exponenciálním vážením, (b) Bayesovskému stažení (shrinkage) kontextu k průměru profilu, (c) cílové proměnné očištěné o exitový šum (`gross bps` nebo poměr `MFE/|MAE|`).
   - *GO / STOP:* **GO**, pokud OOS Spearman odhad vs výsledek překročí `+0,08` (blokový bootstrap po UTC dnech `p < 0,01`) a horní polovina/veto zlepší čistý výsledek v obou polovinách epochy. **STOP**, pokud `ρ <= 0,03` u všech variant → stávající kontexty nenesou využitelný signál.

2. **Doplnění momenta o období 2024–2026 a účtování čistého obratu (po doběhu zamčeného testu)**
   - *Proč:* Ověří aktuálnost případné alfy a odstraní umělou penalizaci pomalejších signálů na 1h/4h.
   - *Offline test:* Jako navazující preregistrovaný běh nad již staženými daty Binance Vision vyhodnotit roky 2024–2026 (OOS) a porovnat variantu **hold-until-flip** (poplatek jen při změně směru/váhy, nikoli každou svíčku).
   - *GO / STOP:* **GO** k modelu plnění jen při čistém průměru `>= +3 bps` na skutečný obrat i v letech 2024–2026 a kladné dolní 95% mezi blokového bootstrapu. **STOP**, pokud alfa po roce 2023 zmizela.

3. **Likvidace + depth20 nerovnováha jako primární zdroj krátkodobého pohybu**
   - *Proč:* Jediný dostupný zdroj dat s reálnou šancí na rychlý pohyb >20–30 bps (viz i náznak u `volatility_breakout`, kde Q5 predikce dosáhla `+13,69 bps` gross).
   - *Offline test:* Na datech recorderu (od 2026-11-30 do ~2027-01-11) + 1m svíčkách otestovat dvě uzamčené hypotézy: (a) vstup po kaskádě likvidací potvrzený depth20 nerovnováhou, (b) průraz volatility filtrovaný nízkým odporem v depth20 knize.
   - *GO / STOP:* **GO** při OOS hrubém průměru `> +15 bps` (čistý při 9 bps `>= +3 bps`, PF `>= 1,20`) na min. 200 nezávislých událostech v druhé polovině dat, podíl nejvyššího symbolu `<= 50 %`. **STOP**, pokud hrubý výsledek nepokryje reálný skluz likvidačních svíček.

4. **Konzervativní simulace maker/limitní exekuce pro signály s gross `>= +6 bps`**
   - *Proč:* Na rozdílu mezi 9–15 bps taker a ~2–4 bps maker stojí přežití signálů střední síly (např. `volatility_breakout` má `+6,62 bps` gross, ale `-2,38 bps` net).
   - *Offline test:* Na datech depth20 recorderu simulovat limitní vstup na BBO s přísným modelem fronty (plnění jen při proražení ceny nebo zobchodování objemu před námi) a započítat neuskutečněné ziskové obchody (adverse selection).
   - *GO / STOP:* **GO** jen pokud čistý průměr přes *všechny* kvalifikované signály dosáhne `>= +2 bps` s kladným denním bootstrapem. **STOP**, pokud nepříznivý výběr smaže úsporu poplatku.

---

### 3. STONKFLY

- **Realistické využití:** Současný diskrétní dekodér (`right_hz - left_hz >= +2 Hz` → BUY i na prázdném vstupu, `KC_spikes=0`, `changed_edges=0`) je informačně prázdný. Nemá smysl ho používat pro rozhodování.
- **Co může být informativní:** Pouze **spojité surové výstupy** před prahem dekodéru (`right_hz`, `left_hz`, rozdíl `right_hz - left_hz`, `gate_spikes`). Po nasbírání alespoň 300–500 BTC obchodů s výzkumným tagem otestovat offline parciální korelaci těchto spojitých veličin s hrubým výnosem BTC obchodů *nad rámec* základních cenových/volatilitních znaků – a to **odděleně dle stáří (0–10 s, 10–60 s, >60 s) a s kontrolou cenového driftu od pozorování**. Pokud v čerstvém pásmu nepřekonají šum (`|ρ| < 0,05`), ponechat Stonkfly jen pasivní bez další práce na integraci.

---

### 4. OBJEM_A_UCENI

- **Je „víc obchodů = lepší učení“ pravda při CONTROL=1 a nulové síle?** **Ne.** Kratší cooldown (180 s) na 4–15m obchodech zvyšuje autokorelaci a překryv pozic na témže symbolu; roste počet řádků, nikoli úměrně efektivní velikost vzorku (`N_eff`). Naopak učení na datech bez informačního obsahu vede pouze k přeučení. Větší objem pomáhá jen při rozšíření **různorodosti** (více symbolů, režimů, delší časové rozpětí) nebo sběru vzácných tagů (Stonkfly, likvidace).
- **Cílová metrika učení:**
  1. **OOS Rank Information Coefficient (Spearman ρ)** mezi predikcí a realizovaným **hrubým výnosem** (případně na fixním horizontu bez vlivu exitů), vyhodnocovaný po UTC dnech.
  2. **OOS přínos selekce nad CONTROL (`E[net | vybráno] - E[net | CONTROL]`)** na totožných kandidátech s denním blokovým bootstrapem.
  3. **Kalibrační sklon a chyba** predikovaného vs realizovaného pohybu (`gross`).

---

### 5. CO_NEDĚLAT

1. **Neladit prahy ani TP/SL/timeouty stávajících 4–15m strategií:** Analýza `NO_EXIT_FIX` (84 variant) prokázala, že ztráta `-7,4 bps` je strukturální problém slabého signálu před vstupem a vysokých nákladů, nikoli exitů.
2. **Nezapínat `ADAPTIVE` (`CONTROL < 1`), dokud odhad neprokáže OOS `ρ > 0`:** Selekce s nulovou přesností (`ρ = -0,01`) pouze znehodnotí čistotu kontrolního vzorku a zhorší statistickou sílu testů.
3. **Neopravovat diskrétní BUY dekodér ani online plasticitu Stonkfly před ověřením spojitých výstupů:** Při `KC_spikes=0` a `changed_edges=0` je ladění dekodéru či zapínání rewardu bez předchozího důkazu signálu v surových datech ztráta času.

---

ZÁPIS_DO_SDÍLENÉ_PAMĚTI
- 2026-12-11 · Gemini · Oponentura: momentum prereg pokrývá jen 2022–2023 a penalizuje hold plným poplatkem za každou svíčku; nutno doplnit 2024–2026 a hold-until-flip, diagnostikovat propad učení (`p=0,011` → `ρ=-0,01`) a Stonkfly hodnotit jen přes spojité metriky s kontrolou cenového driftu. · `_workspace/2026-12-11_gemini_review_learning_profit_plan.md`
- 2026-12-11 · Gemini · Doporučeno nezapínat ADAPTIVE, neladit exity 4–15m strategií a přesunout hlavní výzkum alfy na depth20/likvidace + OOS IC jako hlavní metriku učení. · `_workspace/2026-12-11_gemini_review_learning_profit_plan.md`