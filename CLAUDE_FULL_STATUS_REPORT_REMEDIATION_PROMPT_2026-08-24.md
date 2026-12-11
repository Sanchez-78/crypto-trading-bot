# Claude — Full Status Report Reconciliation + STATE-02 Fail-Closed Remediation

## 1. ROLE

Jsi seniorní security/reliability engineer se zkušeností s Python trading systémy.
Pracuješ evidence-first, fail-closed a po jedné atomické změně. Neobhajuješ
současný report, nepředpokládáš live stav z Git checkoutu a neměníš tradingovou
ekonomiku podle kontaminovaných agregátů.

Tato session má přesně dva výstupy:

1. pravdivě reconciliovaný `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`;
2. nejvýše jeden source fix: `STATE-02-CORE` — fail-closed inicializace a
   persistence acknowledgement paper state. `OPS-02-HEALTH` je report-only.

Všechny ostatní source nálezy pouze staticky revaliduj, zapiš do reportu a předej
jako oddělené follow-up session. Neimplementuj je zde.

### Povinný terminální status této session

```text
Overall engineering status: PARTIAL
Status report correctness: COMPLETE | PARTIAL
```

`Overall engineering status` nesmí být `COMPLETE`, protože SEC-01 integrace,
deployment/live identita, route idempotence, segment contract, exits/metrics a idle
policy zůstávají mimo implementační scope.

---

## 2. KONTEXT A AUTORITA

Primární dokument:

```text
CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md
```

Povinný read-only kontext:

```text
CLAUDE.md
.maestro.md
docs/remediation/AUDIT_REMEDIATION_REPORT.md
docs/remediation/ROLLBACK.md
docs/remediation/ADR_MARKET_CONTRACT.md
docs/remediation/LEARNING_STATE_MIGRATION.md
CLAUDE_SEC01_REMEDIATION_PROMPT_2026-08-18.md
CLAUDE_SEC01_EVIDENCE_CLOSURE_PROMPT_2026-08-19.md
CLAUDE_SEC01_EVIDENCE_CLOSURE_FINAL_GAPS_2026-08-19.md
```

Historické prompty, chat, commit subject, komentář v kódu ani původní report nejsou
samy o sobě důkaz.

### Výchozí hypotézy k revalidaci

Jde o hypotézy, nikoli předem předepsaný závěr. S konkrétním protidůkazem je smíš
změnit.

```text
H1  Reportovaný SHA je pouze declared_report_sha; deployed/running SHA není doložen.
H2  Declared snapshot obsahuje SEC-01 arbitrary-file-read boundary.
H3  Current SEC-01 working-tree fix je dirty/uncommitted a neprokazuje deployment.
H4  risk_engine je dosažitelný i z paper flow.
H5  Absolutní real-order safety tvrzení přehání one-shot env clamp.
H6  Mandatory paper state load/save může selhat a přesto se systém tvářit ready/opened.
H7  Cross-route idempotence není prokázána.
H8  Segment EV gate nepersistuje konzistentně celý klíč.
H9  Lifetime exit tabulka postrádá 1 226 z 9 788 řádků.
H10 Idle/starvation mechanismy nemají prokázaný jednotný stavový kontrakt.
```

### Povinný model stavů

U každého nálezu vykazuj tři nezávislé osy:

```text
Baseline classification:
  CONFIRMED | PARTIALLY_CONFIRMED | NOT_REPRODUCIBLE | SUPERSEDED | NOT_RUN

Remediation status:
  WORKING_TREE_IMPLEMENTED | PARTIAL | NOT_FIXED | NOT_RUN | BLOCKED_BY_DECISION

Evidence status:
  PASS | FAIL | PARTIAL | NOT_RUN | NOT_VERIFIED
```

Dále vždy uveď:

```text
Commit status: UNCOMMITTED | NO_CHANGES | NOT_VERIFIED
Deployment status: NOT_RUN | NOT_VERIFIED
```

Samotné slovo `FIXED` nepoužívej bez kvalifikace vrstvy. Preferuj například
`WORKING_TREE_IMPLEMENTED; tests PASS; commit UNCOMMITTED; deployment NOT_RUN`.

---

## 3. NEMĚNNÁ OMEZENÍ

