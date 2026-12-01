# Návrh: záznam stavu při rozhodnutí + 1s cesta PAPER pozic, s předregistrací filtru vstupu (rev. 3, 2026-12-01)

**Stav:** návrh k Codex re-review R3. Žádný kód není napsaný ani nasazený.

**Historie revizí:**
- rev. 2: review `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- rev. 3: re-review `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md` (obě CHANGES_REQUIRED).
  Mapování připomínek R2 je v §F.

**Hlavní změna rev. 3:** test výstupu C je **z tohoto kroku vyřazen**.
- Nezávislý replay by vyžadoval uspořádané vstupy všech vyhodnocení exitu včetně stavu trendu (R2, D4 replay
  „nevyřešeno“).
- C dostane vlastní návrh později.
- 900s cesta a událost `exec_60s` se sbírají jen **popisně** (pohyb po stopu, kvalita štítku B). Žádný test na nich
  není předregistrován.
- Odpadá hook v `update_paper_positions` i zásah do `bot2/main.py`.

**Kdy:**
- implementace až po předregistrovaném vyhodnocení okna (2. 12. ≥ 09:30 UTC) a po APPROVE tohoto návrhu;
- nasazení vypnutého kódu, aktivace a převzetí jsou tři samostatně schvalované kroky (§E).

**Cíl:** kladné PAPER P/L. Jediný předregistrovaný test je **B (filtr vstupu)**.

## A. Architektura

Nový modul `src/services/paper_decision_journal_v1.py`, přepínač `PAPER_DECISION_JOURNAL_ENABLED`, výchozí `false`.
- **Při `false`:** všechny hooky vrátí hned po kontrole jedné modulové proměnné. Neotevírá se DB, nevzniká vlákno,
  nic se nepublikuje ani neodebírá.
- **Payload `price_tick` se nemění** (R2 bod 3: `shared/bot1/execution_event.py` iteruje přes `data.items()`).
- Starý `shadow_excursion_recorder` se nepřebírá.

### A0. Vlákna, fronty, pořadí, limity

**1. Příjem ticku: přímý hook v `market_stream._dispatch`.**
- Hook je na začátku funkce po validaci (`market_stream.py:82`), před výpočtem OBI a před `update_paper_positions`.
- Volání: `journal.ingest(sym, bid, ask, bid_qty_raw, ask_qty_raw, src)`.
- `_dispatch` dostane volitelný parametr `src` (výchozí `"unknown"`). Volající ho předají:
  - WS `binance_ws` (`:234`);
  - REST `binance_rest` (`:285`);
  - CoinGecko `coingecko` (`:353`).
- `bid_qty_raw` a `ask_qty_raw` jsou hodnoty **před** dosazením nul. `None` znamená „množství nedodáno“.
- Uvnitř `ingest`:
  - jediný **lokální** zámek žurnálu (ne `_POSITION_LOCK`), pod kterým se přidělí `seq += 1` a provede
    `put_nowait((seq, mono_ns, wall_ns, …))`. Pořadí `seq` je tím totožné s pořadím ve frontě;
  - při plné frontě se `seq` zaznamená do **souhrnu ztrát mimo fronty** (§A5) jako ztracený a vrátí se;
  - když je nastaveno `stopped` (limit, chyba, disk), `ingest` okamžitě vrací.
- Žádné SQLite, log I/O ani smyčky přes cesty.

**2. Pracovní vlákno** (jediný konzument ingest fronty a fronty událostí):
- raw ring ticků per symbol, ořezávaný **časem** na 240 s, kapacita 6 000 ticků;
- evidence: `observed_since_mono_ns` (začátek souvisle pozorovaného období), `evicted_by_capacity`, ztracené
  `seq` z ingest, výpadky feedu (mezera > 5 s);
- aktualizace cest, expirace na časovači (i při tichu symbolu), výpočet příznaků;
- hotové řádky odesílá do zápisové fronty.

**3. Writer:** dávkové transakce 1× za 1 s, prioritní a cestová fronta (cestová se zahazuje dřív).

**4. Hlídač** (samostatné lehké vlákno):
- 1× za 10 min vydá stav do journalu:
  `[DECISION_JOURNAL] ok=… lost_ingest=… lost_events=… writer_age_s=… worker_age_s=… disk_skip=… stopped=…`;
- `*_age_s` je stáří heartbeatu workeru a writeru, takže pozná i zastavené vlákno;
- při překročení limitů (§E4) nastaví `stopped`.

**Pořadí hranice rozhodnutí (look-ahead):**
- Hook rozhodnutí přečte pod lokálním zámkem žurnálu `boundary_seq = seq` a `boundary_mono_ns`, `boundary_wall_ns`.
- Zprávu rozhodnutí pošle do **fronty událostí workeru**, ne writeru.
- Worker spočítá příznaky až poté, co z ingest fronty zpracoval všechny ticky se `seq ≤ boundary_seq`, nebo je má
  v souhrnu ztrát jako ztracené. Pak se příznaky označí `loss_in_window`.
- Krajní sekundu sestaví jen z ticků se `seq ≤ boundary_seq`.
- Intervaly a pořadí počítá v monotónním čase, UTC čas se ukládá zvlášť.

**Limity:** nejvýš 64 aktivních cest (nad limit: pokus i otevření se zapíší, cesta ne, `path_refused=capacity`),
zpráva ≤ 8 KiB, ukončení ≤ 2 s.

### A1. Kvalita ticku

- **Zdroje:** `binance_ws`, `binance_rest`, `coingecko`, `unknown`. Test B přijímá jen ticky `binance_ws`. Jiný zdroj
  v okně příznaku znamená, že příznak je `NULL`.
- **Cena:** konečná, `bid > 0`, `ask ≥ bid`. Jinak se tick zapíše jako `invalid` do kvality a do výpočtů nevstoupí.
- **OBI:** jen když jsou obě množství dodaná, konečná a nezáporná a jejich součet je > 0. Jinak `NULL` (chybí), což
  se odlišuje od `NULL` kvůli ztrátě v okně (`loss_in_window`).

### A2. Rozhodnutí: jeden konečný záznam na vrácený kandidátský pokus

- **Hook:** `run_live_tick()` (`p0_8_plus_live_pipeline.py:299–365`).
- **Identita:** `run_id` + `attempt_seq`, `decision_id` = `signal.signal_id`, `decision_namespace`, u úspěchu přesné
  `result["trade_id"]`.
  - `duplicate_decision` se zapíše jako pokus a nezakládá cestu.
  - Vazba úspěšného pokusu na `trade_id` se zachová i při `path_refused`.
- **Fáze a stav:** `stage ∈ {router, quote, neural, probe, map, open}`, `status ∈ {pass, reject, error}`, `reason`.
  Logika ani výjimky pipeline se nemění.
- **Hodnoty:** původní evaluace se zkopíruje **před** přiřazením výsledku revalidace (`:346`). Hodnoty po revalidaci
  se uloží zvlášť. Nevypočtené pole = `NULL`.
- **Důvod učení (kvóta, cooldown, HOLD):**
  - Pasivní hook v `paper_source_learning.evaluate` v místě, kde se dnes `reason` loguje (`:440`).
  - Hook zapíše `(signal_id, reason)` do omezené paměťové mapy žurnálu (TTL 10 min, max 2 000).
  - `run_live_tick` ho připojí k pokusu.
  - `LearningDecision`, tagy ani uložená data se **nemění**. Rozlišují se hodinová kvóta, denní kvóta, cooldown a
    běžný HOLD.
- **Kotace:**
  - **Vstupní kotace:** celý objekt `LastQuote` použitý na `:330` (bid, ask, price, `received_at_s`).
  - **Evaluátorova kotace:** jen to, co evaluátor vrací (bid, ask, label `live`/`synthetic`). Označí se
    `evaluator_quote_partial=1`. Do modelu nevstupuje.
- **Hranice:**
  - Pro otevření je to okamžik **po úspěšné finální revalidaci a před `open_paper_position`**.
  - Pro odmítnuté pokusy je to okamžik zpracování v `run_live_tick` (`boundary_kind=late`).
  - Jejich příznaky jsou **jen auditní** a nevstupují do B.
- **Příznaky** (definice zmrazené; `t_b` = `boundary_mono_ns`, `mid` = (bid + ask) / 2):
  - `decision_mid` = mid vstupní kotace;
  - `spread_bps = 1e4 × (ask − bid) / decision_mid` vstupní kotace;
  - `ret_side_k` (k = 10, 30, 60 s):
    - `= side_sign × 1e4 × (m_b / m_k − 1)`;
    - `m_b` = mid posledního platného `binance_ws` ticku s `seq ≤ boundary_seq`;
    - `m_k` = mid posledního takového ticku s časem ≤ `t_b − k`;
    - `NULL`, pokud je některý konec starší než 5 s od svého cíle nebo okno obsahuje ztrátu;
  - `vol_60s`, `vol_180s`:
    - 1s kbelíky `[floor(s), floor(s)+1)` v monotónním čase, close = mid posledního ticku v kbelíku;
    - log-výnosy mezi **sousedními** neprázdnými kbelíky (rozdíl indexu 1);
    - výběrová směrodatná odchylka (dělitel n − 1) × 1e4;
    - minimum 30, resp. 90 dvojic, jinak `NULL`;
  - `range_60s_bps = 1e4 × (max mid − min mid) / decision_mid` přes ticky v `(t_b − 60 s, t_b]`;
  - `ticks_60s` = počet platných `binance_ws` ticků v `(t_b − 60 s, t_b]`;
  - `obi_side = side_sign × obi` posledního ticku (A1), jinak `NULL`;
  - `drift_since_signal_bps = side_sign × 1e4 × (decision_mid / signal.reference_price − 1)`;
  - kategorie `learning_source`, `regime`; `gross_expected_move_bps`, `uncertainty_buffer_bps`;
  - auditní pole (v modelu nejsou): `regime_confidence`, `signal.confidence`, `feature_snapshot` + verze, tagy
    politiky, `predicted_net_edge_bps`;
  - pokrytí: `coverage_{10,60,180}s`, `loss_in_window`, `observed_since_s`.

### A3. Parametry skutečně zaúčtovaného vstupu

Pasivní kopie skalárních hodnot **po úspěšném `_require_paper_state_save()` a před uvolněním téhož
`_POSITION_LOCK`** (`paper_trade_executor.py:2465`). Předání do fronty hned po uvolnění zámku.

Kopírují se: `trade_id`, `entry_price`, `entry_ts`, `tp`, **počáteční** `sl`, profil, `size_usd`, sazby nákladového
kontraktu a **účinný** limit držení (výsledek funkce na `:1235`, protože `position["max_hold_s"]` může být `None`).

Při `paper_state_save_failed` se nic nekopíruje. Worker spojuje otevření, případný dříve doručený close a výsledek
pokusu v libovolném pořadí podle `trade_id`.

### A4. Cesta pozice (popisná)

- **Zpětný start:** od `entry_ts` (převedeno na ns ve stejné soustavě jako `wall_ns` ticků) z ringu.
  - `start_lost=1`, pokud `observed_since` > `entry_ts`, pokud ring v intervalu `[entry_ts, now]` vytlačil ticky
    kapacitou, nebo pokud v něm chybí `seq`.
- **Obsah:**
  - raw ticky v `[entry_ts, entry_ts + 70 s]` (seq, časy, mid, bid, ask, src);
  - potom 1s kbelíky (OHLC mid, poslední bid/ask) do 900 s, nebo do skutečného close, je-li pozdější, nejvýš do
    účinného limitu držení;
  - první překročení ±5, 10, 15, 20, 30, 40 bps (mid, seq, časy, bid, ask);
  - `exec_60s` = první platný `binance_ws` tick se `seq` přijatým po `entry + 60 s`, čekání nejvýš 5 s. Jen popisně.
- **Uzavření:** pasivní hook na vstupu **`_finalize_journal_close`** (`paper_trade_executor.py:3362`). Tam vstupují
  nové uzavření (`:3411`, přes `_commit_paper_close_result` z `:2668` a `:3706`) i obnova po restartu (`:3399`).
  - Z připraveného `entry` se převezme neměnný výsledek: `trade_id`, čas, cena, `exit_reason`, čisté P/L a způsob
    doručení `normal`/`recovery`.
  - Deduplikace podle `trade_id`.
  - Hook má **vlastní `try/except`** a jeho chyba **nesmí** dojít k `_block_paper_state_on_close_error`.
  - Pád mezi trvalým zápisem close a předáním pokryje offline párování s `paper_close_journal`.
- **Posun stopu:** v místě přiřazení trailing (`:2823`) se ve **stejném zamčeném úseku** přečte starý stop ze
  skutečně měněné pozice, uloží se `(ts, old, new)` do lokální proměnné a předá se po uvolnění. Jen popisně.

### A5. Úložiště, ztráty, restart

**Soubor:** `local_learning_storage/paper_decision_journal.sqlite`, cesta injektovatelná před inicializací. WAL,
`synchronous=NORMAL`, `journal_size_limit` 64 MiB, `wal_autocheckpoint` 1000. Interní celočíselné klíče.

**Rozpočet:**
- odhad 300 cest/den × (≈ 700 raw ticků + ≈ 830 kbelíků) ≈ 0,46 mil. řádků/den, za 50 dní ≈ 23 mil.;
- skutečné bajty včetně indexů, delších cest a zablokovaného checkpointu se **změří v review kódu**;
- tvrdé limity:
  - DB + `-wal` + `-shm` ≤ 4 GiB;
  - před každou dávkou volno na svazku DB ≥ 6 GiB + odhad dávky + `journal_size_limit`;
  - jinak `disk_skip` a `stopped` (ingest okamžitě vrací).
- **Sběr končí s koncem TEST:** po `T_end` + 2 h doběhu hlídač nastaví `stopped`. Flag se pak vypne samostatným
  krokem. Data zůstávají do vyhodnocení + 30 dní.

**Souhrn ztrát mimo fronty:**
- omezená paměťová mapa `(interval_min, symbol, kind) → (expected, lost, seq_min, seq_max)`, nejvýš 10 000 klíčů,
  přetečení se agreguje do `(interval, *, kind)`;
- writer ji přepíše do tabulky `losses`, jakmile zápis funguje;
- chybějící cesty a uzavření se dohledají offline proti kanonickým ID.

**Restart:**
- `runs(run_id, start)`;
- cesta `completed=0` až do atomického dokončení;
- po startu se osiřelé cesty označí `incomplete_crash`;
- žádné spojování přes restart;
- spořádané vypnutí = `partial_shutdown`.

## B. Předregistrace: filtr vstupu (jediný test)

**Jednotky:**
- `net_i = 100 × closed_trades.pnl_pct` v bps (kanonická projekce);
- WR podle kanonického `outcome`;
- USD = `closed_trades.pnl_usd`.

**Seznam otevření a dostupnost:**
- všechna skutečná otevření (`trade_id`) ze tří zdrojů `*_paper_probe_v2`;
- u každého se určí a po dnech a zdrojích zveřejní:
  - (1) `scoreable` = všechny příznaky modelu nejsou `NULL` kvůli ztrátě, je k dispozici snímek hranice a zdroj je
    `binance_ws`. Chybějící hodnota „přirozená“ (například OBI bez množství) se imputuje, ztráta ne;
  - (2) `label_known` (jen pro TRAIN);
  - (3) `pnl_known` (projekce v `closed_trades`). `TIMEOUT_NO_PRICE` a karantény bez projekce se vykážou a do
    P/L nevstupují.

**Štítek `fast_bad` (jen TRAIN):** mid z raw ticků cesty v `[entry_ts, entry_ts + 60 s]` včetně krajů, směrově od
`entry_price`.
- **1**, pokud se objeví tick `≤ −10,0 bps` a v celém intervalu žádný tick `≥ +5,0 bps`;
- **0**, pokud se objeví tick `≥ +5,0 bps`, nebo se `−10,0` nedosáhne;
- `unknown`, pokud je `start_lost`, je ztracený `seq` v intervalu, je tam jiný zdroj, nebo je mezera > 5 s.

**Model:**
- logistická regrese: průměr log-loss + `(1/(2·C·n))·‖w‖²`, `C = 1.0`, intercept bez penalizace;
- Newton–IRLS, ≤ 100 iterací, tolerance `1e-8`;
- při nekonvergenci, < 300 obchodů nebo < 60 v některé třídě TRAIN → `INSUFFICIENT_DATA`;
- **pořadí transformací:**
  1. slovník kategorií z TRAIN (referenční: `trend_cost_aware_paper_probe_v2`, `BEAR_TREND`); nová kategorie
     v TEST = nulový one-hot + čítač;
  2. imputace přirozeně chybějících spojitých hodnot průměrem TRAIN + indikátor chybění (pro sloupce, kde v TRAIN
     něco chybělo);
  3. `log1p(ticks_60s)`;
  4. standardizace průměrem a sd z TRAIN;
  5. sloupec s sd = 0 nebo zcela chybějící v TRAIN se vypustí a zapíše.
- **Práh:** nearest-rank 80. percentil skóre TRAIN (`ceil(0,8·n)`-tý seřazený prvek). Vynechat, pokud skóre
  **> práh**. Skutečný podíl vynechaných v TEST se jen vykáže.
- **Výchozí akce při `scoreable=0` v TEST:** **ponechat** (pravidlo by takový obchod neblokovalo).

**Kalendář (UTC):**
- `T0` = 00:00 UTC dne po potvrzeném převzetí (§E4);
- TRAIN = `[T0, T0+21 d)`;
- mezera = celý den `[T0+21 d, T0+22 d)`;
- TEST = 28 celých UTC dní `[T0+22 d, T0+50 d)`;
- zařazení podle `entry_ts`;
- TRAIN obchody s `exit_ts` nebo projekcí po začátku TEST se z fitu vynechají a vykážou;
- fit proběhne v mezeře jen z dat dostupných před začátkem TEST.

**Hashe:**
- SHA-256 specifikace (§B), kódu modelu a vyhodnocovacího skriptu se uloží do `_workspace/` **před `T0`**;
- po fitu a před začátkem TEST se zvlášť uloží SHA-256 naučených transformací, sloupců, koeficientů a číselného
  prahu.

**Změna kohorty:** změna vstupního prahu, nákladového kontraktu, strategie nebo flagu žurnálu:
- v TRAIN → nový `T0`;
- v TEST → `INSUFFICIENT_DATA`.

**Primární metrika (TEST):**
- populace = všechna otevření s `pnl_known`;
- `Δ = [Σ_i (keep_i ? net_i : 0) − Σ_i net_i] / N`, kde `keep_i` = skóre ≤ práh nebo `scoreable=0`;
- interval: párový bootstrap po celých UTC dnech (všechny symboly dne spolu, stejné dny pro obě politiky);
  - statistika: poměr součtů;
  - B = 2000, seed 7, percentilový 95% interval;
  - den bez obchodů vstupuje s nulou v čitateli i jmenovateli;
- zveřejní se všech 28 denních hodnot;
- citlivost: bootstrap 14 pevných dvoudenních bloků (den 1–2, 3–4, …).

**Sekundární metriky:**
- průměr ponechaných s intervalem;
- součet USD ponechaných;
- WR ponechaných;
- počet WIN mezi vynechanými;
- nejhorších 5 %;
- podíly `scoreable`, `label_known` a `pnl_known`;
- výsledek na podmnožině `scoreable=1` zvlášť.

**Minima TEST:** ≥ 1 000 otevření s `pnl_known`, ≥ 200 ponechaných, ≥ 100 skutečně vynechaných, ≥ 20 dní s
obchody. Jinak `INSUFFICIENT_DATA`.

**Verdikt:**
- `FILTER_HELPS`: dolní mez Δ > 0;
- `POSITIVE_PL`: navíc dolní mez průměru ponechaných > 0 a součet USD ponechaných > 0;
- jinak „zlepšení nedoloženo“.

**Zavedení:** nic automaticky. Zavedení je samostatná změna s review + 7denní replikace se zmrazeným pravidlem
(koeficienty i prahem).

**Mimo B:** účinek na celého bota (doplňování míst, kvóty, cooldown, učení). Bude to samostatná předregistrace
s vlastním prospektivním sběrem.

## C. Vyřazeno z tohoto kroku

Test výstupu v +60 s a test doplňování míst. Popisná 900s cesta a `exec_60s` slouží jen ke kontrole kvality a
k popisu pohybu po stopu. Nebude z nich žádný verdikt.

## D. Odpadá oproti rev. 2

- hook v `update_paper_positions`;
- parametr volajícího;
- vstupy trendového exitu;
- zásah do `bot2/main.py`;
- změna payloadu `price_tick`.

## E. Review kódu, nasazení, převzetí

1. **Testy** (jen `tmp_path`, cesta DB injektovaná před importem):
   - **vypnuto:** nulová DB, vlákna a odběry; shodné návraty, volání executoru, uložený PAPER stav a výjimky
     i při vyhozené výjimce v hooku;
   - **zapnuto:**
     - skutečný hash `trade_id`, opakovaný pokus;
     - close před návratem `opened` (zpětný start), `paper_state_save_failed`;
     - zpožděný tick a souběh producenta s hranicí (`seq` přidělen, `put` ještě neproběhl);
     - tick ve stejné sekundě po hranici;
     - BUY/SELL na hranicích štítku;
     - `TIMEOUT_NO_PRICE`, obnova již připraveného close (`_recover_paper_closes`);
     - chyba hooku close neaktivuje blokaci;
     - plná ingest, událostní i zápisová fronta, selhání DB, tvrdý restart, tichý symbol, `stopped`;
   - **bypass** statický i za běhu (žádné vstupní, výstupní ani publikační primitivy);
   - **mutace** jen s behaviorálními testy.
2. **Měření před aktivací:**
   - latence `_dispatch` (p50/p99) na 10min přehrávce zaznamenaného toku ticků ×1 a ×3, proti základně
     s vypnutým flagem;
   - zastavený worker a writer, zahlcené fronty;
   - bajty na cestu, špička WAL, zablokovaný checkpoint.
3. **Ochrana runtime dat:**
   - `tests/conftest.py` + produkční cesta žurnálu (`-wal`, `-shm`, `-journal`);
   - SHA-256 a existence šesti chráněných souborů v Pythonu před testy i po nich;
   - rozdíl = stop a hlášení.
4. **Nasazení a převzetí:**
   - manifest odvozený ze skutečného diffu (`market_stream.py`, `p0_8_plus_live_pipeline.py`, `paper_trade_executor.py`,
     `paper_source_learning.py`, nový modul, `tests/conftest.py`) s připnutými preimage a postimage;
   - import z připnutého stromu;
   - flag v `deploy_env_check.py`;
   - **nový soubor:** ověřit nepřítomnost (včetně visícího symlinku) při preflightu i těsně před instalací;
     rollback odstraní jen vlastní ověřený postimage; výzkumná DB zůstává;
   - nasazení **vypnutého** kódu je oddělené od aktivace;
   - restart jen při nule otevřených pozic, **bez `ALLOW_OPEN_POSITIONS=1`**;
   - **převzetí:** PAPER, oba REAL vypnuté, identita procesu, nová kohorta; první řetězec pokus → `trade_id` →
     `_finalize_journal_close` → kanonický close → hotová cesta; přírůstek dat, ztráty a latence;
   - **důvody k vypnutí** (hlídač nastaví `stopped` okamžitě, flag se vypne řízeným restartem při nule pozic):
     - p99 `_dispatch` > základna + 5 ms za 10 min;
     - ztráta prioritní fronty > 0;
     - `disk_skip`;
     - chyba hooku > 0/h;
     - `writer_age_s` > 60;
   - do začátku TEST jen technická kvalita, žádný pohled na P/L podle příznaků.

## F. Mapování re-review R2 → rev. 3

| R2 | Kde |
|---|---|
| Bod 1: obnova close obchází `_commit_paper_close_result` | A4: hook na vstupu `_finalize_journal_close`, `normal`/`recovery`, deduplikace, vlastní `try/except` bez blokace |
| Bod 2: místo kopie vstupu, účinný limit | A3 |
| Bod 3: `execution_event.py` iteruje payload | A0: payload `price_tick` beze změny, přímý `ingest` v `_dispatch` |
| Bod 4: pořadí `seq`/`put`, kbelík s pozdějším tickem, monotónní čas, časné odmítnutí | A0 lokální zámek seq+put, worker čeká na `seq ≤ boundary`, A2 krajní sekunda, odmítnuté jen audit |
| Bod 5 + D4 replay | C vyřazeno, D |
| D1 start: kapacita ringu, jednotky | A0 evidence, A4 `start_lost` |
| D1 trailing: starý stop ve stejném úseku | A4 |
| D2 důvod učení | A2 hook v `paper_source_learning.evaluate` |
| D3 kotace | A2 vstupní `LastQuote` celá, evaluátorova `partial` mimo model |
| D3 původ/REST/množství/OBI | A0, A1 |
| D4 štítek a ztráty | B `unknown` |
| D4 model, kalendář, 29 dní, jmenovatel C | B, C vyřazeno |
| D5 kapacita, retence, souhrn ztrát, hlídač | A5, A0 |
| Zmrazit populaci, výchozí akce, podmnožina | B |
| Příznaky a skóre přesně, hashe bez commit požadavku | A2, B |
| Provozní podmínky, manifest, `main.py`, `deploy_env_check`, symlink | E2, E4, D |
| E testy: zpožděný tick, save failed, obnova, dvě vyhodnocení | E1 (dvě vyhodnocení odpadají s C) |
