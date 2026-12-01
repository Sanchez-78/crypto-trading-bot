# Návrh: záznam stavu při rozhodnutí + 1s cesta PAPER pozic, s předregistrací testu (rev. 2, 2026-12-01)

**Stav:** návrh k Codex re-review. Žádný kód není napsaný ani nasazený.

**Rev. 2** zapracovává `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`
(CHANGES_REQUIRED). Mapování připomínek na sekce je v §F.

**Kdy:** implementace až po předregistrovaném vyhodnocení okna (2. 12. ≥ 09:30 UTC). Nasazení vypnutého kódu,
aktivace a převzetí jsou tři samostatně schvalované kroky (§E). Do té doby se kód ani parametry bota nemění.

**Proč:** z dnes ukládaných údajů nelze rozpoznat ztrátový vstup ani testovat brzký exit
(`_workspace/2026-11-30_shadow_audit_and_exit_counterfactuals.md` rev. 2). Cíl je kladné PAPER P/L.

**Primární test:** B (filtr vstupu). Sekundární a jen při nezávislém replayi: C (exit v +60 s).

## A. Architektura

Nový modul `src/services/paper_decision_journal_v1.py`, přepínač `PAPER_DECISION_JOURNAL_ENABLED`, výchozí `false`.

Při `false`:
- hooky okamžitě vrací;
- neotevírá se DB, nevzniká vlákno ani odběr událostí;
- návraty a uložený PAPER stav jsou shodné.

Starý `shadow_excursion_recorder` se nepřebírá. Ten volá `_persist` pod zámkem při expiraci, viz
`shadow_excursion_recorder.py:516`.

### A0. Vlákna, fronty, limity

| Část | Co smí dělat |
|---|---|
| **WS handler** (`price_tick`, synchronní na vlákně `_dispatch`, `event_bus.py:54`) | Validovat konečnost cen. Přidělit lokální pořadové číslo `seq` (monotónní čítač) a `recv_ns = time.time_ns()`. Jedno `put_nowait` do **ingest fronty** (`maxsize=20000`). Žádný zámek pozic, SQLite, log I/O ani smyčka přes cesty. Při plné frontě jen atomický čítač ztrát po (symbol, minuta). |
| **Pracovní vlákno** | Raw ring ticků per symbol: časově ořezaný na 240 s, max 6 000 ticků na symbol. 1s agregace. Aktualizace cest, expirace na časovač i při tichu symbolu, výpočet příznaků. Do **zápisové fronty** jen hotové řádky. |
| **Writer** | Dávkové transakce 1× za 1 s. Dvě fronty: **prioritní** (rozhodnutí, životní události, ztráty; `maxsize=5000`) a **cestová** (`maxsize=20000`). Cestová se zahazuje dřív. |
| **Hooky v pipeline a executoru** | Jen sestavení malého dictu z hodnot, které už jsou spočítané, a `put_nowait` do prioritní fronty. Volání mimo `_POSITION_LOCK` (data se seberou pod zámkem do lokální proměnné, předají se po uvolnění). Vše v `try/except` s čítačem. |

**Limity:**
- nejvýš 64 aktivních cest, další se nezaloží a zaloguje se ztráta;
- zpráva rozhodnutí nejvýš 8 KiB;
- ukončení writeru nejvýš 2 s.

**Měření v review kódu:** latence `_dispatch` s flagem vypnutým, zapnutým a se zastaveným writerem při syntetické
špičce (p50, p99).

### A1. Původ ticku

`price_tick` dnes nenese původ. Přes `_dispatch` chodí i CoinGecko s umělým bid/ask a nulovým OBI
(`market_stream.py:352`).

**Změna:** `_dispatch` dostane parametr `src` (`binance_ws` / `coingecko` / jiný) a přidá do payloadu klíče `src` a
`has_qty`. Ostatní odběratelé čtou jen známé klíče, ověří se `grep` + test. Na nic jiného se nesahá.

B a C přijímají **pouze `binance_ws`**. Jiný zdroj v okně příznaku nebo štítku znamená `unknown`.

### A2. Rozhodnutí: jeden konečný záznam na vrácený kandidátský pokus