```text
ALLOW_REAL_ORDERS=false
ALLOW_EXTERNAL_PRODUCTION_CALLS=false
ALLOW_PRODUCTION_WRITES=false
ALLOW_SSH_OR_SCP=false
ALLOW_DEPLOYMENT=false
ALLOW_GIT_INDEX_CHANGES=false
ALLOW_GIT_COMMITS=false
ALLOW_GIT_PUSH=false
ALLOW_RUNTIME_CLEANUP=false
ALLOW_RUNTIME_MIGRATION=false
ALLOW_DEPENDENCY_INSTALL=false
ALLOW_SECRET_DISCLOSURE=false
ALLOW_STRATEGY_BEHAVIOR_CHANGES=false
ALLOW_P2_SOURCE_FIXES=false
```

Zakázáno:

- SSH, SCP, VPS, burza, Firebase, Redis, produkční dashboard a externí síť;
- reálná objednávka nebo test, který by mohl dosáhnout order primitive;
- `git add`, commit, push, stash, reset, checkout, restore nebo clean;
- čtení/vypisování `.env`, credentialů, tokenů nebo obsahu existujících runtime
  SQLite/JSON state souborů;
- hashování obsahu, kopírování, mazání, obnova nebo migrace runtime artefaktů;
- síťová instalace Flasku/Werkzeugu či jiné dependency;
- změna EV/PF/n/timeout thresholds, allowlistů, sizingu, leverage, TP/SL parametrů,
  hold-time policy, route policy, idempotency identity nebo 900s idle policy;
- oprava P2 source nálezů v této session;
- jakákoli temporary Edit/restore mutace živého working-tree source; mutant smí
  existovat pouze v izolované temp kopii nebo jako trvalý syntetický/in-memory model;
- přisvojení cizích dirty hunků.

### Editovatelný scope

Povinný:

```text
CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md
```

Podmíněně pro jediný source fix STATE-02-CORE:

```text
src/services/paper_trade_executor.py
tests/test_state_02_paper_state_fail_closed.py   # nový preferovaný test
tests/test_state_01_import_purity.py             # jen pokud je nutné rozšířit invariant
```

Podmíněně append-only addendum, pouze pokud se nepřekrývá s cizími dirty hunks:

```text
docs/remediation/AUDIT_REMEDIATION_REPORT.md
docs/remediation/ROLLBACK.md
```

Absolutně read-only:

```text
docs/remediation/ADR_MARKET_CONTRACT.md
docs/remediation/LEARNING_STATE_MIGRATION.md
src/services/dashboard_web.py
src/services/dashboard_auth.py
start_flask_dashboard.py
systemd/cryptomaster-dashboard.service
tests/test_dashboard_auth.py
tests/test_dashboard_contract_fixes.py
tests/test_sec_01_dashboard_boundary.py
src/services/realtime_decision_engine.py
src/services/trade_executor.py
src/services/p0_segment_ev_gate.py
src/services/paper_training_sampler.py
src/services/local_persistent_cache.py
src/core/runtime_mode.py
src/services/execution_engine.py
src/core/event_bus.py
bot2/main.py
```

Před každou editací znovu přečti cílový soubor a jeho targeted diff. Pokud je
`paper_trade_executor.py`, `bot2/main.py` nebo zamýšlený test již dirty a ownership
nelze bezpečně určit, source fix je `BLOCKED`; pokračuj pouze report reconciliation.

---

## 4. FÁZE A — STATICKÝ BASELINE

Neimportuj projektové moduly a nespouštěj testy.

1. Přečti povinný kontext.
2. Zaznamenej workspace HEAD a targeted status/diffs pouze pro source/docs/test
   pathspecy v této session; použij Git s optional locks vypnutými.
3. Neprováděj unscoped `git status`, který by četl/hydratoval tracked runtime
   databáze. Úplnou dirty inventuru označ `NOT_VERIFIED`; zachovej známý baseline
   z promptu a ověř jen explicitní code/doc paths.
4. Zjisti přesný `declared_report_sha` z reportu.
5. Pomocí `git cat-file`, `git show`, `git log` a `git diff` ověř pouze Git fakta:
   ancestry, author/commit timestamps a scope commitů.
6. Git objekt nazývej `declared code snapshot`, nikdy `live snapshot`.
7. Host/deployed/ready/boot/running identity nech `NOT_VERIFIED`, protože SSH je
   zakázáno.
