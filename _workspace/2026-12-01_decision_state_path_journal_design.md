# Návrh: záznam stavu při rozhodnutí + 1s cesta PAPER pozic, s předregistrací filtru vstupu (rev. 5, 2026-12-02)

**Stav:** návrh k Codex re-review R5. Žádný kód není napsaný ani nasazený.

**Historie revizí** (všechna review CHANGES_REQUIRED):
- rev. 2: review `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- rev. 3: `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`;
- rev. 4: `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r3.md`;
- rev. 5: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md`. Mapování R4 je v §F.

**Hlavní změny rev. 5:**
1. **Úplnost** se dokazuje jedním údajem per symbol, `proof_since_mono`, který se posouvá při každém ořezu
   i přetečení. Mezery se ztrátou jsou **uzavřené** intervaly. Jakákoli chyba ingest okamžitě zastaví žurnál
   a zneplatní všechna nedokončená okna (A0).
2. **Kotva vstupu** se měří monotónním časem těsně kolem téhož `time.time()`, který dostane executor (A3).
3. **Raw cesta se ukládá jako komprimované bloky po segmentech**, ne jako řádek na tick. Horní mez místa je díky
   tomu vypočitatelná z bajtů dávky (A5).
4. **Trvalé zastavení** má značku mimo DB a čte se při každém startu (A5).
5. **Uzávěrky a pravidla B:** fit podle termínu v mezeře, pravidlo 2 % jako pevný poměr, zastavení v TEST
   bez rozporu s vypnutím flagu (B).

Test výstupu C zůstává vyřazen (§C).

**Kdy:**
- implementace až po předregistrovaném vyhodnocení okna (2. 12. ≥ 09:30 UTC) a po APPROVE tohoto návrhu;
- nasazení vypnutého kódu, aktivace a převzetí jsou tři samostatně schvalované kroky (§E).

**Cíl:** kladné PAPER P/L. Jediný předregistrovaný test je **B (filtr vstupu)**.

## A. Architektura

Nový modul `src/services/paper_decision_journal_v1.py`, přepínač `PAPER_DECISION_JOURNAL_ENABLED`, výchozí `false`.
- **Při `false`:** všechny hooky vrátí hned po kontrole jedné modulové proměnné. Neotevírá se DB, nevzniká vlákno,
  nic se nepublikuje ani neodebírá.
- **Payload `price_tick` se nemění** (`shared/bot1/execution_event.py` iteruje přes `data.items()`).
- Starý `shadow_excursion_recorder` se nepřebírá.
- **Obal hooku:** každý hook v produkčním kódu má vlastní `try/except Exception` kolem importu, kopie hodnot
  i předání. Původní volání (např. `_finalize_journal_close`) je **mimo** obal a proběhne právě jednou. Obsluha
  chyby jen nastaví `_FAULT = True`, inkrementuje předem importovaný čítač a nastaví `stopped`. Jsou to přiřazení
  modulových proměnných, bez logu a I/O. Hook tak výjimku nikdy nepropustí.
- **Strana:** `LONG`/`BUY` → `side_sign = +1`, `SHORT`/`SELL` → `−1` (stejné jako `_normalize_side`, pipeline
  `:104`).

### A0. Vlákna, fronty, pořadí, důkaz úplnosti

**Měřená populace** = validovaná volání `_dispatch`, tedy ticky, které prošly `market_stream.py:82` (REST navíc
filtrem `:284`). Zprávy vyřazené dřív pro žurnál neexistují. Pravidlo mezery > 5 s je **kontrola časového
pokrytí**, ne důkaz úplnosti feedu.

**1. Příjem ticku: přímý hook v `market_stream._dispatch`.**
- Hook je za validací na `:82`, před výpočtem OBI a před `update_paper_positions`.
- `_dispatch` dostane volitelné parametry `src="unknown"` a `qty_present=None`:
  - WS (`:234`): `src="binance_ws"`, `qty_present = ("B" in data and "A" in data)`;
  - REST (`:285`): `src="binance_rest"`, `qty_present = ("bidQty" in t and "askQty" in t)`;
  - CoinGecko (`:353`): `src="coingecko"`, `qty_present=False`.
- Numerické argumenty pro bota vznikají dál stejným `float(...get(..., 0))`.
- **Uvnitř `ingest`** pod jediným lokálním zámkem žurnálu (ne `_POSITION_LOCK`), jen konstantní práce:
  1. čtení `mono_ns`, `wall_ns`;
  2. `seq += 1`;
  3. při plném ingest: `drops[sym] += 1` a návrat;
  4. jinak `append((seq, sym, mono_ns, wall_ns, bid, ask, bq, aq, qty_present, src, drops[sym]))`.
- Při `stopped` vrací `ingest` okamžitě, ještě před zámkem.
- **Jakákoli výjimka** v hooku nebo v `ingest` (včetně části pod zámkem) → obal (§A): `_FAULT = True` a `stopped`.
  Worker při zpracování každé další položky čte `_FAULT`. Při `True` jsou všechna nedokončená okna, snímky
  i štítky v tomto běhu neúplné (`scoreable=0` / `unknown`). Výjimka pod zámkem nastaví příznak ještě před
  uvolněním zámku, takže žádná pozdější značka nemůže předběhnout ztracený tick.
- Struktura `collections.deque` chráněná tímtéž zámkem. Kapacity: ticky 20 000, **značky** navíc vyhrazených 512.
  Přetečení značek = `stopped` (`marker_overflow`).

