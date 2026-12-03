# Codex re-review R13 — návrh žurnálu rozhodnutí (rev. 13)

- Datum: 2026-12-03
- Prompt: docs/codex_prompts/CODEX_REREVIEW_DECISION_STATE_PATH_JOURNAL_DESIGN_R13_2026-12-03.md
- Posuzovaný soubor: _workspace/2026-12-01_decision_state_path_journal_design.md (rev. 13, commit ce88d1b)
- Spuštění: codex exec -s read-only
- Verdikt: CHANGES_REQUIRED

---

CHANGES_REQUIRED

**Předregistraci B v revizi 13 zatím nelze zmrazit před `T0`.** `proc_nonce` uzavírá případ recyklovaného PID a oddělení metadat zachovává délku provozního `position`. Zůstávají čtyři případy, které mohou změnit výsledek TEST nebo zastavit živého PAPER bota. Předchozí měřicí okno skončilo 2. 12. 2026 v 09:43 UTC výsledkem `KEEP_CURRENT`. Práh zůstává −25 bps. [Provozní stav:254](/C:/Projects/CryptoMaster_srv/docs/OPERATING_STATE.md:254)

### Vypořádání připomínek R12

| Připomínka R12 | Stav | Výsledek R13 |
|---|---|---|
| §1 — starý proces se stejným PID zaplní mezeru v `1 … H` | **Vyřešeno** | Starý doklad neprojde kombinací `(boot_id, pid, proc_nonce)` a `open_mono_ns ≥ start_ns`. Kontrola obou směrů `open_seq ↔ trade_id` před deduplikací je správná. Pro úplnost posledního otevření ještě záleží na okamžiku odečtu `H`. [P1:799](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:799) · [P4:824](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:824) |
| §2 — cizí P/L pod známým `trade_id` | **Částečně** | Potvrzení původu close a odmítnutí projekce u `TIMEOUT_NO_PRICE`, `learning_skipped` a `quarantined` řeší protipříklad R12. Relativní tolerance ale připouští jiné P/L, než potvrdil hlavní běh. [Sesouhlasení:854](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:854) |
| §3 — výzkumná metadata změní rozhodnutí rozpočtu učení | **Vyřešeno pro původní nález** | `read_entries()` měří délku samotného sloupce `position`. Při shodných bajtech a kopiích otevřených pozic bez `research` dostane `current_reason()` stejné obchodní údaje. E1 kontroluje obě strany hranice 131 072 znaků. Nové provozní riziko vzniká při zápisu metadat. [Rozpočet:109](/C:/Projects/CryptoMaster_srv/src/services/paper_learning_budget.py:109) · [E1:1230](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:1230) |
| §4 — rollback žurnál pod jiným jménem | **Částečně** | Kroky 0 a 1 odmítnou existující symbolický i druhý pevný odkaz. Kroky 3a a 5 zachytí cizího zapisovatele, který stále drží DB. Neprokazují původ stránky po pádu zapisovatele před zahájením kopie. [Postup kopie:664](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:664) |

### 1. Chyba výzkumného `INSERT` může zablokovat další PAPER vstupy

E1 výslovně předepisuje, že chyba při vložení do `paper_close_research` má vrátit zpět i provozní close. `_commit_paper_close_result()` pak předá chybu do `_block_paper_state_on_close_error()`, který nastaví stav `FAILED`. Následující `open_paper_position()` vrátí `paper_state_not_ready`. V paměťové SQLite jsem zakázal pouze zápis do výzkumné tabulky. Při použití skutečného `prepare` a obsluhy chyb executoru prošla původní varianta do finalizace ve stavu `READY`. Po vložení navrženého zápisu chyběl provozní řádek, finalizátor se nezavolal a stav byl `FAILED`. Současný E1 by tento škodlivý výsledek přijal. [E1:1234](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:1234) · [Transakce:104](/C:/Projects/CryptoMaster_srv/src/services/paper_close_journal.py:104) · [Obsluha chyby:3413](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:3413) · [Blokace vstupu:1735](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:1735)

**Oprava.** Při chybě výhradně výzkumného zápisu a doloženém rollbacku provést původní `prepare` bez metadat. Při nejistém výsledku commitu nejdřív načíst existující close a zachovat jeho původ. Chybějící výzkumný doklad člena zneplatní B. Upravený E1 musí při stejné injekci ověřit jediný potvrzený provozní close, jednu finalizaci, stav `READY` a `INSUFFICIENT_DATA` pro výzkum. Skutečná chyba provozního zápisu má dál vést k `FAILED`.

### 2. Potvrzující `health` může obsahovat příliš malé `H`

Hlídač čte čítač executoru a značku průchodu pipeline odděleně. Návrh neurčuje pořadí těchto dvou odečtů. Po R1 může hlídač přečíst `H = 1200`, pipeline mezitím dokončí poslední TEST otevření číslo 1201 a zahájí další `run_live_tick`. Pokud hlídač teprve nyní přečte značku průchodu, vznikne řádek splňující P3 se starým `H`. Ztratí-li se před R2 poslední doklad jako v protipříkladu R12, celá požadovaná řada `1 … 1200` projde. Otevření číslo 1201 pak může chybět i ve jmenovateli pravidla 2 %. PID, nonce i čas startu jsou v tomto případě správné. [Odečty hlídače:367](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:367) · [Čtení čítače:507](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:507) · [Potvrzení P3:809](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:809)

