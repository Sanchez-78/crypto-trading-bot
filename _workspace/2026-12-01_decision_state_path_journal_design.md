# Návrh: záznam stavu při rozhodnutí + 1s cesta PAPER pozic, s předregistrací filtru vstupu (rev. 16, 2026-12-04)

**Stav:** **APPROVE_DESIGN** v Codex re-review R16 (2026-12-04,
`_workspace/2026-12-04_codex_rereview_decision_state_path_journal_r16.md`). Jediný NIT, formulace rezervy disku
v A3, je zapracovaný. **Implementace (2026-12-04):** fáze 1 (jádro `src/services/paper_decision_journal_v1.py`, bez hooků, nenasazeno) má Codex `APPROVE_PHASE1` po 8 kolech; fáze 1b (kotva, štítek, cesta) má `APPROVE_PHASE1B` po 5 kolech; fáze 2a (hooky nutné pro B, artefakt nad serverovými bajty) má `APPROVE_PHASE2A` po 3 kolech; fáze 2b (auditní hooky) má `APPROVE_PHASE2B` po 2 kolech; fáze 3a (evaluátor B, export, offline štítky; `scripts/research/pdj_*.py`) má `APPROVE_PHASE3A1` (6 kol) a `APPROVE_PHASE3A2` (7 kol); fáze 3b (linuxová kopie, dohled, jednotky) má `APPROVE_PHASE3B` po 5 kolech a self-test na serveru 24/24; fáze 3c: E4 přijato Codexem (`E4_ACCEPTED`, kolo 5), dohled DB s pravidlem (b); E2 a fáze 4 čekají. Vyhodnocení měřicího okna proběhlo
2026-12-02 09:43 UTC (`KEEP_CURRENT`). Další krok je implementace podle §E: review kódu, nasazení vypnutého
kódu, aktivace a převzetí.

## 0. Na čem stojí platnost B (rev. 9)

Kola R3–R8 dokazovala stále jemněji **úplnost toku žurnálu**: bariéry, zneplatnění běhů a sledovače. Každé kolo
našlo další hranu, například instrukci CPythonu bez čísla řádku. Rev. 9 proto odděluje, co platnost B vyžaduje,
od toho, co jen ovlivňuje přesnost modelu.

**B je platný, když platí tři podmínky:**
- **V1 – žádný look-ahead.** Skóre pokusu vzniká jen z položek toku se `seq ≤ boundary_seq` a ze skalárů signálu,
  zmrazených při zpracování značky `boundary` (A0). Pozdější data je nezmění.
- **V2 – pevné pravidlo.** Transformace, koeficienty a práh jsou zmrazené a zahashované před TEST (§B).
- **V3 – úplná populace a P/L z executoru.** Seznam TEST otevření a jejich P/L pocházejí z úložišť executoru, ne ze
  žurnálu (§B). Úplnost je doložená podmínkami P1, P3 a P4 (rev. 10, P2 zrušena). TEST je vymezený monotónním
  časem jednoho bootu z polí, která ukládá executor (rev. 11).
- **V4 – akce určená na hranici (rev. 10/11).** `keep_i` určuje jen trvale uložený záznam zmrazený na hranici,
  nebo stav sběru přečtený na hranici a uložený executorem s pozicí. Pozdější událost (pád, ztráta záznamu, interval od posledního `health`)
  nikdy nepřepíše doloženou akci. Pokud akci doložit nelze, dostane otevření **nepříznivé přiřazení**: vynechat při
  `net_i > 0`, ponechat při `net_i ≤ 0`, a průměr ponechaných dostane dolní mez přes přípustná přiřazení (§B).
  Pozdější události tak mohou verdikt jen zhoršit.

**Co platnost B neovlivňuje:** ztráta ticku, chyba hooku nebo výpadek žurnálu, zjištěné i nezjištěné. Mohou
zhoršit přesnost příznaků, skóre a štítku, nemohou ale přidat budoucí informaci (V1). Δ se počítá z P/L
executoru za **skutečně učiněná** rozhodnutí filtru (ponechat / vynechat). Měří tedy účinek filtru tak, jak ho
tento kód počítá, včetně jeho chyb.
- Zjištěná ztráta nebo nedostupnost **známá už na hranici** → `scoreable=0` → výchozí **ponechat**. Snižuje to sílu
  testu, ne platnost. Nedostupnost zjištěná až později → nepříznivé přiřazení (V4).
- Chyba štítku v TRAIN zhorší jen fit. Může vést k nižší šanci na `FILTER_HELPS`, ne k falešně kladnému verdiktu,
  protože TEST se vyhodnocuje na skutečném P/L.
- Nedostupnost žurnálu v TEST je omezená pravidlem 2 dnů (síla testu).

**Důsledek:** odpadá bariéra přes zásobníky, zneplatnění celého běhu, sledovač probíhajících otevření, sémantika
`clean` jako podmínka platnosti a podmínky na snímek TRAIN (§D). Detekce ztrát z A0 zůstává jako best-effort
kvalita dat a vykazuje se.

**Změny rev. 16** (R15 `_workspace/2026-12-04_codex_rereview_decision_state_path_journal_r15.md`, mapování v §Q):
1. **Výzkumná metadata close nejsou v close žurnálu (R15 §1):**
   - `paper_close_journal.py` se nemění a close žurnál má bajty, SQL i spotřebu stránek jako bez flagu;
   - executor po `prepare` vloží `research_close` přes `put_nowait` do prioritní fronty žurnálu rozhodnutí;
   - writer žurnálu ho zapíše v rámci kontroly disku A5;
   - chyba ani plná fronta se nepropagují. Chybějící doklad znamená `INSUFFICIENT_DATA`.
2. **NIT:** E1 ověří pád mezi `prepare` a dávkou writeru po restartu. Čítač chyb se vyžaduje jen tam, kde ho proces
   stihl zvýšit.

**Změny rev. 15** (R14 `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r14.md`, mapování v §P):
1. **Výzkumný zápis až po provozním commitu (R14 §1):**
   - nahrazuje savepoint z rev. 14;
   - provozní transakce `prepare` je beze změny. Výzkumný řádek se zapíše ve vlastní transakci až po ní;
   - chyba výzkumného kroku (včetně `SQLITE_FULL` a selhaného `ROLLBACK`) se nikdy nepropaguje;
   - při volnu pod rezervou A5 se výzkumný krok přeskočí;
   - chybějící doklad znamená `INSUFFICIENT_DATA`.
2. **Potvrzené vyprázdnění fronty dohledu (R14 §2):** export přijme log až po záznamu `drained` téže
   `instance_nonce` s `drain_start_mono > t_last_read_mono`. Jinak `INSUFFICIENT_DATA`.
3. **NIT:** náhradní `outcome` jen při `pnl_pct` různém od `None`.

**Změny rev. 14** (R13 `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r13.md`, mapování v §O):
1. **Chyba výzkumného zápisu nezastaví bota (R13 §1):**
   - výzkumný `INSERT` běží v `SAVEPOINT` až po provozním `INSERT`. Jeho chyba vrátí jen savepoint a provozní close
     se commitne beze změny;
   - tabulku zakládá aktivace, ne `prepare`;
   - chybějící výzkumný řádek člena znamená `INSUFFICIENT_DATA`;
   - čítač chyb je v `health`.
2. **Pořadí odečtů hlídače (R13 §2):** nejdřív lokální kopie `_LAST_PIPELINE_TICK`, potom `paper_open_seq`. Obě
   hodnoty jdou do jednoho řádku `health`.
3. **Přesná aritmetika (R13 §3):**
   - sesouhlasení vyžaduje přesnou rovnost po skutečném mapování projekce;
   - Δ, průměry a bootstrap se počítají v přesných zlomcích (`fractions.Fraction` z hodnot `float`);
   - ostré `> 0` tak nemůže projít kvůli zaokrouhlovacímu šumu.
4. **Dohled nad zapisovateli DB od převzetí do exportu (R13 §4):** samostatný proces s `fanotify` (`FAN_MODIFY`
   nese PID) na obou DB:
   - každá změna obsahu musí pocházet od `MainPID`;
   - `(st_dev, st_ino)` se musí shodovat se stavem při převzetí;
   - při převzetí se provede sken horkých žurnálů pod cizím jménem;
   - mezera v dohledu, přetečení fronty nebo cizí zapisovatel → `INSUFFICIENT_DATA`.

**Změny rev. 13** (R12 `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r12.md`, mapování v §N):
1. **Identita běhu (R12 §1):**
   - executor při aktivaci vygeneruje `proc_nonce` (16 B z `os.urandom`). Nese ho každé `research`
     a `research_close` a každý řádek `health` spolu s `pid`;
   - řada `1 … H` se skládá jen z otevření s `proc_nonce` potvrzujícího `health` a s `open_mono_ns ≥` startem
     `MainPID` (`ExecMainStartTimestampMonotonic`);
   - `open_seq` a `trade_id` si musí odpovídat jednoznačně v obou směrech.

   Starší proces se stejným PID tak mezeru nezaplní.
2. **Původ P/L (R12 §2):** každé `pnl_known=1` se sesouhlasí s potvrzeným close hlavního běhu v close žurnálu
   (R1 ∪ R2). Shodovat se musí:
   - `trade_id` a `proc_nonce`;
   - `entry_ts` a `exit_ts`;
   - `pnl_pct` a `pnl_usd` podle mapování projekce;
   - `outcome`.

   `INSUFFICIENT_DATA` znamená:
   - projekce u close, který ji vynechává (`TIMEOUT_NO_PRICE`, `learning_skipped`, `quarantined`);
   - chybějící close;
   - rozpor hodnot.
3. **Provozní serializace beze změny (R12 §3):**
   - `research` a `research_close` se do pole `position` close žurnálu nezapisují. Ukládají se v téže transakci
     `prepare` do samostatné tabulky `paper_close_research`;
   - `get_open_positions()` vrací kopie bez `research`;
   - E1 ověří stejné `current_reason()` s flagem zapnutým i vypnutým, přesně na hranici 131 072 znaků.
4. **Jedno jméno DB a rollback žurnálu (R12 §4):** platí pro každý pokus o kopii:
   - DB se otevírá s `O_NOFOLLOW`, musí to být běžný soubor s `st_nlink = 1` a adresář musí být kanonický;
   - cesta, kterou používá bot, nesmí obsahovat symbolický odkaz;
   - sken `/proc/*/fd` připustí jako držitele inodu DB jen `MainPID`;
   - nedoložená identita znamená neplatný pokus.

   E1 obsahuje odkaz na DB s přelitou stránkou. Časování testu záměny adresáře je upřesněné.

**Změny rev. 12** (R11 `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r11.md`, mapování v §M):
1. **Čas hranice (R11 §2):**
   - `research_ref` nese `boundary_mono_ns` odečtený při vytvoření značky;
   - doložená akce (třídy 1 a 2) vyžaduje `TEST_start_mono ≤ boundary_mono_ns ≤ open_mono_ns < T_end_mono`,
     jinak `disputed`.
2. **Úplná řada otevření (R11 §3):**
   - `health` nese skutečný čítač `paper_open_seq` = `H`;
   - čísla `1 … H` hlavního procesu musí mít v R1 ∪ R2 právě jedno `trade_id`, takže se odhalí i ztracený konec řady;
   - kontrola cizího zápisu JSON přes inode při každém vlastním uložení (`foreign_json_writes`);
   - procesní zámek se nepoužívá, protože by měnil chování při vypnutém flagu; detekce pokrývá všechny cesty
     zásahu do dat hlavního procesu.
3. **Únik `research` (R11 §4):**
   - `closed_trade` (běžný close i `TIMEOUT_NO_PRICE`) a vstup následných účinků dostanou očištěnou kopii;
   - E1 porovná skutečné argumenty Firebase `.add()` a `learner.record_close()`.
4. **Kopie přes držené deskriptory (R11 §5):**
   - `openat` a sledování na `/proc/self/fd`;
   - shoda `(st_dev, st_ino)` na obou koncích;
   - fronta vyčtená do `EAGAIN`;
   - `ftruncate` se počítá jako `IN_MODIFY`;
   - E4 ověří knihovnu Pythonu bota (bez atomického zápisu, `mmap_size = 0`, `ext4`, `delete`).
5. **NIT:** nesoulad UTC a mono se jen vykáže (§B i E1). Sken sirotků spojuje se všemi autoritativními ID.

**Změny rev. 11** (R10 `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md`, mapování v §L):
1. **`POSITIVE_PL` se spornými obchody (R10.1):**
   - minima počítají jen doložené akce;
   - mez 1 % platí pro repliky bez doloženě ponechaného obchodu;
   - dolní mez průměru se počítá přes přípustná přiřazení (vzestupné přidávání sporných výnosů).
2. **`stopped_before` (R10.1):** jen z `collecting_at_boundary = false`, přečteného na hranici a uloženého s pozicí.
   Porovnání podle UTC se ruší.