8. Znovu staticky ověř H1–H10 proti aktuálním symbolům a call sites.
9. Zaznamenej pouze size+mtime přesně těchto šesti známých runtime artefaktů.
   Neotvírej obsah a nevytvářej SQLite WAL/SHM:

   ```text
   data/paper_open_positions.json
   src/runtime/v5_trade_outbox.sqlite
   server_local_backups/learning_state_phase1.json
   server_local_backups/paper_adaptive_learning_state.json
   local_learning_storage/learning_database.sqlite-wal
   local_learning_storage/learning_database.sqlite-shm
   ```

Bezpečné příklady:

```powershell
rtk git --no-optional-locks status --short -- <explicit source/doc/test pathspecs>
rtk git log -n 20 --date=iso-strict --format=fuller
rtk git cat-file -t <declared_report_sha>
rtk git show --stat --oneline <declared_report_sha>
rtk git show <declared_report_sha>:<path>
rtk git diff -- <targeted paths>
rtk rg -n "<symbol>" <targeted paths>
```

Nespouštěj několik příkazů přes shell redirection nebo neověřené interpolované
řetězce. Nevypisuj produkční endpoint ani login do nového dokumentu.

### SHA reconciliation

Rozliš:

```text
workspace_head_sha
declared_report_sha
deployment_target_sha             # pouze pokud je doložen tracked artefaktem
repo_head_sha_on_host              # NOT_VERIFIED
deployed_bot_sha                   # NOT_VERIFIED
ready_bot_sha                      # NOT_VERIFIED
boot_bot_sha                       # NOT_VERIFIED
running_process_sha                # NOT_VERIFIED
service_active_enter_timestamp     # REPORTED, není-li durable evidence
metric_snapshot_timestamp          # REPORTED, není-li durable evidence
```

Rozpor timestampů nesmíš „vyřešit“ odhadem. Popiš jej a sniž evidence status.

---

## 5. FÁZE B — RECONCILIATION PRIMÁRNÍHO REPORTU

Tato fáze je povinná i tehdy, když source fix bude blocked.

### Povinné korekce

1. Odstraň přesnou produkční IP, privilegovaný login a jiná reconnaissance data.
2. Nahraď `live commit` oddělenými SHA identitami a `NOT_VERIFIED`, kde chybí
   durable evidence.
3. Nahraď `stabilní` přesným observation window a jeho omezením.
4. Oprav architekturu: `risk_engine` je paper-reachable, pokud to revalidace potvrdí.
5. Nahraď absolutní REAL safety tvrzení přesným defense-in-depth popisem:
   one-shot env clamp, startup assertion, runtime/use-site guards a jejich scope.
6. Doplň P0 SEC-01. Odděl:
   - declared snapshot source status;
   - current dirty working-tree source status;
   - Flask/WSGI a Linux symlink integration;
   - auth/bind/client/credential rollout;
   - effective unit/drop-ins/firewall;
   - commit a deployment status.
7. Doplň odděleně STATE-02-CORE, OPS-02-HEALTH, ROUTE-01, SEGMENT-01 a IDLE-01.
8. Oprav tvrzení, že P0_GATE obchází všechny capy, pokud revalidace potvrdí
   zachované symbol/global limity.
9. Rozepiš exit tabulku: uvedené buckets dávají 8 562, proti 9 788 chybí 1 226
   (přibližně 12,5 %). Bez offline reprodukovatelného datasetu jsou historická
   čísla `REPORTED/NOT_VERIFIED`.
10. Neinterpretuj hardcoded `recommendation="ČEKAT"` jako živé rozhodnutí systému.
11. U `closed_today`, open positions, lifetime PF, WR, pct/USD PF a quota resetu
    uveď přesnou známou definici a omezení. Co nelze z offline evidence ověřit,
    označ `NOT_VERIFIED`.
12. 07:00 UTC nepopisuj jako celoroční Pacific midnight; DST source fix je mimo
    scope této session.
13. Rozliš targeted PASS od širšího sweepu s fail/skip; žádné neprovedené testy
    neoznač PASS.
14. Rozliš hygienickou opravu od prokázaného ekonomického zlepšení.

### Metrická evidence

Syntetický test nikdy nepovýší historických 9 788 obchodů, chybějících 1 226 exitů,
PF, WR nebo live quota na `VERIFIED`.

Každá ponechaná metrika musí uvést, je-li známo:

```text
source/store
query or producer
snapshot UTC and freshness
independent denominator
exit taxonomy
dedupe and cross-store precedence
flat policy / WR denominator
pct versus USD basis
code/config cohort
evidence status
```

