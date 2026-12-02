# Návrh: záznam stavu při rozhodnutí + 1s cesta PAPER pozic, s předregistrací filtru vstupu (rev. 8, 2026-12-02)

**Stav:** návrh k Codex re-review R8. Žádný kód není napsaný ani nasazený. Vyhodnocení měřicího okna proběhlo
2026-12-02 09:43 UTC (`KEEP_CURRENT`), podmínka „po okně“ je tedy splněná; implementace čeká jen na APPROVE.

**Změny rev. 8** (R7 `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r7.md`, mapování v §I):
1. **Bariéra přes zásobníky vláken** (`sys._current_frames()` a rozsahy řádků obalů) nahrazuje mapu
   `_INFLIGHT`. Zachytí i hook, jehož první instrukce selhala a obsluha ještě neproběhla. `_FAULT` se čte až po
   průchozí bariéře.
2. **Výjimka pro TRAIN zrušena.** Běh bez `clean` zneplatní i svá TRAIN data, takže B skončí
   `INSUFFICIENT_DATA`.
3. **Uzavření běhu** i při `period_end` za běžícího bota a při každém `stopped`. Výsledek je `end_kind`
   `clean` nebo `fault`.
4. **Export ze zmrazených snímků:**
   - JSON se zkopíruje, obě SQLite se zálohují jednokrokovým backup API;
   - `pnl_known` = projekce ve snímku cache, `created_at` se nepoužívá;
   - opakování čtou jen z kopií.
5. **Důkaz pokrytí má podmínky:**
   - sledovač probíhajících otevření (žádné otevření s časem před hranicí nesmí běžet při snímku);
   - žádný restart hostitele od začátku období;
   - jediné místo otevření.
6. NIT: `timeout_no_price` před `quarantine`; spojení v A3; formulace meze 5 ms.

**Změny rev. 7** (mapa `_INFLIGHT`, výjimka TRAIN a `created_at` z bodů 3 a 4 jsou v rev. 8 nahrazené; R6 `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r6.md`, mapování v §H):
1. **První položka symbolu** bez předchůdce, která nese ztrátu, posune `invalid_before_mono` na svůj čas
   **včetně** (předchůdce = −∞).
2. **Štítek pro všechny polohy kotvy:** počítá se na společném jádru `[m1, m0 + 60 s]`. Dotykový tick v pásmech
   `[m0, m1)` nebo `(m0 + 60 s, m1 + 60 s]` dává `anchor_ambiguous`.
3. **Neurčitý konec běhu = pravidlo `_FAULT`.** Běh bez `end_kind='clean'` je při exportu celý neplatný.
   - `clean` vzniká až po uzavření příjmu, doběhnutí rozpracovaných hooků (mapa `_INFLIGHT`) a trvalém
     vypořádání chyby.
   - Snímek TRAIN dokládá vypořádání řádkem `health`.
4. **Export bez dvou průchodů:**
   - populace = sjednocení tří zdrojů v pořadí JSON → close žurnál → `closed_trades` (důkaz pokrytí z pořadí
     zápisů executoru);
   - `pnl_known` jen z projekce v **jediné** čtecí transakci `closed_trades` s `created_at` ≤ pevné uzávěrky;
   - `no_projection` je jeho doplněk.
5. **Všichni producenti na cestě bota** (`ingest`, `mark`, události) berou zámek s mezí 5 ms.

**Změny rev. 6** (R5 `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r5.md`, mapování v §G):
1. Úplnost přes **monotónní** `invalid_before_mono` s ostrou nerovností. Jakákoli chyba hooku nebo timeout zámku
   **zneplatní celý běh** pro B, protože pořadí chyby vůči značkám nelze doložit.
2. Štítek ze **průběžného souhrnu** workeru (dotyky, pokrytí, digest), nezávisle na archivaci raw dat. Raw segmenty
   jsou rozdělené na části s mezí bajtů. `raw0` začíná v `entry_m0 − 5 s`.
3. Štítek se počítá pro obě polohy kotvy (`m0`, `m1`). Při rozdílu je `unknown`. (V rev. 7 nahrazeno jádrem
   a pásmy kotvy.)
4. Značka `boundary` nese neměnné skaláry signálu.
5. **Konečný export = dva po sobě jdoucí shodné průchody** všemi třemi zdroji. (V rev. 7 nahrazeno, viz výše.)
6. **Neurčitý konec běhu** (bez čistého ukončení) ponechá žurnál zastavený do ručního rozhodnutí. Stav před převzetím
   je časově omezený a `T0`/`T_end` se zapisují jednorázově.
7. Mez čekání na zámek v `_dispatch`.

**Historie revizí** (všechna review CHANGES_REQUIRED):
- rev. 2: review `_workspace/2026-12-01_codex_review_decision_state_path_journal_design.md`;
- rev. 3: `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r2.md`;
- rev. 4: `_workspace/2026-12-01_codex_rereview_decision_state_path_journal_r3.md`;
- rev. 5: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r4.md`. Mapování R4 je v §F;
- rev. 6: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r5.md`. Mapování R5 je v §G;
- rev. 7: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r6.md`. Mapování R6 je v §H;
- rev. 8: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r7.md`. Mapování R7 je v §I.

**Změny rev. 5** (zachované v rev. 6):
1. **Úplnost:** mezery se ztrátou jsou **uzavřené** intervaly (v rev. 6 doplněno monotónní `invalid_before_mono`).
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
- **Bariéra hooků přes zásobníky vláken** (nahrazuje mapu `_INFLIGHT` z rev. 7, jejíž první zápis mohl selhat
  dřív, než se hook zaregistroval):
  - každý obal hooku je ve zdrojovém kódu ohraničen komentáři `# DJ_HOOK_BEGIN` / `# DJ_HOOK_END`. Při aktivaci
    žurnál přes `inspect.getsourcelines` určí pro každou hookovanou funkci (`co_filename`, `co_firstlineno`)
    rozsahy řádků obalů včetně obsluhy `except`. Celé tělo funkcí nového modulu se počítá jako obal. Nejde-li
    rozsahy určit, žurnál se neaktivuje;
  - **bariéra** = snímek `sys._current_frames()` (CPython 3.12.3 na serveru). Projdou se zásobníky všech vláken
    kromě vlastních vláken žurnálu. Bariéra **projde**, jen když žádný rámec neleží v rozsahu obalu (podle
    `f_code` a `f_lineno`);
  - hook, který výjimku už vyhodil a obsluhu ještě nedokončil, stále běží v rámci obalu (instrukce výjimky
    i obsluhy leží v rozsahu), takže ho bariéra zachytí. Platí to i pro selhání úplně první instrukce obalu;
  - `_FAULT` se čte **až po** průchozí bariéře. Každý hook, který začal před bariérou a obal opustil, má případnou
    chybu už zapsanou;
  - na horké cestě to nestojí nic. Bariéru volá jen hlídač (A0 bod 6) a uzavření běhu (A5);
  - E1 pozastaví producenta přímo mezi vyhozením výjimky a `_FAULT` (vložená čekací událost v obsluze testovací
    verze) a ověří, že bariéra neprojde.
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
- **Předvázání:** při aktivaci se do modulové proměnné `market_stream` uloží odkaz na `journal.ingest`. Horká cesta
  nic neimportuje. Hook je jen `if _J is not None: _J(sym, bid, ask, bq, aq, qty_present, src)` v obalu §A.