**2. Značky ve stejném toku.** `journal.mark(kind, sym, ref)` pod týmž zámkem přidělí `seq += 1` a přidá
`(seq, MARK, kind, sym, mono_ns, wall_ns, drops[sym], ref)`. Druhy:
- `boundary`: hook rozhodnutí (A2), `ref` = `run_id + attempt_seq`;
- `label_end`: vloží ji worker, když monotónní čas dosáhne `entry_mono + 61 s` pro sledovanou pozici;
- `flush`: expirace cest a vypnutí.

**3. Fronta událostí** (pokus, otevření A3, close A4, posun stopu): kapacita 4 096. Přetečení = `stopped`
(`event_overflow`). Plní ji hooky po uvolnění svých zámků.

**4. Pracovní vlákno** (jediný konzument). Pod zámkem jen odebere dávku (≤ 1 000 položek `popleft`) a zámek
uvolní. Výpočty, digest i předání writeru probíhají mimo zámek.
- raw ring per symbol, ořez časem na 240 s, kapacita 6 000 ticků;
- per symbol drží:
  - `last_seen_drops` (`drops_before` posledního zpracovaného ticku nebo značky);
  - **mezery se ztrátou**: když položka nese `drops > last_seen_drops`, ztracené ticky leží v **uzavřeném**
    intervalu `[mono předchozí zpracované položky, mono této položky]` (shodné `mono_ns` dávají `[t, t]`, který
    okno v čase `t` zasáhne). Seznam per symbol má nejvýš 1 000 položek;
  - **`proof_since_mono`** = nejstarší okamžik, od kterého worker drží raw ticky **i** evidenci ztrát:
    - na začátku běhu = mono prvního zpracovaného ticku symbolu;
    - při ořezu ringu časem nebo kapacitou se posune na mono nejstaršího ponechaného ticku a mezery starší než
      tato hodnota se odstraní;
    - přetečení seznamu mezer ho posune na mono aktuální položky.
- **Okno `[a, b]` je úplné**, když platí všechno:
  - `a ≥ proof_since_mono` v okamžiku výpočtu;
  - žádná mezera se ztrátou neprotíná `[a, b]` (uzavřené intervaly);
  - všechny položky toku až po příslušnou značku jsou zpracované;
  - `_FAULT` je `False`.
- **Zmrazení na hranici:** při zpracování značky `boundary` worker okamžitě spočítá a zmrazí příznaky A2 pod
  `run_id + attempt_seq`, včetně digestu vstupů. Pozdější výsledek pokusu je s nimi jen spojí podle `trade_id`.
  Žádný pozdější tick ani pozdější ořez ringu je nemůže změnit.
- **Aktivní štítek:** když dorazí otevření (A3), worker založí strukturu štítku. Zkopíruje do ní ticky ringu od
  `entry_mono − 5 s` a ověří úplnost tohoto začátku. Dál přidává ticky symbolu průběžně až do `label_end`. Štítek
  tak nezávisí na pozdějším ořezu ringu.
- **Konzervativnost:** ztráta po `entry_mono + 60 s`, ale před značkou `label_end` (interval
  `[poslední tick, značka]`), může štítek zbytečně označit `unknown`. To je přijaté. Četnost takových případů se
  vykáže.

**5. Writer:** dávka 1× za 1 s, nejvýš 500 řádků a **2 MiB dat**. Prioritní fronta (pokusy, otevření, uzavření,
štítky, stavy) má kapacitu 4 096 a její ztráta = `stopped`. Cestová fronta (bloky segmentů, A4) má kapacitu 2 000
a zahazuje se dřív. Před **každou** dávkou proběhne kontrola disku (A5).

**6. Hlídač** (samostatné vlákno, kontrola každých 10 s):
- `worker_age_s`, `writer_age_s` (heartbeat) a **`worker_lag_s`** = stáří nejstarší nezpracované položky toku
  a fronty událostí (čte se pod zámkem jen `deque[0]`);
- meze: `worker_age_s > 30`, `worker_lag_s > 30`, `writer_age_s > 60` → `stopped`;
- **konec sběru:** při startu se z `control` načte `T_end + 2 h` a převede na monotónní deadline. Po jeho dosažení
  hlídač nastaví `stopped` (`period_end`) i v nepřetržitě běžícím procesu;
- stav každých 60 s: řádek `[DECISION_JOURNAL] …`, řádek v tabulce `health` a atomicky přepsaný
  `local_learning_storage/paper_decision_journal_status.json` (`pid`, `run_id`, čítače, `stopped_reason`);
- přechod do `stopped` → nejdřív značka zastavení mimo DB (A5), pak status soubor, `control` a log. Každý krok
  je samostatně v `try`. Selhání pozdějšího kroku nezruší dřívější.

**Limity:** nejvýš 64 aktivních cest (nad limit se pokus i otevření zapíší, cesta ne, `path_refused=capacity`),
zpráva události ≤ 8 KiB, ukončení ≤ 2 s.

### A1. Kvalita ticku a OBI

- **Zdroje:** `binance_ws`, `binance_rest`, `coingecko`, `unknown`. Model B používá jen `binance_ws`. Okno
  s tickem jiného zdroje je **smíšené**, tedy ztrátový `NULL`.
- **Cena:** konečná, `bid > 0`, `ask ≥ bid`, jinak `invalid` (do výpočtů nevstoupí, počítá se).
- **OBI** (vzorec `market_stream.py:85–88`): `obi = (bid·bq − ask·aq) / (bid·bq + ask·aq)`. Jen při `qty_present`,
  konečných nezáporných množstvích a jmenovateli > 0. Jinak přirozený `NULL`.

### A2. Rozhodnutí: jeden konečný záznam na vrácený kandidátský pokus

- **Hook:** `run_live_tick()` (`p0_8_plus_live_pipeline.py:263–365`).
- **Identita:** `run_id` + `attempt_seq`, `decision_id` = `signal.signal_id`, `decision_namespace`, u úspěchu přesné
  `result["trade_id"]`. `duplicate_decision` se zapíše jako pokus bez cesty. Vazba na `trade_id` se zachová i při
  `path_refused`.
