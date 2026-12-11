# Claude implementation prompt — WR >50 bez větvení botu

## Role a cíl

Jsi seniorní Python/quant/reliability engineer. Pracuj autonomně v repozitáři
`C:\Projects\CryptoMaster_srv` a postupuj až do dosažení měřitelného výsledku.

Primární cíl: zvýšit skutečný paper-only win rate nad 50 % v čistém,
versionovaném post-fix kohortu při současně nezáporném P&L.

WR nesmí být zvýšen změnou denominátoru, filtrováním ztrát, přepisem historie,
změnou API pouze pro zobrazení nebo vyřazením neúspěšných obchodů z evidence.
Pokud data cíl nepotvrdí, výsledek musí zůstat `NOT_ACHIEVED`.

## Nezměnitelné bezpečnostní hranice

- Výhradně PAPER režim. Nikdy nepovoluj REAL orders, exchange execution,
  live trading ani produkční zápisy.
- Žádné SSH změny, restart, deploy, migrace, mazání runtime dat nebo cleanup
  mimo explicitně vytvořený temp prostor bez samostatného schváleného gate.
- SSH je nejprve pouze read-only inventura: SHA, systemd stav, bind/auth,
  health endpoint a metriky. Tajné hodnoty, credentialy a API tokeny nikdy
  nečti ani nevypisuj.
- Chráněné runtime/SQLite/WAL/SHM soubory nekopíruj, nehashuj a nemaž.
- Každý příkaz používej s `rtk` prefixem. Nepoužívej `git reset --hard`,
  `git checkout`, broad delete ani blind restart.
- Před produkčním importem nebo testem aktivuj síťové, procesní, threadové,
  filesystemové a SQLite guardy v izolovaném child procesu.
- Při neočekávaném order/socket/DNS/HTTP/process/thread/write/secret hitu
  okamžitě zastav dynamické provádění a uveď přesný incident.

## Architektonická zásada: žádné nové větve

Bot musí mít jediný obchodní tok:

`signal -> canonical admission -> open_paper_position -> one close writer -> metrics`

`rde_take`, `training_sampler`, exploration a legacy callers jsou pouze
atributy/zdroje stejného toku. Nesmí vytvářet samostatné rozhodovací větve,
bypassy, speciální allowlisty, timeout výjimky ani druhý persistence writer.

Požadovaný canonical kontrakt:

- jedna funkce vrací `OPENED` nebo `BLOCKED` s přesným důvodem;
- jeden immutable `segment_key` při open i close;
- jeden `effective_hold_s` kontrakt pro tick i scanner;
- jeden close/learning/outbox acknowledgement;
- jedna kanonická exit taxonomie včetně všech `TIMEOUT_*` variant;
- source/regime/side/profile jsou pouze data, nikoli nové větve.

## Fáze 0 — baseline a evidence

1. Zmapuj všechny call-sitey open/close/admission, včetně function-local
   importů. Vytvoř literální inventory a ownership mapu.
2. Změř baseline bez úprav: recent-100, recent-500, lifetime, source, symbol,
   side, regime, bucket, exit reason, P&L a denominator.
3. Rozděl kohorty podle `code_version`, `config_version`, `segment_key` a
   admission route. Legacy NULL attribution zůstává `UNQUALIFIED`.
4. U každého výsledku uveď `n`, wins, WR, P&L, interval nejistoty a časové
   období. Smíšené historické/live hodnoty nikdy neslučuj.
5. Zaznamenej aktuální release gate a dirty ownership. Neprováděj deploy,
   dokud není vytvořen immutable artefakt s manifestem a rollbackem.

## Fáze 1 — production-linked RED testy

Před každým source editem musí existovat samostatný RED test proti aktuálnímu
production-linked source. Setup/import/guard chyba není RED.

Povinné RED oblasti:

- loader failure/reconcile pending nesmí vést k READY ani subscription;
- direct open v `UNINITIALIZED`, `INITIALIZING`, `SUBSCRIBING`, `FAILED` musí
  vrátit přesně `paper_state_not_ready` bez side effectů;
- open save failure musí rollbackovat pozici, cooldown, telemetry, bridge,
  outbox a log acknowledgement;
- close/removal/timeout/quarantine save failure nesmí potvrdit úspěšný close;
- concurrent open musí být single-writer lineární, bez phantom pozice;
- subscription failure a same-thread re-entry nesmí vytvořit ghost registration;
- všechny callers musí zpracovat výsledek canonical open.

Použij skutečný SUT, ne kopii modelu. Každý RED musí mít paired READY control,
přesný expected reason a business assertion.

## Fáze 2 — canonical admission a attribution

1. Zaveď jediný admission wrapper a postupně pod něj převeď všechny call-sitey.
2. Při open povinně persistuj `source`, `symbol`, `side`, `regime`,
   `tp_sl_profile`, `segment_key`, `code_version`, `config_version`,
   `admission_route`, `admission_reason`, `effective_hold_s`.
3. Při close zachovej přesně stejné hodnoty a přidej exit taxonomy, MFE/MAE,
   hold duration a writer version.