- **Hook:** `run_live_tick()` (`p0_8_plus_live_pipeline.py:299–365`).
- **Identita:**
  - `run_id` (UUID procesu) + `attempt_seq` (čítač);
  - stabilní `decision_id` = `signal.signal_id` a `decision_namespace`;
  - u úspěchu **přesné `result["trade_id"]`** (hash `paper_decision_…`, `paper_trade_executor.py:1170–1187`).
  - Opakovaný pokus se stejným `decision_id` (`duplicate_decision`) se zapíše jako pokus, ale **nezakládá cestu** a
    nepřepisuje původní otevření. B počítá jeden `trade_id` jednou.
- **Fáze a stav:** strukturovaná pole `stage ∈ {router, quote, neural, probe, map, open}`, `status ∈ {pass, reject,
  error}`, `reason` (text z již provedené kontroly). Dnešní společný `except` (ř. 341–365) se pro záznam rozdělí na
  fáze. Logika ani výjimky se nemění, mění se jen to, kterou fázi záznam uvede.
- **Hodnoty:**
  - původní evaluace (`gross_expected_move_bps`, `net_expected_edge_bps`, `expected_cost_bps`,
    `uncertainty_buffer_bps`, `decision_code`, kódy učení);
  - zvlášť hodnoty po finální revalidaci;
  - nevypočtené pole = `NULL`, nikdy 0 (`signal_router.py:176`).
- **Důvody kvót a cooldownu:**
  - Přenáší se kód z kontroly, která už proběhla: `paper_source_learning.evaluate` → router
    `P0_REJECT_PAPER_LEARNING` + důvod z `learning_metadata`, pokud je; revalidace `paper_probe_<reason>`; executor
    status a reason.
  - `current_reason()` se kvůli záznamu znovu **nevolá**.
- **Pokrytí před kandidátem:** pasivní čítače po (symbol, minuta) v `p0_8_plus_shadow_evaluator.evaluate_symbol` pro
  málo svíček (`:338`) a chyby generátoru či routeru (`:376`). Jen inkrement v paměti, writer je zapíše 1× za minutu.
- **Hranice rozhodnutí (bez look-ahead):**
  - Pro otevření je to okamžik **po úspěšné finální revalidaci a před voláním `open_paper_position`**. Pro dřívější
    zamítnutí je to konec příslušné fáze.
  - Hook na hranici uloží `boundary_seq` = poslední `seq` přidělený WS handlerem (atomické čtení) a `boundary_ns`.
  - Pracovní vlákno počítá příznaky **jen z ticků se `seq ≤ boundary_seq`**, nikdy z aktuálního konce bufferu.
  - Uloží se obě kotace: evaluátorova (`:342`) a vstupní (`:330`), každá s `received_at_s`, cenami a stářím. K tomu
    `market_data_event_time_ms` (čas uzavření svíčky).
- **Příznaky** (zmrazený seznam pro model v §B, ostatní jen audit):
  - `spread_bps` vstupní kotace;
  - `ret_side_{10,30,60}s`: směrový výnos středu mezi posledním tickem `≤ boundary` a posledním tickem `≤ boundary − k`.
    Pokud takový tick neexistuje nebo je starší než `k + 5 s`, hodnota je `NULL`;
  - `vol_{60,180}s`: směrodatná odchylka 1s log-výnosů středu z kbelíků s **≥ 30 (resp. 90) sousedními sekundami**,
    jinak `NULL`;
  - `range_60s_bps`, `ticks_60s`;
  - `obi_side` = `side_sign × obi` (jen při `has_qty`, jinak `NULL`);
  - **`drift_since_signal_bps`** = `side_sign × 1e4 × (decision_mid / signal.reference_price − 1)`, tj. kolik pohybu
    už proběhlo od ceny, z níž strategie odvodila vstup;
  - kategorie `learning_source`, `regime`;
  - `gross_expected_move_bps`, `uncertainty_buffer_bps`;
  - audit: `regime_confidence`, `signal.confidence`, `feature_snapshot` + verze, tagy politiky (oba prefixy),
    `predicted_net_edge_bps` (v modelu ne, je odvozený z gross, nákladu a rezervy);
  - pokrytí: `coverage_last_{10,60,180}s` = podíl sekund s tickem `binance_ws`.

### A3. Parametry skutečně zaúčtovaného vstupu