3. **Výzkumná pole executoru (R10.2, R10.3):** executor při zapnutém flagu ukládá do pozice
   `research.{boot_id, pid, open_mono_ns, open_seq, ref}` a při close `research_close`.
   - **TEST je vymezený monotónně** od záznamu `freeze` z kroku fitu na serveru;
   - člen = `open_mono_ns` v `[TEST_start_mono, T_end_mono)` téhož bootu;
   - potvrzení P3 = `t1_mono < last_pipeline_tick_mono < R2_start_mono`.
4. **P4 (R10.3):**
   - vlastník = `research.pid` / `research_close.pid` = `MainPID`;
   - kontinuita = souvislá řada `open_seq`. Odhalí druhou instanci (`main.py`) i obnovu obsahu se stejným inode;
   - `bot_pids` a `st_ino`/`st_size` se ruší.
5. **Kopie DB hlídaná přes `inotify` (R10.4):** kopie bez jakékoli události `IN_MODIFY` / vytvoření `-journal`
   během kopírování. Přelitá nepotvrzená stránka s následným `ROLLBACK` se tak odhalí. Archiv leží mimo `data/`
   s kontrolou volného místa.
6. **NIT:** kopie výzkumné DB pro fit se pořizuje a hashuje v okně TRAIN.

**Změny rev. 10** (R9 `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r9.md`, mapování v §K):
1. **V4 a `keep_i` (R9.1).** Přednost má trvale uložený snímek hranice. Bez snímku se ponechá jen otevření po trvale
   zapsaném zastavení (≥ 60 s před vstupem). Jinak platí nepříznivé přiřazení. Interval nedostupnosti slouží jen pro
   mez 2 d.
2. **Populace TEST bez hodin (R9.2).** P2 (journald) a dokladové otevření se ruší. Populace = otevření, jejichž volání
   executoru začalo před prvním čtením `t1`. Úplnost dokládá:
   - **druhé čtení** R2 po potvrzení z vlákna pipeline;
   - potvrzení = `last_pipeline_tick_mono` > mono `t1` v řádku `health`. To je začátek `run_live_tick`, tedy mimo
     volání executoru.
   Nové TEST otevření v R2 nebo zmizelé ID z R1 znamená `INSUFFICIENT_DATA`.
3. **Původ populace (R9.3):**
   - členství vyžaduje `rde_decision == "P0_8_PLUS_EVIDENCE_COLLECTION"` (pipeline `:350`);
   - pozice tří zdrojů s jiným `rde_decision` → `INSUFFICIENT_DATA`;
   - jediný proces podle `MainPID` a skenu `/proc` v `health`;
   - kontinuita úložišť;
   - nezávislý sken `closed_trades` na sirotky.
4. **Export bez zámků (R9.4).** Samostatný proces kopíruje bajty souborů DB bez SQLite a bez zámků.
   - Kopie je platná, jen když `-journal` chybí před i po kopii a čítač změn v hlavičce (offset 24) se nezměnil.
     Jinak opakování.
   - Bot nikdy nečeká na exportér.
   - Blokové čtení živé DB se ruší.
5. **`period_end` = `T_end + 3 h`**, aby žurnál potvrzoval průchod pipeline i během konečného exportu. Archiv
   žurnálu se pořizuje až po jeho zastavení.
6. Exportér a pravidlo „platí první automatický pokus v okně“ jsou v hashi před `T0`. Archiv obsahuje i vstupy
   `keep_i` a doklady P1, P3 a P4.

**Změny rev. 9** (R8 `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r8.md`, mapování v §J):
1. Princip §0. Chyba hooku a nečistý konec už nezneplatňují běh, jen zastaví sběr a vykážou se.
2. **Populace TEST** se dokazuje bez žurnálu podmínkami P1–P3 (§B):
   - P1: stejný boot;
   - P2: stabilní posun hodin z journald;
   - P3: pozdější otevření ze stejného jediného vlákna pipeline (důkaz z pořadí volání).
3. **Export krátkými čteními** v pevném okně místo backupu:
   - populace = JSON ∪ close žurnál (po blocích `rowid`);
   - `closed_trades` se čte podle `trade_id` po 100;
   - každé čtení je samostatná krátká transakce, časy se zaznamenají a výsledek se archivuje. Zmeškání okna znamená
     `INSUFFICIENT_DATA`.
4. **Jedno pravidlo nedostupnosti v TEST:** sjednocení intervalů bez sběru (stop, pád, restart, chyba). Otevření
   v nich mají `scoreable=0` a ponechají se. Součet > 2 d znamená `INSUFFICIENT_DATA`.
5. Statická kontrola atribuce u druhého volání executoru `trade_executor.py:2687` (`RDE_TAKE`) a jednovláknovosti
   pipeline (`p0_8_plus_live_pipeline.py:428–456`).

**Změny rev. 8** (bariéra, výjimka TRAIN, uzavření běhu jako podmínka platnosti, backup a sledovač otevření jsou
v rev. 9 zrušené nebo nahrazené) (R7 `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r7.md`, mapování v §I):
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
- rev. 8: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r7.md`. Mapování R7 je v §I;
- rev. 9: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r8.md`. Mapování R8 je v §J;
- rev. 10: `_workspace/2026-12-02_codex_rereview_decision_state_path_journal_r9.md`. Mapování R9 je v §K;
- rev. 11: `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r10.md`. Mapování R10 je v §L;
- rev. 12: `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r11.md`. Mapování R11 je v §M;
- rev. 13: `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r12.md`. Mapování R12 je v §N;
- rev. 14: `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r13.md`. Mapování R13 je v §O;
- rev. 15: `_workspace/2026-12-03_codex_rereview_decision_state_path_journal_r14.md`. Mapování R14 je v §P;
- rev. 16: `_workspace/2026-12-04_codex_rereview_decision_state_path_journal_r15.md`. Mapování R15 je v §Q.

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
- **Bariéra hooků (rev. 8) je zrušena.** Platnost B nezávisí na důkazu, že každá chyba hooku byla zapsána (§0).
  `_FAULT` je ukazatel kvality a provozní spoušť zastavení.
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
  a `stopped`.
  - Worker, který `_FAULT` nebo `stopped` uvidí, už nic nefinalizuje. Nezmrazené snímky a nepotvrzené štítky
    dostanou `scoreable=0` / `unknown`.
  - Dříve zmrazené příznaky a potvrzené štítky zůstávají. Případná nezjištěná ztráta je šum, ne look-ahead (§0).
  - Pro akci filtru v TEST rozhoduje jen třída `keep_i` z §B (V4). Otevření bez uloženého snímku je
    `stopped_before`, nebo `disputed`.
  - `fault_at` se zapíše do `runs`. Celkový počet se vykazuje. E1 testuje, že chyba v běžném provozu nenastává.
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
  - worker v okamžiku finalizace neviděl `_FAULT` ani `stopped`.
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
štítky, stavy, `research_close` z rev. 16) má kapacitu 4 096 a její ztráta = `stopped`. Cestová fronta (části segmentů, A4) má mez **64 MiB**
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
  - v `T_end + 3 h` → `stopped` (`period_end`) a dopsání front, i když bot dál běží. Konečný export (§B) tak leží
    celý v době, kdy žurnál ještě zapisuje řádky `health` s potvrzením průchodu pipeline;
- stav každých 60 s: řádek `[DECISION_JOURNAL] …` a atomicky přepsaný
  `local_learning_storage/paper_decision_journal_status.json` (`pid`, `run_id`, čítače, `stopped_reason`).
- Řádek v tabulce `health` obsahuje:
  - `wall`, `mono`, `boot_id`, čítače, `_FAULT`, `worker_lag_s`, `stopped`;
  - **(rev. 10)** `last_pipeline_tick_mono` a `last_pipeline_tick_thread`. Zapisuje je hook na začátku
    `run_live_tick` (A2) jedním přiřazením n-tice `(time.monotonic_ns(), threading.get_ident())`, bez zámku a I/O;
  - **(rev. 12)** `paper_open_seq` a `foreign_json_writes` z čtecí funkce executoru (A3);
  - **(rev. 13)** `pid` (`os.getpid()`) a `proc_nonce` executoru (A3);
  - **(rev. 14) pořadí odečtů:** hlídač nejdřív uloží lokální kopii `_LAST_PIPELINE_TICK` a **až potom** zavolá
    čtecí funkci executoru (`paper_open_seq` atd.). Obě takto získané hodnoty zapíše do téhož řádku.
    - Pipeline má jediné vlákno a `_OPEN_SEQ` se zvýší uvnitř volání executoru, které vrátí před dalším
      `run_live_tick`;
    - `H` v řádku proto zahrnuje každé otevření dokončené před průchodem zapsaným v témže řádku;
  - **(rev. 14/16)** `research_write_errors` = počet chyb vložení `research_close` do fronty žurnálu (A3);

  Pro B se z `health` používá potvrzení průchodu (P3) a kontinuita řádků (nedostupnost). Chybějící
  nebo `NULL` hodnoty znamenají nedoloženo, tedy `INSUFFICIENT_DATA`;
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
- **Značka průchodu (rev. 10):** první příkaz `run_live_tick` (v obalu §A) přiřadí
  `_LAST_PIPELINE_TICK = (time.monotonic_ns(), threading.get_ident())`. Je to mimo jakékoli volání
  `open_paper_position`. Hlídač hodnotu kopíruje do `health` (A0 bod 6).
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
  - **(rev. 11/12)** Tentýž hook **v rámci vytvoření značky** přečte `collecting = not stopped and not _FAULT`
    (modulové proměnné) a `boundary_mono_ns` (týž `mono_ns`, který dostane značka; při `stopped` se značka do toku
    nevloží, odečet se provede stejně). Do `extra` přidá `research_ref = (run_id, attempt_seq, collecting,
    boundary_mono_ns)`. Selhání hooku v obalu §A znamená, že `research_ref` chybí (třída `disputed`). Volání
    executoru proběhne beze změny.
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

**Výzkumná pole executoru (rev. 11)**, jen při flagu zapnutém při startu procesu (modulová konstanta), jinak se
nic nemění:
- první příkaz `open_paper_position`: `open_mono_ns = time.monotonic_ns()`;
- při sestavení pozice: `position["research"] = {boot_id, pid, proc_nonce, open_mono_ns, open_seq: None, ref:
  extra.get("research_ref")}`. `boot_id` se čte jednou při aktivaci z `/proc/sys/kernel/random/boot_id`, chyba =
  `None`, tedy anomálie původu;
- **(rev. 13)** `proc_nonce` = `os.urandom(16).hex()` vygenerovaný jednou při aktivaci. Odliší dva procesy se
  stejným PID ve stejném bootu;
- pod `_POSITION_LOCK` těsně před `_require_paper_state_save()`: `_OPEN_SEQ += 1`, `research.open_seq =
  _OPEN_SEQ`. Při `OSError` (`:2469`) se ve stejném zamčeném úseku `_OPEN_SEQ -= 1`;
- **(rev. 16) výzkumná metadata close mimo close žurnál** (nahrazuje tabulku `paper_close_research` z rev. 13–15,
  R15 §1):
  - `paper_close_journal.py` se **nemění**. `prepare` dostane `position` **bez** klíče `research`, tedy se stejnými
    bajty jako s vypnutým flagem. Close žurnál, jeho SQL, stránky i spotřeba místa jsou stejné jako bez flagu;
  - po návratu `prepare` (úspěch i nejistý commit, stejné místo jako dnešní `:3411`) executor vloží do
    **prioritní fronty žurnálu rozhodnutí** (A0 bod 5) záznam `research_close(trade_id, research, research_close =
    {boot_id, pid, proc_nonce, mono_ns})` přes `put_nowait`;
  - celé vložení obaluje `try/except Exception`. Plná fronta, zastavený žurnál nebo jiná chyba znamenají
    `_RESEARCH_WRITE_ERRORS += 1`, výjimka se nepropaguje a executor pokračuje stejně jako bez flagu. Na executor
    se nikdy nečeká;
  - writer žurnálu zapíše záznam do tabulky `research_close(trade_id PRIMARY KEY, …)` v
    `paper_decision_journal.sqlite` ve své dávce. Zápis na sdílený svazek volné místo spotřebovává. A5 však
    před každou dávkou kontroluje rezervu 6 GiB i přirážku na růst DB a WAL (`F ≥ 6 GiB + 4·U + 256 MiB`, mez DB
    4 GiB). Jinak žurnál přejde do stavu `stopped`;
  - ztráta záznamu (plná fronta, `stopped`, pád před dávkou) znamená chybějící doklad člena → `INSUFFICIENT_DATA`
    (§B), což je konzervativní výsledek;
  - tabulku `research_close` zakládá schéma žurnálu při aktivaci (A5);
  - s vypnutým flagem se nic nevkládá;
- **(rev. 13)** `get_open_positions()` (`:3736`) vrací při zapnutém flagu mělké kopie pozic bez klíče `research`.
  Ostatní provozní čtenáři tak vidí stejné klíče jako s vypnutým flagem;
- **kontrola cizího zápisu JSON (rev. 12):** při každém vlastním uložení JSON executor těsně před `os.replace`
  porovná `st_ino` aktuálního souboru s inodem, který sám zapsal minule (`fstat` dočasného souboru před
  `os.replace`). Neshoda → `_FOREIGN_JSON_WRITES += 1`. Je to jen `os.stat` a porovnání, výjimka v obalu §A =
  hodnota `NULL`;