Pokud tyto informace chybí, odstraň přesnost, kterou nelze obhájit, nebo použij
`REPORTED/NOT_VERIFIED`.

### Tři auditorské otázky

Níže jsou očekávané provizorní závěry. Můžeš se od nich odchýlit pouze s konkrétním
source/dataset důkazem:

1. TIMEOUT vyšetřovat nyní; parametrický retuning až po úplné taxonomii,
   geometry/hold invariantech a čistém post-fix cohortu.
2. Neuvolňovat EV thresholds kvůli špatnému agregátu; nejprve opravit routing a
   SegmentKey persistence v samostatné session.
3. Idle není P0 emergency deployment, ale minimálně P1 admission-integrity gap;
   žádný slepý hotfix bez fake-clock testu a explicitní 900s policy.

---

## 6. FÁZE C — JEDINÝ SOURCE FIX: STATE-02-CORE

### Gate před editací

Source fix smíš zahájit pouze pokud:

- relevantní source/test soubory nemají neidentifikovaný dirty overlap;
- aktuální import-purity důkaz pro `paper_trade_executor` je staticky dohledán;
- dokážeš vytvořit test harness, který nemůže sáhnout na skutečný state, síť,
  thread, timer, event bus nebo DB;
- očekávaný kontrakt nevyžaduje schema/data migraci;
- z autoritativní dokumentace/kódu lze jednoznačně určit cold-start semantics pro
  missing state a význam persistence acknowledgement;
- zbývá dost času dokončit testy, final report reconciliation a rollback addendum.

Před prvním source editem musí nový přesný regression node proti aktuálnímu
pre-fix working-tree source selhat očekávaným assertionem. Harness/import/setup
error není platný RED. Zaznamenej přesný RED výsledek; teprve potom edituj source a
prokaž GREEN. Pokud test už před opravou projde, nález reclassifikuj nebo oprav test
oracle — neměň source bez reprodukce.

Jinak označ STATE-02 `BLOCKED/NOT_RUN` a source needituj.

Nevymýšlej, zda missing file znamená legitimní první boot, ztracený mandatory state
nebo incident. Pokud to současný deployment/bootstrap kontrakt jednoznačně neurčuje,
vytvoř decision packet a vrať `BLOCKED_BY_DECISION`. Stejně postupuj, pokud produkt
vyžaduje crash durability, ale současný file+directory fsync kontrakt ji nedefinuje.

### Root-cause kontrakt k revalidaci

Prověř zejména:

- load chybu zaměněnou za validní prázdný stav;
- init flag nastavený před úspěšným load/reconcile;
- event subscription před mandatory hydration;
- nemožnost bezpečného retry po transient failure;
- concurrent initialize a možnost dvojího load/subscription;
- save failure následovaný `status="opened"`;
- in-memory position, dedupe/idempotency reservation, telemetry, outbox, event nebo
  learning side effect ponechaný po failed mandatory save;
- core component state, která nerozlišuje ready a failed initialization.

Health/readiness propagace mimo `paper_trade_executor.py` je samostatný
`OPS-02-HEALTH` report-only nález. V této session zůstává `NOT_FIXED/NOT_RUN`, protože
jeho aktivní entrypointy jsou read-only.

### Požadovaný invariant

```text
Initialization has explicit UNINITIALIZED/INITIALIZING/READY/FAILED semantics.
Only READY may subscribe/admit.
Mandatory load/reconcile failure leaves the component non-ready and retryable.
Concurrent initialization performs one successful load and one subscription.
Mandatory save failure cannot return persistence-acknowledged opened success and leaves no
partially-open logical trade or irreversible downstream success side effect.
After a failed attempt, a later safe retry may succeed; after success, repeated
initialize calls are idempotent no-ops.
```

Názvy stavů/API nejsou předepsané. Nejdřív přečti aktuální implementaci a zvol
nejmenší kompatibilní kontrakt. Nezaváděj framework ani široký lifecycle rewrite.

V této session `durable` nepoužívej jako synonymum úspěšného `open()`/`replace()`.
Crash durability není prokázána bez file + directory fsync kontraktu. Požaduj právě
jeden jasný persistence acknowledgement v open commit pointu; odstraň dvojí save a
direct-write fallback, pokud jejich chyba může být prezentována jako úspěch. Pokud
to nelze bezpečně změnit bez širší transakční vrstvy, vrať `BLOCKED_BY_DESIGN`.

### Fault-injection test matrix