- **Zámek s mezí pro všechny producenty na cestě bota:** `ingest`, `mark` (včetně `boundary` těsně před
  `open_paper_position`) i vložení události (A0 bod 3) berou zámek jen přes `lock.acquire(timeout=0.005)`.
  - Při vypršení → `_FAULT` a `stopped` a hook se vrátí. `_dispatch` i pipeline pokračují beze změny, volání
    executoru proběhne právě jednou.
  - Nastavený timeout je 5 ms na jedno volání hooku. Skutečnou dobu návratu ovlivňuje plánovač, měří ji E2.
  - Blokující `acquire` smí použít jen vlastní vlákna žurnálu a jeho ukončení.
- **Jakákoli výjimka** v hooku nebo v `ingest` (před zámkem i pod ním) a timeout zámku → obal (§A): `_FAULT = True`
  a `stopped`. Pořadí chyby vůči značkám nelze obecně doložit (producent může být přerušen před nastavením
  příznaku). Proto `_FAULT` zapíše do `runs.fault_at` a **celý běh je pro B neplatný**: všechny jeho snímky mají
  `scoreable=0` a štítky `unknown`, i ty dříve potvrzené. Uplatní se při exportu. V TRAIN to znamená nový `T0`
  (§B, zastavení), v TEST platí pravidlo zastavení. E1 testuje, že chyba nenastává.
- Struktura `collections.deque` chráněná tímtéž zámkem. Kapacity: ticky 20 000, **značky** navíc vyhrazených 512.
  Přetečení značek = `stopped` (`marker_overflow`).

**2. Značky ve stejném toku.** `journal.mark(kind, sym, ref)` pod týmž zámkem přidělí `seq += 1` a přidá
`(seq, MARK, kind, sym, mono_ns, wall_ns, drops[sym], ref)`. Druhy:
- `boundary`: hook rozhodnutí (A2), `ref` = `run_id + attempt_seq` a neměnné skaláry potřebné k okamžitému výpočtu
  příznaků: `side_sign`, `signal.reference_price`, `signal_id`, `learning_source`, `regime`,
  `gross_expected_move_bps`, `uncertainty_buffer_bps`. Kopie skalárů je konstantní práce. Událost pokusu, která
  dorazí po značce, se se zmrazenými příznaky jen spojí podle `ref`;
- `label_end`: vloží ji worker, když monotónní čas dosáhne `entry_m1 + 61 s` pro sledovanou pozici;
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
  - **`invalid_before_mono`** = okamžik, před kterým (včetně) už worker nemůže doložit raw ticky ani evidenci ztrát.
    Aktualizuje se **jen přes `max`**, takže nikdy neklesne:
    - **první zpracovaná položka symbolu** (tick i značka) nemá předchůdce. Ten se bere jako `−∞`:
      - nese-li `drops > 0`, ztráta leží v `(−∞, mono]`, tedy `max(·, mono)`. Okno začínající v `mono` je
        neúplné;
      - jinak `max(·, mono − 1 ns)`. Je-li první položkou tick, ten sám je platný;
      - pozdější první tick po úvodní značce hodnotu nikdy nesníží (vše jen přes `max`);
    - při ořezu ringu (časem i kapacitou) `max(·, mono odstraněného ticku)`. Ořez uprostřed skupiny se shodným
      `mono_ns` tak vyloučí celou skupinu;
    - mezery starší než `invalid_before_mono` se smí odstranit;
    - přetečení seznamu mezer: `max(·, mono aktuální položky)`.
- **Okno `[a, b]` je úplné**, když platí všechno:
  - `a > invalid_before_mono` (ostře) v okamžiku výpočtu;
  - žádná mezera se ztrátou neprotíná `[a, b]` (uzavřené intervaly);
  - všechny položky toku až po příslušnou značku jsou zpracované;
  - běh nemá `_FAULT`.
- **Zmrazení na hranici:** při zpracování značky `boundary` worker okamžitě spočítá a zmrazí příznaky A2 pod
  `run_id + attempt_seq`, včetně digestu vstupů.
  - Pozdější výsledek pokusu se s nimi spojí podle `ref = (run_id, attempt_seq)`.
  - Cesta a štítek se váží na `trade_id` jen z úspěšného `opened` téhož pokusu. Odmítnutá duplicita se stejným
    `trade_id` zůstane jen pokusem.
  Žádný pozdější tick ani pozdější ořez ringu je nemůže změnit.
- **Aktivní štítek = průběžný souhrn**, ne seznam ticků. Když dorazí otevření (A3), worker:
  1. ověří `entry_m0 − 5 s > invalid_before_mono` a úplnost začátku `[entry_m0 − 5 s, now]`;
  2. projde ticky ringu od `entry_m0 − 5 s` a založí souhrn:
     - příznaky dotyku ≤ −10 a ≥ +5 v **jádru** `[m1, m0 + 60 s]`;
     - příznak `ambiguous_touch`, pokud dotykový tick (kterýkoli z obou směrů) leží v `[m0, m1)` nebo
       `(m0 + 60 s, m1 + 60 s]` (§B štítek);
     - počet ticků, první a poslední mono, největší mezera, množina zdrojů a průběžný `label_digest`;
  3. každý další tick symbolu do `label_end` souhrn aktualizuje v konstantním čase;
  4. každá nová mezera se ztrátou, která protne okno štítku, nastaví v souhrnu trvalý příznak ztráty.
  Pozdější ořez ringu ani archivace raw dat souhrn neovlivní.
- **Konzervativnost:** ztráta po `entry_m1 + 60 s`, ale před značkou `label_end` (interval
  `[poslední tick, značka]`), může štítek zbytečně označit `unknown`. To je přijaté. Četnost takových případů se
  vykáže.

**5. Writer:** dávka 1× za 1 s, nejvýš 500 řádků a **2 MiB dat**. Prioritní fronta (pokusy, otevření, uzavření,
štítky, stavy) má kapacitu 4 096 a její ztráta = `stopped`. Cestová fronta (části segmentů, A4) má mez **64 MiB**
a 2 000 položek a zahazuje se dřív. Každé zahození části zapíše do prioritní fronty poznámku
`(trade_id, segment, part, dropped)`. Před **každou** dávkou proběhne kontrola disku (A5).