Pasivní hook **uvnitř `open_paper_position`**, hned po sestavení pozice a před jejím zveřejněním
(`paper_trade_executor.py:2244–2312`). Pod zámkem se zkopírují hodnoty do lokálního dictu:
- `trade_id`, `entry_price`, `entry_ts`;
- `tp`, **počáteční** `sl`, profil, `timeout_s`, `max_hold_s`, `size_usd`;
- sazby nákladového kontraktu (fee, slippage, `paper_trade_executor.py:1266`).

Po uvolnění zámku se dict předá do fronty. Pozdější čtení pozice by mohlo vrátit už posunutý stop.

### A4. Cesta pozice

- **Start bez ztráty začátku:** worker drží raw ring ticků za 240 s. Hook A3 předá `entry_ts`. Worker cestu založí
  **zpětně od `entry_ts`** z ticků v ringu (`recv_ns ≥ entry_ts`), takže zásah stopu před návratem `opened`
  (`:2465–2531`) se neztratí.
  - Pokud ring `entry_ts` nepokrývá (např. ztráta v ingest frontě), cesta má `start_lost=1` a štítek B je `unknown`.
  - Při `status != opened` se nic nezakládá.
- **Obsah:**
  - **raw ticky prvních 120 s** (seq, `recv_ns`, mid, bid, ask, src), protože agregované OHLC neobnoví pořadí uvnitř
    sekundy a štítek B i událost C potřebují přesné pořadí;
  - od 120 s do horizontu 1s OHLC středu + poslední bid/ask;
  - první překročení ±5, 10, 15, 20, 30, 40 bps (směrově od `entry_price`, cenou mid jako exit smyčka; seq,
    `recv_ns`, mid, bid, ask).
- **Horizont:** 900 s od vstupu nezávisle na uzavření, aby byl vidět pohyb po stopu. Pokud pozice trvá déle, cesta
  pokračuje **do skutečného close**, nejvýš do `max_hold_s` z A3.
- **Událost C (`exec_60s`):** první platný tick `binance_ws` **přísně po `entry_ts + 60 s`**, s maximálním čekáním 5 s.
  Ukládá se seq, `recv_ns`, mid, bid a ask. Když do 5 s žádný tick nepřijde, je C pro pozici `unknown`.
- **Uzavření:** hook v **`_commit_paper_close_result`** (`paper_trade_executor.py:3407`). To je společné potvrzené
  místo pro běžný close (`:3706`), `TIMEOUT_NO_PRICE` (`:2668`) i obnovu (`:3393`). Ukládá se `trade_id`, `exit_ts`,
  cena, důvod, čisté P/L a typ (běžný / bez ceny / karanténa / obnova).
  - Kanonickou referencí zůstává `paper_close_journal`. Offline se páruje podle `trade_id` a neshody se vykazují.
- **Posun stopu:** v místě trailing (`:2821`) se pod zámkem do lokální proměnné uloží `(ts, old, new)`, **jen když
  přiřazení skutečně proběhlo**. Předání do fronty až po uvolnění zámku.
- **Vstupy exit vyhodnocení pro replay C:** pasivní hook v `update_paper_positions` pro sledované pozice uloží 1×
  za sekundu poslední vyhodnocení:
  - ts, použitá cena, zda šlo o čerstvou kotaci, nebo `last_price` (`:2896–2900`);
  - volající (`_dispatch` / `on_price` / hlavní smyčka / timeout skener, předaný parametrem s výchozí hodnotou);
  - u trendové větve verze vstupů `_evaluate_p0_8_plus_dynamic_exit` (aktuální stop, TP, průběžné MFE, hash
    příznaků svíček) a výsledek.
  - Bez toho je C `NOT_VERIFIED`.

### A5. Úložiště, ztráty, restart

**Soubor a klíče:**
- samostatný SQLite `local_learning_storage/paper_decision_journal.sqlite` (cesta injektovatelná env/parametrem
  **před** inicializací);
- WAL, `synchronous=NORMAL`, `journal_size_limit` 64 MiB, `wal_autocheckpoint` 1000 stran;
- interní klíče jsou celá čísla (`path_id`, `attempt_id`). Textový `trade_id` je jen v tabulce `paths`.