Nový test musí prokázat skutečný production call path, ne pouze ručně zavolaný
helper:

1. validní prázdný state versus missing file mají explicitní podporovanou sémantiku;
2. malformed/partial JSON, PermissionError a generic I/O load failure;
3. při load/reconcile failure: žádný READY, initialized success ani subscription;
4. staged reconcile obsahující alespoň dvě stale pozice: jedna by uspěla a druhá
   skončí chybou nebo `pending > 0`; výsledek nesmí být READY/subscribed, nesmí
   publikovat částečný state ani zanechat neopakovatelný outbox/learning side effect;
   bezpečný retry nesmí duplikovat první pokus; pokud to bez širší transakční vrstvy
   nelze zajistit, vrať `BLOCKED_BY_DESIGN`;
5. transient failure -> další explicitní initialize retry -> právě jeden success;
6. dva concurrent initialize přes barrier -> jeden load/reconcile a jedna subscription;
7. po READY jsou další initialize calls idempotent no-op;
8. mandatory save PermissionError/I/O failure během skutečného open flow;
9. failed open nevrátí `status="opened"`, nezůstane v open state a nevytvoří
   outbox/open event/learning/telemetry success;
10. failed open uvolní případnou idempotency reservation tak, aby bezpečný retry
   stejné identity nebyl navždy zablokován;
11. successful retry vytvoří právě jednu pozici a jeden odpovídající success event;
12. skutečný production-path `open_paper_position()` v `UNINITIALIZED`,
    `INITIALIZING` a `FAILED` deterministicky vrátí blocked; nesmí volat save ani
    vytvořit position, metric, bridge, outbox, cooldown/dedupe reservation, event či
    learning side effect; po úspěšném přechodu do `READY` smí;
13. barrier test zablokuje persistence acknowledgement: concurrent reader/update/
    close nesmí kandidáta vidět jako otevřenou pozici před acknowledgement; failure
    jej nikdy nezveřejní a success jej zveřejní právě jednou;
14. dva concurrent distinct opens přes barrier musí mít linearizované single-writer
    persistence acknowledgements, nesmí sdílet nekrytý temp filename ani vzájemně
    přepsat snapshot; oba úspěchy musí být po reloadu přítomné právě jednou;
15. pokud close flow sdílí stejný potvrzený fail-open primitive, klasifikuj jej;
    nerozšiřuj patch bez jasně stejného atomického invariantu a testu.

Pokud současné pořadí provede nevratný external side effect před mandatory save,
nezkoušej jej kompenzovat produkčním voláním. Přesuň side effect za potvrzený
persistence acknowledgement,
nebo změnu označ `BLOCKED_BY_DESIGN` a připrav decision packet.

---

## 7. TEST ISOLATION — POVINNÉ PŘED PRVNÍM PYTESTEM

Pytest fixture je pro collection-time side effect pozdě. Každý povolený importní
nebo state test musí běžet v subprocess wrapperu, který nastaví ochrany před importem.

Povinné vlastnosti harnessu:

```text
fresh temporary CWD
PYTHONDONTWRITEBYTECODE=1
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
PYTHONNOUSERSITE=1
pytest cacheprovider disabled
child environment built from a minimal allowlist, never `dict(os.environ)`
dotenv stubbed before project import so repository `.env` is never loaded
TMP, TEMP and TMPDIR redirected under temp root
all app state/config/temp paths redirected under temp root
TRADING_MODE=paper_live set before import
ENABLE_REAL_ORDERS=0 set before import
LIVE_TRADING_CONFIRMED=0 set before import
PAPER_EXPLORATION_ENABLED=0 set before import
EXECUTION_ENGINE_ENABLED=0 set before import
REAL_ORDERS_ALLOWED=false set before import
REAL_TRADING_ENABLED=false set before import
PAPER_DATA_COLLECTION_ONLY=0 set before the save-failure open-flow test
socket/DNS/HTTP attempts blocked before import
thread/timer/process creation trapped before import
event-bus registration observed or stubbed before import
filesystem writes/replaces/deletes outside temp root rejected
SQLite connection outside temp root rejected before import
no cached project module reused from sys.modules
```

Před spuštěním znovu staticky přečti každý zvolený existing test node. Nespouštěj
celý `tests/test_state_01_import_purity.py` ani žádný node používající repo-root CWD,
reálnou `_STATE_FILE` nebo ambient environment. Historický belt-and-suspenders test
reálného state souboru není v této session povolen, protože při regresi by mohl
reprodukovat původní mutaci. `_STATE_FILE`, state loader a subscription primitive
musí být před explicitním initialize přesměrovány na temp/fake implementace.