**Paměť cest:** raw buffer jedné cesty má mez 1 MiB, všech cest dohromady 64 MiB. Nad mez se raw data cesty dál
nearchivují (`raw_truncated` v prioritním záznamu). Štítek ani příznaky to neovlivní.

**6. Hlídač** (samostatné vlákno, kontrola každých 10 s):
- `worker_age_s`, `writer_age_s` (heartbeat) a **`worker_lag_s`** = stáří nejstarší nezpracované položky toku
  a fronty událostí (čte se pod zámkem jen `deque[0]`);
- meze: `worker_age_s > 30`, `worker_lag_s > 30`, `writer_age_s > 60` → `stopped`;
- **časové meze:** hlídač každých 60 s znovu čte `control`:
  - před převzetím je fáze `pre_t0` s `activation_deadline` = aktivace + 7 dní. Bez potvrzeného převzetí do té doby
    → `stopped` (`no_takeover`);
  - převzetí zapíše **jednorázově** (zápis selže, pokud hodnoty už existují) `T0` a `T_end` samostatným CLI krokem.
    Běžící hlídač je převezme při dalším čtení;
  - v `T_end + 2 h` provede **uzavření běhu** (A5) s `end_reason='period_end'`, i když bot dál běží. Výsledek je
    `end_kind='clean'` nebo `'fault'`, potom `stopped` (`period_end`);
- stav každých 60 s: řádek `[DECISION_JOURNAL] …`, řádek v tabulce `health` a atomicky přepsaný
  `local_learning_storage/paper_decision_journal_status.json` (`pid`, `run_id`, čítače, `stopped_reason`);
  - **bariérový záznam** (řádek `health` i status JSON) obsahuje:
    - `wall`, `mono`, `pid`, `run_id`;
    - `barrier_ok` (A0 bariéra), stav `_FAULT` a `_PENDING_FAULT` přečtený **po** bariéře;
    - `worker_lag_s`, `stopped`;
    - `oldest_pending_boundary_wall` (sledovač otevření níže);
  - status JSON se zapisuje i po `stopped`, dokud proces běží;
- **sledovač probíhajících otevření** (aktivní při zapnutém flagu i po `stopped`, protože je nezávislý na toku):
  - hook značky `boundary` (před kotvou A3) vloží `pending[(run_id, attempt_seq)] = time.time()`. Hodnota je
    ≤ pozdějšímu `entry_wall`;
  - hook výsledku pokusu (po návratu `open_paper_position`, i při výjimce: hook stojí ve větvi `finally`, kterou
    obal neovlivní) položku odstraní;
  - vlastní malý zámek s mezí 5 ms. Chyba nebo timeout → `_PENDING_FAULT = True` (důkaz úplnosti populace pak
    chybí, §B);
  - položka, jejíž odstranění selhalo, zůstane navždy. To je konzervativní;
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
- **`features_input_digest`** = SHA-256 nad UTF-8 řádky `f"{seq},{mono_ns},{src},{bid!r},{ask!r},{bq!r},{aq!r},{qp}\n"`,
  kde `qp` je `1`, `0`, nebo `n` pro `None`,
  všech ticků symbolu s mono v `[t_b − 185 s, t_b]` a `seq ≤ boundary_seq`, ve vzestupném pořadí `seq`.

### A3. Parametry skutečně zaúčtovaného vstupu a kotva času

**Kotva vstupu** (pipeline `:349`): místo `time.time()` jako argumentu se v těsné posloupnosti přečte `m0 =
time.monotonic_ns()`, `entry_wall = time.time()`, `m1 = time.monotonic_ns()` a executoru se předá **totéž**
`entry_wall`. Hodnota předaná executoru se tím nemění, jen se pojmenuje. Kotva `(m0, m1, entry_wall)` se váže
na `run_id + attempt_seq` a odešle se až s výsledkem pokusu.
- skutečný okamžik odečtu `e` leží kdekoli v `[m0, m1]`.
  - Každé okno `[e, e + 60 s]` obsahuje celé jádro `[m1, m0 + 60 s]`. Navíc nanejvýš části pásem `[m0, m1)`
    a `(m0 + 60 s, m1 + 60 s]`.
  - Neleží-li v pásmech žádný dotykový tick, má každá poloha stejnou množinu dotyků a štítek je jednoznačný.
  - Jinak `unknown` (`anchor_ambiguous`, §B);
- `entry_mono` pro cestu a popis = `m1`;
- `m1 − m0 > 50 ms` = nejistá kotva, tedy `start_lost=1` a štítek `unknown`;
- kotva je potvrzená, jen pokud uložená pozice má `entry_ts == entry_wall` přesně (A3 kopie). Jinak `unknown`;
- `entry_wall = time.time()` a volání executoru jsou **mimo** obal hooku. Selhání monotónního odečtu (v obalu §A)
  jen znamená chybějící kotvu (`unknown`). Volání `open_paper_position` proběhne právě jednou.

**Kopie po uložení:** pasivní kopie skalárních hodnot **po úspěšném návratu `_require_paper_state_save()`**
(`paper_trade_executor.py:2467`), stále pod `_POSITION_LOCK`. Při `OSError` (`:2469`) se nic nekopíruje. Předání
proběhne po uvolnění zámku. Kopírují se:
- `trade_id`, `symbol`, `side`, `learning_source`;
- `entry_price`, `entry_ts`, `tp`, **počáteční** `sl`, profil, `size_usd`;
- sazby nákladového kontraktu;
- skaláry potřebné pro `_effective_paper_hold_s` (`training_bucket`, `bucket`, `explore_bucket`, `paper_source`,
  `mode`, `max_hold_s`, `timeout_s`). Účinný limit se vypočte až **po uvolnění zámku** stejnou funkcí (`:1209`) nad
  kopií, protože funkce loguje.

Worker spojuje kotvu a výsledek pokusu podle `ref = (run_id, attempt_seq)`. Otevření (A3 kopie), close a cestu
spojuje podle `trade_id` jen z úspěšného `opened` téhož pokusu, v libovolném pořadí příchodu.

### A4. Cesta pozice (popisná) a štítek