- **Fáze a stav:** `stage ∈ {router, quote, neural, probe, map, open}`, `status ∈ {pass, reject, error}`, `reason`.
  Logika ani výjimky pipeline se nemění. Hodnoty neprovedeného stupně (např. zástupné nuly routeru,
  `signal_router.py:176`) se ukládají jako `NULL`.
- **Čítače před vrácením kandidáta:** pasivní čítače v existujících větvích `p0_8_plus_shadow_evaluator.py` –
  nedostatek svíček (`:338`), výjimka generátoru (`:376`), výjimka routeru (`:417`). Píší se jen do aktivního
  `ContextVar` (níže), ve stínové smyčce nic nedělají. Evaluátor je proto v instalačním rozsahu (§E4).
- **Hodnoty:** původní evaluace se zkopíruje **před** přiřazením výsledku revalidace (`:346`), hodnoty po revalidaci
  zvlášť. Nevypočtené pole = `NULL`.
- **Důvod učení, vázaný na volání:**
  - `run_live_tick` nastaví kolem `evaluate_symbol(symbol)` (`:295`) `ContextVar` (výchozí `None`) s novým sběrným
    objektem pro toto volání a ve `finally` provede `reset(token)`.
  - Produkční cesta: evaluátor předá `paper_learning_fn` (`p0_8_plus_shadow_evaluator.py:348`), router ho synchronně
    volá (`signal_router.py:354–356`). Stínová smyčka (`:443`) `ContextVar` nemá.
  - V `paper_source_learning.evaluate` se hned po `decide` (`:434`) uloží do lokální proměnné
    `action_before_budget = decision.action`. `budget_reason` = výsledek `current_reason` z `:440` (včetně `allow`),
    u zdroje mimo `PROBE_SOURCES` `not_checked`. Těsně před původním `return decision` pasivní hook předá skaláry
    `(signal_id, action_before_budget, budget_reason, decision.allowed)` do aktivního sběrného objektu.
  - Vracený objekt, `LearningDecision`, tagy i počet čtení rozpočtu se **nemění**. Uniklá výjimka by na `:365`
    routeru změnila přijetí na zamítnutí, proto platí obal §A a test v §E1.
  - Pokus převezme záznam se shodným `signal_id` jen z vlastního volání, jednorázově. Výjimka v `evaluate` =
    `learning_not_recorded`.
  - Finální rozpočtová kontrola revalidace má vlastní důvod (`paper_probe_<reason>`, pipeline `:240–242`).
- **Kotace:**
  - **Kotace hranice** (modelová): poslední platný `binance_ws` tick symbolu se `seq ≤ boundary_seq` z ringu
    (`seq`, `src`, `mono`, bid, ask, množství). Starší než 5 s v `t_b` = ztrátový `NULL`.
  - **Vstupní `LastQuote`** z `:330` jen auditně.
  - **Vykazuje se** stáří obou kotací v `t_b` a rozdíl jejich mid v bps.
  - **Evaluátorova kotace:** jen `quote_source` (`live`/`synthetic`), ceny `NULL`.
- **Hranice:**
  - U otevření se značka `boundary` vloží **po úspěšné finální revalidaci, těsně před kotvou vstupu (A3)
    a `open_paper_position`**.
  - U odmítnutých pokusů se vloží v okamžiku zpracování (`boundary_kind=late`). Jejich příznaky jsou jen auditní.
- **Příznaky** (zmrazené; `m_b`, `bid_b`, `ask_b` = kotace hranice; okna v monotónním čase končí v `t_b`; každé
  okno musí být úplné podle A0, jinak ztrátový `NULL`):
  - `spread_bps = 1e4 × (ask_b − bid_b) / m_b`;
  - `ret_side_k` (k = 10, 30, 60 s) `= side_sign × 1e4 × (m_b / m_k − 1)`:
    - `m_k` = mid posledního platného `binance_ws` ticku s mono ≤ `t_b − k`;
    - úplnost se ověřuje na `[t_b − k − 5 s, t_b]`;
    - `m_k` starší než `t_b − k − 5 s` = ztrátový `NULL`;
  - `vol_60s`, `vol_180s`:
    - kbelíky `k = floor(mono_ns / 1e9)`, `K` = kbelík `t_b`;
    - okno `[K − 59, K]`, resp. `[K − 179, K]`; kbelík `K` jen z ticků se `seq ≤ boundary_seq`;
    - close kbelíku = mid posledního ticku;
    - log-výnosy jen mezi `(k − 1, k)` s oběma kbelíky neprázdnými v okně;
    - výběrová sd (n − 1) × 1e4;
    - minimum 30, resp. 90 dvojic. Úplné okno a méně dvojic = přirozený `NULL`, neúplné = ztrátový;
  - `range_60s_bps = 1e4 × (max mid − min mid) / m_b` přes ticky v `(t_b − 60 s, t_b]` se `seq ≤ boundary_seq`;
  - `ticks_60s` = počet platných `binance_ws` ticků v témž intervalu;
  - `obi_side = side_sign × obi` ticku kotace hranice, jinak přirozený `NULL`;
  - `drift_since_signal_bps = side_sign × 1e4 × (m_b / signal.reference_price − 1)`;
  - `gross_expected_move_bps`, `uncertainty_buffer_bps` ze signálu;
  - kategorie `side`, `learning_source`, `regime`;
  - u každého příznaku `null_kind ∈ {none, natural, loss}`;
  - auditní pole mimo model: `LastQuote`, `regime_confidence`, `signal.confidence`, `feature_snapshot` + verze,
    tagy politiky, `predicted_net_edge_bps`, `quote_source`, pokrytí.