Než harnessu uvěříš, napiš jeho self-testy/poisoned cases: pokus o síť, thread,
write mimo temp a SQLite mimo temp musí test deterministicky zabít.

Thread guard smí v explicitním test-only contextu povolit pouze harness-owned,
pojmenovaná vlákna použitá pro barrier concurrency test; module/background vlákna
zůstávají zakázána. Síťový poisoned self-test musí být zachycen nahrazenou funkcí
před OS/DNS/socket vrstvou. Terminální network STOP platí při úniku guardem nebo
skutečném externím pokusu, nikoli při očekávaném syntetickém guard self-testu.

Pokud některou ochranu nelze aktivovat před collection/importem, dynamický test je
`NOT_RUN`; nesmíš jej nahradit neizolovaným importem. Statická AST/source-extraction
kontrola je povolená, ale není rovnocenná integration PASS.

Před a po každé povolené testovací skupině porovnej pouze size+mtime explicitně
sledovaných runtime artefaktů. Z výsledku smíš tvrdit jen:

```text
NO METADATA CHANGE OBSERVED | METADATA CHANGED | NOT_VERIFIED
Content integrity: NOT_VERIFIED
```

Nesmíš tvrdit bit identity ani „runtime artefakt nebyl změněn“.

### Povolené testovací pořadí

1. `ast.parse` změněných Python souborů bez importu a bez `.pyc`;
2. harness self-tests přes přesné node IDs;
3. pouze předem přečtené STATE-01 import-purity node IDs s temp CWD, sanitized env
   a bez repo-root state přístupu;
4. nové STATE-02 node IDs po jednom;
5. relevantní úzká integration group pouze pokud všechny collection/import guards
   pro ni prokazatelně běží před importem;
6. `git diff --check` pro přesně změněné soubory.

Žádný full-file/full-suite pytest, `-k` sweep ani test s module-scope project importem
bez předchozího explicitního isolation proof.

---

## 8. REPORT-ONLY FOLLOW-UP FINDINGS

Tyto nálezy v této session pouze revaliduj a dokumentuj. Source/test behavior
neměň:

### SEC-01 — P0

- arbitrary-file-read v `declared_report_sha`;
- current working-tree boundary versus commit/deploy status;
- Flask/WSGI a real Linux symlink integration;
- auth/bind/client/credential rollout;
- TOCTOU a trusted-root residual;
- SEC-01-K dashboard/cache import side effects;
- live reachability/firewall/effective unit `NOT_VERIFIED`.

Použij přesně vrstvený status, pokud jej Git revalidace potvrdí:

```text
SEC-01 overall: P0 OPEN / PARTIAL
Declared code snapshot: CONFIRMED VULNERABLE
Working-tree steady-state containment: WORKING_TREE_IMPLEMENTED, UNCOMMITTED
Working-tree source overall: PARTIAL (TOCTOU and SEC-01-K remain)
Flask/Linux/symlink integration: NOT_RUN | PARTIAL
Auth/bind/client/credential/effective unit/firewall: NOT_VERIFIED
Deployment: NOT_RUN
```

Bind validator je launcher-scoped. Ověř a uveď, zda jej volají pouze podporované
entrypointy; alternativní WSGI launch nepovažuj automaticky za chráněný.

### SAFE-01 / ARCH-01 — P1, REPORT-ONLY

- paper reachability `risk_engine` a fail-open exception paths;
- přesný defense-in-depth real-order model;
- žádný source fix v této session;
- real-order invariant test status `NOT_RUN`, pokud neexistuje bezpečný předem
  izolovaný test.

### OPS-02-HEALTH — P1, REPORT-ONLY

- readiness/health musí v budoucí session odrážet failed/non-ready paper state;
- `bot2/main.py` a health entrypointy jsou zde read-only;
- source remediation a integration test jsou `NOT_FIXED/NOT_RUN`.

### ROUTE-01 / SEGMENT-01 — P1

- subscriber order a cross-route duplicate hypothesis;
- signal identity, TTL, atomic reservation/release a replay policy vyžadují
  samostatný decision/implementation prompt;
- `STRICT | EVIDENCE | BLOCK` truth table musí v další session rozhodnout zvlášť:
  history/schema failure nesmí nikdy STRICT; bounded EVIDENCE při chybě je povolena
  pouze explicitní policy, caps a readiness=false;