- **Zpětný start** z ringu od `entry_m0 − 5 s`. `start_lost=1` při neúplném začátku (A0) nebo nepotvrzené kotvě (A3).
- **Segmenty cesty**, rozdělené na **části** po nejvýš 4 096 prvcích (≤ 135 KB před kompresí). Každá část je jeden
  řádek s blokem `zlib` (úroveň 6) nad polem struktur `<Q q d d B>` (`seq`, `mono_ns`, `bid`, `ask`, `src_code`):
  - `raw0`: raw ticky symbolu v `[entry_m0 − 5 s, entry_m1 + 70 s]` (předvstupní úsek kvůli offline kontrole
    pokrytí);
  - `buckets`: 1s kbelíky `<i d d d d d d>` (index, OHLC mid, poslední bid, ask) od 70 s do 300 s;
  - `buckets10`: 10s kbelíky od 300 s do skutečného close, nejvýš do účinného limitu držení;
  - každá část nese pořadí, počet prvků, `seq_min`, `seq_max` a SHA-256 nekomprimovaného obsahu. Prioritní záznam
    cesty nese seznam očekávaných částí;
  - první překročení ±5, 10, 15, 20, 30, 40 bps a `exec_60s` (první platný `binance_ws` tick se `seq` přijatým po
    `entry + 60 s`, čekání ≤ 5 s) jsou v prioritním záznamu cesty.
- **Štítek `fast_bad`** počítá worker v paměti při zpracování `label_end` (definice v §B). Do prioritního záznamu
  uloží štítek, `label_ticks_n`, `seq_min`, `seq_max`, `label_digest` a příčinu případného `unknown`.
  - `label_digest` = SHA-256 nad UTF-8 řádky `f"{seq},{mono_ns},{src},{bid!r},{ask!r}\n"` použitých ticků ve
    vzestupném `seq`.
- **Offline kontrola štítku:**
  - část `raw0` chybí **s doloženou příčinou** (poznámka o zahození ve writeru nebo `raw_truncated`) → „přehrání
    nedostupné“; potvrzený štítek workeru platí;
  - část chybí **bez doložené příčiny**, má neplatný SHA-256 nebo nesouhlasí počet → `unknown`;
  - všechny části `raw0` jsou uložené → přepočet štítku (jádro a pásma kotvy, §B) a pokrytí od `entry_m0 − 5 s` musí
    dát stejný počet, digest i štítek. Rozpor je chyba implementace, štítek je `unknown`.
- **Uzavření:** pasivní hooky **u obou volajících** `_finalize_journal_close`, těsně před voláním, s obalem §A:
  - nové uzavření `:3412` (po úspěšném `prepare`; z `_commit_paper_close_result` ← `:2668` `TIMEOUT_NO_PRICE`
    a `:3706`), `delivery="normal"`;
  - obnova po restartu `:3399`, `delivery="recovery"`.
  - Převezme se neměnný finanční výsledek z `entry`: `trade_id`, čas, cena, `exit_reason`, čisté P/L, `stage`.
  - Deduplikace finančního výsledku podle `trade_id`.
  - Offline se zvlášť ověří dokončení fáze podle close žurnálu (`paper_close_journal.stage == 'done'`, tedy
    finalizátor došel k `finish_effects`; karanténa smí dávku účinků přeskočit a chyby bridge či outboxu zůstávají
    uvnitř obsluhy) a existence projekce (skutečný řádek v `closed_trades`, rozhodující pro B). `cache_done` se jako důkaz projekce **nepoužívá**, protože může být
    1 i při záměrném přeskočení projekce (`:3349`).
- **Posun stopu:** v místě přiřazení trailing (`:2823`) se ve stejném zamčeném úseku přečte starý `sl`
  z `_POSITIONS[trade_id]`. `(trade_id, mono, wall, old, new)` se předá po uvolnění. Jen popisně.

### A5. Úložiště, ztráty, restart, zastavení

**Soubor:** `local_learning_storage/paper_decision_journal.sqlite`, cesta injektovatelná před inicializací. WAL,
`synchronous=NORMAL`, `journal_size_limit` 64 MiB, `wal_autocheckpoint` 1000. Interní celočíselné klíče.

**Objem** (řádek na pokus, otevření, close a segment; žádný řádek na tick):
- cesta: `raw0` ≈ 750 ticků × 33 B ≈ 25 KB před kompresí, kbelíky ≈ 230 × 52 B + ≤ 60 × 52 B ≈ 15 KB. Horní mez
  raw dat jedné cesty je 1 MiB (paměťová mez A0), jedné části 135 KB;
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
- E2 změří špičkový přírůstek DB + WAL + SHM ve dvou nejhorších případech: dávka 2 MiB velkých částí a dávka
  500 malých řádků měnících různé stránky indexů, obojí při téměř plném WAL (těsně pod 256 MiB) a s checkpointem.
  Pokud špička překročí `4·U + 256 MiB`, koeficient se zvýší před aktivací.

**Trvalé zastavení:**
- **značka mimo DB:** `local_learning_storage/paper_decision_journal.STOPPED`, vytvořená `os.open(O_CREAT|O_EXCL|O_WRONLY)`
  s krátkým textem důvodu (při plném disku zůstane aspoň prázdný soubor), pak `fsync` souboru a `fsync`
  adresáře. Zapisuje se **první**;
- pak tabulka `control(phase, T0, T_end, activation_deadline, stopped_reason, stopped_at)`;
- **běh se trvale označí jako neukončený ještě před příjmem prvního ticku:** `runs(run_id, start, end_kind=NULL)`
  s `synchronous=FULL` pro tento zápis;
- **uzavření běhu** (při SIGTERM ≤ 2 s, při `period_end` v `T_end + 2 h` za běžícího bota a při každém přechodu
  do `stopped`):
  1. nastaví `stopped` (producenti toku se vrátí před zámkem);
  2. vlákno uzavření vezme zámek (blokující, ≤ 0,5 s) a nastaví `closed = True`. Producenti kontrolují `closed`
     pod zámkem a nic dalšího nepřidají;
  3. opakuje bariéru (§A) až do průchodu (≤ 0,5 s);
  4. worker zpracuje zbytek toku a writer zapíše prioritní frontu;
  5. potom přečte `_FAULT`. Při `_FAULT` zapíše `fault_at` a `end_kind='fault'`, jinak `end_kind='clean'`, spolu
     s `end_reason` a seznamem probíhajících otevření (`synchronous=FULL`).
  - Vypršení kroku 2 nebo 3 nebo selhání kroku 4 → `end_kind='fault'`.
  - Jen `clean` znamená trvale vyloučenou chybu.
  - Při `stopped` z technického důvodu (disk, WAL, hlídač) se uzavře tok. Sledovač otevření a status JSON běží
    dál (A0 bod 6);
- **export:** běh s `end_kind ≠ 'clean'` (`NULL` po pádu, zabití nebo výpadku, nebo `'fault'`) se posuzuje
  **pravidlem `_FAULT` pro celý `run_id`, včetně jeho TRAIN dat**. Platnost TRAIN se tedy konečně rozhoduje až
  v konečném exportu;