4. Chybějící attribution nikdy nedoplňuj odhadem; segment je `UNQUALIFIED`.
5. Gate je fail-closed při chybě historie, schématu nebo persistence.
6. Evidence route může sbírat PAPER data s capy, ale nikdy se nesmí označit
   jako STRICT/READY/REAL.

## Fáze 3 — exit/TP-SL/timeout kontrakt

- Validuj finální TP/SL až po kalibraci a cost-floor clampu.
- Invalidní geometrii neproměňuj tiše na timeout-only; pozici karantenizuj.
- Sjednoť tick a scanner na jeden `effective_hold_s`.
- TP/SL na hraničním ticku má prioritu před timeoutem.
- Scanner buď skutečně běží nezávisle na price ticku, nebo dokumentaci
  oprav tak, aby netvrdila opak.
- Oprav dead dict iteration v nouzovém close loopu.
- Přidej fake-clock testy pro TP, SL, exact timeout, invalid levels, restart,
  rehydration a exactly-once close.

## Fáze 4 — WR experiment, ne manipulace metrik

Nejprve spusť PAPER shadow kohortu se stejnými signály a jediným canonical
admission tokem. Porovnej `training_sampler` a `rde_take` bez vyřazení řádků.

Experiment musí mít:

- předem zafixovaný config/code version;
- minimální velikost vzorku a confidence interval;
- max-loss cap a automatický rollback configu;
- stejné exit/fee/timeout podmínky;
- oddělené all-source, source-scoped a qualified-only dashboard metriky;
- raw input count == součet všech mutually-exclusive bucketů;
- `OTHER/UNKNOWN` bucket pro každý neznámý exit/source/version.

WR >50 je přijatelné pouze pokud:

1. kohorta je post-fix a versionově homogenní;
2. denominator je explicitní a všechny vstupy jsou zahrnuté;
3. WR >50 je reprodukovatelný na předem určeném holdout okně;
4. P&L je po poplatcích nezáporné;
5. nejsou přítomny unresolved NULL attribution, duplicate closes nebo
   ztracené exit rows;
6. strict/readiness/REAL gate zůstávají zavřené, dokud to výslovně neschválí
   samostatný deployment review.

## Fáze 5 — dashboard/API

Dashboard nesmí měnit výpočet kvůli cíli WR. Zobrazuj minimálně:

- `win_rate_pct`, `win_rate_window`, `win_rate_basis`, `win_rate_scope`,
  `win_rate_denominator`;
- canonical source-scoped WR/P&L;
- count `UNKNOWN/UNQUALIFIED/OTHER`;
- code/config version a timestamp freshness;
- all-source metriky odděleně od qualified/post-fix kohort.

API alias `/api/metrics` může sdílet stejný handler, ale nesmí obcházet auth.
Přidej statické kontraktní testy i paper-only endpoint testy.

## Fáze 6 — testy a mutation-kill

Po každém fixu spusť jen explicitní paper-only node IDs:

- unit/contract tests canonical admission;
- open/close persistence acknowledgement;
- concurrency/barrier tests;
- timeout/TP-SL fake-clock matrix;
- metrics reconciliation;
- dashboard/API contract;
- mutation test každého původního bug invariantu.

Mutant musí nejprve projít čistým baseline importem a poté selhat pouze
expected assertion. SyntaxError, ImportError, timeout, guard failure nebo
no-op transform není killed mutant.

## Fáze 7 — immutable release gate

Deployment je povolen pouze pokud:

- chráněné production paths jsou vlastnicky reconciled a čisté;
- existuje immutable artefakt s SHA-256 manifestem všech zdrojů;
- paper smoke evidence je přiložena a reprodukovatelná;
- rollback artefakt je připraven a otestován;
- dashboard auth/bind/systemd hardening je ověřen odděleně;
- host SHA, running process SHA a deployed SHA jsou potvrzeny read-only
  inventurou nebo zůstávají `NOT_VERIFIED`;
- žádný REAL order ani produkční zápis nebyl použit jako test.

Pokud gate selže, výsledek je `NOT_READY_FOR_DEPLOYMENT`; nesmíš jej obcházet.

## Povinný finální report

Vytvoř vždy nový `CLAUDE_*.md` report s:

- baseline vs. remediation status v oddělených dimenzích;
- přesnými command/node IDs, exit codes a počty pass/fail/skip;
- seznamem změněných souborů a ownership caveat;
- WR/P&L tabulkou s denominatorem, kohortou a intervalem;
- mutation-kill důkazem;
- release gate stavem;
- runtime metadata/content stavem jako `NOT_VERIFIED`, pokud nebyl bezpečně
  měřen;
- počty REAL orders/external calls/production writes/deployments;
- residual risks a přesným dalším krokem.

Nikdy netvrď „WR >50 dosaženo“, pokud podmínky výše nejsou splněny. Platné
terminální stavy jsou `ACHIEVED`, `PARTIAL`, `NOT_ACHIEVED`, `BLOCKED_BY_SCOPE`
nebo `NOT_VERIFIED`; žádné hybridní statusy.