- **čítač pro hlídače (rev. 12/13/14):** executor při aktivaci zaregistruje v žurnálu čtecí funkci `(_OPEN_SEQ,
  _FOREIGN_JSON_WRITES, _RESEARCH_WRITE_ERRORS, pid, proc_nonce)`. Hlídač ji volá bez zámku (jen čte hodnoty),
  **až po** kopii `_LAST_PIPELINE_TICK` (A0 bod 6). Hodnoty zapisuje do `health` (`paper_open_seq`,
  `foreign_json_writes`, `research_write_errors`, `pid`, `proc_nonce`);
- **pole se nepřenášejí** do `closed_trades`, outboxu, Firebase ani vstupů učení. Současný kód by je přenesl:
  - běžný close kopíruje `**pos` do `closed_trade` (`paper_trade_executor.py:3657`) a ten jde přes
    `market_stream.py:168` → `trade_executor.py:1653` do Firebase `.add()` (`:1671`);
  - `learner.record_close` dostane sloučené `**pos` (`:3317`, `:3527`).

  Proto se při sestavení `closed_trade` v běžné větvi (`:3657`) i ve větvi `TIMEOUT_NO_PRICE` (`:2653`) vyjmou
  klíče `research` a `research_close`. Pro následné účinky (`:3382`, včetně recovery) se předá očištěná kopie
  `entry["position"]`. Výzkumná metadata zůstanou jen v otevřeném JSON a v tabulce `research_close` žurnálu
  rozhodnutí (rev. 16). Pole `position` close žurnálu je stejné jako s vypnutým flagem.
  E1 porovná se stavem s vypnutým flagem:
  - skutečný argument Firebase `.add()`;
  - argument `learner.record_close()`;
  - řádek SQL a V5 událost;
  - pole `position` close žurnálu;
  - výsledek `current_reason()`;
  - návrat `get_open_positions()`;
- jsou to jen přiřazení a čtení monotónních hodin. Žádné I/O navíc: `research_close` jde přes `put_nowait` do fronty
  žurnálu (rev. 16). Pole se jinak uloží v existujícím zápisu JSON.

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
- **ukončení** (SIGTERM ≤ 2 s, `period_end`, každé `stopped`):
  - nastaví `stopped`;
  - worker zpracuje zbytek toku bez další finalizace (A0);
  - writer dopíše prioritní frontu;
  - zapíše `end_kind` (`clean` bez `_FAULT`, jinak `fault`) a `end_reason`.
  - `end_kind` je jen popisný (§0). Pro B rozhoduje interval nedostupnosti (§B);
- **při startu procesu** se žurnál nespustí ani se zapnutým flagem, pokud:
  - existuje značka `STOPPED`;
  - `control` obsahuje důvod;
  - `control` nelze přečíst, nebo je v rozporu se značkou či status souborem;
  - fáze je `pre_t0` po `activation_deadline`, nebo je po `T_end + 3 h`;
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
- po ručně potvrzeném nečistém restartu totéž s `incomplete_crash`. Interval od posledního řádku `health` do
  startu nového běhu je nedostupnost (§B);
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

Společný atomický snímek bez zastavení bota neexistuje. **Rev. 11 kopíruje soubory bez zámků, hlídaně přes
inotify.** Exportér je **samostatný proces**, nikdy importovaný do procesu bota. Uzavření libovolného deskriptoru
souboru v procesu uvolní všechny POSIX zámky, které tento proces na souboru drží (SQLite „How To Corrupt“ §2.2).
Exportér proto živé DB nikdy neotevírá přes SQLite a nedrží na nich žádný zámek. Bot na exportér nikdy nečeká.

- **Kopie DB bez zámků** (obě DB běží v `journal_mode=delete`, ověřeno read-only 2026-12-02: cache 20,8 MB, close
  žurnál 58,9 MB). Pro každou DB:
  0. **(rev. 13) jediné jméno:**
     - provozní cesta = konstanta z hashovaného kódu (`data/paper_open_positions.closes.sqlite`, cesta `cache.sqlite`
       podle `local_persistent_cache`), rozvinutá relativně k `readlink /proc/<MainPID>/cwd`;
     - žádná složka té cesty (adresáře i soubor) není symbolický odkaz (`lstat` po složkách), adresář DB je tedy
       kanonický (`os.path.realpath(dir) == dir`);
     - SQLite bota tak DB otevírá pod jediným skutečným jménem a rollback žurnál vzniká jako `<dir>/<name>-journal`;
  1. otevři adresář DB (`O_DIRECTORY | O_NOFOLLOW`) a DB přes `openat(dirfd, name, O_RDONLY | O_NOFOLLOW)`.
     Symbolický odkaz tedy selže (`ELOOP`) a znamená neplatný pokus. Oba deskriptory drž po celý pokus a ověř:
     - `(st_dev, st_ino)` obou odpovídá `os.stat` provozní cesty;
     - `fstat` DB: `S_ISREG` a `st_nlink == 1`. Jiný pevný odkaz by dal SQLite druhé jméno a jiný `-journal`;
  2. založ `inotify` (Linux, `ctypes`) na **tytéž objekty** přes `/proc/self/fd/<fd>`:
     - na DB: `IN_MODIFY | IN_ATTRIB | IN_CLOSE_WRITE | IN_DELETE_SELF | IN_MOVE_SELF`;
     - na adresáři: `IN_CREATE | IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO | IN_DELETE_SELF | IN_MOVE_SELF`;
  3. ověř, že `<db>-journal` neexistuje (`os.stat(name + "-journal", dir_fd=dirfd)`);
  3a. **(rev. 13) držitelé DB:** projdi `/proc/*/fd` (exportér běží jako root, jen čte). Každý deskriptor, jehož
     `stat` dává `(st_dev, st_ino)` DB, smí patřit jen `MainPID` nebo exportéru:
     - nepotvrzená přelitá stránka vyžaduje otevřenou transakci, tedy otevřený deskriptor zapisovatele;
     - zapisovatel `MainPID` používá jediné jméno z kroku 0, takže jeho `-journal` odhalí krok 3;
     - jakýkoli jiný držitel znamená neplatný pokus;
     - nečitelný adresář `/proc/<pid>/fd` jiného procesu než jádrového vlákna znamená neplatný pokus;
  4. zkopíruj bajty **z drženého deskriptoru DB** (`os.pread`, bloky 1 MiB) do archivu;
  5. ověř:
     - `<db>-journal` relativně k drženému adresáři stále neexistuje;
     - `(st_dev, st_ino)` provozní cesty adresáře i DB se stále shoduje s drženými deskriptory, `st_nlink == 1`;
     - sken držitelů (3a) znovu projde;
     - fronta `inotify` přečtená neblokujícím čtením až do `EAGAIN` **neobsahuje žádnou událost** týkající se DB,
       jejího `-journal` ani adresáře samotného (včetně `IN_IGNORED`, `IN_Q_OVERFLOW`); chyba čtení fronty
       = neplatné;
  6. jinak kopii zahoď a opakuj po 1 s, nejvýš 30 pokusů. Pak `INSUFFICIENT_DATA` (u TRAIN nový `T0`);
  7. nad kopií v archivu proběhne `PRAGMA quick_check` (`mode=ro`) s výsledkem `ok`. Kontroluje jen strukturu,
     původ P/L dokládají kroky 1–5.

  **Proč to stačí** (za předpokladů ověřených v E4: lokální `ext4`, standardní unixový VFS knihovny, kterou používá
  Python bota, bez `SQLITE_ENABLE_ATOMIC_WRITE` / `SQLITE_ENABLE_BATCH_ATOMIC_WRITE` v `PRAGMA compile_options`,
  `mmap_size = 0`, obě DB v `journal_mode=delete`; jinak `INSUFFICIENT_DATA`):
  - Obsah souboru DB se mění jen `write()` a délka jen `ftruncate()`. Obojí vyvolá `IN_MODIFY` na sledovaném
    inodu. Kopie bez události je tedy bajtovým obrazem téhož souboru, který se během kopírování neměnil.
  - Bez atomického zápisu VFS zapisuje SQLite v režimu `delete` do DB jen při existujícím `-journal`, který
    vzniká v témže adresáři. Neexistence `-journal` na začátku a žádné vytvoření během kopie znamenají, že kopie
    je poslední potvrzený stav.
  - Záměna adresáře nebo DB za jinou kopii mezi kroky změní `(st_dev, st_ino)` provozní cesty, nebo vyvolá
    `IN_MOVE_SELF` / `IN_DELETE_SELF`. Kopie se zahodí.
  - Případ R10 (přelitá nepotvrzená stránka a pak `ROLLBACK`) vyvolá `IN_MODIFY` a kopie se zahodí.
  - **Případ R12 (rev. 13):** stránka přelitá **před** založením sledování a zapisovatel stojí po celou kopii.
    Takový zapisovatel drží DB otevřenou:
    - jiný proces než `MainPID` neprojde krokem 3a;
    - `MainPID` používá jméno bez odkazu (krok 0) a `st_nlink = 1`. Jeho rollback žurnál je proto právě
      `<dir>/<name>-journal`, který krok 3 najde.
    DB pod jiným jménem (symbolický nebo pevný odkaz) neprojde kroky 0 a 1.
  - **Případ R13 (rev. 14):** cizí zapisovatel pod dočasným jménem přelije stránku a spadne. Horký žurnál pak leží
    pod zaniklým jménem a stránku nikdo nedrží. Kroky 0–5 to nevidí. Vylučuje to dohled níže: každá změna obsahu
    DB od převzetí pochází od `MainPID`, a ten používá jediné kanonické jméno.
- **Dohled nad zapisovateli DB (rev. 14)**, samostatná jednotka `cryptomaster-research-dbwatch` (root, jen čte,
  bot na ni nečeká, hashovaná a spuštěná **před převzetím**):
  - **fanotify:** `fanotify_init(FAN_CLASS_NOTIF, O_RDONLY)` a `fanotify_mark(FAN_MARK_ADD, FAN_MODIFY |
    FAN_CLOSE_WRITE)` na soubory obou DB. Značka je vázaná na inode, ne na jméno. Každá událost nese PID
    procesu, který soubor změnil, bez ohledu na jméno, pod kterým ho otevřel;
  - **pravidlo:** každá událost `FAN_MODIFY` / `FAN_CLOSE_WRITE` od převzetí do konce posledního exportu má
    `pid` = aktuální `MainPID` služby `cryptomaster`:
    - dohled drží poslední známý `MainPID`;
    - při neshodě jednou znovu přečte `systemctl show -p MainPID,ExecMainStartTimestampMonotonic`;
    - shoda s novou hodnotou = zaznamenaná změna `MainPID` (restart služby; po `freeze` ho P1 stejně zneplatní);
    - událost od jiného PID → záznam `foreign_db_write` (PID, `comm`, čas);
    - `FAN_Q_OVERFLOW` → záznam `overflow`;
  - **identita souboru:** dohled každých 10 s ověří, že `(st_dev, st_ino)` provozní cesty = stav při převzetí
    a `st_nlink = 1`. Změna → záznam `db_replaced` / `nlink_changed`;
  - **kontinuita:** dohled zapisuje každých 60 s heartbeat do vlastního souboru `research_archive/dbwatch.log`
    (append, `fsync`). Jako `gap` se zaznamená:
    - mezera mezi heartbeaty > 5 min;
    - chybějící start před převzetím;
    - **každý další start dohledu po převzetí** (zápisy během restartu dohledu nejsou pozorované);
    - neúspěšné `fanotify_mark`;
  - **výchozí stav při převzetí:** jednorázový sken všech lokálních připojených souborových systémů (`findmnt
    -t ext4,xfs,btrfs,tmpfs`, `find -xdev -name '*-journal' -size +0`). Za vadný se považuje každý soubor
    s hlavičkou horkého žurnálu (prvních 8 B `d9 d5 05 f9 20 a1 63 d7`), jehož základní jméno:
    - neexistuje;
    - nebo se rozvine na inode některé z obou DB pod jiným než kanonickým jménem.
    Nález → převzetí se nepotvrdí;
  - **(rev. 15) potvrzení vyprázdnění fronty (R14 §2):**
    - dohled při startu zapíše `instance_nonce` (`os.urandom(16).hex()`);
    - v každém průchodu smyčky čte frontu `fanotify` neblokujícím čtením až do `EAGAIN`;
    - **teprve potom** zapíše a `fsync`-ne všechny nálezy tohoto průchodu a záznam
      `drained(instance_nonce, drain_start_mono, drain_end_mono)`. `drain_start_mono` je `CLOCK_MONOTONIC` těsně
      před prvním čtením fronty v tomto průchodu;
    - průchod běží nejméně každých 5 s;
  - **vyhodnocení:**
    - exportér si po dokončení posledního čtení snímku (konec R2, u TRAIN konec R1) uloží `t_last_read_mono`;
    - pak čeká nejvýš 5 min na záznam `drained` s `drain_start_mono > t_last_read_mono` od **téže**
      `instance_nonce`, která běží od převzetí (bez `gap`). Teprve potom přečte `dbwatch.log`;
    - jádro zařadí událost `FAN_MODIFY` do fronty synchronně při `write()`. Každý zápis před `t_last_read_mono`
      je tedy ve frontě dřív, než začne takový průchod, a jeho nález je v logu před záznamem `drained`;
    - chybějící záznam `drained` do 5 min → `INSUFFICIENT_DATA`;
    - jakýkoli záznam `foreign_db_write`, `overflow`, `db_replaced`, `nlink_changed` nebo `gap` od převzetí do
      tohoto záznamu `drained` znamená `INSUFFICIENT_DATA` pro TEST (u TRAIN snímku nový `T0`);
    - log je součástí archivu.

  **Proč to stačí:** nepotvrzená stránka v DB vzniká jen zápisem (`write()`), a ten vyvolá `FAN_MODIFY`
  s PID zapisovatele. Od převzetí tedy každou stránku zapsal `MainPID`. Ten DB otevírá jen pod kanonickým jménem
  (krok 0, E4), takže jeho rollback žurnál je vždy `<dir>/<name>-journal`, který krok 3 najde. Pád `MainPID`
  znamená restart a podle P1 `INSUFFICIENT_DATA`. Stav před převzetím pokrývá sken horkých žurnálů. Data TRAIN
  i TEST navíc vznikají až po převzetí.