- **při startu procesu** se žurnál nespustí ani se zapnutým flagem, pokud:
  - existuje značka `STOPPED`;
  - `control` obsahuje důvod;
  - `control` nelze přečíst, nebo je v rozporu se značkou či status souborem;
  - fáze je `pre_t0` po `activation_deadline`, nebo je po `T_end + 2 h`;
  - **předchozí běh nemá `end_kind`** (pád, zabití, výpadek, nebo pád mezi `stopped` v paměti a značkou). Takový
    konec nelze odlišit od technického zastavení, proto žurnál zůstane zastavený (`unclean_previous_run`) do ručního
    rozhodnutí podle §B;
- obnovení sběru = ruční samostatný krok (smazání značky, důvodu, potvrzení neukončeného běhu) s review;
- `stopped` zastaví ingest, pokusy, cesty i štítky. Writer dopíše zbytek prioritní fronty, pokud projde kontrola
  disku.

**Ztráty:**
- ingest: přesně per symbol a uzavřená mezera (A0), s `run_id`;
- writer: zahozené segmenty per `(run_id, trade_id, segment)` v prioritním záznamu cesty;
- ztráta prioritní fronty nebo fronty událostí = `stopped`;
- chybějící cesty a uzavření se dohledají offline proti nezávislému seznamu otevření (§B).

**Restart:**
- `runs(run_id, start, end_kind, fault_at)`;
- cesta `completed=0` až do atomického dokončení;
- po čistém restartu se osiřelé cesty označí `partial_shutdown` a jejich nepotvrzené štítky a nezmrazené snímky jsou
  `unknown` / `scoreable=0`;
- po ručně potvrzeném nečistém restartu: celý předchozí běh `incomplete_crash` (pravidlo `_FAULT`);
- žádné spojování přes restart.

## B. Předregistrace: filtr vstupu (jediný test)

**Jednotky:**
- `net_i = 100 × closed_trades.pnl_pct` v bps (kanonická projekce);
- WR podle kanonického `outcome`;
- USD = `closed_trades.pnl_usd`.

**Zdroje** (přesný seznam, `paper_learning_budget.py:19–20`): `trend_cost_aware_paper_probe_v2`,
`volatility_breakout_paper_probe_v2`, `sideways_mean_reversion_paper_probe_v2`. Shoda s nasazeným kódem se ověří
před `T0` a je součástí hashe.

**Nezávislý seznam otevření** (TRAIN i TEST). Zdroje jsou ve třech úložištích:
- otevřené pozice `data/paper_open_positions.json` (`paper_trade_executor.py:189`);
- close žurnál `data/paper_open_positions.closes.sqlite` (`:3339`);
- `closed_trades` v `cache.sqlite`.

Společný atomický snímek všech tří bez zastavení bota neexistuje. Rev. 8 proto zmrazí každý zdroj samostatně
**konzistentním snímkem** v pevném pořadí a každý údaj odvodí z jediného snímku.

- **Pořízení snímků** v čase `t_snap ≥` uzávěrky, v tomto pořadí:
  1. JSON: jedno čtení souboru nahrazovaného atomicky přes `os.replace` a uložení kopie bajtů;
  2. close žurnál: `sqlite3` backup API (`src.backup(dst, pages=-1)`, jeden krok), zdroj otevřený `mode=ro`
     s `query_only`, cíl je nový soubor mimo produkční adresáře;
  3. `cache.sqlite` stejným způsobem.
  - Obě DB běží v režimu `journal_mode=delete` (ověřeno read-only 2026-12-02: cache 20,8 MB, close žurnál
    58,9 MB). Jednokrokový backup drží sdílený zámek jen po dobu kopie. E2 změří jeho délku na dvojnásobné
    velikosti souborů a souběžný close musí doběhnout v limitech `busy_timeout` (cache 2 s, close žurnál 10 s).
    Kopie delší než 0,5 s v E2 = před aktivací přejít na jiný způsob snímku a nechat ho znovu posoudit;
  - okamžik uzávěrky P/L = začátek čtecí transakce backupu `cache.sqlite` (zaznamená se). Do uzávěrky patří
    přesně projekce potvrzené před ní;
  - uloží se kopie, jejich SHA-256 a časy. **Všechna další čtení a opakování vyhodnocení čtou jen z kopií.**
  - Selhání pořízení: celé pořadí se opakuje po 60 s, nejvýš 10× (pravidlo předem pevné, nezávislé na datech).
    Jinak `INSUFFICIENT_DATA`.
  - Vlastní export, ne `read_entries()` (filtr na jeden den, limit 1 001).
- **Populace = sjednocení `trade_id`** se `entry_ts` v období ze tří snímků (jen tři zdroje, deduplikace podle
  `trade_id`).
- **Důkaz pokrytí** (z pořadí zápisů executoru, ověřuje E1):
  - otevření je v JSON od úspěšného `_require_paper_state_save()` (`:2467`), ještě před návratem;
  - close nejdřív commitne `prepare` do close žurnálu (`:3411`), pak zapíše projekci (`:3366`) a teprve potom
    odebere pozici z JSON (`:3368–3370`);
  - close žurnál řádky nemaže (`paper_close_journal.py` nemá `DELETE`).
  - Otevření s `entry_ts` < `T_end`, jehož volání executoru **už skončilo**, je proto v čase snímku JSON buď
    v JSON, nebo už v close žurnálu, kde zůstane i v jeho pozdějším snímku.
- **Podmínky platnosti důkazu** (jinak je úplnost populace neověřená a výsledek `INSUFFICIENT_DATA`; u snímku
  TRAIN nový `T0`):
  - **žádné probíhající otevření s časem před hranicí období.** Platí, když existuje bariérový záznam (A0 bod 6)
    procesu, který v době snímku běží:
    - je zapsaný **před** snímkem JSON a nejdřív 10 min po hranici období (`T0+21 d` u TRAIN, `T_end` u TEST).
      10 min pokrývá `worker_lag_s ≤ 30` i krok hodin;
    - má `barrier_ok`, `_PENDING_FAULT = 0` a `oldest_pending_boundary_wall` prázdné nebo ≥ hranice.
    - Hodnota sledovače je ≤ `entry_wall`, takže otevření s `entry_ts` < hranice by se v něm ukázalo. Procesy
      ukončené dřív své rozpracované otevření skončily s nimi (neuložené otevření neexistuje).
  - **žádný restart hostitele:** `btime` z `/proc/stat` je menší než začátek období (`T0` u TRAIN, začátek TEST
    u TEST) a snímky proběhnou v témže bootu. Uložení JSON synchronizuje soubor, ne adresář
    (`paper_trade_executor.py:808`), takže výpadek napájení by mohl vrátit starší JSON. Restart jen služby bota
    to neovlivní;
  - **jediné místo otevření:** statická kontrola při review (§E4), že `open_paper_position` se pro tři zdroje
    volá jen z `p0_8_plus_live_pipeline.py:348`.