**Rozpočet:**
- odhad: 300 cest × (≈ 1 500 raw ticků za 120 s + 780 s kbelíků + ≈ 900 vstupů exit) za den;
- skutečné bajty na cestu a špička WAL se **změří v review kódu** na dočasné DB s reprezentativní zátěží;
- tvrdý strop: DB včetně `-wal`/`-shm` ≤ 4 GiB a volné místo na `/` ≥ 6 GiB (sběrač zastavuje pod 5 GiB, na disku
  běží i bot), jinak `disk_skip` s čítačem;
- retence: data se nemažou, dokud se nevyhodnotí TEST + 30 dní. Mazání je samostatný krok.

**Evidence ztrát:**
- tabulka `losses(interval_start, symbol, kind, expected, written, path_ids)` pro ingest, cestu, rozhodnutí,
  crossing a close;
- analýza tak pozná dotčenou část cesty;
- prioritní fronta má vyhrazenou kapacitu, takže ztráta rozhodnutí nebo close se eviduje zvlášť;
- provozní stav **mimo DB**: 1× za 10 min jeden řádek do journalu
  (`[DECISION_JOURNAL] ok=… dropped=… disabled=… disk_skip=… busy=…`). Vypnutí writeru nebo přetrvávající
  `SQLITE_BUSY` se tak pozná i bez čtení DB.

**Restart:**
- při startu se zapíše řádek `runs(run_id, start)`;
- cesta má `completed=0` až do atomického dokončení;
- při dalším startu se osiřelé cesty označí `incomplete_crash` a porovnají s `paper_close_journal`;
- cesty se přes restart nespojují;
- `flush_all()` při spořádaném ukončení označí rozpracované `partial_shutdown`.

## B. Předregistrace: filtr vstupu (primární test)

**Populace:**
- jedinečné `trade_id` otevřené přes P0.8+ ze tří zdrojů `*_paper_probe_v2`;
- `start_lost=0`;
- pokrytí `binance_ws` ≥ 90 % sekund v `[boundary−60 s, boundary]` a `[entry, entry+60 s]`.

Podíl vyřazených pro pokrytí se zveřejní po zdrojích a dnech.

**Štítek `fast_bad`** (směrově od `entry_price`, mid z raw ticků v `[entry_ts, entry_ts + 60 s]` včetně krajních):
- **1**, pokud se objeví tick s `≤ −10,0 bps` a předtím ani potom v intervalu žádný tick `≥ +5,0 bps`;
- **0**, pokud se objeví tick `≥ +5,0 bps`, nebo se nedosáhne `−10,0 bps`;
- `unknown`, pokud chybí pořadí nebo pokrytí.

Platí pro celou první minutu i po dřívějším uzavření, protože cesta pokračuje.

**Příznaky** (zmrazené, bez výběru):
- `spread_bps`, `ret_side_10s`, `ret_side_30s`, `ret_side_60s`, `vol_60s`, `vol_180s`, `range_60s_bps`;
- `log1p(ticks_60s)`, `obi_side`, `drift_since_signal_bps`, `gross_expected_move_bps`, `uncertainty_buffer_bps`;
- one-hot `learning_source` (referenční kategorie trend) a `regime` (referenční BEAR_TREND).

**Model:**
- logistická regrese, ztráta = **průměr** log-loss + `(1/(2·C·n)) · ‖w‖²`, `C = 1.0`, intercept bez penalizace;
- standardizace (průměr, sd) jen z TRAIN;
- chybějící hodnota = průměr TRAIN + indikátor chybění u každého spojitého příznaku;
- konstantní sloupec se vypustí (zapsáno v hashi specifikace);
- optimalizace: Newton–IRLS, nejvýš 100 iterací, tolerance `1e-8` na změnu log-lossu; bez konvergence =
  `MODEL_FAIL` → `INSUFFICIENT_DATA`;
- minimum TRAIN: ≥ 300 obchodů a ≥ 60 v každé třídě, jinak `INSUFFICIENT_DATA`.

**Práh:**
- 80. percentil skóre TRAIN, metoda „nearest-rank“ (`ceil(0.8·n)`-tý prvek seřazených skóre);
- vynechat, pokud skóre **> práh**;
- v TEST se použijí stejné škálování, koeficienty a číselný práh. Skutečný podíl vynechaných se jen vykáže.