- **Místo pro archiv:** archiv se zapisuje do `research_archive/` (mimo `data/`). Před exportem musí být volno ≥
  6 GiB + 3 × součet velikostí kopírovaných souborů, jinak `INSUFFICIENT_DATA`. Rezerva bota (A5) se tak nezmenší.
- **JSON:** jedno čtení souboru nahrazovaného atomicky přes `os.replace` (otevřený deskriptor drží jednu verzi).
  Uloží se kopie bajtů. JSON musí jít naparsovat.
- **Okno exportu:**
  - konečný export `[T_end + 2 h + 5 min, T_end + 2 h + 35 min]`;
  - snímek TRAIN `[T0+21 d + 1 h, T0+21 d + 1 h 30 min]`.

  Platí **první automatický pokus** v okně. Spouští ho časovač nainstalovaný před `T0`, ruční opakování výsledek
  nenahrazuje. Začne-li čtení později nebo skončí-li po okně, je výsledek `INSUFFICIENT_DATA` (u TRAIN nový `T0`).
- **Čtení R1** v pořadí:
  1. JSON, `t1_mono` = `time.monotonic_ns()` těsně před otevřením souboru;
  2. kopie close žurnálu;
  3. kopie `cache.sqlite`.

  Exportér zaznamená `boot_id` a `time.monotonic_ns()` na začátku a konci každého kroku.
- **Čtení R2** (jen konečný export) v pořadí:
  1. JSON (`R2_start_mono` těsně před otevřením);
  2. kopie close žurnálu.

  R2 začne nejdřív 3 min po konci R1 a skončí v okně.
- Vlastní export, ne `read_entries()` (filtr na jeden den, limit 1 001). Vyhodnocení i jeho opakování čte jen
  archiv.
- **Archiv** dostane manifest SHA-256 a obsahuje:
  - bajtové kopie R1 a R2;
  - časy a mono všech kroků;
  - doklady P1, P3 a P4;
  - kopie DB žurnálu rozhodnutí (vstupy `keep_i`, fitu a `health`), pořízené backup API ze samostatného procesu.
    Je to výzkumná DB ve WAL, čtení zapisovatele neblokuje:
    - **v okně TRAIN** se pořídí kopie se snímky a štítky pro fit (hash se uloží s TRAIN snímkem);
    - **pro konečný export** se pořídí až po `period_end` (`T_end + 3 h`) a `end_kind`.
- **Výzkumná pole executoru (rev. 11/13)** zapisuje executor jen při zapnutém flagu (A3):
  - u otevřených pozic v JSON;
  - u close v tabulce `research_close` žurnálu rozhodnutí (rev. 16), spojené podle `trade_id`. Čte se z kopie DB
    žurnálu pořízené po `period_end` (výše). Pole `position` close žurnálu je provozní a nic z nich neobsahuje.

  Pole:
  - `research.boot_id`, `research.pid`, `research.proc_nonce` (rev. 13);
  - `research.open_mono_ns`: první příkaz `open_paper_position`;
  - `research.open_seq`: pořadí úspěšných otevření v procesu;
  - `research.ref`: `run_id`, `attempt_seq`, `collecting_at_boundary` z pipeline, nebo `NULL`;
  - u close `research_close.{boot_id, pid, proc_nonce, mono_ns}`.

  Řádek close žurnálu bez řádku `research_close` (nebo naopak) znamená u člena chybějící pole `research`.
- **Fáze TEST v monotónním čase (rev. 11):**
  - krok fitu na serveru zapíše do hashovaného souboru parametrů `freeze = (boot_id, mono_ns, wall)`;
  - `TEST_start_mono = freeze.mono_ns + (T0+22 d − freeze.wall)`, `T_end_mono = TEST_start_mono + 28 d`;
  - `TEST_start_mono − freeze.mono_ns < 30 min` → `INSUFFICIENT_DATA`.

  Hodiny UTC se tak pro TEST použijí jen jednou, v okamžiku zmrazení, ještě před daty TEST.
- **Populace TEST** (R1):
  - sjednocení `trade_id` z JSON a close žurnálu, deduplikace podle `trade_id`;
  - `learning_source` je jedním ze tří zdrojů;
  - `rde_decision == "P0_8_PLUS_EVIDENCE_COLLECTION"`. To je hodnota z jediného volání pipeline
    `p0_8_plus_live_pipeline.py:348–351`, executor ji ukládá do `rde_decision` (`paper_trade_executor.py:2285`);
  - `research.boot_id == freeze.boot_id`;
  - **(rev. 13)** `research.proc_nonce` = `proc_nonce` potvrzujícího řádku `health` (P3) a `research.pid = MainPID`;
  - `TEST_start_mono ≤ research.open_mono_ns < T_end_mono`.

  Den bootstrapu = `floor((open_mono_ns − TEST_start_mono) / 86 400 s)`. Volání zahájené po `t1` do populace
  nepatří, protože `t1_mono ≥ T_end_mono + 2 h` (jinak `INSUFFICIENT_DATA`).
- **Populace TRAIN:** podle `entry_ts` v TRAIN z kopie pořízené v okně TRAIN, se stejnými podmínkami zdroje
  a původu. Data TRAIN fyzicky předcházejí kopii TRAIN, ta předchází `freeze` a každé TEST otevření začíná po
  `TEST_start_mono` > `freeze`. Look-ahead fitu je tedy vyloučený nezávisle na hodinách.
- **Anomálie původu** (TEST → `INSUFFICIENT_DATA`, TRAIN → vyřazení a vykázání). Pozice tří zdrojů s
  `entry_ts` v TEST, nebo s `open_mono_ns` v TEST v témže bootu, se kterou platí cokoli z tohoto:
  - jiné `rde_decision` (např. `RDE_TAKE` z `trade_executor.py:2687`);
  - chybějící pole `research`;
  - `research.pid ≠ MainPID` nebo jiný boot;
  - **(rev. 13)** jiný `proc_nonce`, než má potvrzující řádek `health`.

  Nesoulad mezi zařazením podle `entry_ts` a podle mono se jen vykáže, protože členství určuje mono.
- **Důkaz pokrytí** (z pořadí zápisů executoru, ověřuje E1):
  - otevření je v JSON od úspěšného `_require_paper_state_save()` (`:2467`), ještě před návratem;
  - close nejdřív commitne `prepare` do close žurnálu (`:3411`), pak zapíše projekci (`:3366`) a teprve potom
    odebere pozici z JSON (`:3368–3370`);
  - close žurnál řádky nemaže (`paper_close_journal.py` nemá `DELETE`).
  - Otevření, jehož volání executoru **skončilo před čtením JSON**, je proto v JSON, nebo v close žurnálu, jehož
    kopie vzniká později.
- **Podmínky úplnosti populace TEST** (jinak `INSUFFICIENT_DATA`). TRAIN je nepotřebuje, protože neúplný TRAIN
  jen mírně změní fit (§0):
  - **P1 – stejný boot a proces:**
    - `boot_id` R1, R2, potvrzujícího řádku `health` a všech členů populace = `freeze.boot_id`;
    - `MainPID` služby `cryptomaster` při R1 = `research.pid` všech členů;
    - `ExecMainStartTimestampMonotonic` < `freeze.mono_ns` (`systemctl show -p
      MainPID,ExecMainStartTimestampMonotonic`);
    - **(rev. 13) identita běhu:**
      - `systemctl show` se čte při R1 i při R2 se shodným `MainPID` a `ExecMainStartTimestampMonotonic`;
      - `start_ns` = `ExecMainStartTimestampMonotonic × 1000`. Jednotky systemd jsou µs a `CLOCK_MONOTONIC` je tentýž
        jako u `time.monotonic_ns()`;
      - všechny řádky `health` od `freeze` do R2 mají `pid = MainPID`, týž `proc_nonce` a týž `boot_id`;
      - `freeze.mono_ns > start_ns`.
    Restart hostitele nebo služby mezi zmrazením a R2 tak znamená `INSUFFICIENT_DATA`.
  - **P3 – potvrzení průchodu pipeline a druhé čtení:**
    - **jediné vlákno:** volání s `rde_decision` pipeline pochází jen z `run_live_tick` (`:348`). `run_live_tick`
      volá jen vlákno `p0-8-plus-live-pipeline` (`:461`) a volání v něm jdou po sobě (statická kontrola §E4);
    - **potvrzení:** existuje řádek `health` s `t1_mono < last_pipeline_tick_mono < R2_start_mono`.
      `last_pipeline_tick_thread` se shoduje ve všech řádcích `health` od `freeze` do R2. Začátek `run_live_tick`
      po `t1` znamená, že **každé** volání executoru zahájené před `t1`, a tedy každý člen populace, už vrátilo
      a uložilo pozici;
    - **druhé čtení:** proto je každý člen v R2 (JSON nebo close žurnál). Podmínky:
      - člen populace (podle definice výše), který je v R2 a chybí v R1 → `INSUFFICIENT_DATA`;
      - `trade_id` z R1, které v R2 chybí → `INSUFFICIENT_DATA` (regrese úložiště).
  - **P4 – jediný vlastník PAPER stavu a kontinuita otevření:**
    - **vlastník:** každá pozice v kopiích R1 a R2 (JSON ∪ close žurnál), jejíž `research.open_mono_ns` nebo
      `research_close.mono_ns` leží v `[freeze, R2]` v témže bootu, má `research.pid` a `research_close.pid` =
      `MainPID`. Close člena bez `research_close` nebo s jiným PID → `INSUFFICIENT_DATA`. Druhá instance (např.
      `python main.py`, `main.py:28`) se zapnutým flagem zapíše svůj PID. S vypnutým flagem zapíše pozici či close
      bez pole;
    - **cizí zápis JSON:** `foreign_json_writes` ve všech řádcích `health` od `freeze` do R2 je 0. Jinak
      `INSUFFICIENT_DATA`;
    - **úplná řada otevření až po skutečný čítač (rev. 12/13):** potvrzující řádek `health` (P3) nese
      `H = paper_open_seq` a `proc_nonce` hlavního běhu.
      - **doklady řady:** pozice v R1 ∪ R2 se shodným `(boot_id, pid, proc_nonce)` a s `open_mono_ns ≥ start_ns`
        (P1). Pozice starého procesu se stejným PID má jiný `proc_nonce` nebo dřívější `open_mono_ns`, a proto do
        řady nepatří;
      - **jednoznačnost v obou směrech před deduplikací:** každé číslo `1 … H` má **právě jedno** `trade_id`
        a každé `trade_id` hlavního běhu má ve všech kopiích totéž jediné `open_seq`. Jinak `INSUFFICIENT_DATA`;
      - čísla > H (otevření po odečtu) se jen vykážou.
      Ztráta posledního otevření bez následujícího otevření se tak odhalí. Nezávisí to na
      inode ani velikosti souborů. Čítač se zvyšuje těsně před uložením, takže `H` přečtené během rozpracovaného
      uložení může vést jen ke konzervativnímu `INSUFFICIENT_DATA`;
    - **proč stačí detekce a ne procesní zámek:**
      - zámek by měnil chování bota i s vypnutým flagem (rozpor s §A);
      - zámek by mohl zablokovat další procesy, které importují executor (dashboard, testy).
      Populace jsou jen rozhodnutí `MainPID`. Ztracené otevření cizí instance do ní nepatří. Cizí zásah do dat
      hlavního procesu se odhalí:
      - v JSON přes `foreign_json_writes` a R2;
      - v close žurnálu přes `research_close`;
      - v `closed_trades` přes sken sirotků a **sesouhlasení každé projekce s close hlavního běhu** (rev. 13,
        `pnl_known` níže). Pod známým `trade_id` se tak nemůže objevit cizí P/L, i když `foreign_json_writes`
        cizí `os.replace` v okně mezi `stat` a vlastním `replace` nezachytí;
      - ztráta vlastních otevření přes řadu `1 … H` s `proc_nonce`;
    - **sken sirotků:** v kopii `cache.sqlite` z R1 se projdou všechny řádky `closed_trades` se `entry_ts` v TEST
      a jedním ze tří zdrojů. Nejdřív se spojí se **všemi** `trade_id` z JSON a close žurnálu (R1 ∪ R2, bez filtru
      populace). Řádek bez autoritativního ID znamená `INSUFFICIENT_DATA`. U dohledaného ID rozhoduje o členství
      mono (výše).