- **Křížová kontrola:** otevření známá žurnálu rozhodnutí (A3), která ve sjednocení chybí, se přidají jako
  `no_projection` (`journal_only`) a vykážou. Ruční zásah mimo executor tak nemůže populaci tiše zmenšit.
- **`pnl_known`** = řádek `trade_id` ve **snímku** `cache.sqlite`. Hodnoty `pnl_pct`, `pnl_usd` a `outcome`
  se berou z téhož snímku.
  - `created_at` se nepoužívá. Zachycuje okamžik `INSERT`, ne `COMMIT`, a pozdější `REPLACE`
    (`market_stream.py:168` → `trade_executor.py:1662`) ho přepíše.
  - Pozdější `REPLACE` ve snímku už nic nezmění.
- **`no_projection`** = doplněk `pnl_known` mezi jedinečnými otevřeními. Podkategorie podle priority:
  1. `timeout_no_price` (`closed_trade.exit_reason`; executor u něj nastavuje i `learning_skipped`, `:2658`);
  2. `quarantine` (`closed_trade.quarantined` nebo `learning_skipped` v close žurnálu: executor projekci záměrně
     nezapíše, `:3354`);
  3. `in_flight` (řádek close žurnálu bez projekce do uzávěrky);
  4. `open` (jen v JSON);
  5. `journal_only`.
  - Přítomnost v JSON a `stage` close žurnálu se vykazují **samostatně**, klasifikaci nemění.
- Teprve k seznamu se připojí žurnál (snímek, štítek).

**Dostupnost** (zveřejní se po dnech a zdrojích):
- `scoreable` = existuje zmrazený snímek hranice, kotace hranice je `binance_ws` a žádný modelový příznak nemá
  `null_kind=loss`;
- `label_known` = štítek není `unknown`;
- `pnl_known` = projekce ve snímku `cache.sqlite` (výše).

**Štítek `fast_bad`** (počítá worker z průběžného souhrnu, A0/A4):
- `r = side_sign × 1e4 × (mid / entry_price − 1)` pro platné `binance_ws` ticky symbolu, tolerance `ε = 1e-9` bps;
- **dotykový tick** = tick s `r ≤ −10 + ε` nebo `r ≥ +5 − ε`;
- **jádro** = `[m1, m0 + 60 s]` (protože `m1 − m0 ≤ 50 ms`, je obsaženo v okně `[e, e + 60 s]` pro každé
  `e ∈ [m0, m1]`), **pásma** = `[m0, m1)` a `(m0 + 60 s, m1 + 60 s]`;
- `L = 1`, pokud jádro obsahuje tick s `r ≤ −10 + ε` a žádný tick jádra nemá `r ≥ +5 − ε`;
- `L = 0`, pokud jádro obsahuje tick s `r ≥ +5 − ε` (v libovolném pořadí), nebo se `−10` nedosáhne;
- štítek = `L`, pokud v pásmech neleží žádný dotykový tick. Pak má každá poloha kotvy stejnou množinu dotyků;
- **`unknown`**, pokud platí cokoli z tohoto:
  - v pásmech leží dotykový tick (`anchor_ambiguous`). Příklad R6 (+6 bps v `0,010 s` a `60,030 s`, −11 bps
    v `30 s`, kotva `[0, 0,040 s]`) je `unknown`;
  - `start_lost` nebo nepotvrzená kotva;
  - okno `[m0 − 5 s, m1 + 60 s]` není úplné (A0, včetně mezery zjištěné u `label_end`);
  - běh má `_FAULT`;
  - interval obsahuje tick jiného zdroje;
  - interval je prázdný, první tick má mono > `m0 + 5 s`, poslední < `m1 + 55 s`, nebo je mezi sousedními ticky
    mezera > 5 s;
  - pád nebo vypnutí před `label_end`;
  - offline rozpor nebo nevysvětlená absence části (A4).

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
  a nezávislého seznamu, SHA-256 uložen. Podmínky platnosti důkazu pokrytí (výše) musí platit, jinak nový `T0`.
  - Fit se zmrazí, ale **platnost TRAIN dat se konečně rozhoduje v konečném exportu**. Pokud běh, z něhož TRAIN
    pochází, skončí jinak než `clean` nebo má `fault_at`, je výsledek B `INSUFFICIENT_DATA`. Výjimka pro TRAIN
    z rev. 7 je zrušena;
- **termín fitu:** fit, uložení naučených parametrů a jejich hashů nejpozději `T0+22 d − 1 h`. Zmeškání = TEST
  nezačne, kohorta končí `INSUFFICIENT_DATA` a je potřeba nový `T0`;
- **konečný snímek:** po uzavření běhu `period_end` v `T_end + 2 h` (A5). Snímky se pořídí od `T_end + 2 h +
  5 min` postupem nezávislého seznamu, SHA-256 uložen. Uzávěrka P/L je začátek backupu `cache.sqlite`;
  - export ověří, že běh pokrývající TEST má `end_kind='clean'` s `end_reason='period_end'` (nebo dřívější
    řádné uzavření) a že podmínky platnosti důkazu pokrytí platí;
- **pravidlo 2 %:** podíl TEST otevření `no_projection` (doplněk `pnl_known`) ze všech jedinečných TEST otevření
  sjednocení včetně `journal_only`. Nad 2 % je výsledek `INSUFFICIENT_DATA`. Podkategorie se vykážou zvlášť.
- TRAIN snímek i konečný snímek používají stejný postup čtení. TRAIN snímek nepotřebuje `pnl_known`.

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
- **čistý restart** (`end_kind='clean'`, například řízený restart bota bez změny instalovaných souborů): okna
  nedokončená v době restartu jsou `scoreable=0` / `unknown`, sběr pokračuje. Výpadek se vykáže;
- **`_FAULT`, `end_kind='fault'` nebo nečistý konec (`end_kind` NULL)** se posuzují stejně, pro celý běh včetně
  TRAIN dat (A5):
  - běh zahrnující TRAIN → `INSUFFICIENT_DATA`;
  - běh jen v TEST (po čistém restartu): jeho TEST otevření mají `scoreable=0` a ponechají se. Pravidlo dvou dnů
    se počítá od začátku běhu;
  - žurnál po nečistém konci zůstane zastavený (A5);
- **restart hostitele** po začátku TEST → `INSUFFICIENT_DATA` (důkaz pokrytí, výše);
- v TRAIN nebo v mezeře: technické `stopped`, nečistý konec nebo `_FAULT` → po ručním obnovení nový `T0`.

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
- `observed_since`, `cap_evicted_until`, `unusable_until` a `proof_since_mono` (nahrazeno monotónním
  `invalid_before_mono`);