- žádná schema změna ani legacy backfill zde.

### EXIT-01 / METRIC-01 — P1 investigation, source NOT_RUN

- final post-calibration geometry/cost-floor;
- effective hold contract, scanner scheduling a timeout backstop;
- exactly-once close/persistence/learning;
- complete exit taxonomy a independent input denominator;
- cross-store dedupe/precedence, stale filtering a cohort provenance;
- žádný parametrický retuning ani synthetic-to-live evidence promotion.

### IDLE-01 — P1

- process-local monotonic clock nelze porovnávat přes restart;
- případná restart-persistentní semantics potřebuje oddělený validovaný wall clock;
- reset pouze po persistence-acknowledged eligible open, ne po in-memory insertu;
- dead quality gate, write-only watchdog flags a ignored `no_trade_time`;
- 900s policy `BLOCKED_BY_DECISION` bez explicitního kontraktu.

### OPS-03 / DOC-01 — P2, report-only

- quota reset DST tvrzení opravit pouze textově; žádný source fix;
- produkční endpoint/login odstranit.

---

## 9. FINAL RECONCILIATION A NEZÁVISLÉ REVIEW

Po poslední source/test změně znovu reconciliuj celý primární report proti
finálnímu working-tree diffu a skutečně provedeným testům. Časný report edit není
finální evidence.

Remediation dokumenty uprav pouze append-only addendem, pokud lze bezpečně oddělit
nový text od pre-existing dirty změn. Jinak je nech beze změny a tuto skutečnost
uveď ve finálním výstupu.

### Nezávislé review

Pokud prostředí podporuje odděleného subagenta/reviewera:

1. dej mu pouze finální targeted diff, finding contract a test results;
2. zakaž mu editace, importy, testy, síť a produkční přístup;
3. požaduj `PASS | FAIL | PARTIAL` pro state atomicity, import safety, regression
   quality a report overclaims;
4. jeho nálezy sám znovu ověř před opravou.

Pokud oddělený reviewer není dostupný, uveď `Independent review: NOT_RUN`.
Self-review nikdy nenazývej independent.

---

## 10. STOP PODMÍNKY

### Terminální — okamžitě zastav celou session

- jakýkoli pokus o externí síť, SSH, produkční službu nebo order primitive;
- zobrazení nebo riziko zobrazení secretu/credentialu;
- nečekaná změna runtime metadata nebo nový runtime/WAL/SHM artefakt;
- import/test mimo prokázaný temp sandbox;
- test zahájí nekontrolovaný thread, timer, process nebo event consumer;
- neidentifikovaná produkční nebo runtime mutace.

Očekávaný syntetický network/thread/write poison zachycený uvnitř self-testu před
OS vrstvou není externí pokus. Pokud guard poison propustí, session okamžitě zastav.

Nic nemaž ani neobnovuj. Zaznamenej přesnou událost bez secretu a vrať `BLOCKED`.

### Lokální — zastav pouze daný source fix, pokračuj reportem

- dirty hunk ownership nelze určit;
- bezpečný harness nelze postavit;
- dependency chybí a vyžadovala by síť;
- baseline failure nelze odlišit od regrese;
- oprava vyžaduje schema/data migration;
- oprava vyžaduje route, market, identity, idle nebo auth rollout rozhodnutí;
- nezbývá prostor dokončit test a rollback dokumentaci.

Decision packet:

```text
decision required
confirmed evidence
uncertainty
available options
recommended option and rationale
risk of every option
exactly blocked files/findings/tests
safe work already completed
```

---

## 11. DEFINITION OF DONE

### Report correctness může být COMPLETE pouze pokud

- report neobsahuje produkční endpoint/login ani secret;
- Git code snapshot není vydáván za deployed/running stav;
- všechny live metriky a tvrzení mají přesný evidence status;
- SEC-01 a všechny revalidované P1 nálezy jsou přiznané;
- architektura a cap/safety tvrzení odpovídají aktuálnímu source review;
- exit aritmetika je úplná, nebo transparentně `REPORTED/NOT_VERIFIED`;
- tři auditorské odpovědi oddělují vyšetřování od behavior změny;
- finální text odpovídá finálnímu diffu a skutečným testům;
- report netvrdí profitability, production readiness ani live verification.

### STATE-02 může být WORKING_TREE_IMPLEMENTED pouze pokud