**Bloky (UTC kalendář):**
- `T0` = 00:00 UTC prvního dne po potvrzeném převzetí (§E3);
- TRAIN = `[T0, T0 + 21 d)`;
- mezera = `[T0 + 21 d, T0 + 21 d + 1 h)`;
- TEST = `[T0 + 21 d + 1 h, T0 + 49 d + 1 h)`;
- zařazení podle `entry_ts`;
- TRAIN obchody musí mít `exit_ts` < začátek TEST, jinak se z TRAIN vynechají a vykážou;
- obchody na konci TEST mají doběh pro close 2 h (`max_hold_s`), potom chybějící = `unknown`;
- chybějící nebo slabé dny se **nenahrazují**.

**Hash specifikace** (tento oddíl, seznam příznaků, kód modelu a vyhodnocovací skript): uloží se do
`_workspace/` a commitne **před** koncem TRAIN. TEST se otevře jednou.

**Změna kohorty:** pokud se během TRAIN nebo TEST změní vstupní práh (`PAPER_PROBE_MIN_NET_BPS`), nákladový kontrakt
nebo strategie, blok končí k okamžiku změny. Výsledek se vyhodnotí jen pokud splní minima, jinak `INSUFFICIENT_DATA`
a nový `T0`.

**Metriky:**
- **primární:** `Δ = Σ_i (ponechat_i ? net_i : 0) − Σ_i net_i`, děleno počtem způsobilých otevření, kde `net_i` je
  kanonický čistý výsledek z `closed_trades`;
- **interval:** párový bootstrap po celých UTC dnech (všechny symboly dne spolu, stejný výběr pro obě politiky),
  statistika poměr součtů, B = 2000, seed 7, percentilový interval 95 %;
- **zveřejní se:** všech 28 denních hodnot a citlivost s blokovým bootstrapem po 2 dnech;
- **sekundární:**
  - průměr ponechaných a jeho interval;
  - součet USD při skutečných velikostech;
  - WR ponechaných;
  - počet WIN mezi vynechanými;
  - nejhorších 5 %;
  - pokrytí.

**Minima TEST:** ≥ 1 000 jedinečných způsobilých otevření, ≥ 200 **ponechaných**, ≥ 100 skutečně vynechaných. Jinak
`INSUFFICIENT_DATA`.

**Verdikt:**
- `FILTER_HELPS`: dolní mez Δ > 0;
- `POSITIVE_PL`: navíc dolní mez průměru ponechaných > 0 a kladný součet USD;
- jinak „zlepšení nedoloženo“.

**Zavedení:** nic se nezavádí automaticky. Zavedení je samostatná změna s review a 7denní replikace se **zmrazeným**
pravidlem.

**Mimo B:** účinek na celého bota (doplňování uvolněných míst, kvóty, cooldown, učení). Případně se předregistruje
samostatně.

## C. Předregistrace: exit v +60 s (sekundární, jen při úspěšném replayi)

**Populace:** pozice z B v TEST se známým štítkem a událostí `exec_60s`.

**Pravidlo:** pozice otevřená v okamžiku `exec_60s` se štítkem B = 1 se zavře za mid tohoto ticku.
- Pokud skutečný exit proběhl **do tohoto ticku včetně**, ponechá se skutečný výsledek.
- Náklady se berou ze vstupního kontraktu pozice (A3). 8 + 1 bps slouží jen jako kontrola kohorty.
- Proveditelnost se vykáže zvlášť (bid pro BUY, ask pro SELL).

**Brána replaye:** z A4 se nezávisle přehraje skutečný výstup každé způsobilé pozice.
- Jmenovatel tvoří všechny kanonické obchody.
- Shoda: čas exitu ± 1 s, důvod přesně, cena ± 0,5 bps, čisté P/L ± 0,5 bps.
- Požadavek: ≥ 95 % celkem **a zároveň ≥ 95 % ve skupině, které C mění exit**, a žádná neshoda nesmí obrátit znaménko
  rozdílu dotčeného obchodu.
- Jinak C = `NOT_VERIFIED`. B se tím nemění.

**Metrika a minima:** stejné jako B. Dotčených pozic (skutečně změněný exit) ≥ 100.

**Testování:** B je jediný primární test, C sekundární. Korekce se neprovádí, ale C nemůže sám odůvodnit zavedení
bez vlastní replikace.

## D. Mimo rozsah tohoto kroku

- Cesty nepřijatých kandidátů a test doplňování míst se předregistrují později samostatně. Podklad dají A2 pokusy
  + raw ring.
- Maker exekuce.

