# Návrh: záznam stavu při rozhodnutí + 1s cesta PAPER pozic, s předregistrací filtru vstupu (rev. 4, 2026-12-02)

**Stav:** návrh k Codex re-review R4. Žádný kód není napsaný ani nasazený.

**Historie revizí:**
- rev. 2: review `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- rev. 3: re-review `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`;
- rev. 4: re-review `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r3.md` (všechna tři
  CHANGES_REQUIRED). Mapování R3 je v §F.

**Hlavní změny rev. 4** (tři rozhodující mezery R3):
1. **Původ vstupní kotace.** Modelové příznaky už nečtou `LastQuote`. Kotace hranice = poslední platný `binance_ws`
   tick z ringu žurnálu se `seq ≤ boundary_seq`; ta má vlastní `seq` i `src`. `LastQuote` zůstává jen auditní.
2. **Důkaz úplnosti po ticku.** Minutový souhrn ztrát je nahrazen přesnou evidencí. Každá položka ingest nese
   per-symbolový čítač zahozených ticků a hranice i konec okna štítku jsou **značky ve stejném uspořádaném toku**
   s vyhrazenou kapacitou (A0). Ztráta je tak lokalizována na konkrétní mezeru mezi dvěma přijatými ticky téhož
   symbolu.
3. **Štítek a příznaky počítá worker v paměti** a ukládá je v prioritním záznamu s digestem použitých ticků.
   Zahozený cestový řádek mezi workerem a writerem štítek nemění. Raw řádky slouží jen k auditu (A4, B).

Test výstupu C zůstává vyřazen (rev. 3, §C).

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
- **Každý hook** v produkčním kódu je obalen vlastním `try/except Exception`, který zahrnuje import, kopii hodnot
  i předání. Obsluha chyby pouze inkrementuje předem importovaný celočíselný čítač modulu, nevolá log, I/O ani nic,
  co může vyhodit výjimku. Výjimka hooku tak nikdy neopustí hook.

### A0. Vlákna, fronty, pořadí, důkaz úplnosti

**1. Příjem ticku: přímý hook v `market_stream._dispatch`.**
- Hook je na začátku funkce po validaci (`market_stream.py:82`), před výpočtem OBI a před `update_paper_positions`.
- `_dispatch` dostane volitelné parametry `src="unknown"` a `qty_present=None`. Volající je předají:
  - WS (`:234`): `src="binance_ws"`, `qty_present = ("B" in data and "A" in data)`, zjištěno **před** dosazením
    nul na `:238–239`;
  - REST (`:285`): `src="binance_rest"`, `qty_present = ("bidQty" in t and "askQty" in t)`, zjištěno před `:289`;
  - CoinGecko (`:353`): `src="coingecko"`, `qty_present=False`.
- Numerické hodnoty pro výpočet bota (`bid_qty`, `ask_qty` s nulami) se nemění.
- **Rozsah:** žurnál vidí jen ticky, které prošly validací na `:82` (REST navíc filtr na `:284`). Dřív zahozené
  zprávy pro žurnál neexistují. Jejich chybění pokryje pravidlo mezery > 5 s (A2, B).
- **Uvnitř `ingest`** pod jediným **lokálním** zámkem žurnálu (ne `_POSITION_LOCK`):
  1. čtení `mono_ns`, `wall_ns`;
  2. `seq += 1` (globální pořadí);
  3. pokud je ingest plný: `drops[sym] += 1`, `last_drop_mono[sym] = mono_ns` a návrat;
  4. jinak `append((seq, sym, mono_ns, wall_ns, bid, ask, bq, aq, qty_present, src, drops[sym]))`.
     Poslední pole `drops_before` je hodnota per-symbolového čítače zahozených ticků v okamžiku zařazení.
- Při `stopped` (§A5, E4) `ingest` okamžitě vrací, ještě před zámkem.
- Struktura je `collections.deque` chráněná tímtéž zámkem. Ticky mají kapacitu 20 000, **značky** mají vyhrazenou
  kapacitu 512 nad ní. Plný ingest ticků tak nikdy nezablokuje značku. Plná kapacita značek = `stopped`
  (`marker_overflow`).
- Žádné SQLite, log I/O ani smyčky přes cesty.

**2. Značky ve stejném toku.** `journal.mark(kind, sym, ref)` pod týmž zámkem přidělí `seq += 1` a přidá
`(seq, MARK, kind, sym, mono_ns, wall_ns, drops[sym], ref)`. Značka je tedy v toku **za** všemi ticky, které byly
zařazeny nebo zahozeny před ní. Druhy značek:
- `boundary`: hook rozhodnutí (A2), `ref` = id pokusu;
- `label_end`: worker ji vloží, když monotónní čas dosáhne `entry_mono + 60 s + 1 s` pro otevřenou cestu (A4);
- `flush`: pro expiraci cest a vypnutí.

**3. Pracovní vlákno** (jediný konzument toku a fronty událostí, kterou plní hooky A2–A4):
- raw ring per symbol, ořezávaný časem na 240 s, kapacita 6 000 ticků;
- per symbol drží:
  - `observed_since_mono` (první přijatý tick souvislého pozorování v tomto běhu);
  - `last_seen_drops` (hodnota `drops_before` posledního zpracovaného ticku);
  - **mezery se ztrátou**: když tick nese `drops_before > last_seen_drops`, ztracené ticky leží v otevřeném
    intervalu `(mono předchozího přijatého ticku, mono tohoto ticku)`. Interval se uloží do seznamu per symbol
    (ořez 240 s, max 1 000 položek);
  - `cap_evicted_until_mono` = mono posledního ticku vytlačeného kapacitou (ne časem);
  - `unusable_until_mono`: přetečení seznamu mezer nastaví hodnotu na `now + 240 s`; do té doby jsou všechna okna
    symbolu nepoužitelná.
- U značky porovná `drops` ze značky s `last_seen_drops`. Rozdíl > 0 znamená ztrátu v intervalu
  `(mono posledního přijatého ticku, mono značky]` a uloží se jako mezera.
- Zpracování značky `boundary` = **až všechny položky před ní v toku jsou zpracované**. To je přesná podmínka
  „čekání“ z R3 a nepotřebuje další tick symbolu.
- Aktualizuje cesty, expiruje je na časovači (i při tichu symbolu), počítá příznaky a štítek a hotové řádky posílá
  writeru.
- **Okno `[a, b]` symbolu je úplné**, když platí všechno:
  - `observed_since_mono ≤ a`;
  - `cap_evicted_until_mono < a`;
  - `unusable_until_mono ≤ b`;
  - žádná uložená mezera se ztrátou neprotíná `[a, b]`.

**4. Writer:** dávka 1× za 1 s, nejvýš 5 000 řádků. Prioritní fronta (pokusy, otevření, uzavření, štítky, stavy)
má kapacitu 4 096 a její ztráta = `stopped`. Cestová fronta má 50 000 řádků a zahazuje se dřív. Před **každou**
dávkou se kontroluje disk (A5).

**5. Hlídač** (samostatné lehké vlákno, kontrola každých 10 s):
- heartbeaty `worker_age_s` a `writer_age_s`; mez worker > 30 s, writer > 60 s = `stopped`;
- stav každých 60 s:
  - řádek `[DECISION_JOURNAL] ok=… lost_ingest=… lost_rows=… worker_age_s=… writer_age_s=… disk_skip=… stopped=…`;
  - řádek v tabulce `health` žurnálové DB;
  - atomicky přepsaný soubor `local_learning_storage/paper_decision_journal_status.json` s `pid`, `run_id`,
    čítači a `stopped_reason`;
- přechod do `stopped` zapíše **okamžitě** do všech tří míst. Systemd journal na serveru drží jen ~4 min, takže
  trvalým důkazem jsou DB a soubor.

**Limity:** nejvýš 64 aktivních cest (nad limit se pokus i otevření zapíší, cesta ne, `path_refused=capacity`),
zpráva ≤ 8 KiB, ukončení ≤ 2 s.

### A1. Kvalita ticku a OBI

- **Zdroje:** `binance_ws`, `binance_rest`, `coingecko`, `unknown`. Model B používá jen ticky `binance_ws`. Okno
  příznaku s tickem jiného zdroje je **smíšené**, což je ztrátový `NULL`.
- **Cena:** konečná, `bid > 0`, `ask ≥ bid`. Tick s `ask < bid` nebo nekonečnou hodnotou je `invalid` a do výpočtů
  nevstoupí. Nekladné ceny žurnál nevidí (A0).
- **OBI** (stejný vzorec jako `market_stream.py:85–88`, cenově vážený):
  `obi = (bid·bq − ask·aq) / (bid·bq + ask·aq)`.
  Počítá se jen při `qty_present`, konečných nezáporných množstvích a jmenovateli > 0. Jinak je to **přirozený**
  `NULL`, ne nula.

### A2. Rozhodnutí: jeden konečný záznam na vrácený kandidátský pokus

- **Hook:** `run_live_tick()` (`p0_8_plus_live_pipeline.py:263–365`).
- **Identita:** `run_id` + `attempt_seq`, `decision_id` = `signal.signal_id`, `decision_namespace`, u úspěchu přesné
  `result["trade_id"]`.
  - `duplicate_decision` se zapíše jako pokus a nezakládá cestu.
  - Vazba úspěšného pokusu na `trade_id` se zachová i při `path_refused`.
- **Fáze a stav:** `stage ∈ {router, quote, neural, probe, map, open}`, `status ∈ {pass, reject, error}`, `reason`.
  Logika ani výjimky pipeline se nemění. Hodnoty z neprovedeného stupně (např. zástupné nuly routeru při časném
  odmítnutí, `signal_router.py:176`) se ukládají jako `NULL` podle posledního skutečně provedeného stupně.
- **Čítače před vrácením kandidáta** (per symbol a minuta, v paměti workeru, zapisované s `health`): nedostatek
  svíček, výjimka generátoru, výjimka routeru (`p0_8_plus_shadow_evaluator.py:338/417`).
- **Hodnoty:** původní evaluace se zkopíruje **před** přiřazením výsledku revalidace (`:346`). Hodnoty po revalidaci
  se uloží zvlášť. Nevypočtené pole = `NULL`.
- **Důvod učení — vázaný na konkrétní volání:**
  - `run_live_tick` nastaví kolem `evaluate_symbol(symbol)` (`:295`) `contextvars.ContextVar` se sběrným seznamem
    pro toto volání a po návratu ho zruší.
  - `paper_source_learning.evaluate` volá jen centrální router uvnitř `evaluate_symbol` (`p0_8_plus_shadow_evaluator.py:348`),
    synchronně. Pasivní hook těsně před `return decision` (`paper_source_learning.py:444`) přidá do aktivního
    seznamu `(signal_id, policy_action_before_budget, budget_reason, allowed_final)`:
    - `policy_action_before_budget` ∈ {CONTROL, WARMUP, PROBE, ADAPTIVE, HOLD} z `decide` (`:327–334`);
    - `budget_reason` = výsledek `current_reason` z `:440`, včetně `allow`, nebo `not_checked` u zdroje mimo
      `PROBE_SOURCES`.
  - Bez aktivního seznamu (stínová smyčka `:443`) hook nic nedělá.
  - Pokus převezme záznam se shodným `signal_id` **jen z vlastního volání**, a to jednorázově. Výjimka v `evaluate`
    = `learning_not_recorded`.
  - Finální rozpočtová kontrola revalidace má vlastní důvod (`paper_probe_<reason>`, pipeline `:240–242`).
  - `LearningDecision`, tagy, uložená data ani počet čtení rozpočtu se **nemění**.
- **Kotace:**
  - **Kotace hranice** (modelová): poslední platný `binance_ws` tick symbolu se `seq ≤ boundary_seq` z ringu
    (`seq`, `src`, `mono`, bid, ask). Starší než 5 s v `t_b` = ztrátový `NULL` pro všechny příznaky na ní závislé.
  - **Vstupní `LastQuote`** z `:330` (bid, ask, price, `received_at_s`) se uloží jen auditně. Do modelu nevstupuje.
    Shoda cen s kotací hranice se jen vykáže.
  - **Evaluátorova kotace:** `CandidateEvaluation` nevrací bid ani ask. Uloží se jen `quote_source`
    (`live`/`synthetic`), ceny jsou `NULL`.
- **Hranice:**
  - U otevření je to okamžik **po úspěšné finální revalidaci a před `open_paper_position`**: `journal.mark("boundary",
    sym, attempt)`. `boundary_seq`, `t_b = boundary_mono`, `boundary_wall` jsou hodnoty značky.
  - U odmítnutých pokusů se značka vloží v okamžiku zpracování v `run_live_tick` (`boundary_kind=late`). Jejich
    příznaky jsou **jen auditní** a do B nevstupují.
- **Příznaky** (zmrazené; `m_b`, `bid_b`, `ask_b` = kotace hranice, `mid = (bid + ask) / 2`, okna se měří
  v monotónním čase a končí v `t_b`; každé okno musí být úplné podle A0, jinak ztrátový `NULL`):
  - `spread_bps = 1e4 × (ask_b − bid_b) / m_b`;
  - `ret_side_k` (k = 10, 30, 60 s) `= side_sign × 1e4 × (m_b / m_k − 1)`:
    - `m_k` = mid posledního platného `binance_ws` ticku s mono ≤ `t_b − k`;
    - úplnost se ověřuje na okně `[t_b − k − 5 s, t_b]`;
    - pokud je `m_k` starší než `t_b − k − 5 s`, jde o ztrátový `NULL`;
  - `vol_60s`, `vol_180s`:
    - 1s kbelíky `k = floor(mono_ns / 1e9)`; `K` = kbelík `t_b`;
    - okno kbelíků `[K − 59, K]`, resp. `[K − 179, K]`; kbelík `K` se staví jen z ticků se `seq ≤ boundary_seq`;
    - close kbelíku = mid posledního ticku v kbelíku;
    - log-výnosy jen mezi dvojicemi `(k − 1, k)`, kde jsou oba kbelíky neprázdné a v okně;
    - výběrová sd (dělitel n − 1) × 1e4;
    - minimum 30, resp. 90 dvojic. Při úplném okně a méně dvojicích jde o **přirozený** `NULL` (tichý trh).
      Při neúplném okně jde o ztrátový `NULL`;
  - `range_60s_bps = 1e4 × (max mid − min mid) / m_b` přes ticky s mono v `(t_b − 60 s, t_b]` a `seq ≤ boundary_seq`;
  - `ticks_60s` = počet platných `binance_ws` ticků v témž intervalu;
  - `obi_side = side_sign × obi` ticku kotace hranice (A1), jinak přirozený `NULL`;
  - `drift_since_signal_bps = side_sign × 1e4 × (m_b / signal.reference_price − 1)`;
  - `gross_expected_move_bps`, `uncertainty_buffer_bps` ze signálu;
  - kategorie `side`, `learning_source`, `regime`;
  - **zahřívání:** okno začínající před `observed_since_mono` je neúplné, tedy ztrátový `NULL`;
  - auditní pole (v modelu nejsou): `LastQuote`, `regime_confidence`, `signal.confidence`, `feature_snapshot` +
    verze, tagy politiky, `predicted_net_edge_bps`, `quote_source`, pokrytí `coverage_{10,60,180}s`;
  - u každého příznaku se ukládá `null_kind ∈ {none, natural, loss}`.

### A3. Parametry skutečně zaúčtovaného vstupu

Pasivní kopie skalárních hodnot **po úspěšném návratu `_require_paper_state_save()`** (`paper_trade_executor.py:2467`)
a před uvolněním téhož `_POSITION_LOCK`. Při `OSError` (vrácení vložení na `:2469`) se nic nekopíruje. Předání do
fronty proběhne hned po uvolnění zámku.

Kopírují se:
- `trade_id`, `symbol`, `side`, `learning_source`;
- `entry_price`, `entry_ts`, `tp`, **počáteční** `sl`, profil, `size_usd`;
- sazby nákladového kontraktu;
- **účinný** limit držení = `_effective_paper_hold_s(position)` (`:1209`), protože `max_hold_s` může být `None`;
- **dvojice hodin** `(time.monotonic_ns(), time.time_ns())` přečtená v témže místě. Převod:
  `entry_mono = snap_mono − (snap_wall − entry_ts_ns)`. Je-li `|snap_wall − entry_ts_ns| > 2 s` (krok hodin nebo
  zpoždění), převod je nejednoznačný, takže `start_lost=1` a štítek je `unknown`.

Worker spojuje otevření, případně dříve doručený close a výsledek pokusu v libovolném pořadí podle `trade_id`.

### A4. Cesta pozice (popisná) a štítek

- **Zpětný start** z ringu od `entry_mono`. `start_lost=1`, pokud okno `[entry_mono − 5 s, now]` není úplné (A0),
  nebo pokud je převod hodin nejednoznačný (A3).
- **Obsah cesty** (popis a audit):
  - raw ticky symbolu v `[entry_mono, entry_mono + 70 s]` (seq, časy, mid, bid, ask, src);
  - potom 1s kbelíky (OHLC mid, poslední bid/ask) do 900 s, nebo do skutečného close, je-li pozdější, nejvýš do
    účinného limitu držení;
  - první překročení ±5, 10, 15, 20, 30, 40 bps;
  - `exec_60s` = první platný `binance_ws` tick se `seq` přijatým po `entry + 60 s`, čekání nejvýš 5 s.
- **Štítek `fast_bad` počítá worker v paměti** při zpracování značky `label_end` pro tento `trade_id` (definice
  v §B). Do prioritního záznamu uloží:
  - štítek;
  - `label_ticks_n`, `seq_min`, `seq_max`;
  - `label_digest` = SHA-256 posloupnosti `(seq, mid)` použitých ticků;
  - příčinu případného `unknown`.
  Ztracené cestové řádky ve writeru štítek neovlivní. Offline kontrola: pokud uložené raw řádky intervalu mají
  stejný počet a digest, štítek se z nich přepočítá a musí se shodovat. Nesoulad je chyba implementace a štítek
  je `unknown`.
- **Uzavření:** pasivní hooky **u obou volajících** `_finalize_journal_close`, těsně před voláním:
  - nové uzavření `:3412` (po `prepare`, z `_commit_paper_close_result` ← `:2668` `TIMEOUT_NO_PRICE` / `:3706`)
    s `delivery="normal"`;
  - obnova po restartu `:3399` s `delivery="recovery"`.
  - Převezme se neměnný finanční výsledek z `entry`: `trade_id`, čas, cena, `exit_reason`, čisté P/L, `stage`.
  - Deduplikace finančního výsledku podle `trade_id`. Stav projekce v `closed_trades` a dokončení vedlejších účinků
    (`cache_done`) se ověřují offline zvlášť.
  - Hook má vlastní `try/except` podle §A. Jeho chyba nedojde k `_block_paper_state_on_close_error`. Injekce chyby
    se testuje v obou větvích (§E1).
  - Pád mezi trvalým zápisem close a předáním pokryje nezávislý seznam otevření (§B).
- **Posun stopu:** v místě přiřazení trailing (`:2823`) se ve **stejném zamčeném úseku** přečte starý `sl` přímo
  z `_POSITIONS[trade_id]`. Uloží se `(trade_id, mono, wall, old, new)` do lokální proměnné a předá se po uvolnění.
  Jen popisně.

### A5. Úložiště, ztráty, restart, zastavení

**Soubor:** `local_learning_storage/paper_decision_journal.sqlite`, cesta injektovatelná před inicializací. WAL,
`synchronous=NORMAL`, `journal_size_limit` 64 MiB, `wal_autocheckpoint` 1000. Interní celočíselné klíče.

**Rozpočet a disk:**
- Odhad: 300 cest/den × (≈ 700 raw ticků + ≈ 830 kbelíků) ≈ 0,46 mil. řádků/den. Za 50 dní + sběr před `T0`
  (≤ 10 dní) ≈ 28 mil. řádků.
- Konzervativní horní mez **512 B na řádek** včetně indexů. E2 ji změří. Pokud změřená hodnota mez překročí,
  zvýší se konstanta před aktivací.
- Před **každou** dávkou writer změří skutečnou velikost DB + `-wal` + `-shm` (`S`) a volno na svazku (`F`).
  `U = řádky_dávky × 512 B`. Dávka se zapíše, jen když:
  - `S + 2·U + 64 MiB ≤ 4 GiB`;
  - `F ≥ 6 GiB + 2·U + 64 MiB`.
  Jinak `disk_skip` a `stopped`.
- `-wal` > 256 MiB (blokovaný checkpoint) = `stopped` (`wal_blocked`).

**Zastavení je trvalé:**
- tabulka `control(stopped_reason, stopped_at)`;
- při startu procesu se `control` přečte. Při zapsaném důvodu nebo po `T_end + 2 h` (datum uložené v `control` při
  `T0`) se žurnál nespustí ani se zapnutým flagem;
- obnovení sběru = ruční samostatný krok (výmaz důvodu) s review;
- `stopped` zastaví ingest, pokusy, cesty i štítky. Writer dopíše zbytek prioritní fronty, pokud projde kontrola disku.

**Ztráty:**
- ingest: přesně per symbol a mezera (A0), uloženo s `run_id`;
- writer: zahozené cestové řádky se počítají per `(run_id, trade_id)` a uloží v prioritním záznamu cesty
  (`raw_rows_expected`, `raw_rows_dropped`);
- ztráta prioritní fronty = `stopped`;
- chybějící cesty a uzavření se dohledají offline proti nezávislému seznamu otevření (§B).

**Restart:**
- `runs(run_id, start)`;
- cesta `completed=0` až do atomického dokončení;
- po startu se osiřelé cesty označí `incomplete_crash` a jejich nepotvrzené štítky jsou `unknown`;
- žádné spojování přes restart;
- spořádané vypnutí = `partial_shutdown`.

## B. Předregistrace: filtr vstupu (jediný test)

**Jednotky:**
- `net_i = 100 × closed_trades.pnl_pct` v bps (kanonická projekce);
- WR podle kanonického `outcome`;
- USD = `closed_trades.pnl_usd`.

**Nezávislý seznam otevření** (pro TRAIN i TEST):
- sestaví se z `paper_close_journal.position` a otevřených pozic ve stavu PAPER (read-only snímky, vzor
  `paper_learning_budget.py:100`), deduplikace podle `trade_id`, jen tři zdroje `*_paper_probe_v2`;
- teprve k němu se připojí žurnál (snímek, štítek) a `closed_trades` (P/L);
- přehled tedy obsahuje i zcela chybějící snímky, karantény a `TIMEOUT_NO_PRICE` (vynechání projekce
  `paper_trade_executor.py:3349`).

**Dostupnost** (zveřejní se po dnech a zdrojích):
- `scoreable` = existuje snímek hranice, kotace hranice je `binance_ws` a žádný modelový příznak nemá
  `null_kind=loss`;
- `label_known` = štítek není `unknown`;
- `pnl_known` = projekce existuje v **konečném snímku** (níže).

**Štítek `fast_bad`** (počítá worker v paměti, A4): mid platných `binance_ws` ticků symbolu s mono
v `[entry_mono, entry_mono + 60 s]`, směrově od `entry_price`:
`r = side_sign × 1e4 × (mid / entry_price − 1)`.
- **1**, pokud existuje tick s `r ≤ −10,0` a žádný tick v celém intervalu nemá `r ≥ +5,0`;
- **0**, pokud existuje tick s `r ≥ +5,0` (v libovolném pořadí vůči −10), nebo se `−10,0` nedosáhne;
- **`unknown`**, pokud platí cokoli z tohoto:
  - `start_lost`;
  - okno `[entry_mono − 5 s, entry_mono + 60 s]` není úplné (A0), včetně ztráty zjištěné u značky `label_end`;
  - interval obsahuje tick jiného zdroje;
  - interval je prázdný, první tick má mono > `entry_mono + 5 s`, poslední tick má mono < `entry_mono + 55 s`, nebo
    je mezi sousedními ticky mezera > 5 s;
  - pád nebo vypnutí před zpracováním `label_end`;
  - offline nesoulad digestu (A4).
- Ztráta až po `entry_mono + 60 s` už potvrzený štítek nemění.

**Fitovací populace TRAIN** (jediná pro transformace, fit, minima tříd i práh):
- otevření z nezávislého seznamu s `entry_ts` v TRAIN, `scoreable=1` a `label_known`;
- projekce P/L **není** podmínkou fitu (štítek je z cesty).

**Modelové sloupce** (zmrazený výčet):
- spojité: `spread_bps`, `ret_side_10s`, `ret_side_30s`, `ret_side_60s`, `vol_60s`, `vol_180s`, `range_60s_bps`,
  `log1p(ticks_60s)`, `obi_side`, `drift_since_signal_bps`, `gross_expected_move_bps`, `uncertainty_buffer_bps`;
- kategorie (one-hot, reference v závorce): `side` (BUY), `learning_source` (`trend_cost_aware_paper_probe_v2`),
  `regime` (`BEAR_TREND`);
- přirozený `NULL` se smí imputovat **jen** u `obi_side`, `vol_60s` a `vol_180s`;
- `m_b` (`decision_mid`) je jen mezivýpočet.

**Model:**
- logistická regrese: průměr log-loss + `(1/(2·C·n))·‖w‖²`, `C = 1.0`, intercept bez penalizace;
- Newton–IRLS, ≤ 100 iterací, konvergence `max |Δw| < 1e-8` (včetně interceptu);
- při nekonvergenci, < 300 obchodů nebo < 60 v některé třídě TRAIN → `INSUFFICIENT_DATA`;
- **pořadí transformací:**
  1. slovník kategorií z TRAIN; nová kategorie v TEST = nulový one-hot + čítač;
  2. imputace tří povolených sloupců průměrem TRAIN + indikátor chybění (jen pro sloupce, kde v TRAIN něco chybělo);
  3. `log1p(ticks_60s)`;
  4. standardizace **všech spojitých sloupců** (ne indikátorů ani one-hot) průměrem a sd TRAIN s dělitelem n;
  5. sloupec s sd = 0 nebo zcela chybějící v TRAIN se vypustí a zapíše.
- **Skóre** = odhad `P(fast_bad = 1) = σ(b + w·x)`.
- **Práh:** nearest-rank 80. percentil skóre fitovací populace (`ceil(0,8·n)`-tý seřazený prvek). Vynechat, pokud
  skóre **> práh**. Skutečný podíl vynechaných v TEST se jen vykáže.
- **Výchozí akce při `scoreable=0` v TEST:** **ponechat**.

**Kalendář (UTC):**
- `T0` = 00:00 UTC dne po potvrzeném převzetí (§E4);
- TRAIN = `[T0, T0+21 d)`;
- mezera = celý den `[T0+21 d, T0+22 d)`;
- TEST = 28 celých UTC dní `[T0+22 d, T0+50 d)`, `T_end = T0+50 d`;
- zařazení podle `entry_ts`;
- **snímek před TEST** v `T0+22 d − 1 min`: read-only export fitovací populace (žurnál a nezávislý seznam), SHA-256
  uložen. Fit proběhne v mezeře jen z něj;
- **konečný snímek** v `T_end + 2 h`: read-only export (`mode=ro`, `query_only`) nezávislého seznamu, žurnálu a
  `closed_trades`, SHA-256 uložen. Projekce vzniklé později (i po obnově) se ignorují a vykážou. Pokud je takových
  TEST otevření > 2 %, výsledek je `INSUFFICIENT_DATA`.

**Hashe:**
- **před `T0`** SHA-256:
  - celého tohoto návrhu (A0–A5 a B);
  - nasazeného souboru `paper_decision_journal_v1.py` (příjem, značky, úplnost, příznaky, štítek);
  - kódu modelu a vyhodnocovacího skriptu;
  - uloží se do `_workspace/`;
- **po fitu a před TEST** zvlášť SHA-256 naučených transformací, sloupců, koeficientů a číselného prahu.

**Změna kohorty** (vstupní práh, nákladový kontrakt, strategie, flag nebo kód žurnálu):
- v TRAIN nebo v mezeře → nový `T0`;
- v TEST → `INSUFFICIENT_DATA`.

**Technické `stopped` bez změny flagu:**
- v TRAIN nebo v mezeře: po ručním obnovení sběru nový `T0`;
- v TEST: otevření v době zastavení mají `scoreable=0`, takže se ponechají. Pokud zastavení trvá souhrnně > 2 dny
  TEST, výsledek je `INSUFFICIENT_DATA`. Obnovení během TEST je zakázané.

**Primární metrika (TEST):**
- populace = všechna otevření nezávislého seznamu v TEST s `pnl_known`;
- `Δ = [Σ_i (keep_i ? net_i : 0) − Σ_i net_i] / N`, kde `keep_i` = skóre ≤ práh nebo `scoreable=0`;
- interval: párový bootstrap po celých UTC dnech (všechny symboly dne spolu, stejné dny pro obě politiky):
  - statistika: poměr součtů;
  - B = 2000, `numpy.random.default_rng(7)`, výběr 28 dní s vracením;
  - den bez obchodů vstupuje s nulou v čitateli i jmenovateli;
  - **percentily nearest-rank**: dolní = 50. a horní = 1950. nejmenší replika (`ceil(0,025·B)`, `ceil(0,975·B)`);
- zveřejní se všech 28 denních hodnot;
- citlivost: bootstrap 14 pevných dvoudenních bloků (den 1–2, 3–4, …). **Jen vykázaná, do verdiktu nevstupuje.**

**Sekundární metriky:**
- průměr ponechaných `Σ net_kept / N_kept` s intervalem ze stejných denních replik. Replika s `N_kept = 0` se
  vyřadí a počet se vykáže; vyřazení > 1 % replik = `INSUFFICIENT_DATA` pro `POSITIVE_PL`;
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

Hook v `update_paper_positions`, parametr volajícího, vstupy trendového exitu, zásah do `bot2/main.py` a změna
payloadu `price_tick`. V rev. 4 navíc odpadá modelové použití `LastQuote`, mapa důvodů s TTL a minutový souhrn
ztrát.

## E. Review kódu, nasazení, převzetí

1. **Testy** (jen `tmp_path`, cesta DB injektovaná před importem):
   - **vypnuto:** nulová DB, vlákna a odběry; shodné návraty, volání executoru, uložený PAPER stav a výjimky
     i při vyhozené výjimce v hooku;
   - **zapnuto:**
     - skutečný hash `trade_id`, opakovaný pokus;
     - close před návratem `opened` (zpětný start), `paper_state_save_failed`;
     - souběh producenta s hranicí: tick zařazený těsně před značkou, plný ingest těsně před značkou, ztráta
       posledního ticku před hranicí bez dalšího ticku symbolu;
     - ztráty `{100, 102, 105}` a `{100, 104, 105}` dávají různé mezery;
     - přetečení seznamu mezer → `unusable_until`;
     - tick ve stejné sekundě po hranici;
     - BUY/SELL na hranicích štítku, oba dotyky v obou pořadích, mezera > 5 s na začátku, konci i uvnitř, prázdný
       interval, pád před `label_end`;
     - zahozený cestový řádek ve writeru nemění štítek;
     - dva pokusy se stejným `signal_id` (první cooldown, druhý běžný `HOLD`) dostanou každý svůj důvod;
     - `TIMEOUT_NO_PRICE`, obnova již připraveného close (`_recover_paper_closes`), injekce chyby hooku close
       v obou větvích bez blokace;
     - nejednoznačný převod hodin (A3);
     - plná ingest, značková, prioritní i cestová fronta, selhání DB, tvrdý restart, tichý symbol, `stopped`,
       restart se zapnutým flagem po `stopped` a po `T_end + 2 h` (sběr se neobnoví);
   - **bypass** statický i za běhu (žádné vstupní, výstupní ani publikační primitivy);
   - **mutace** jen s behaviorálními testy.
2. **Měření před aktivací:**
   - latence `_dispatch` (p50/p99) na 10min přehrávce zaznamenaného toku ticků ×1 a ×3, proti základně
     s vypnutým flagem;
   - zastavený worker a writer, zahlcené fronty;
   - bajty na řádek a cestu (ověření meze 512 B), špička WAL, zablokovaný checkpoint.
3. **Ochrana runtime dat:**
   - `tests/conftest.py` + produkční cesta žurnálu (`-wal`, `-shm`, `-journal`);
   - SHA-256 a existence šesti chráněných souborů v Pythonu před testy i po nich. Hash se počítá **po blocích**
     (1 MiB), ne `read_bytes()`;
   - rozdíl = stop a hlášení.
4. **Nasazení a převzetí:**
   - **review** zahrnuje: instalované soubory (`market_stream.py`, `p0_8_plus_live_pipeline.py`,
     `paper_trade_executor.py`, `paper_source_learning.py`, nový modul), testy a `tests/conftest.py` a samostatně
     změny nasazovacího nástroje (allowlist souborů a klíčů v `deploy/research_eval/deploy_bot_files.sh:55`
     a `deploy_pinned.sh:38`, validátor flagu v `deploy_env_check.py:123`, instalace nového souboru);
   - **instalují se** jen instalované soubory s připnutými preimage a postimage z manifestu odvozeného ze
     skutečného diffu;
   - import z připnutého stromu;
   - **nový soubor:** ověřit nepřítomnost (včetně visícího symlinku) při preflightu i těsně před instalací;
     rollback odstraní jen vlastní ověřený postimage; výzkumná DB zůstává;
   - nasazení **vypnutého** kódu je oddělené od aktivace;
   - restart jen při nule otevřených pozic, **bez `ALLOW_OPEN_POSITIONS=1`**;
   - **převzetí:**
     - PAPER, oba REAL vypnuté, nová kohorta;
     - účinný flag ověřený u téhož `MainPID`: čte se jen jediný klíč z `/proc/<pid>/environ`, nic jiného
       z prostředí, a porovná se s `pid` ve stavovém souboru;
     - první řetězec pokus → `trade_id` → štítek → hook close → kanonický close s doloženou projekcí
       v `closed_trades` → `completed=1`;
     - přírůstek dat, ztráty a latence;
   - **důvody k vypnutí** (hlídač nastaví `stopped` okamžitě, flag se vypne řízeným restartem při nule pozic):
     - p99 `_dispatch` > základna + 5 ms za 10 min;
     - ztráta prioritní fronty nebo přetečení značek;
     - `disk_skip`, `wal_blocked`;
     - chyba hooku > 0/h;
     - `worker_age_s` > 30 nebo `writer_age_s` > 60;
   - do začátku TEST jen technická kvalita, žádný pohled na P/L podle příznaků.

## F. Mapování re-review R3 → rev. 4

| R3 | Kde |
|---|---|
| Úvod: transport vstupní kotace | A2 kotace hranice z ringu (`seq`, `src`), `LastQuote` jen audit |
| Úvod: souhrn ztrát nedokazuje úplnost | A0 `drops_before` per symbol, značky ve stejném toku s vyhrazenou kapacitou, mezery se ztrátou, definice úplného okna |
| Úvod: ztráta řádku mění štítek | A4 štítek v paměti workeru + digest, B `unknown` |
| 1 způsob doručení close, rozsah `try/except` | A4 hooky u obou volajících s `delivery`, §A obal celého hooku, E1 injekce v obou větvích |
| 2 místo `:2467`, `symbol`/`side`/`learning_source` | A3 |
| 3 přítomnost množství, rozsah `invalid` | A0 `qty_present` před dosazením nul, rozsah po validaci, A1 |
| 4 důvod učení vázaný na volání, `allow`, `HOLD` z `:334` | A2 `ContextVar` kolem `evaluate_symbol`, hook před `return`, jednorázové převzetí |
| 5 přesná podmínka čekání, ztráta posledního ticku | A0 značka `boundary` ve stejném toku |
| D1 start: hodiny, globální mezera `seq` | A3 dvojice hodin, A0 per-symbolové čítače |
| D1 trailing z `_POSITIONS[trade_id]` | A4 |
| D2 čítače před kandidátem, zástupné nuly | A2 |
| D3 evaluátor nevrací bid/ask | A2 jen `quote_source` |
| D3 vzorec OBI, výčet sloupců | A1, B modelové sloupce |
| D4 štítek, kvalita | B `unknown` včetně okrajů, prázdného intervalu, pádu |
| D4 model: populace, standardizace, IRLS, skóre | B |
| D4 intervaly, uzávěrka, mezera | B snímky, percentily, `N_kept = 0`, citlivost mimo verdikt |
| D5 horní mez DB a WAL | A5 512 B/řádek, kontrola `S`, `F`, `wal_blocked` |
| D5 ztráty po běhu, symbolu, stupni; přetečení | A0 mezery + `unusable_until`, A5 writer per `trade_id` |
| D5 chybějící cesty | B nezávislý seznam |
| E3 hash po blocích | E3 |
| Zmrazit: populace TRAIN/TEST, nezávislý seznam | B |
| Zmrazit: hash A0–A2 a kódu žurnálu | B hashe |
| Zmrazit: kohorta v mezeře, `stopped`, snímky | B |
| Provoz 1: kapacity, zdraví, `worker_age_s`, trvalé `stopped`, retence journalu | A0 kapacity a hlídač, A5 `control`, E4 |
| Provoz 2: review vs. instalace, allowlisty, `MainPID` | E4 |