- **`features_input_digest`** = SHA-256 nad UTF-8 řádky `f"{seq},{mono_ns},{src},{bid!r},{ask!r},{bq!r},{aq!r},{int(qty_present)}\n"`
  všech ticků symbolu s mono v `[t_b − 185 s, t_b]` a `seq ≤ boundary_seq`, ve vzestupném pořadí `seq`.

### A3. Parametry skutečně zaúčtovaného vstupu a kotva času

**Kotva vstupu** (pipeline `:349`): místo `time.time()` jako argumentu se v těsné posloupnosti přečte `m0 =
time.monotonic_ns()`, `entry_wall = time.time()`, `m1 = time.monotonic_ns()` a executoru se předá **totéž**
`entry_wall`. Hodnota předaná executoru se tím nemění, jen se pojmenuje. Kotva `(m0, m1, entry_wall)` se váže
na `run_id + attempt_seq` a odešle se až s výsledkem pokusu.
- `entry_mono = m1` (konzervativně pozdější konec, takže okno štítku nezačne před rozhodnutím);
- `m1 − m0 > 50 ms` = nejistá kotva, tedy `start_lost=1` a štítek `unknown`;
- kotva je potvrzená, jen pokud uložená pozice má `entry_ts == entry_wall` přesně (A3 kopie). Jinak `unknown`.

**Kopie po uložení:** pasivní kopie skalárních hodnot **po úspěšném návratu `_require_paper_state_save()`**
(`paper_trade_executor.py:2467`), stále pod `_POSITION_LOCK`. Při `OSError` (`:2469`) se nic nekopíruje. Předání
proběhne po uvolnění zámku. Kopírují se:
- `trade_id`, `symbol`, `side`, `learning_source`;
- `entry_price`, `entry_ts`, `tp`, **počáteční** `sl`, profil, `size_usd`;
- sazby nákladového kontraktu;
- skaláry potřebné pro `_effective_paper_hold_s` (`training_bucket`, `bucket`, `explore_bucket`, `paper_source`,
  `mode`, `max_hold_s`, `timeout_s`). Účinný limit se vypočte až **po uvolnění zámku** stejnou funkcí (`:1209`) nad
  kopií, protože funkce loguje.

Worker spojuje kotvu, otevření, close a výsledek pokusu v libovolném pořadí podle `trade_id`.

### A4. Cesta pozice (popisná) a štítek

- **Zpětný start** z ringu od `entry_mono`. `start_lost=1` při neúplném začátku `[entry_mono − 5 s, …]` (A0) nebo
  nepotvrzené kotvě (A3).
- **Segmenty cesty**, každý jako jeden řádek s blokem `zlib` (úroveň 6) nad polem struktur `<Q q d d B>`
  (`seq`, `mono_ns`, `bid`, `ask`, `src_code`):
  - `raw0`: raw ticky symbolu v `[entry_mono, entry_mono + 70 s]`;
  - `buckets`: 1s kbelíky `<i d d d d d d>` (index, OHLC mid, poslední bid, ask) od 70 s do 300 s;
  - `buckets10`: 10s kbelíky od 300 s do skutečného close, nejvýš do účinného limitu držení;
  - každý segment nese počet prvků, `seq_min`, `seq_max` a SHA-256 nekomprimovaného obsahu;
  - první překročení ±5, 10, 15, 20, 30, 40 bps a `exec_60s` (první platný `binance_ws` tick se `seq` přijatým po
    `entry + 60 s`, čekání ≤ 5 s) jsou v prioritním záznamu cesty.
- **Štítek `fast_bad`** počítá worker v paměti při zpracování `label_end` (definice v §B). Do prioritního záznamu
  uloží štítek, `label_ticks_n`, `seq_min`, `seq_max`, `label_digest` a příčinu případného `unknown`.
  - `label_digest` = SHA-256 nad UTF-8 řádky `f"{seq},{mono_ns},{src},{bid!r},{ask!r}\n"` použitých ticků ve
    vzestupném `seq`.
- **Offline kontrola štítku:**
  - segment `raw0` chybí nebo je evidován jako zahozený ve writeru → „přehrání nedostupné“; potvrzený štítek
    workeru platí;
  - segment `raw0` je uložen → přepočet štítku z ticků intervalu musí dát stejný počet, digest i štítek. Rozpor
    je chyba implementace a štítek je `unknown`.
- **Uzavření:** pasivní hooky **u obou volajících** `_finalize_journal_close`, těsně před voláním, s obalem §A:
  - nové uzavření `:3412` (po úspěšném `prepare`; z `_commit_paper_close_result` ← `:2668` `TIMEOUT_NO_PRICE`
    a `:3706`), `delivery="normal"`;
  - obnova po restartu `:3399`, `delivery="recovery"`.
  - Převezme se neměnný finanční výsledek z `entry`: `trade_id`, čas, cena, `exit_reason`, čisté P/L, `stage`.
  - Deduplikace finančního výsledku podle `trade_id`.
  - Offline se zvlášť ověří dokončení vedlejších účinků (`paper_close_journal.stage == 'done'`) a existence
    projekce (skutečný řádek v `closed_trades`). `cache_done` se jako důkaz projekce **nepoužívá**, protože může být
    1 i při záměrném přeskočení projekce (`:3349`).
- **Posun stopu:** v místě přiřazení trailing (`:2823`) se ve stejném zamčeném úseku přečte starý `sl`
  z `_POSITIONS[trade_id]`. `(trade_id, mono, wall, old, new)` se předá po uvolnění. Jen popisně.

### A5. Úložiště, ztráty, restart, zastavení