## E. Review kódu, nasazení, převzetí

1. **Kód a testy** (jen `tmp_path`, cesta DB injektovaná před importem):
   - **vypnuto:** nulové otevření DB, žádné vlákno ani odběr, shodné návraty a volání executoru a uložený PAPER
     stav při řízeném čase;
   - **zapnuto:** skutečný hash `trade_id`, opakovaný pokus, close před návratem `opened` (zpětný start), tick ve
     stejné sekundě po hranici (look-ahead), BUY/SELL na hranicích štítku, souběh skutečného exitu s `exec_60s`,
     `TIMEOUT_NO_PRICE`, plná ingest i zápisová fronta, selhání DB, tvrdý restart (osiřelé cesty), tichý symbol
     (expirace);
   - **bypass** statický i za běhu: modul nevolá vstupní, výstupní ani publikační primitivy;
   - **mutace:** jen behaviorální testy;
   - **latence `_dispatch`:** vypnuto / zapnuto / zastavený writer;
   - **měření bajtů na cestu a špičky WAL.**
2. **Ochrana runtime dat:**
   - `tests/conftest.py` se doplní o produkční cestu žurnálu včetně `-wal`, `-shm` a `-journal`;
   - SHA-256 šesti chráněných souborů a jejich existence se porovná v Pythonu (`protected_sha.py`) před cílenými
     testy i po nich;
   - rozdíl = stop a hlášení.
3. **Nasazovací krok:**
   - přesný diff, připnuté preimage a postimage, allowlist modulů a přepínačů, kontrola prostředí `MainPID`;
   - **nový soubor:** dnešní `deploy_bot_files.sh` vyžaduje existující preimage (`:55`, `:86`, `:154`). Doplní se
     podpora „očekávaná nepřítomnost“: ověřit, že soubor neexistuje; rollback odstraní **jen** vlastní ověřený
     postimage; výzkumná DB zůstává;
   - nasazení **vypnutého** kódu je oddělené od aktivace flagu;
   - restart jen při nule otevřených pozic (výchozí kontrola), **bez `ALLOW_OPEN_POSITIONS=1`**.
4. **Převzetí po aktivaci:**
   - PAPER režim, oba REAL přepínače vypnuté, identita procesu, nová kohorta, zdraví bota;
   - po první přirozeně otevřené pozici doložit řetězec pokus → `trade_id` → `_commit_paper_close_result` → hotová
     cesta, přírůstek dat, ztráty a latence;
   - **důvody k vypnutí sběru:** p99 latence `_dispatch` + 5 ms proti vypnutému stavu, ztráty prioritní fronty > 0,
     `disk_skip`, výjimky v hooku > 0 za hodinu. Rollback = flag `false` + restart při nule pozic.
   - Do otevření TEST jen technická kvalita, žádný pohled na P/L podle příznaků.

## F. Mapování připomínek re-review rev. 1 → rev. 2

| Připomínka | Kde |
|---|---|
| D1 latence na vlákně WS, limity cest | A0 |
| D1 start po `opened` | A4 zpětný start z ringu, `start_lost` |
| D1 `TIMEOUT_NO_PRICE`, trailing pod zámkem | A4 hook v `_commit_paper_close_result`, posun jen při přiřazení, předání mimo zámek |
| D2 `trade_id` je hash, opakované pokusy | A2 identita |
| D2 pokrytí před kandidátem, fáze, NULL vs 0 | A2 |
| D2 důvody kvót bez nového volání | A2 |
| D2 skutečná geometrie | A3 |
| D3 hranice a look-ahead | A2 `boundary_seq` |
| D3 pokrytí, původ, CoinGecko | A1, A2 definice příznaků, B populace |
| D3 nový příznak `drift_since_signal`, `obi_side`, bez net edge | A2, B |
| D4 štítek, model, práh, bloky, bootstrap, minima, kritéria, primární/sekundární | B, C |
| D4 kotace provedení C, priorita skutečného exitu | A4 `exec_60s`, C |
| D4 replay brána, vstupy trendu | A4 vstupy exit vyhodnocení, C brána |
| D5 rozpočet, klíče, WAL, strop | A5 |
| D5 ztráty po částech, stav mimo DB | A5 |
| D5 restart | A5 |
| D6 rozsah | D |
| Review kódu / nasazení / převzetí | E |