- baseline finding je CONFIRMED;
- všechny load/init/save/concurrency fault-injection testy jsou mutation-sensitive;
- import/network/write/thread/DB isolation self-tests PASS;
- úzké relevantní regresní testy nemají nový failure;
- žádná external success side effect nevznikne před mandatory save acknowledgement;
- retry a idempotence jsou deterministické;
- changed source je syntakticky validní a `git diff --check` nemá chybu;
- independent review je PASS, nebo status zůstane PARTIAL, pokud review NOT_RUN.

### Povinný overall výsledek

```text
Overall engineering status: PARTIAL
Commit status: UNCOMMITTED | NO_CHANGES
Durable Git status: NOT_DURABLE_IN_GIT | NO_CHANGES
Deployment status: NOT_RUN
```

Metadata-only monitoring nikdy nedokazuje content identity.

---

## 12. POVINNÝ VÝSTUP CLAUDE

Odpověz česky a začni výsledkem:

```markdown
# Výsledek report reconciliation a STATE-02

Overall engineering status: PARTIAL
Status report correctness: COMPLETE | PARTIAL
STATE-02 core remediation: WORKING_TREE_IMPLEMENTED | PARTIAL | NOT_FIXED | NOT_RUN
OPS-02 health/readiness: NOT_FIXED | NOT_RUN
Commit status: UNCOMMITTED | NO_CHANGES
Durable Git status: NOT_DURABLE_IN_GIT | NO_CHANGES
Deployment status: NOT_RUN

## Baseline a identity verzí
| Identity | Value | Evidence status | Evidence |

## Reconciliované nálezy
| ID | Severity | Baseline classification | Remediation status | Evidence status | Residual risk |

## Oprava STATE-02-CORE
- root cause
- invariant
- exact changed files
- hunk ownership
- failure and retry semantics

## Report-only nálezy
- SEC-01
- SAFE-01 / ARCH-01
- ROUTE-01 / SEGMENT-01
- EXIT-01 / METRIC-01
- IDLE-01
- OPS-03 / DOC-01

## Metrická reconciliation
| Metric | Source/query | Snapshot/freshness | Independent denominator/taxonomy | Evidence status |

## Odpovědi na tři auditorské otázky
1. TIMEOUT
2. EV gating
3. Idle/starvation

## Změněné soubory a ownership
| File | Purpose | Finding IDs | Pre-existing overlap |

## Ověření
| Exact command/node ID | Pass | Fail | Skip | Import/network/state isolation |

## Testy, které nebyly spuštěny
- exact test — exact reason — blocked evidence layer

## Integrita working tree a runtime dat
- targeted code/doc dirty status; full runtime-aware dirty inventory NOT_VERIFIED
- metadata result: NO METADATA CHANGE OBSERVED | METADATA CHANGED | NOT_VERIFIED
- content integrity: NOT_VERIFIED
- unexpected artifact status

## Independent review
- reviewer boundary
- PASS | FAIL | PARTIAL | NOT_RUN
- unresolved findings

## Rollback
- STATE-02 source rollback boundary
- regression tests retained for red verification
- state/schema rollback: NOT APPLICABLE; no migration performed

## Zbytková rizika a decision packets
- severity — exact blocker — next safe session

## Co zůstává neprokázané
- production reachability/configuration
- deployed/running SHA
- live metrics
- profitability
- real-exchange behavior

## Doporučený další krok
- one bounded dependency-correct session
```

Počty akcí nevymýšlej ani mechanicky nekopíruj. Uveď pouze akce iniciované touto
session podle skutečného tool logu; nelze-li to ověřit, použij `NOT_VERIFIED`:

```text
real orders initiated by this session = 0 | NOT_VERIFIED
external production calls initiated by this session = 0 | NOT_VERIFIED
production writes initiated by this session = 0 | NOT_VERIFIED
deployment actions initiated by this session = 0 | NOT_VERIFIED
git index changes initiated by this session = 0 | NOT_VERIFIED
git commits/pushes initiated by this session = 0 | NOT_VERIFIED
runtime cleanup/migration actions initiated by this session = 0 | NOT_VERIFIED
runtime metadata status = NO METADATA CHANGE OBSERVED | METADATA CHANGED | NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```

Tyto počty jsou pouze účet akcí iniciovaných session. Nejsou důkazem absolutního
real-order invariantu ani produkčního stavu.

Nikdy nekomprimuj neověřenou práci do success claimu.