**Soubor:** `local_learning_storage/paper_decision_journal.sqlite`, cesta injektovatelná před inicializací. WAL,
`synchronous=NORMAL`, `journal_size_limit` 64 MiB, `wal_autocheckpoint` 1000. Interní celočíselné klíče.

**Objem** (řádek na pokus, otevření, close a segment; žádný řádek na tick):
- cesta: `raw0` ≈ 700 ticků × 33 B ≈ 23 KB před kompresí, kbelíky ≈ 230 × 52 B + ≤ 60 × 52 B ≈ 15 KB. Horní mez
  segmentu `raw0` = 6 000 ticků × 33 B ≈ 198 KB před kompresí;
- pokus ≤ 2 KiB (prioritní záznam včetně příznaků a auditních polí);
- odhad: 300 cest/den × ≤ 40 KB + ≤ 20 000 pokusů/den × 2 KiB ≈ 52 MB/den, za 60 dní (sběr před `T0` + 50 dní)
  ≈ 3,1 GB. To je **pod** 4 GiB, ale bez velké rezervy, takže:
  - E2 změří skutečné bajty na pokus a cestu. Pokud projekce na 60 dní překročí **3 GiB**, auditní pole odmítnutých
    pokusů se před aktivací zúží (pokusy jsou mimo B). Teprve pak lze aktivovat;
  - B nepotřebuje nic z odmítnutých pokusů.
- **Kontrola před každou dávkou:** `S` = skutečná velikost DB + `-wal` + `-shm`, `F` = volno na svazku,
  `U` = součet délek dat dávky + 512 B na řádek (index a stránková režie). Dávka (≤ 2 MiB) se zapíše, jen když
  `S + 4·U + 256 MiB ≤ 4 GiB` a `F ≥ 6 GiB + 4·U + 256 MiB`. Jinak `disk_skip` a `stopped`. Člen 256 MiB pokrývá
  WAL až do meze `wal_blocked`.
- `-wal` > 256 MiB (blokovaný checkpoint) = `stopped` (`wal_blocked`).
- E2 změří špičkový přírůstek DB + WAL + SHM při dávce 2 MiB včetně checkpointu. Pokud překročí `4·U + 256 MiB`,
  koeficient se zvýší před aktivací.

**Trvalé zastavení:**
- **značka mimo DB:** `local_learning_storage/paper_decision_journal.STOPPED`, vytvořená `os.open(O_CREAT|O_EXCL|O_WRONLY)`
  s krátkým textem důvodu (při plném disku zůstane aspoň prázdný soubor). Zapisuje se **první**;
- pak tabulka `control(stopped_reason, stopped_at)`, kde je i `T_end`;
- **při startu procesu** se žurnál nespustí ani se zapnutým flagem, pokud:
  - existuje značka `STOPPED`;
  - `control` obsahuje důvod;
  - `control` nelze přečíst, nebo je v rozporu se značkou či status souborem;
  - je po `T_end + 2 h`;
- obnovení sběru = ruční samostatný krok (smazání značky a důvodu) s review;
- `stopped` zastaví ingest, pokusy, cesty i štítky. Writer dopíše zbytek prioritní fronty, pokud projde kontrola disku;
- pád mezi `stopped` v paměti a zápisem značky: při restartu chybí značka, ale `runs` ukáže nedokončený běh a jeho
  nedokončená okna jsou `incomplete_crash`. Sběr pokračuje novým `run_id`. Pro B to platí podle pravidel o
  restartu (níže a §B).

**Ztráty:**
- ingest: přesně per symbol a uzavřená mezera (A0), s `run_id`;
- writer: zahozené segmenty per `(run_id, trade_id, segment)` v prioritním záznamu cesty;
- ztráta prioritní fronty nebo fronty událostí = `stopped`;
- chybějící cesty a uzavření se dohledají offline proti nezávislému seznamu otevření (§B).

**Restart:**
- `runs(run_id, start, end_kind)`;
- cesta `completed=0` až do atomického dokončení;
- po startu se osiřelé cesty označí `incomplete_crash` a jejich nepotvrzené štítky a nezmrazené snímky jsou
  `unknown` / `scoreable=0`;
- žádné spojování přes restart; spořádané vypnutí = `partial_shutdown`.

## B. Předregistrace: filtr vstupu (jediný test)

**Jednotky:**
- `net_i = 100 × closed_trades.pnl_pct` v bps (kanonická projekce);
- WR podle kanonického `outcome`;
- USD = `closed_trades.pnl_usd`.

**Zdroje** (přesný seznam, `paper_learning_budget.py:19–20`): `trend_cost_aware_paper_probe_v2`,
`volatility_breakout_paper_probe_v2`, `sideways_mean_reversion_paper_probe_v2`. Shoda s nasazeným kódem se ověří
před `T0` a je součástí hashe.

**Nezávislý seznam otevření** (TRAIN i TEST):
- vlastní read-only export (ne `read_entries()`, které má filtr na jeden den a limit 1 001):
  1. otevřené pozice ze stavu PAPER;
  2. `paper_close_journal.position` všech řádků s `entry_ts` v období;
  3. `closed_trades` stejných `trade_id`;
  4. znovu otevřené pozice;
- deduplikace podle `trade_id`, jen tři zdroje;
- `trade_id`, který se v kroku 4 už nenachází mezi otevřenými a nemá řádek v kroku 2, je `in_flight` (bez projekce);
- teprve k seznamu se připojí žurnál (snímek, štítek) a P/L;
- přehled obsahuje i chybějící snímky, karantény a `TIMEOUT_NO_PRICE`.

**Dostupnost** (zveřejní se po dnech a zdrojích):
- `scoreable` = existuje zmrazený snímek hranice, kotace hranice je `binance_ws` a žádný modelový příznak nemá
  `null_kind=loss`;