- **Křížová kontrola:** otevření známá žurnálu rozhodnutí (A3), která ve sjednocení chybí, se přidají jako
  `no_projection` (`journal_only`) a vykážou.
- **`pnl_known`** = řádek `trade_id` v **archivované kopii** `cache.sqlite` z R1. Hodnoty `pnl_pct`, `pnl_usd`
  a `outcome` se berou z téže kopie.
  - **Sesouhlasení původu P/L (rev. 13).** Každý řádek `pnl_known = 1` člena TEST musí mít v close žurnálu
    R1 ∪ R2 potvrzený close hlavního běhu:
    - řádek `paper_close_journal` a řádek `research_close` žurnálu rozhodnutí (rev. 16) se stejným `trade_id`;
    - `research_close.(boot_id, pid, proc_nonce)` = hlavní běh;
    - `closed_trade` bez `learning_skipped`, bez `quarantined` a s `exit_reason ≠ TIMEOUT_NO_PRICE`. To jsou
      větve, které projekci záměrně nezapisují (`paper_trade_executor.py:3354`, `:2658`).

    **Přesná shoda (rev. 14)** po skutečném mapování projekce (`local_persistent_cache.py:305–309`, `:358`):
    - `entry_ts`, `exit_ts` a `pnl_usd` přímo;
    - `pnl_pct` = `closed_trade.pnl_pct`, pokud není `None`, jinak `closed_trade.net_pnl_pct`;
    - `outcome` = `closed_trade.outcome`, pokud není `None`. Jinak `classify_outcome(pnl_pct).value`, pokud
      `pnl_pct` není `None`. Jinak `NULL` (rev. 15, `local_persistent_cache.py:309`).

    Čísla musí být konečná a rovnat se přesně (`==` na `float` po načtení z JSON a z SQLite `REAL`; JSON
    serializace `repr` i SQLite `REAL` zachovávají double beze ztráty). Shodovat se musí i typ `NULL` /
    hodnota. Žádná tolerance se nepoužívá.
  - Evaluátor volá stejnou mapovací funkci z hashovaného stromu. E1 ověří, že výsledek je shodný se skutečně
    zapsaným řádkem.
  - `INSUFFICIENT_DATA` znamená:
    - projekce u close, který ji vynechává;
    - projekce bez potvrzeného close hlavního běhu;
    - rozporná hodnota.

    Cizí finanční výsledek pod známým `trade_id` (např. close druhé instance, po kterém hlavní proces zavřel
    tutéž pozici jako `TIMEOUT_NO_PRICE`) se tak do Δ nedostane.
  - `created_at` z `closed_trades` se nepoužívá (zachycuje `INSERT`, ne `COMMIT`; `REPLACE` ho přepíše:
    `market_stream.py:168` → `trade_executor.py:1662`).
  - Kopie je konzistentní stav k jednomu okamžiku v okně. Okno je pevné a archiv je jediným zdrojem pro
    vyhodnocení, takže pozdější `REPLACE` výsledek nezmění.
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
- `scoreable` = existuje **trvale uložený** zmrazený snímek hranice spojený s `trade_id` (přes výsledek pokusu
  `opened`), kotace hranice je `binance_ws` a žádný modelový příznak nemá `null_kind=loss`. Určuje se jen z obsahu
  snímku, pozdější intervaly nedostupnosti ho nemění (V4);
- `label_known` = štítek není `unknown`;
- `pnl_known` = projekce v archivované kopii `cache.sqlite` z R1 (výše).

**Akce filtru `keep_i` v TEST (V4, rev. 10/11)**, třídy podle priority:
**Podmínka doložené akce (rev. 12):** třídy 1 a 2 platí jen pro pozici s `research.ref` ze stejného bootu a
s `TEST_start_mono ≤ ref.boundary_mono_ns ≤ research.open_mono_ns < T_end_mono` (u třídy 1 navíc `boundary_mono`
snímku = `ref.boundary_mono_ns`). Hranice před `TEST_start_mono` (pipeline pozastavená mezi značkou a executorem
přes fit), chybějící nebo nekonzistentní `ref` → třída 3. Model se tak nikdy nepoužije na hranici před `freeze`.

1. **`frozen`:** trvale uložený snímek hranice spojený s `trade_id` existuje.
   - `keep_i = (scoreable = 0) or (skóre ≤ práh)`;
   - platí bez ohledu na pozdější pád, zastavení nebo interval od posledního `health`.
2. **`stopped_before`:** snímek neexistuje a pozice nese `research.ref.collecting_at_boundary = false`.
   - Hodnotu přečte vlákno pipeline **v okamžiku hranice** (A2) z modulové proměnné žurnálu a executor ji uloží
     s pozicí ještě před jakýmkoli výsledkem obchodu.
   - Pak `keep_i = 1`, protože na hranici nebylo skóre k dispozici a předregistrovaná výchozí akce je ponechat.
   - Časové porovnání s UTC ani s posledním `health` se nepoužívá (R10).
3. **`disputed`:** všechno ostatní, např. pád po vstupu, ztracená vazba pokusu na `trade_id` nebo nezapsaný snímek.
   Pro Δ a USD součet ponechaných platí **nepříznivé přiřazení** `keep_i = (net_i ≤ 0)`. To je minimum v každé
   replice: jmenovatel Δ je pevný a příspěvek sporné pozice je `min(0, net_i)`. Průměr ponechaných má vlastní
   dolní mez (sekundární metriky).

Počty tříd se zveřejní po dnech. Pozdější událost může otevření přesunout jen z třídy 1 nebo 2 do třídy 3 (chybějící
záznam), nikdy opačně. Nemůže tak zvýšit žádnou metriku verdiktu (příklad R9.1 skončí jako `disputed` → vynechat
+20 bps).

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
  - worker viděl `_FAULT` nebo `stopped` před finalizací štítku;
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
- **Výchozí akce v TEST:** podle tříd `keep_i` výše (`frozen` se `scoreable=0` a `stopped_before` → ponechat,
  `disputed` → nepříznivé přiřazení).

**Kalendář (UTC):**
- `T0` = 00:00 UTC dne po potvrzeném převzetí (§E4);
- TRAIN = `[T0, T0+21 d)`, mezera = `[T0+21 d, T0+22 d)`, TEST = `[T0+22 d, T0+50 d)`, `T_end = T0+50 d`;
- zařazení: TRAIN podle `entry_ts`, TEST podle `research.open_mono_ns` vůči `TEST_start_mono` a `T_end_mono`
  (výše). TEST tak nezávisí na hodinách UTC;
- **snímek TRAIN** v `T0+21 d + 1 h` (štítky jsou hotové 61 s po vstupu): read-only export fitovací populace
  a nezávislého seznamu v okně exportu TRAIN (výše, jen R1), archiv a SHA-256 uloženy. P1, P3 a P4 se pro TRAIN
  nevyžadují;
- **termín fitu:** fit, uložení naučených parametrů, záznamu `freeze` a jejich hashů nejpozději `T0+22 d − 1 h`.
  Fit běží na serveru, aby `freeze.mono_ns` patřil bootu TEST. Zmeškání = TEST
  nezačne, kohorta končí `INSUFFICIENT_DATA` a je potřeba nový `T0`;
- **konečný export** v okně `[T_end + 2 h + 5 min, T_end + 2 h + 35 min]` postupem nezávislého seznamu (R1 + R2).
  Archiv a SHA-256 se uloží, P1, P3 a P4 se ověří. Musí platit `t1_mono ≥ T_end_mono + 2 h`. Kopie DB žurnálu
  přibude po `T_end + 3 h`;
- **pravidlo 2 %:** podíl TEST otevření `no_projection` (doplněk `pnl_known`) ze všech jedinečných TEST otevření
  sjednocení včetně `journal_only`. Nad 2 % je výsledek `INSUFFICIENT_DATA`. Podkategorie se vykážou zvlášť.
- TRAIN snímek i konečný export používají stejný postup kopií. TRAIN snímek nepotřebuje `pnl_known`, R2 ani
  P1, P3 a P4.

**Hashe:**
- **před `T0`** SHA-256 tohoto návrhu, všech nasazených instalovaných souborů (§E4: nový modul a pět
  hookovaných souborů, které určují `src`, hranici, kotvu, důvod učení a výzkumná pole executoru; rev. 16:
  `paper_close_journal.py` se nemění a hashuje se jako nezměněný), kódu modelu, vyhodnocovacího skriptu,
  **exportéru a jednotky jeho časovače**, jednotky a skriptu dohledu DB (rev. 14) (pravidlo prvního automatického pokusu, pořadí kroků, pořadí ID podle
  `trade_id`). Vše se uloží do `_workspace/`;
- **po fitu a před TEST** zvlášť SHA-256 naučených transformací, sloupců, koeficientů a číselného prahu.

**Změna kohorty** (vstupní práh, nákladový kontrakt, strategie, kód žurnálu nebo jeho zapnutí):
- v TRAIN nebo v mezeře → nový `T0`;
- v TEST → `INSUFFICIENT_DATA`.

**Nedostupnost žurnálu (jedno pravidlo, TRAIN i TEST):**
- **interval nedostupnosti** = čas, kdy žurnál nesbíral:
  - od `stopped_at`, `fault_at` nebo posledního řádku `health` neukončeného běhu do začátku dalšího běhu;
  - u neobnoveného sběru do `T_end`.
  - mezera mezi řádky `health` > 5 min.
- **Interval slouží jen pro mez 2 d.** Akci `keep_i` neurčuje (V4): otevření bez snímku mají třídu `stopped_before`
  nebo `disputed` (výše), otevření s uloženým snímkem zůstávají `frozen`.
- **TEST:** součet intervalů nedostupnosti v TEST > 2 d → `INSUFFICIENT_DATA` (síla testu, §0).
- **TRAIN:** nedostupnost jen zmenší fitovací populaci. Minima fitu platí.
- **obnovení sběru:**
  - řízený restart bota s `end_kind='clean'` pokračuje automaticky;
  - po nečistém konci jen ručním krokem s review (A5). V TEST se sběr po nečistém konci neobnovuje;
- **následné provozní vypnutí flagu** již zastaveného žurnálu patří ke stejnému incidentu a není změnou kohorty,
  protože žurnál neovlivňuje obchodování;
- **restart hostitele nebo služby** po `freeze` → `INSUFFICIENT_DATA` (P1).

**Primární metrika (TEST):**
- populace = otevření nezávislého seznamu v TEST s `pnl_known`;
- `Δ = [Σ_i (keep_i ? net_i : 0) − Σ_i net_i] / N`, `keep_i` podle tříd `frozen` / `stopped_before` /
  `disputed` (výše);
- **přesná aritmetika (rev. 14):**
  - `net_i` = `100 × Fraction(pnl_pct)`, tedy přesná racionální hodnota sesouhlaseného `float` (§B `pnl_known`);
  - USD = `Fraction(pnl_usd)`;
  - všechny součty, poměry, průměry, dolní meze přes přípustná přiřazení a porovnání s nulou se počítají ve
    `fractions.Fraction`. Zaokrouhlení vznikne jen při zobrazení;
  - verdikt tak závisí jen na potvrzených hodnotách executoru, ne na pořadí sčítání v plovoucí čárce;
- párový bootstrap po celých dnech TEST podle mono (všechny symboly dne spolu, stejné dny pro obě politiky):
  - statistika: poměr součtů;
  - B = 2000, `numpy.random.default_rng(7)`, výběr 28 dní s vracením;
  - den bez obchodů vstupuje s nulou v čitateli i jmenovateli;
  - percentily nearest-rank z počtu **platných** replik `B'`: dolní = `ceil(0,025·B')`-tá, horní =
    `ceil(0,975·B')`-tá nejmenší;
- zveřejní se všech 28 denních hodnot;
- citlivost: bootstrap 14 pevných dvoudenních bloků. Jen vykázaná, do verdiktu nevstupuje.

**Sekundární metriky:**
- **průměr ponechaných se stejnými denními replikami (rev. 11, dolní mez přes přípustná přiřazení):**
  - v replice `r` (dny s násobností) jsou `S_r`, `K_r` součet a počet **doloženě ponechaných** (`frozen` ponechané,
    `stopped_before`);
  - sporné výnosy dne se zařadí s násobností dne a seřadí vzestupně;
  - `m_r` = minimum z `S_r / K_r` a ze všech průměrů po přidání prvních `j` sporných (`j = 1 … J`);
  - replika s `K_r = 0` je pro dolní mez **neúspěch** (`m_r = −∞`) a započte se do meze 1 %;
  - podíl replik s `K_r = 0` > 1 % → `INSUFFICIENT_DATA` pro `POSITIVE_PL`;
  - dolní mez průměru = `ceil(0,025·B)`-tá nejmenší hodnota `m_r` ze všech `B` replik.

  Bez sporných obchodů se to shoduje s obyčejným průměrem. Protipříklad R10 (4 dny +10 bps ponecháno, 24 dny
  −1 bps vynecháno, jeden sporný obchod) skončí `INSUFFICIENT_DATA` pro `POSITIVE_PL`, stejně jako vyhodnocení
  s akcí určenou na hranici;