- zneplatnění jen nedokončených oken při chybě (nahrazeno zneplatněním celého běhu);
- export čtyřmi postupnými čteními a protokol dvou shodných průchodů (nahrazeno sjednocením populace
  s důkazem pokrytí a `pnl_known` z jediné transakce s pevnou uzávěrkou přes `created_at`);
- automatické pokračování po nečistém konci běhu;
- štítek jako shoda `L(m0) = L(m1)` (nahrazeno jádrem a pásmy kotvy);
- konzervativní čas incidentu z posledního `health` (nahrazeno pravidlem `_FAULT` pro běh bez `clean`);
- mapa `_INFLIGHT` a `settled_mono` (nahrazeno bariérou přes zásobníky vláken);
- výjimka pro TRAIN z vypořádaného snímku (zrušena);
- `closed_trades.created_at` jako uzávěrka (nahrazeno snímkem backup API).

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
     - **výjimka v hooku** před zámkem i pod ním na jediném příznivém dotyku, se značkou ještě před probuzením
       hlídače a bez další položky ve frontě → celý běh neplatný, i již potvrzené štítky;
     - **timeout zámku**: worker zastavený přímo v kritické sekci → `_dispatch` čeká ≤ 5 ms a pokračuje, běh
       neplatný;
     - **přetečení mezer → další ořez → opožděné otevření** v jednom běhu: `invalid_before_mono` neklesne;
     - ořez uprostřed skupiny se shodným `mono_ns` (včetně odstraněného REST ticku) → okno začínající v tomto čase
       je neúplné;
     - tick ve stejné sekundě po hranici, pozdější výsledek pokusu nemění zmrazené příznaky;
     - BUY/SELL na hranicích štítku včetně `entry_price=100`, `mid=100,05`; oba dotyky v obou pořadích; mezera
       > 5 s na začátku, konci i uvnitř; prázdný interval; pád před `label_end`;
     - **kotva:** krok UTC o ±0,75 s mezi kotvou a kopií, `m1 − m0 > 50 ms`, `entry_ts ≠ entry_wall`, jakýkoli
       dotykový tick v pásmech kotvy → `anchor_ambiguous`; selhání monotónního odečtu nezmění volání executoru;
     - událost pokusu doručená po značce `boundary`;
     - zahozená část ve writeru nemění štítek; offline: doložená příčina vs. nevysvětlená absence vs. rozpor;
     - `raw0` nad 1 MiB (`raw_truncated`), cestová fronta nad 64 MiB;
     - dva pokusy se stejným `signal_id` (cooldown, pak běžný `HOLD`) dostanou každý svůj důvod;
       `action_before_budget` při rozpočtovém zákazu; výjimka hooku učení nezmění přijetí routeru;
     - čítače evaluátoru jen v živém volání;
     - `TIMEOUT_NO_PRICE`, obnova připraveného close, injekce chyby hooku close v obou větvích bez blokace;
       `cache_done=1` bez projekce;
     - plná ingest, značková, událostní, prioritní i cestová fronta, selhání DB, tvrdý restart, tichý symbol;
     - `stopped`: pád mezi zastavením v paměti a značkou, selhání `O_CREAT`; restart se zapnutým flagem při
       značce, při důvodu v `control`, při nečitelném `control`, po nečistém konci předchozího běhu, ve fázi
       `pre_t0` po `activation_deadline` a po `T_end + 2 h` (sběr se neobnoví); jednorázový zápis `T0`/`T_end`
       převzatý běžícím hlídačem; deadline v běžícím procesu;
     - **export:**
       - projekce zapsaná mezi snímkem JSON a snímkem cache;
       - pozice odebraná z JSON mezi snímkem JSON a snímkem close žurnálu (zůstane v populaci);
       - transakce projekce otevřená přes začátek backupu → do snímku nepatří;
       - zápis ve stejné sekundě po uzávěrce → do snímku nepatří;
       - následný `REPLACE` původně včasné projekce nezmění výsledek opakovaného vyhodnocení (čte se kopie);
       - **opožděné otevření:** otevření pozastavené mezi převzetím `entry_wall` < hranice a uložením JSON →
         bariérový záznam ukáže probíhající otevření a výsledek je `INSUFFICIENT_DATA`. Totéž platí při
         `_PENDING_FAULT`;
       - `btime` ≥ začátek období → `INSUFFICIENT_DATA`;
       - `TIMEOUT_NO_PRICE` s `learning_skipped` spadne do `timeout_no_price`;
       - `quarantine` / `learning_skipped` bez projekce;
       - otevření známé jen žurnálu (`journal_only`);
       - jeden řádek nemůže být zároveň `no_projection` i `pnl_known`;
       - hranice 2,00 % vs. 2,05 %;
       - deset selhání čtení → `INSUFFICIENT_DATA`;
     - **první položka symbolu se ztrátou:** fronta plná jinými symboly, první REST tick symbolu zahozen, první
       přijatý WS tick se stejným `mono_ns` začíná kbelík `vol_180s` → okno neúplné. Totéž, když je první
       položkou značka;
     - **pásma kotvy:** příklad R6 `0, 1, 0` (dotyky v `0,010 s` a `60,030 s`, kotva 40 ms) → `anchor_ambiguous`.
       Totéž pro dotyk přesně v `m0`, těsně před `m1` a v `m1 + 60 s`. Dotyk přesně v `m1` a v `m0 + 60 s` je
       v jádru;
     - **zámek u značky:** worker zastavený v kritické sekci → `mark(boundary)` vrátí ≤ 5 ms po vypršení,
       `open_paper_position` je zavolán právě jednou, `_dispatch` zvlášť pokračuje; běh je `fault`;
     - **ukončení, pád a bariéra:**
       - pád (SIGKILL) po potvrzení štítků a před zápisem `fault_at` → export celého běhu včetně TRAIN
         `scoreable=0` a `unknown`, i dříve potvrzené výsledky; B `INSUFFICIENT_DATA`;
       - producent pozastavený mezi selháním **první** instrukce obalu a `_FAULT` → bariéra neprojde, nevznikne
         `clean` ani platný bariérový záznam;
       - hook rozpracovaný při uzavření → čekání na bariéru, po 0,5 s `end_kind='fault'`;
       - výjimka hooku těsně před `closed` → `fault`;
       - čisté ukončení bez chyby → `clean`;
       - zdravý průchod přes `T_end + 2 h` bez SIGTERM → `period_end` uzavře běh jako `clean`, bot běží dál;
       - rozsahy obalů nejdou určit (chybí komentář) → žurnál se neaktivuje;
   - **bypass** statický i za běhu (žádné vstupní, výstupní ani publikační primitivy);
   - **mutace** jen s behaviorálními testy.