- `label_known` = štítek není `unknown`;
- `pnl_known` = projekce existuje v **konečném snímku**.

**Štítek `fast_bad`** (počítá worker, A4): platné `binance_ws` ticky symbolu s mono v `[entry_mono, entry_mono + 60 s]`,
`r = side_sign × 1e4 × (mid / entry_price − 1)`, porovnání s tolerancí `ε = 1e-9` bps:
- **1**, pokud existuje tick s `r ≤ −10 + ε` a žádný tick nemá `r ≥ +5 − ε`;
- **0**, pokud existuje tick s `r ≥ +5 − ε` (v libovolném pořadí), nebo se `−10` nedosáhne;
- **`unknown`**, pokud platí cokoli z tohoto:
  - `start_lost` nebo nepotvrzená kotva;
  - okno `[entry_mono − 5 s, entry_mono + 60 s]` není úplné (A0, včetně mezery zjištěné u `label_end` a `_FAULT`);
  - interval obsahuje tick jiného zdroje;
  - interval je prázdný, první tick má mono > `entry_mono + 5 s`, poslední < `entry_mono + 55 s`, nebo je mezi
    sousedními ticky mezera > 5 s;
  - pád nebo vypnutí před `label_end`;
  - offline rozpor (A4).

**Fitovací populace TRAIN** (jediná pro transformace, fit, minima tříd i práh): otevření z nezávislého seznamu
s `entry_ts` v TRAIN, `scoreable=1` a `label_known`. Projekce P/L není podmínkou.

**Modelové sloupce:**
- spojité: `spread_bps`, `ret_side_10s`, `ret_side_30s`, `ret_side_60s`, `vol_60s`, `vol_180s`, `range_60s_bps`,
  `log1p(ticks_60s)`, `obi_side`, `drift_since_signal_bps`, `gross_expected_move_bps`, `uncertainty_buffer_bps`;
- kategorie (one-hot, reference v závorce): `side` (BUY), `learning_source` (`trend_cost_aware_paper_probe_v2`),
  `regime` (`BEAR_TREND`);
- přirozený `NULL` se smí imputovat jen u `obi_side`, `vol_60s` a `vol_180s`;
- `m_b` je jen mezivýpočet.

**Model:**
- logistická regrese: průměr log-loss + `(1/(2·C·n))·‖w‖²`, `C = 1.0`, intercept bez penalizace;
- Newton–IRLS, ≤ 100 iterací, konvergence `max |Δw| < 1e-8` (včetně interceptu);
- nekonvergence, < 300 obchodů nebo < 60 v některé třídě → `INSUFFICIENT_DATA`;
- **pořadí transformací:**
  1. slovník kategorií z TRAIN; nová kategorie v TEST = nulový one-hot + čítač;
  2. imputace tří povolených sloupců průměrem TRAIN + indikátor chybění (jen kde v TRAIN něco chybělo);
  3. `log1p(ticks_60s)`;
  4. standardizace všech spojitých sloupců průměrem a sd TRAIN (dělitel n);
  5. sloupec s sd = 0 nebo zcela chybějící v TRAIN se vypustí a zapíše.
- **Skóre** = `P(fast_bad = 1) = σ(b + w·x)`.
- **Práh:** nearest-rank 80. percentil skóre fitovací populace (`ceil(0,8·n)`-tý prvek). Vynechat, pokud skóre
  **> práh**.
- **Výchozí akce při `scoreable=0` v TEST:** **ponechat**.

**Kalendář (UTC):**
- `T0` = 00:00 UTC dne po potvrzeném převzetí (§E4);
- TRAIN = `[T0, T0+21 d)`, mezera = `[T0+21 d, T0+22 d)`, TEST = `[T0+22 d, T0+50 d)`, `T_end = T0+50 d`;
- zařazení podle `entry_ts`;
- **snímek TRAIN** v `T0+21 d + 1 h` (štítky jsou hotové 61 s po vstupu): read-only export fitovací populace
  a nezávislého seznamu, SHA-256 uložen;
- **termín fitu:** fit, uložení naučených parametrů a jejich hashů nejpozději `T0+22 d − 1 h`. Zmeškání = TEST
  nezačne, kohorta končí `INSUFFICIENT_DATA` a je potřeba nový `T0`;
- **konečný snímek** v `T_end + 2 h` stejným postupem jako nezávislý seznam, SHA-256 uložen. Pozdější projekce se
  ignorují;
- **pravidlo 2 %:** podíl TEST otevření bez projekce v konečném snímku ze všech jedinečných TEST otevření. Nad 2 %
  je výsledek `INSUFFICIENT_DATA`. Karantény, `TIMEOUT_NO_PRICE` a `in_flight` se vykážou zvlášť.

**Hashe:**
- **před `T0`** SHA-256 tohoto návrhu, všech nasazených instalovaných souborů (§E4: nový modul a pět
  hookovaných souborů, které určují `src`, hranici, kotvu i důvod učení), kódu modelu a vyhodnocovacího skriptu.
  Vše se uloží do `_workspace/`;
- **po fitu a před TEST** zvlášť SHA-256 naučených transformací, sloupců, koeficientů a číselného prahu.

**Změna kohorty** (vstupní práh, nákladový kontrakt, strategie, kód žurnálu nebo jeho zapnutí):
- v TRAIN nebo v mezeře → nový `T0`;
- v TEST → `INSUFFICIENT_DATA`.

**Zastavení a restart v TEST:**
- technické `stopped`: otevření od `stopped_at` mají `scoreable=0` a ponechají se. **Následné provozní vypnutí
  flagu již zastaveného žurnálu patří ke stejnému incidentu a není změnou kohorty**, protože žurnál neovlivňuje
  obchodování;