- součet USD ponechaných, WR ponechaných, počet WIN mezi vynechanými, nejhorších 5 %;
- podíly `scoreable`, `label_known` a `pnl_known`, četnost konzervativních `unknown` (A0);
- stáří obou kotací a jejich rozdíl (A2);
- výsledek na podmnožině `scoreable=1` zvlášť.

**Minima TEST:** ≥ 1 000 otevření s `pnl_known`, ≥ 200 **doloženě** ponechaných, ≥ 100 **doloženě** vynechaných
(třída `frozen`), ≥ 20 dní s obchody. Sporné obchody se do minim nepočítají. Jinak `INSUFFICIENT_DATA`.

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
- `closed_trades.created_at` jako uzávěrka (nahrazeno snímkem backup API);
- **rev. 9 (§0):** zneplatnění celého běhu při chybě či nečistém konci, bariéra přes zásobníky, sledovač
  probíhajících otevření, `end_kind='clean'` jako podmínka platnosti, nový `T0` při zastavení v TRAIN, backup API
  (nahrazeno krátkými čteními v pevném okně), podmínky důkazu pokrytí pro TRAIN;
- **rev. 10:**
  - blokové čtení živých DB (`rowid` po 200, `trade_id IN` po 100) a mez bloku 50 ms jsou nahrazené kopií bajtů
    bez zámků se změnovým čítačem;
  - P2 (posun hodin z journald) a dokladové otevření z `[T_end + 10 min, T_end + 1 h]` jsou nahrazené potvrzením
    průchodu pipeline a druhým čtením R2;
  - alternativa přes `paper_close_journal.created_at` je zrušená;
  - `scoreable=0` / ponechat pro otevření v intervalu nedostupnosti je nahrazeno třídami `keep_i` (V4);
- **rev. 11:**
  - `stopped_before` podle `stopped_at` / `fault_at` ≥ 60 s před `entry_ts` je nahrazeno hodnotou
    `collecting_at_boundary` uloženou s pozicí;
  - pravidlo „replika s `N_kept = 0` se vyřadí“ je nahrazeno dolní mezí přes přípustná přiřazení;
  - zařazení TEST podle `entry_ts` je nahrazeno monotónním `open_mono_ns` od `freeze`;
  - `bot_pids`, `st_ino`/`st_size` a `btime` jsou nahrazeny poli `research` (PID, `open_seq`) a
    `ExecMainStartTimestampMonotonic` < `freeze`;
  - kontroly `-journal` + čítač na offsetu 24 jsou nahrazeny kopií hlídanou přes `inotify`;
- **rev. 12:**
  - kontrola řady `{1, …, max}` je nahrazena řadou `1 … H` se skutečným čítačem;
  - sledování podle cesty je nahrazeno drženými deskriptory;
  - pravidlo E1 „nesoulad UTC/mono → `INSUFFICIENT_DATA`“ je nahrazeno vykázáním.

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
     - **výjimka v hooku** před zámkem i pod ním → `stopped`; nezmrazené snímky a nepotvrzené štítky jsou
       `scoreable=0` / `unknown`, dříve zmrazené zůstanou; volání bota beze změny;
     - **timeout zámku**: worker zastavený přímo v kritické sekci → `acquire` je volán s `timeout=0.005`,
       `_dispatch` pokračuje, žurnál `stopped` (skutečná latence v E2);
     - **look-ahead (V1):** po zmrazení na hranici libovolná pozdější data (ticky, ztráty, chyba, ořez ringu)
       nezmění příznaky ani `features_input_digest`;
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
       `pre_t0` po `activation_deadline` a po `T_end + 3 h` (sběr se neobnoví); jednorázový zápis `T0`/`T_end`
       převzatý běžícím hlídačem; deadline v běžícím procesu;
     - **export** (nad soubory v `tmp_path`, souběžný zapisovatel v **jiném procesu**):
       - **záměna adresáře** (rev. 13 upřesněno) mezi založením sledování a prvním `pread`, s rollbackem v
         náhradní DB → neshoda `(st_dev, st_ino)` nebo `IN_MOVE_SELF` → kopie se zahodí. Totéž mezi otevřením
         deskriptorů a založením sledování;
       - **(rev. 13) jiné jméno DB:**
         - provozní `cache.sqlite` je symbolický odkaz na běžný soubor na témže `ext4`;
         - zapisovatel v jiném procesu přelije nepotvrzenou stránku P/L **před** založením sledování a po celou
           kopii stojí uvnitř transakce.

         Očekávaný výsledek: `ELOOP`, resp. neúspěch kroku 0, a pokus je neplatný. Totéž platí pro pevný odkaz
         (`st_nlink = 2`) a pro odkaz ve složce adresáře;
       - **(rev. 13) cizí držitel:** stejný stojící zapisovatel bez odkazu, ale v jiném procesu než simulovaný
         `MainPID` → krok 3a, neplatný pokus. Se zapisovatelem `MainPID` najde krok 3 `-journal`;
       - **(rev. 14) dohled `fanotify`** (Linux, root, souborový systém v kontejneru testu):
         - **protipříklad R13 §4:** cizí proces otevře DB přes dočasný pevný odkaz, přelije nepotvrzenou stránku
           projekce a spadne (`SIGKILL`). Odkaz zanikne **před** instalací sledování exportéru. Kopie projde
           `quick_check = ok`, ale dohled má `foreign_db_write` → `INSUFFICIENT_DATA`;
         - totéž přes symbolický odkaz a přes knihovnu SQLite, která odkazy nerozvíjí;
         - zápis simulovaného `MainPID` → bez záznamu. Restart simulované služby se změnou `MainPID` →
           zaznamenaná změna, bez `foreign_db_write`;
         - náhrada DB (`os.replace`), přidání pevného odkazu, `SIGKILL` dohledu a jeho nový start, přetečení
           fronty → `db_replaced`, `nlink_changed`, `gap`, `overflow` → `INSUFFICIENT_DATA`;
         - sken při převzetí najde horký žurnál pod zaniklým jménem i pod jménem odkazu na DB → převzetí se
           nepotvrdí. Prázdný žurnál a žurnál s nulovou hlavičkou nevadí;
         - **(rev. 15) protipříklad R14 §2:**
           - cizí zápis proběhne před R1;
           - zpracování fronty dohledu je pozdržené až za R2 a heartbeat zůstává čerstvý.

           Export nesmí přijmout čistý log. Čeká na `drained` s `drain_start_mono > t_last_read_mono`, pak najde
           `foreign_db_write` → `INSUFFICIENT_DATA`. Zastavený dohled (bez `drained` do 5 min) → `INSUFFICIENT_DATA`.
           Záznam `drained` jiné `instance_nonce` se nepřijme;
       - **`ftruncate`** DB během kopie → `IN_MODIFY` → kopie se zahodí;
       - **kopie hlídaná přes `inotify`:**
         - zapisovatel commitne během kopírování;
         - je rozpracovaný při kroku 2 nebo 4;
         - zanechá horký `-journal`, který jiný proces obnoví mezi kroky 2 a 4;
         - **přelije nepotvrzenou stránku a pak provede `ROLLBACK`** (případ R10, `cache_size` malá, velká
           transakce);
         - přeteče fronta `inotify`.

         Ve všech případech se kopie zahodí a opakuje, po 30 pokusech `INSUFFICIENT_DATA`. Platná kopie projde
         `quick_check` a obsahuje jen potvrzené P/L;
       - nedostatek volného místa pro archiv → `INSUFFICIENT_DATA` bez zápisu;
       - **bot nečeká:** zapisovatel (`prepare` i projekce) pozastavený exportér nikdy neblokuje, bez `FAILED`
         i při exportéru zastaveném `SIGSTOP` uprostřed kopie;
       - exportér nikdy neotevře živou DB přes `sqlite3` (statická kontrola a kontrola za běhu přes
         `/proc/self/fd`);
       - projekce zapsaná mezi čtením JSON a kopií `cache.sqlite`;
       - pozice odebraná z JSON mezi čtením JSON a kopií close žurnálu (zůstane v populaci);
       - následný `REPLACE` projekce nezmění opakované vyhodnocení (čte se archiv);
       - začátek nebo konec čtení mimo okno a ruční druhý pokus → `INSUFFICIENT_DATA`, resp. bez vlivu;
       - **P3:**
         - pipeline pozastavená v `open_paper_position` přes R1. Bez řádku `health` s `t1_mono <
           last_pipeline_tick_mono < R2_start_mono` → `INSUFFICIENT_DATA`. Po uvolnění se člen objeví v R2 →
           `INSUFFICIENT_DATA`;
         - **otevření zahájené po `t1`, které je už v obou čteních** (krok UTC zpět, `entry_ts` v TEST): do populace
           nepatří, protože `open_mono_ns ≥ T_end_mono`. Nesoulad UTC a mono se jen vykáže (členství určuje mono);
         - **pozastavení po vytvoření značky a před vstupem do executoru** přes kopii TRAIN, fit a `TEST_start_mono`:
           `boundary_mono_ns < TEST_start_mono ≤ open_mono_ns` → člen populace, třída `disputed`;
         - **přechodný krok UTC vpřed v TRAIN:** otevření s datem TEST, ale `open_mono_ns` < `freeze`, se do TEST
           nezařadí a fit nepoužije žádná data fyzicky po kopii TRAIN;
         - `trade_id` z R1 chybí v R2 → `INSUFFICIENT_DATA`;
       - **P1:** jiný `boot_id` u R1, R2, potvrzujícího `health` nebo člena, jiný `MainPID` nebo
         `ExecMainStartTimestampMonotonic` po `freeze` → `INSUFFICIENT_DATA`;
       - **P4:**
         - **druhá instance přes `main.py`** se zapnutým flagem otevře, uloží JSON a skončí před close. Hlavní
           proces JSON přepíše:
           - její pozice má cizí PID, do populace nepatří; zachytí-li ji R1 nebo R2 → `INSUFFICIENT_DATA`;
           - pozici hlavního procesu dočasně chybějící v JSON zachytí R2 (nový člen) nebo mezera v `open_seq`;
           - druhá instance zavírající pozici hlavního procesu → `research_close.pid ≠ MainPID` →
             `INSUFFICIENT_DATA`;
         - **druhá instance s vypnutým flagem:** pozice nebo close bez pole `research` → `INSUFFICIENT_DATA`;
         - **obnova obsahu close žurnálu nebo JSON při stejném inode a velikosti:** chybějící `open_seq` →
           `INSUFFICIENT_DATA`;
         - `OSError` při uložení vrátí čítač, řada `open_seq` zůstane souvislá;
         - **ztráta posledního otevření** (obnova close žurnálu i JSON, číslo `H` bez následujícího otevření) →
           chybí `trade_id` pro číslo `H` → `INSUFFICIENT_DATA`;
         - **druhá instance přepíše JSON a hlavní proces ho vzápětí přepíše zpět:** `foreign_json_writes > 0` →
           `INSUFFICIENT_DATA`;
         - **(rev. 13) protipříklad R12 §1:**
           - close žurnál obsahuje číslo 1 předchozího procesu se stejným bootem a PID;
           - nový proces otevře 1 201 pozic a doklad jeho čísla 1 se po obnově ztratí.

           Starý řádek má jiný `proc_nonce` a `open_mono_ns < start_ns`, takže do řady nepatří. Číslo 1 chybí →
           `INSUFFICIENT_DATA`. Totéž platí pro `trade_id` se dvěma různými `open_seq` a pro dvě `trade_id` s jedním
           číslem;
         - **(rev. 13) protipříklad R12 §2:**
           - druhá instance připraví close pozice hlavního procesu, zapíše projekci se záporným P/L a skončí;
           - close žurnál se obnoví do dřívějšího stavu;
           - hlavní proces pozici uzavře jako `TIMEOUT_NO_PRICE`.

           Projekce u close bez projekce → `INSUFFICIENT_DATA`. Totéž platí pro:
           - známé ID s rozporným `pnl_pct`, `pnl_usd`, `outcome` nebo časem;
           - projekci bez řádku `research_close`;
           - projekci u `quarantined`;
         - **(rev. 13) mapovací funkce:** hodnoty, které evaluátor odvodí z `closed_trade` close žurnálu, jsou
           přesně shodné se skutečně zapsaným řádkem `closed_trades` pro běžný close i recovery (souhlas na 100 %
           případů testu). Testují se i případy `pnl_pct = None` a `outcome = None` a hranice ±0,05 p. b.;
         - **(rev. 14) protipříklad R13 §3:**
           - 28 dní po 40 obchodech, z toho 8 doloženě vynechaných (4× `+0,125 %`, 4× `−0,125 %`);
           - projekce jednoho záporného obchodu denně obsahuje `−0,12500000000006 %`.

           Sesouhlasení → `INSUFFICIENT_DATA`. Bez podvržené projekce je Δ přesně 0 a verdikt není `FILTER_HELPS`.
           Výsledek nezávisí na pořadí sčítání (permutace vstupu);
         - **(rev. 14) pořadí odečtů hlídače:** test vynutí přepnutí vláken mezi odečtem `_LAST_PIPELINE_TICK`
           a čítače. Mezi nimi pipeline dokončí otevření 1 201 a zahájí další průchod. Řádek `health` musí mít
           `H ≥ 1201`. Ztráta dokladu 1 201 před R2 → `INSUFFICIENT_DATA`. Obrácené pořadí odečtů (mutace) test
           shodí;
         - sirotek v `closed_trades` → `INSUFFICIENT_DATA`;
       - **výzkumná pole:** s vypnutým flagem je JSON pozice bajtově shodný se současným kódem. Se zapnutým flagem
         jsou se stavem s vypnutým flagem shodné:
         - skutečný argument Firebase `.add()` z `_save_paper_trade_closed`;
         - argument `learner.record_close()`;
         - řádek `closed_trades` a V5 událost;
         - **(rev. 13)** bajty pole `position` v `paper_close_journal`;
         - návrat `get_open_positions()` (klíče a hodnoty);
         - to vše v běžném close, `TIMEOUT_NO_PRICE` i recovery;
         - **(rev. 13) hranice rozpočtu učení:** syntetická pozice, jejíž `position` má s vypnutým flagem přesně
           131 072 znaků. `current_reason()` a `pacing_reason()` dávají s flagem zapnutým i vypnutým stejný výsledek
           (`allow`). Pozice s 131 073 znaky dál dává `oversized_probe_position` (zachovaný test
           `tests/test_paper_learning_budget.py:258`);
         - **(rev. 16) close žurnál beze změny:** se zapnutým flagem jsou bajty souboru close žurnálu, jeho SQL
           (trace callback), `page_count` a návratové hodnoty `prepare` shodné s během bez flagu u běžného close,
           `TIMEOUT_NO_PRICE` i recovery. **Protipříklad R15 §1:** close žurnál s `max_page_count` na hranici, kdy
           další provozní close potřebuje novou stránku. Výsledek dalšího close je s flagem i bez něj stejný;
         - **(rev. 16) injekce chyby jen do výzkumného zápisu** se skutečným `prepare` a obsluhou chyb executoru,
           u běžného close i `TIMEOUT_NO_PRICE`. Injektované chyby:
           - plná prioritní fronta žurnálu (`queue.Full`);
           - zastavený žurnál;
           - výjimka při sestavení záznamu;
           - `SQLITE_FULL` a jiná chyba writeru žurnálu;
           - pád procesu po `prepare` a před dávkou writeru.
           Očekává se:
           - právě jeden potvrzený provozní řádek se stejnými bajty jako bez flagu;
           - jedna finalizace a stav PAPER `READY`. U pádu se ověří **po restartu**;
           - další `open_paper_position()` projde;
           - `research_write_errors` se zvýší u chyb, při kterých proces čítač stihl zvýšit;
           - u člena TEST chybí výzkumný doklad → `INSUFFICIENT_DATA`.

           Skutečná chyba provozního `INSERT` nebo commitu dál vede k `FAILED` jako bez flagu;
       - **původ:** pozice tří zdrojů s `rde_decision = "RDE_TAKE"` v TEST → `INSUFFICIENT_DATA`, v TRAIN se
         vyřadí;
       - **`keep_i` (V4):**
         - dvě historie se stejnou hranicí a stejným uloženým snímkem, lišící se jen pádem po close před dalším
           `health` → stejné `keep_i`;
         - příklad R9.1 bez uloženého snímku → `disputed`, vynechat +20 bps a verdikt není `FILTER_HELPS`;
         - `collecting_at_boundary = false` → `stopped_before`, ponechat;
         - zastavení až po hranici (pozastavení pipeline mezi `boundary` a `entry_wall`, krok UTC zpět) →
           `collecting = true` bez snímku → `disputed`;
         - **protipříklad R10:** 4 dny po 50 obchodech +10 bps ponecháno, 24 dny −1 bps vynecháno, jediný sporný
           obchod 5. dne. `POSITIVE_PL` musí skončit `INSUFFICIENT_DATA` (repliky bez doloženě ponechaného > 1 %),
           shodně s vyhodnocením s akcí určenou na hranici;
         - dolní mez průměru přes přípustná přiřazení se rovná obyčejnému průměru, když sporné obchody nejsou;
       - nedostupnost: sjednocení překrývajících se intervalů (stop, pád, restart) a mez 2 d;
       - `TIMEOUT_NO_PRICE` s `learning_skipped` spadne do `timeout_no_price`;
       - `quarantine` / `learning_skipped` bez projekce;
       - otevření známé jen žurnálu (`journal_only`);
       - jeden řádek nemůže být zároveň `no_projection` i `pnl_known`;
       - hranice 2,00 % vs. 2,05 %;
     - **první položka symbolu se ztrátou:** fronta plná jinými symboly, první REST tick symbolu zahozen, první
       přijatý WS tick se stejným `mono_ns` začíná kbelík `vol_180s` → okno neúplné. Totéž, když je první
       položkou značka;
     - **pásma kotvy:** příklad R6 `0, 1, 0` (dotyky v `0,010 s` a `60,030 s`, kotva 40 ms) → `anchor_ambiguous`.
       Totéž pro dotyk přesně v `m0`, těsně před `m1` a v `m1 + 60 s`. Dotyk přesně v `m1` a v `m0 + 60 s` je
       v jádru;
     - **zámek u značky:** worker zastavený v kritické sekci → `mark(boundary)` volá `acquire(timeout=0.005)`,
       po vypršení se vrátí, `open_paper_position` je zavolán právě jednou, `_dispatch` zvlášť pokračuje;
     - **ukončení a pád:**
       - pád (SIGKILL) → interval nedostupnosti od posledního `health`, žurnál při startu zůstane zastavený;
       - čisté ukončení → `end_kind='clean'`, sběr po restartu pokračuje;
       - zdravý průchod přes `T_end + 3 h` → `stopped` (`period_end`), bot běží dál;
   - **bypass** statický i za běhu (žádné vstupní, výstupní ani publikační primitivy);
   - **mutace** jen s behaviorálními testy.