2. **Měření před aktivací:**
   - na 10min přehrávce zaznamenaného toku ×1 a ×3 proti základně s vypnutým flagem zvlášť: čekání na zámek
     žurnálu, celá `_dispatch` (p50/p99), souběh značek, zpomalený worker (`worker_lag_s`);
   - zastavený worker a writer, zahlcené fronty;
   - bajty na pokus, otevření a cestu, projekce na 60 dní (≤ 3 GiB, A5), špička DB + WAL + SHM při dávce 2 MiB
     včetně checkpointu;
   - **snímky exportu:** délka jednokrokového backupu kopií produkčních DB zvětšených na dvojnásobek
     (≤ 0,5 s) a souběžný close (projekce i `prepare`) dokončený v rámci `busy_timeout`, bez `FAILED`. Měří se
     v `tmp_path`, ne na produkčních souborech;
   - doba bariéry (`sys._current_frames()` a průchod zásobníků) při skutečném počtu vláken bota.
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
   - **statická kontrola jediného místa otevření:** `open_paper_position` se pro tři zdroje B volá jen
     z `p0_8_plus_live_pipeline.py:348` (§B, důkaz pokrytí). Kontrolují se i značky `DJ_HOOK_BEGIN/END`
     u všech obalů;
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

## G. Mapování re-review R5 → rev. 6

| R5 | Kde |
|---|---|
| 1 `done` = dokončení fáze, projekce zvlášť (NIT) | A4 uzavření |
| 2 krajní tick u kotvy, selhání monotónního odečtu | A3 obě polohy kotvy, `anchor_ambiguous`; volání executoru mimo obal |
| 5 skaláry pro okamžitý výpočet, pokus po značce | A0 značka `boundary` nese skaláry signálu, spojení podle `ref` |
| A0 shodné `mono_ns` při ořezu | A0 `invalid_before_mono` přes `max` mono odstraněného ticku, ostrá nerovnost |
| A0 výjimka před zámkem, potvrzené štítky | A0 předvázání `_J`, `_FAULT` → celý běh neplatný (i potvrzené výsledky), `runs.fault_at` |
| A0 přetečení → ořez → opožděné otevření | A0 monotónní `max`; aktivní štítek s trvalým příznakem ztráty |
| A0 konzervativní `unknown` (NIT) | A0 Konzervativnost (vykazuje se počet intervalů přesahujících konec okna) |
| Společný snímek, 2 % | B protokol dvou shodných průchodů, `no_projection` s podkategoriemi |
| `raw0` od −5 s, nevysvětlená absence | A4 `raw0` od `m0 − 5 s`, části s poznámkou o zahození, offline pravidla |
| Worker drží zámek | A0 `acquire(timeout=5 ms)` → `_FAULT`, `_dispatch` pokračuje; E1 |
| Velikost segmentů, RAM, malé řádky a WAL | A0 paměť cest 1 MiB / 64 MiB, cestová fronta 64 MiB, části ≤ 4 096 prvků; A5 dvě nejhorší dávky při plném WAL |
| Trvalé zastavení při pádu před značkou | A5 `runs.end_kind=NULL` před prvním tickem, nečistý konec → zastaveno, `fsync` souboru i adresáře, konzervativní čas incidentu |
| Deadline před převzetím | A0 hlídač: `pre_t0` + `activation_deadline`, jednorázový zápis `T0`/`T_end` |
| NIT `qty_present=None` v digestu | A2 `qp ∈ {1, 0, n}` |

## H. Mapování re-review R6 → rev. 7

| R6 | Kde |
|---|---|
| 1 první položka symbolu se ztrátou | A0 bod 4: předchůdce `−∞`, `max(·, mono)` včetně; platí i pro značku; E1 |
| 1 štítek uvnitř intervalu kotvy | A3, A0 aktivní štítek, B štítek: jádro `[m1, m0 + 60 s]`, dotyk v pásmech = `anchor_ambiguous`; offline stejné pravidlo (A4); E1 příklad `0,1,0` |
| 1 pád před trvalým `_FAULT` | §A `_INFLIGHT`; A5 čisté ukončení (zavření příjmu, doběhnutí hooků, vypořádání) a export: `end_kind ≠ 'clean'` = pravidlo `_FAULT` pro celý běh; B zastavení v TEST; vypořádání snímku TRAIN přes `health.settled_mono`; E1 |
| 2 dva průchody nedokládají stav, dvojí klasifikace | B nezávislý seznam: sjednocení s důkazem pokrytí z pořadí zápisů, `pnl_known` z jediné transakce `closed_trades` s `created_at` ≤ pevné uzávěrky, `no_projection` = doplněk s prioritou podkategorií, JSON a `stage` jen popisně, `closed_trade` pro `quarantine` / `timeout_no_price`; E1 |
| 3 čekání `mark(boundary)` na zámek | A0 bod 1: mez 5 ms pro všechny producenty (`ingest`, `mark`, události); E1 |
| NIT ř. 120 vs. ř. 91 (spojení) | A0 bod 4: pokus podle `ref = (run_id, attempt_seq)`, cesta podle `trade_id` jen z úspěšného `opened` |

## I. Mapování re-review R7 → rev. 8

| R7 | Kde |
|---|---|
| 2 opožděné otevření (čas před hranicí, uložení po snímku JSON) | A0 bod 6 sledovač probíhajících otevření a bariérový záznam; B podmínky platnosti důkazu; E1 |
| 2 výpadek napájení a JSON bez `fsync` adresáře | B podmínka `btime` < začátek období a snímky v témže bootu; B zastavení v TEST; E1 |
| 2 `created_at` (INSERT vs. COMMIT, sekundové rozlišení, `REPLACE`) | B: snímky backup API, `pnl_known` = projekce ve snímku cache, uzávěrka = začátek backupu, opakování čtou kopie; E1 tři případy |
| 3 selhání registrace hooku před `_FAULT` | §A bariéra přes `sys._current_frames()` a rozsahy obalů; `_FAULT` čten po bariéře; A5 uzavření běhu; výjimka TRAIN zrušena (A5, B kalendář); E1 pozastavený producent |
| 4 `period_end` bez SIGTERM | A0 bod 6 a A5: uzavření běhu při `period_end` za běžícího bota; B konečný snímek ověří `end_reason`; E1 |
| 4 dlouhé čtení živé SQLite (rollback journal) | ověřen `journal_mode=delete` u obou DB; B jednokrokový backup, kopie mimo produkci; E2 doba backupu ≤ 0,5 s a souběžný close |
| NIT `TIMEOUT_NO_PRICE` vs. `learning_skipped` | B priorita podkategorií |
| NIT A3 spojení | A3 poslední odstavec |
| NIT formulace 5 ms | A0 bod 1 |