- obnovení sběru během TEST je zakázané, takže zastavení trvá od `stopped_at` do `T_end`. Pokud
  `T_end − stopped_at > 2 d`, výsledek je `INSUFFICIENT_DATA`;
- restart procesu bez značky `STOPPED` (pád, deploy jiného kódu): okna nedokončená v době restartu jsou
  `scoreable=0` / `unknown`, sběr pokračuje. Výpadek se vykáže.
- v TRAIN nebo v mezeře: technické `stopped` → po ručním obnovení nový `T0`.

**Primární metrika (TEST):**
- populace = otevření nezávislého seznamu v TEST s `pnl_known`;
- `Δ = [Σ_i (keep_i ? net_i : 0) − Σ_i net_i] / N`, `keep_i` = skóre ≤ práh nebo `scoreable=0`;
- párový bootstrap po celých UTC dnech (všechny symboly dne spolu, stejné dny pro obě politiky):
  - statistika: poměr součtů;
  - B = 2000, `numpy.random.default_rng(7)`, výběr 28 dní s vracením;
  - den bez obchodů vstupuje s nulou v čitateli i jmenovateli;
  - percentily nearest-rank z počtu **platných** replik `B'`: dolní = `ceil(0,025·B')`-tá, horní =
    `ceil(0,975·B')`-tá nejmenší;
- zveřejní se všech 28 denních hodnot;
- citlivost: bootstrap 14 pevných dvoudenních bloků. Jen vykázaná, do verdiktu nevstupuje.

**Sekundární metriky:**
- průměr ponechaných `Σ net_kept / N_kept` se stejnými denními replikami. Replika s `N_kept = 0` se vyřadí a počet
  se vykáže; vyřazení > 1 % replik = `INSUFFICIENT_DATA` pro `POSITIVE_PL`;
- součet USD ponechaných, WR ponechaných, počet WIN mezi vynechanými, nejhorších 5 %;
- podíly `scoreable`, `label_known` a `pnl_known`, četnost konzervativních `unknown` (A0);
- stáří obou kotací a jejich rozdíl (A2);
- výsledek na podmnožině `scoreable=1` zvlášť.

**Minima TEST:** ≥ 1 000 otevření s `pnl_known`, ≥ 200 ponechaných, ≥ 100 skutečně vynechaných, ≥ 20 dní s
obchody. Jinak `INSUFFICIENT_DATA`.

**Verdikt:**
- `FILTER_HELPS`: dolní mez Δ > 0;
- `POSITIVE_PL`: navíc dolní mez průměru ponechaných > 0 a součet USD ponechaných > 0;
- jinak „zlepšení nedoloženo“.

**Zavedení:** nic automaticky. Zavedení je samostatná změna s review + 7denní replikace se zmrazeným pravidlem.

**Mimo B:** účinek na celého bota (doplňování míst, kvóty, cooldown, učení). Bude to samostatná předregistrace.

## C. Vyřazeno z tohoto kroku

Test výstupu v +60 s a test doplňování míst. Popisná cesta a `exec_60s` slouží jen ke kontrole kvality a popisu
pohybu po stopu.

## D. Odpadá oproti rev. 2–4

- hook v `update_paper_positions`, vstupy trendového exitu, zásah do `bot2/main.py`, změna payloadu `price_tick`;
- modelové použití `LastQuote`, mapa důvodů s TTL, minutový souhrn ztrát;
- řádek na raw tick a kbelík (nahrazeno bloky segmentů);
- 1s kbelíky nad 300 s (nahrazeno 10s);
- `observed_since`, `cap_evicted_until` a `unusable_until` (nahrazeno `proof_since_mono`).

## E. Review kódu, nasazení, převzetí

1. **Testy** (jen `tmp_path`, cesty DB, status souboru a značky injektované před importem):
   - **vypnuto:** nulová DB, vlákna a odběry; shodné návraty, volání executoru, uložený PAPER stav a výjimky
     i při vyhozené výjimce v hooku;
   - **zapnuto:**
     - skutečný hash `trade_id`, opakovaný pokus;
     - close před návratem `opened` (zpětný start), `paper_state_save_failed`;
     - souběh producenta s hranicí: tick těsně před značkou, plný ingest těsně před značkou, ztráta posledního
       ticku před hranicí bez dalšího ticku symbolu;
     - ztráty `{100, 102, 105}` a `{100, 104, 105}` dávají různé mezery;
     - **shodné `mono_ns`** u přijatého, zahozeného a dalšího ticku na začátku, konci okna i u značky;
     - **výjimka v `ingest`** na jediném příznivém dotyku a značka ještě před probuzením hlídače → `unknown`;
     - **opožděné otevření po ořezu ringu** a přetečení seznamu mezer → `proof_since_mono`;
     - tick ve stejné sekundě po hranici, pozdější výsledek pokusu nemění zmrazené příznaky;
     - BUY/SELL na hranicích štítku včetně `entry_price=100`, `mid=100,05`; oba dotyky v obou pořadích; mezera
       > 5 s na začátku, konci i uvnitř; prázdný interval; pád před `label_end`;
     - **kotva:** krok UTC o ±0,75 s mezi kotvou a kopií, `m1 − m0 > 50 ms`, `entry_ts ≠ entry_wall`;
     - zahozený segment ve writeru nemění štítek; offline „přehrání nedostupné“ vs. rozpor;
     - dva pokusy se stejným `signal_id` (cooldown, pak běžný `HOLD`) dostanou každý svůj důvod;
       `action_before_budget` při rozpočtovém zákazu; výjimka hooku učení nezmění přijetí routeru;
     - čítače evaluátoru jen v živém volání;
     - `TIMEOUT_NO_PRICE`, obnova připraveného close, injekce chyby hooku close v obou větvích bez blokace;
       `cache_done=1` bez projekce;
     - plná ingest, značková, událostní, prioritní i cestová fronta, selhání DB, tvrdý restart, tichý symbol;
     - `stopped`: pád mezi zastavením v paměti a značkou; restart se zapnutým flagem při značce, při důvodu
       v `control`, při nečitelném `control` a po `T_end + 2 h` (sběr se neobnoví); deadline v běžícím procesu;
   - **bypass** statický i za běhu (žádné vstupní, výstupní ani publikační primitivy);
   - **mutace** jen s behaviorálními testy.