2. **Měření před aktivací:**
   - na 10min přehrávce zaznamenaného toku ×1 a ×3 proti základně s vypnutým flagem zvlášť: čekání na zámek
     žurnálu, celá `_dispatch` (p50/p99), souběh značek, zpomalený worker (`worker_lag_s`);
   - zastavený worker a writer, zahlcené fronty;
   - bajty na pokus, otevření a cestu, projekce na 60 dní (≤ 3 GiB, A5), špička DB + WAL + SHM při dávce 2 MiB
     včetně checkpointu;
   - **kopie exportu:** doba kopie a podíl opakování (`inotify` událost nebo `-journal`) na kopiích produkčních DB
     zvětšených na dvojnásobek. Současně běží zapisovatel s četností close jako v nejrušnější hodině za posledních
     30 dní ×3. Aspoň 95 % exportů musí uspět do 5 pokusů. Souběžný close nesmí nikdy skončit `FAILED`. Měří se
     v `tmp_path`, ne na produkčních souborech. Překročení = nové posouzení před aktivací;
   - **dry run P3/P4 před `T0`:** exportér nad kopiemi pořízenými během `pre_t0` ověří:
     - souvislou řadu `open_seq` pro `MainPID` a jeho `proc_nonce` (rev. 13);
     - `research_close` (tabulka žurnálu rozhodnutí, rev. 16) u všech close;
     - sesouhlasení všech projekcí s close hlavního běhu (rev. 13);
     - kroky 0 a 3a kopie na serveru: kanonickou cestu, `st_nlink = 1` a jediného držitele `MainPID`;
     - **(rev. 14)** dohled `fanotify` za celé `pre_t0` bez záznamu `foreign_db_write`, `gap` a `overflow`.
       Zapisuje-li do některé DB legitimně jiný proces (např. dashboard), návrh se před `T0` přepracuje;
     - **(rev. 14)** `research_write_errors = 0`;
     - potvrzení průchodu.
     Selhání = oprava před `T0`.
3. **Ochrana runtime dat:**
   - `tests/conftest.py` + produkční cesty žurnálu (`-wal`, `-shm`, `-journal`), status JSON a jeho dočasný soubor,
     značka `STOPPED`;
   - SHA-256 (po blocích 1 MiB) a existence šesti chráněných souborů před testy i po nich;
   - rozdíl = stop a hlášení.
4. **Nasazení a převzetí:**
   - **instalované soubory:** `market_stream.py`, `p0_8_plus_live_pipeline.py`, `p0_8_plus_shadow_evaluator.py`,
     `paper_trade_executor.py`, `paper_source_learning.py`, nový modul. `paper_close_journal.py` se od rev. 16
     nemění;
   - **review** zahrnuje instalované soubory, testy a `tests/conftest.py` a samostatně změny nasazovacího nástroje:
     allowlist souborů a klíčů (`deploy/research_eval/deploy_bot_files.sh:55`, `deploy_pinned.sh:38`), validátor
     flagu (`deploy_env_check.py:123`) a instalaci nového souboru;
   - **statická kontrola pro P3 (§B)** před `T0`:
     - jediné volání s `reason="P0_8_PLUS_EVIDENCE_COLLECTION"` je `p0_8_plus_live_pipeline.py:348–351` uvnitř
       `run_live_tick`;
     - `run_live_tick` volá jen vlákno `p0-8-plus-live-pipeline` (`:461`, včetně synchronních volání neurálního
       plánovače z téhož vlákna) a spouštěcí funkce vlákna se v procesu volá jednou (`bot2/main.py:1719`);
     - značka průchodu je první příkaz `run_live_tick`;
     - **(rev. 11/12)** předpoklady kopie hlídané `inotify`, ověřené na knihovně SQLite, kterou načítá **Python
       bota** (`sqlite3.sqlite_version`, `PRAGMA compile_options`):
       - bez `ENABLE_ATOMIC_WRITE` a `ENABLE_BATCH_ATOMIC_WRITE`;
       - pro nové spojení `mmap_size = 0` a bot ho nikde nenastavuje;
       - obě DB v `journal_mode=delete` na lokálním `ext4` (`findmnt`);
       - výchozí unixový VFS;
       - **(rev. 13)** bot otevírá obě DB jen přes konstanty z kroku 0 (seznam všech `sqlite3.connect` na tyto
         cesty v instalovaném stromu). `WorkingDirectory` služby ani složky `data/` nejsou symbolické odkazy;
         exportér běží jako root kvůli čtení `/proc/*/fd`;
       - **(rev. 14)** jádro podporuje `fanotify` (`CONFIG_FANOTIFY`, zkušební `fanotify_init` jako root
         a událost `FAN_MODIFY` s PID na zkušebním souboru téhož souborového systému). Jednotka dohledu, její
         skript a sken při převzetí jsou v hashi před `T0`.
       Nedoložený předpoklad = `INSUFFICIENT_DATA` pro export, nebo přepracování před `T0`;
     - výzkumná pole executoru se nedostanou do `closed_trades`, outboxu, Firebase ani učení.
     - Původ pozic se navíc ověřuje za běhu z uloženého `rde_decision` (§B), statická kontrola `RDE_TAKE` tedy
       není jediným důkazem. Neplatí-li to, P3 se před aktivací přepracuje a jde znovu k review;
   - instalace s připnutými preimage a postimage z manifestu odvozeného ze skutečného diffu, import z připnutého
     stromu;
   - **nový soubor:** ověřit nepřítomnost (včetně visícího symlinku) při preflightu i těsně před instalací;
     rollback odstraní jen vlastní ověřený postimage; výzkumná DB zůstává;
   - nasazení **vypnutého** kódu je oddělené od aktivace;
   - restart jen při nule otevřených pozic, **bez `ALLOW_OPEN_POSITIONS=1`**;
   - **převzetí:**
     - PAPER, oba REAL vypnuté, nová kohorta;
     - **(rev. 14)** dohled DB běží a zaznamenal `MainPID` a `(st_dev, st_ino)` obou DB. Sken horkých žurnálů je bez
       nálezu;
     - účinný flag u téhož `MainPID`: z `/proc/<pid>/environ` se čte jen jediný klíč a porovná se s `pid` ve
       stavovém souboru;
     - první řetězec pokus → kotva → `trade_id` → štítek → hook close → projekce v `closed_trades` → `completed=1`;
     - přírůstek dat, ztráty a latence;
     - **(rev. 11)** pozice otevřené po aktivaci nesou `research` s `pid == MainPID`, řada `open_seq` je souvislá,
       `last_pipeline_tick_mono` roste a `last_pipeline_tick_thread` je stálý. Jinak se P3 a P4 před `T0`
       přepracují;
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

## J. Mapování re-review R8 → rev. 9