**Oprava.** Předepsat, že hlídač nejprve uloží lokální kopii `_LAST_PIPELINE_TICK` a **až potom** přečte `paper_open_seq`. Do téhož řádku zapíše obě takto získané hodnoty. Díky jedinému vláknu pipeline pak `H` zahrnuje všechna TEST otevření dokončená před potvrzujícím průchodem. E1 má vynutit přepnutí vláken mezi odečty a ztrátu posledního dokladu.

### 3. Tolerance finančních polí může změnit `FILTER_HELPS`

Skutečná projekce bere `pnl_pct`, pokud není `None`, jinak `net_pnl_pct`. `outcome` přebírá z obchodu a klasifikaci volá pouze při chybějící hodnotě. `entry_ts`, `exit_ts` a `pnl_usd` předává přímo. To je důležité i na hranici ±0,05 procentního bodu, protože executor klasifikuje výsledek před zaokrouhlením. Větev `TIMEOUT_NO_PRICE` nastavuje `learning_skipped=True` a projekce správně přeskakuje i karanténu. [Mapování:305](/C:/Projects/CryptoMaster_srv/src/services/local_persistent_cache.py:305) · [SQL:358](/C:/Projects/CryptoMaster_srv/src/services/local_persistent_cache.py:358) · [Klasifikace:1335](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:1335) · [Timeout:2658](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:2658) · [Přeskočení projekce:3354](/C:/Projects/CryptoMaster_srv/src/services/paper_trade_executor.py:3354)

Návrh bere do Δ hodnotu z cache i při relativním rozdílu do `1e-12`. V paměťovém příkladu mělo všech 28 dní po 40 obchodech, z toho osm doloženě vynechaných. Jejich potvrzené výnosy byly čtyřikrát `+0,125 %` a čtyřikrát `−0,125 %`. Potvrzená Δ tedy v každé replice vyšla přesně nula. Když jediná záporná projekce denně obsahovala `−0,12500000000006 %`, rozdíl prošel tolerancí a dolní mez vyšla `+1,50 × 10⁻¹³ bps`. Všechna početní minima byla splněna. Při předepsaném ostrém `> 0` se verdikt změnil na `FILTER_HELPS`. [Tolerance:867](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:867) · [Verdikt:1049](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:1049)

**Oprava.** Vyžadovat přesnou rovnost konečných čísel po skutečném mapování a shodu `outcome`. Do Δ lze potvrzené procentní P/L s přesností executoru převést na celé setiny bps a sčítat přímo záporné příspěvky vynechaných obchodů. Do E1 přidat nenulový rozdíl uvnitř dosavadní tolerance a případ s přesně nulovou Δ.

### 4. Po pádu nemusí mít nepotvrzená stránka žádného držitele

Krok 3a předpokládá, že nepotvrzená přelitá stránka vyžaduje otevřený deskriptor zapisovatele. To platí pro pozastavený proces z E1. Při pádu může stránka zůstat v DB a její původní obsah v horkém rollback žurnálu. Pokud cizí zapisovatel používal dočasný pevný odkaz a tento odkaz před R1 zanikl, provozní cesta už má `st_nlink = 1`, oba skeny `/proc` projdou a horký žurnál zůstane pod dřívějším jménem. Během kopie nemusí vzniknout žádná událost. Takto může projít i nepotvrzené vložení projekce odpovídající jinak platnému close hlavního běhu. Číselné sesouhlasení pak projde, ale `pnl_known=1` chybně zvětší populaci s potvrzenou projekcí. [Předpoklad kroku 3a:678](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:678) · [Závěrečná kontrola:685](/C:/Projects/CryptoMaster_srv/_workspace/2026-12-01_decision_state_path_journal_design.md:685) · [SQLite o horkém žurnálu](https://www.sqlite.org/lockingv3.html#dealing_with_hot_journals) · [SQLite o více jménech jedné DB](https://www.sqlite.org/howtocorrupt.html#multiple_links_to_the_same_file)

**Oprava.** Pro obě DB doložit výchozí konzistentní stav a zachování jediného jména pro všechny zapisovatele od převzetí do exportu. Změna počtu odkazů, výměna či obnova DB nebo mezera v tomto dohledu musí kohortu zneplatnit. Do E1 přidat pád zapisovatele s horkým žurnálem pod dřívějším jménem a zánik odkazu **před** instalací sledování. Očekávaný výsledek je `INSUFFICIENT_DATA` i při `quick_check = ok`.

**Rozsah ověření.** Posuzovaný návrh měl SHA-256 `df9e9e60eaae6c37d99b2bff72f9813869f3ee46e919a401e2195a316751bd10`. Kódové cesty jsem ověřil staticky, dopad chyby výzkumného zápisu a numerický protipříklad také v paměti. E1 a E2 mají stav `NOT_RUN`. Skutečná topologie DB a splnění E4 na serveru mají stav `NOT_VERIFIED`.