2. **Měření před aktivací:**
   - na 10min přehrávce zaznamenaného toku ×1 a ×3 proti základně s vypnutým flagem zvlášť: čekání na zámek
     žurnálu, celá `_dispatch` (p50/p99), souběh značek, zpomalený worker (`worker_lag_s`);
   - zastavený worker a writer, zahlcené fronty;
   - bajty na pokus, otevření a cestu, projekce na 60 dní (≤ 3 GiB, A5), špička DB + WAL + SHM při dávce 2 MiB
     včetně checkpointu.
3. **Ochrana runtime dat:**
   - `tests/conftest.py` + produkční cesty žurnálu (`-wal`, `-shm`, `-journal`), status JSON a jeho dočasný soubor,
     značka `STOPPED`;
   - SHA-256 (po blocích 1 MiB) a existence šesti chráněných souborů před testy i po nich;
   - rozdíl = stop a hlášení.
4. **Nasazení a převzetí:**
   - **instalované soubory:** `market_stream.py`, `p0_8_plus_live_pipeline.py`, `p0_8_plus_shadow_evaluator.py`,
     `paper_trade_executor.py`, `paper_source_learning.py`, nový modul;
   - **review** zahrnuje instalované soubory, testy a `tests/conftest.py` a samostatně změny nasazovacího nástroje:
     allowlist souborů a klíčů (`deploy/research_eval/deploy_bot_files.sh:55`, `deploy_pinned.sh:38`), validátor
     flagu (`deploy_env_check.py:123`) a instalaci nového souboru;
   - instalace s připnutými preimage a postimage z manifestu odvozeného ze skutečného diffu, import z připnutého
     stromu;
   - **nový soubor:** ověřit nepřítomnost (včetně visícího symlinku) při preflightu i těsně před instalací;
     rollback odstraní jen vlastní ověřený postimage; výzkumná DB zůstává;
   - nasazení **vypnutého** kódu je oddělené od aktivace;
   - restart jen při nule otevřených pozic, **bez `ALLOW_OPEN_POSITIONS=1`**;
   - **převzetí:**
     - PAPER, oba REAL vypnuté, nová kohorta;
     - účinný flag u téhož `MainPID`: z `/proc/<pid>/environ` se čte jen jediný klíč a porovná se s `pid` ve
       stavovém souboru;
     - první řetězec pokus → kotva → `trade_id` → štítek → hook close → projekce v `closed_trades` → `completed=1`;
     - přírůstek dat, ztráty a latence;
   - **důvody k vypnutí** (hlídač nastaví `stopped` okamžitě, flag se vypne řízeným restartem při nule pozic):
     - p99 `_dispatch` > základna + 5 ms za 10 min;
     - ztráta prioritní fronty nebo fronty událostí, přetečení značek;
     - `disk_skip`, `wal_blocked`;
     - chyba hooku (`_FAULT`);
     - `worker_age_s` > 30, `worker_lag_s` > 30 nebo `writer_age_s` > 60;
   - do začátku TEST jen technická kvalita, žádný pohled na P/L podle příznaků.

## F. Mapování re-review R4 → rev. 5

| R4 | Kde |
|---|---|
| 1 `cache_done` ≠ projekce | A4: `stage='done'` a řádek `closed_trades` zvlášť |
| 2 kotva času kolem `time.time()` | A3 kotva `m0/entry_wall/m1`, `entry_mono = m1`, potvrzení `entry_ts == entry_wall` |
| 3 měřená populace, mezera = pokrytí | A0 úvod |
| 4 původní akce před rozpočtovým `replace`, výjimka hooku v routeru | A2 `action_before_budget` po `:434`, obal §A, E1 |
| 5 zmrazení příznaků na hranici | A0 „Zmrazení na hranici“ |
| A0 shodné `mono_ns` | A0 uzavřené intervaly, E1 |
| A0 výjimka před `append` | §A obal, A0 `_FAULT` → `stopped` + zneplatnění, E1 |
| A0 časový ořez, opožděné otevření | A0 `proof_since_mono`, aktivní štítek |
| A0 opačná (konzervativní) chyba | A0 „Konzervativnost“, B sekundární |
| Populace: přesné zdroje, export, 2 %, společný snímek | B zdroje, nezávislý seznam (vlastní export, pořadí čtení, `in_flight`), pravidlo 2 % |
| Offline kontrola štítku, digesty, hash hooků | A4 offline, A2/A4 serializace digestů, B hashe |
| Uzávěrka TRAIN, `stopped` vs. flag | B kalendář (snímek +1 h, termín fitu), zastavení v TEST |
| Stáří a rozdíl kotací | A2, B sekundární |
| Fronta událostí, zámek, lag | A0 body 3, 4, 6 |
| Mez 512 B, retence | A4 bloky segmentů, A5 objem a kontrola dávky |
| Trvalé `stopped` mimo DB, deadline, izolace | A5, A0 bod 6, E3 |
| Evaluátor v instalaci | A2 čítače, E4 |
| NIT strana, tolerance, platné repliky, účinný limit po odemčení | §A, B štítek a percentily, A3 |