| R8 | Kde |
|---|---|
| 2 bariéra nemá důkaz (`PUSH_EXC_INFO` bez řádku, vlákna žurnálu, nová vlákna) | §0: platnost B na důkazu zapsání chyby nestojí, bariéra zrušena (§A, §D); chyba → `stopped`, nezmrazené snímky `scoreable=0`, zmrazené zůstanou (A0) |
| 3 krok hodin zpět u sledovače otevření | sledovač zrušen; P3 z pořadí volání v jediném vlákně a P2 posun hodin z journald (§B); E1 |
| 3 jediný zapisovatel, `boot_id`, `RDE_TAKE` | P1 `btime` + `boot_id`; §E4 statická kontrola atribuce `trade_executor.py:2687` a jednovláknovosti `run_live_tick` |
| 4 jednokrokový backup drží zámek, posun první uzávěrky | backup zrušen; krátké transakce po blocích (`rowid` / `trade_id IN`), pevné okno s nejzazším časem, záznam časů bloků, archiv; E2 blok ≤ 50 ms i se zpomaleným I/O a souběžný close |
| 5 dva verdikty pro běh jen v TEST | jedno pravidlo nedostupnosti (sjednocení intervalů, mez 2 d) pro všechny běhy; `end_kind` jen popisný (A5, §B) |
| 1 NIT 5 ms v E1 | E1 kontroluje nastavený `timeout=0.005`, pokračování a jediné volání executoru; latence v E2 |

## K. Mapování re-review R9 → rev. 10

| R9 | Kde |
|---|---|
| R9.1 pád po vstupu zpětně mění „vynechat“ na „ponechat“ | §0 V4; §B třídy `keep_i` (`frozen` má přednost, `stopped_before` jen se záznamem ≥ 60 s před vstupem, jinak `disputed` s nepříznivým přiřazením); interval nedostupnosti jen pro mez 2 d; E1 dvě historie a příklad R9.1 |
| R9.2 P2 vzorkuje hodiny jen u zpráv, chybějící TEST otevření | P2 zrušena; populace = volání zahájená před `t1`; P3 = značka průchodu na začátku `run_live_tick` v `health` po `t1` + druhé čtení R2 (nové TEST otevření nebo zmizelé ID → `INSUFFICIENT_DATA`); `period_end` = `T_end + 3 h`; E1 dva opačné kroky hodin |
| R9.2 alternativa `created_at` | zrušena (§D) |
| NIT retence journald | P2 už journald nepoužívá |
| R9.3 statická kontrola `RDE_TAKE` nestačí, dvě instance, obnova úložišť, sirotci | populace vyžaduje `rde_decision == "P0_8_PLUS_EVIDENCE_COLLECTION"`, cizí původ v TEST → `INSUFFICIENT_DATA`; P4: `MainPID` a `ExecMainStartTimestampMonotonic`, `bot_pids` v `health`, `st_ino`/`st_size` DB, sken sirotků v celé kopii `closed_trades`; §E4 |
| R9.4 pozastavená čtečka drží `SHARED` a blokuje `COMMIT` close | kopie bajtů bez SQLite a bez zámků v samostatném procesu (`-journal` + čítač na offsetu 24, opakování, `quick_check` kopie); E1 `SIGSTOP` exportéru bez `FAILED`; E2 podíl opakování |
| Uzávěrka: připnout exportér, pořadí, první pokus, archiv vstupů `keep_i` a dokladů | §B hashe (exportér a časovač před `T0`), první automatický pokus, archiv s kopií DB žurnálu po `period_end` a doklady P1/P3/P4 |
| R8 §3 částečně (krok hodin, jediný zapisovatel) | P3 bez hodin, P4 |
| R8 §4 částečně (zámek) | R9.4 |

## L. Mapování re-review R10 → rev. 11

| R10 | Kde |
|---|---|
| 1 `disputed` může zvýšit průměr ponechaných (falešný `POSITIVE_PL`) | §B sekundární metriky: dolní mez průměru přes přípustná přiřazení, `K_r = 0` = neúspěch a mez 1 %; minima jen z doložených akcí; E1 protipříklad R10 |
| 1 `stopped_before` bez důkazu pořadí vůči hranici | §B třída 2 jen z `collecting_at_boundary` přečteného na hranici (A2) a uloženého executorem (A3); E1 pozastavení za `boundary` a krok UTC |
| 2 R1 i R2 mohou souhlasně zahrnout otevření zahájené po `t1` | A3 `research.open_mono_ns` v executoru; §B členství `open_mono_ns ∈ [TEST_start_mono, T_end_mono)` a `t1_mono ≥ T_end_mono + 2 h`; P3 `t1_mono < last_pipeline_tick_mono < R2_start_mono`; E1 otevření po `t1` v obou čteních |
| 2 přechodný krok UTC vpřed v TRAIN (look-ahead) | §B fáze TEST monotónně od `freeze` z kroku fitu na serveru; TRAIN fyzicky před kopií TRAIN < `freeze` < `TEST_start_mono`; E1 |
| 3 druhá instance přes `main.py`, obnova obsahu se stejným inode | A3 `research.pid`, `open_seq`, `research_close`; P4 vlastník a souvislá řada `open_seq`; E1 obě situace; E2 dry run před `T0` |
| 4 kopie s přelitou nepotvrzenou stránkou a `ROLLBACK` | §B kopie hlídaná přes `inotify` (`IN_MODIFY` na DB, vytvoření `-journal`), `mmap_size = 0` (E4); E1 případ R10 a obnova horkého journalu mezi kontrolami |
| 4 místo pro archiv | §B `research_archive/` mimo `data/`, kontrola volna 6 GiB + 3 × velikost |
| NIT archiv vstupů TRAIN | §B archiv: kopie výzkumné DB backup API v okně TRAIN, hash se snímkem TRAIN |

## M. Mapování re-review R11 → rev. 12

| R11 | Kde |
|---|---|
| 2 hranice před fitem, otevření v TEST (look-ahead) | A2 `research_ref.boundary_mono_ns` z vytvoření značky; §B podmínka doložené akce `TEST_start_mono ≤ boundary ≤ open < T_end_mono`, jinak `disputed`; E1 pozastavení mezi značkou a executorem přes fit |
| 3 ztráta posledního otevření | A0 `health.paper_open_seq`; §B P4 řada `1 … H` s právě jedním `trade_id`; E1 |
| 3 druhá instance přepsaná hlavním procesem | A3 kontrola inode při vlastním uložení JSON (`foreign_json_writes`), P4; zdůvodnění, proč detekce místo zámku; E1 |
| 4 `research` uniká do Firebase a `learner.record_close` | A3 vyjmutí z `closed_trade` (`:3657`, `:2653`) a očištěná kopie pro účinky (`:3382`, recovery); E1 skutečné argumenty `.add()` a `record_close()` |
| 5 sledování podle cesty, záměna adresáře | §B kopie: `O_DIRECTORY` + `openat`, `inotify` na `/proc/self/fd`, `pread` z drženého fd, `(st_dev, st_ino)` na obou koncích, fronta do `EAGAIN`, `IN_IGNORED`/`IN_Q_OVERFLOW`; E1 záměna adresáře |
| 5 `ftruncate`, atomický zápis VFS | §B „Proč to stačí“ s předpoklady; E4 `compile_options`, `mmap_size`, `ext4`, `delete` u knihovny Pythonu bota; E1 `ftruncate` |
| 1 `stopped_before`: odečet součástí vytvoření značky | A2 (rev. 11/12) |
| NIT nesoulad UTC/mono, sken sirotků | §B vykázání; sken nejdřív se všemi autoritativními ID; E1 sjednoceno |

## N. Mapování re-review R12 → rev. 13

| R12 | Kde |
|---|---|
| 1 starší proces se stejným PID zaplní mezeru v `1 … H` | A3 `proc_nonce`; A0 `health.pid`, `health.proc_nonce`; §B populace a anomálie původu; P1 identita běhu v R1 i R2, `start_ns`; P4 doklady řady jen s `proc_nonce` a `open_mono_ns ≥ start_ns`, jednoznačnost `open_seq` ↔ `trade_id` v obou směrech; E1 protipříklad 1 201 otevření |
| 2 `foreign_json_writes` a sken sirotků nedokládají původ P/L | §B `pnl_known`: sesouhlasení každé projekce s potvrzeným close hlavního běhu (`trade_id`, `proc_nonce`, časy, `pnl_pct`, `pnl_usd`, `outcome` podle mapování projekce); projekce u close, který ji vynechává, chybějící close nebo rozpor → `INSUFFICIENT_DATA`; P4 zdůvodnění detekce; E1 protipříklad druhé instance s `TIMEOUT_NO_PRICE`, mapovací funkce; E2 dry run |
| 3 `research` mění výsledek `read_entries()` (limit 131 072) | A3: `paper_close_research` v téže transakci `prepare`, pole `position` beze změny; `get_open_positions()` bez `research`; `paper_close_journal.py` mezi instalovanými soubory (E4) a v hashi; E1 hranice 131 072 s `current_reason()` a zachovaný test limitu |
| 4 rollback žurnál pod jiným jménem (symbolický odkaz) | §B kopie: krok 0 (cesta bota bez odkazů, kanonický adresář), krok 1 `O_NOFOLLOW`, `S_ISREG`, `st_nlink = 1`, krok 3a jediný držitel `MainPID` přes `/proc/*/fd`, opakování v kroku 5; „Proč to stačí“ případ R12; E4 konstanty cest a `WorkingDirectory`; E1 odkaz s přelitou stránkou, pevný odkaz, cizí držitel, upřesněné časování záměny adresáře |

## O. Mapování re-review R13 → rev. 14

| R13 | Kde |
|---|---|
| 1 chyba výzkumného `INSERT` zablokuje PAPER vstupy | A3: `SAVEPOINT research` po provozním `INSERT`, chyba vrátí jen savepoint a nepropaguje se; tabulka zakládaná při aktivaci; `research_write_errors` v `health`; chybějící doklad člena → `INSUFFICIENT_DATA`; E1 injekce chyby (jeden provozní close, jedna finalizace, `READY`, další otevření projde; skutečná provozní chyba dál `FAILED`); E2 dry run |
| 2 potvrzující `health` se starým `H` | A0 bod 6 a A3: hlídač čte `_LAST_PIPELINE_TICK` před čítačem a obojí zapíše do jednoho řádku; E1 vynucené přepnutí vláken a mutace pořadí |
| 3 tolerance finančních polí změní `FILTER_HELPS` | §B `pnl_known`: přesná rovnost po skutečném mapování (`pnl_pct` / `net_pnl_pct`, `outcome` / `classify_outcome`); primární metrika v `fractions.Fraction`; E1 protipříklad 28 × 40 s rozdílem `6e-14`, nulová Δ a permutace pořadí |
| 4 nepotvrzená stránka po pádu cizího zapisovatele bez držitele | §B dohled `fanotify` (`FAN_MODIFY` s PID) od převzetí do konce exportu, identita `(st_dev, st_ino)` a `st_nlink`, kontinuita (heartbeat, každý další start = `gap`), sken horkých žurnálů při převzetí; „Proč to stačí“; E1 protipříklad pádu přes dočasný odkaz; E2 dry run bez cizích zápisů; E4 podpora `fanotify` a hash dohledu; převzetí |

## P. Mapování re-review R14 → rev. 15

| R14 | Rev. 15 |
|---|---|
| 1 `SQLITE_FULL` u výzkumného `INSERT` vrátí celou transakci a zablokuje PAPER | A3: výzkumný řádek ve vlastní transakci až po provozním commitu (provozní `prepare` beze změny); obal `try/except`, `ROLLBACK` v dalším `try`, nic se nepropaguje; přeskočení při volnu pod rezervou A5; pád mezi commity → chybějící doklad → `INSUFFICIENT_DATA`; E1 `SQLITE_FULL`, selhaný `ROLLBACK`, pád mezi commity, nízké volno |
| 2 nezpracovaná událost `fanotify` ve frontě při čtení logu | §B dohled: `instance_nonce`, vyčtení fronty do `EAGAIN` a pak `fsync` nálezů a záznam `drained`; export čeká na `drained` s `drain_start_mono > t_last_read_mono` téže instance (nejvýš 5 min, jinak `INSUFFICIENT_DATA`); E1 pozdržené zpracování za R2 |
| NIT `outcome` při `pnl_pct = None` | §B `pnl_known`: náhradní klasifikace jen při `pnl_pct` různém od `None`, jinak `NULL` |

## Q. Mapování re-review R15 → rev. 16

| R15 | Rev. 16 |
|---|---|
| 1 úspěšný výzkumný zápis spotřebuje stránku close žurnálu a zablokuje další provozní close | A3: `research_close` jde přes `put_nowait` do prioritní fronty žurnálu rozhodnutí a do jeho DB (kontrola disku A5). `paper_close_journal.py` beze změny, close žurnál bajtově i stránkově shodný s během bez flagu; §B čte `research_close` z kopie DB žurnálu po `period_end`; E1 protipříklad `max_page_count` na hranici, trace SQL a `page_count`; E4 bez `paper_close_journal.py` mezi měněnými soubory |
| NIT pád mezi commity, čítač | E1: pád po `prepare` a před dávkou writeru ověřen po restartu (jedna finalizace, `READY`, chybějící doklad); čítač jen u chyb, při kterých ho proces stihl zvýšit |
