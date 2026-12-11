# Claude prompt — CryptoMaster kompletní code + SSH audit

## 0. Cíl a terminální bezpečnostní hranice

Proveď úplný, evidence-first audit pracovního stromu CryptoMaster a podle
explicitního SSH targetu také read-only audit hosta. Cílem je zjistit skutečný
stav kódu, testů, persistence, metrik, deploymentu a běžící verze; neprováděj
opravy naslepo.

REAL trading zůstává absolutní `NO-GO`. Tento audit nesmí odeslat objednávku,
měnit produkční stav, restartovat službu, instalovat balíčky, migrovat data ani
upravovat konfiguraci.

Výsledný report vytvoř jako:

`CLAUDE_FULL_CODE_AND_SSH_AUDIT_REPORT_2026-09-02.md`

## 1. Povinné potvrzení před SSH

Před připojením musí uživatel dodat nebo potvrdit:

- hostname/IP a SSH user;
- zda jde o Hetzner primary, Render/Railway secondary, nebo jiný host;
- explicitní read-only autorizaci pro tento host;
- povolený časový limit a zda smíš číst systemd/journal/logy;
- zda je dovoleno číst git metadata na hostu.

Pokud některá položka chybí, proveď pouze lokální audit a SSH označ `NOT_RUN`.
Nikdy nehádej host z `.env`, credentialu, shell history nebo neověřeného reportu.

## 2. Povolený rozsah lokálního auditu

Nejdříve proveď targeted inventory, nikoli bezhlavé načtení celého repozitáře.
Zaměř se na:

- `src/`, `bot2/`, `scripts/research/`, `tests/`, `systemd/` a entrypointy;
- state/load/save, event bus, RDE/EV gates, signal routing, duplicate handling,
  TP/SL/TIMEOUT, metrics, dashboard/auth a runtime mode guards;
- research a auditní dokumenty pro návaznost tvrzení;
- test discovery, import purity, mutation sensitivity a missing coverage.

Každý nález eviduj jako `ID`, severity (`P0/P1/P2`), baseline classification,
remediation status, evidence status a residual risk. Nikdy neslučuj statusy do
nejasného hybridu.

Povinně rozlišuj `CONFIRMED`, `INFERENCE`, `REPORTED`, `NOT_VERIFIED`,
`NOT_RUN`, `PARTIAL`, `NOT_FIXED`, `FIXED` a `BLOCKED_BY_DECISION`.

## 3. Absolutně zakázané lokální akce

Bez nového explicitního povolení nesmíš:

- editovat `src/**`, `bot2/**`, systemd, workflow, runtime nebo research skripty;
- spouštět pytest/full suite, aplikaci, trading engine nebo import s vedlejšími
  účinky bez předem popsané izolace;
- číst, vypisovat, hashovat nebo kopírovat `.env`, API keys, tokens, service
  accounts, private keys, SQLite/WAL/SHM nebo produkční runtime data;
- měnit git index, commitovat, pushovat, resetovat nebo mazat soubory;
- spouštět `py_compile`, deployment, migration, cleanup runtime dat nebo
  network call mimo autorizovaný SSH/read-only rozsah.

Používej `rtk` jako prefix každého shell příkazu. Python spouštěj jako
`python -I -S -B`, pokud je skutečně nutný. Výstupy sanitizuj; nikdy do reportu
nepiš secret, credential, raw environment ani absolutní citlivé cesty.

## 4. Lokální statická analýza

Proveď a zdokumentuj:

1. strukturu modulů a entrypointů;
2. call graph pro signal → decision → admission → open → persistence → close;
3. všechny readiness/state transitions a jejich fail-open/fail-closed chování;
4. všechny `_save_*`, close/removal/migration writery a kontrolu acknowledgement;
5. event subscriptions, duplicate/idempotency markers a pořadí registrace;
6. exit taxonomy a konzistenci TP/SL/TIMEOUT mezi tickem, scannerem a reloadem;
7. attribution/segment key round-trip při open/close/history loadu;
8. metrický denominator, dedupe, unknown bucket a rolling-window logiku;
9. REAL-order guards, runtime mode a production entrypointy;
10. dashboard bind/auth/credential/systemd boundary;
11. import-time side effects, thread/timer/process/network/SQLite access;
12. existující testy, jejich skutečnou vazbu na production source a false-green
    syntetické modely.

Statické tvrzení musí uvést přesný soubor, řádky/AST pattern a zda jde o fakt
nebo inferenci. Pokud zdroj nebyl načten, status je `NOT_VERIFIED`.

## 5. Bezpečný SSH read-only audit

SSH použij pouze přes `rtk ssh` s absolutně read-only příkazy, bounded timeoutem
a `BatchMode=yes`. Nepoužívej shell redirection, `sudo`, `systemctl restart`,
`rm`, `mv`, `cp`, `sed -i`, package manager, git write nebo příkaz, který může
měnit stav.

Předem zaznamenej canonical target, UTC timestamp a command allowlist. Povolené
dotazy (podle uživatelem potvrzeného hosta) jsou pouze:

- `hostname`, `uname -a`, `date -u`;
- `systemctl is-active` / `show` pouze pro konkrétně jmenovanou službu;
- `journalctl -n N --no-pager` pouze pro konkrétní službu, s malým N;
- `ps`/`pgrep` pouze pro proces identity a command-line bez environmentu;
- `git rev-parse HEAD` a `git status --short` pouze pokud host-git read je
  explicitně autorizován;
- read-only checksum/version marker pouze pro předem jmenované source soubory,
  nikdy pro runtime/credential/data cesty.

Nesmíš číst `/proc/*/environ`, shell history, `.env`, secrets directories,
cloud credentials, API keys, database contents, WAL/SHM ani private logs mimo
explicitně povolený service log scope. SSH failure, permission denial nebo
missing service je evidence `NOT_VERIFIED/NOT_RUN`, nikoli důvod k retry smyčce.

## 6. Reconciliation lokál vs. host

Porovnej pouze identity, které byly skutečně změřeny:

- workspace HEAD vs. host repo/deployed/running SHA;
- tracked unit vs. effective unit/drop-ins;
- configured bind/auth mode vs. runtime process arguments;
- source version marker vs. journal evidence;
- local report claims vs. host observations;
- live metrics timestamp, denominator a provenance.

Nikdy netvrď „deployed“, „running“, „production safe“, „no blast radius“ nebo
„data unchanged“, pokud pro to neexistuje přímý host evidence. Používej přesně
`CONFIRMED`, `REPORTED` nebo `NOT_VERIFIED`.

## 7. Risk prioritization

P0: REAL-order exposure, arbitrary file read/write, fail-open persistence/state,
unsafe deployment mismatch, credential exposure, data corruption.

P1: duplicate lifecycle, non-atomic writers, wrong exit/metric taxonomy,
segment attribution loss, readiness bypass, import side effects, stale runtime
identity, unbounded Firebase/network activity.

P2: dashboard cosmetics, documentation drift, non-critical observability gaps.

Pro každý P0/P1 uveď reprodukční důkaz nebo přesný důvod `NOT_RUN`; nesmíš
navrhnout source patch bez pre-fix RED důkazu a rollback boundary.

## 8. Povinná struktura výsledného reportu

Report musí obsahovat:

1. executive summary a terminal safety status;
2. scope, autorizace a přesné příkazy;
3. lokální source/test audit;
4. SSH host audit a jeho evidence status;
5. local↔host SHA/deployment reconciliation;
6. prioritizovanou tabulku P0/P1/P2;
7. state/persistence/route/exit/metrics findings;
8. security/auth/systemd/REAL-order findings;
9. test-quality a evidence gaps;
10. doporučené kroky rozdělené na report-only, research-only a source-change
    decision packets;
11. rollback/deployment prerequisites;
12. exact command table s exit code, timestampem, scope a sanitized output;
13. counters a residual risks;
14. final reconciliation po všech opravách reportu.

## 9. Povinné závěry

Na konci musí být jednoznačně uvedeno:

- zda je cíl `WR > 50 % AND positive paper P&L` prokázán (`NO`/`NOT_VERIFIED`);
- zda je blended metric zkreslen exploratory bucketem;
- stav `bucket=None` a neúplné atribuce;
- stav A_STRICT_TAKE a symbolové koncentrace;
- zda funding-carry Kolo 9/10 mění rozhodnutí (defaultně ne);
- zda je kód skutečně bezpečný pro deployment (defaultně `NO-GO`);
- co je potřeba ověřit před jakoukoli změnou strategie;
- co bylo pouze reportováno a co bylo přímo pozorováno přes SSH.

## 10. Povinné handoff counters

```text
real orders initiated by this session = 0
external production writes initiated by this session = 0
deployment/restart actions = 0
private API calls = 0
SSH read-only commands = <literal measured integer or NOT_RUN>
local source edits = 0 unless explicitly authorized
runtime/data/SQLite/WAL/SHM writes = 0
live identity = CONFIRMED | NOT_VERIFIED
runtime content identity = NOT_VERIFIED unless directly authorized and measured
overall engineering status = PARTIAL | NO-GO | COMPLETE
REAL trading = ABSOLUTE NO-GO
```

`NOT_VERIFIED` nesmí být nahrazeno odhadem. Pokud SSH nebylo autorizováno nebo
neproběhlo, zachovej `SSH = NOT_RUN` a odděl to od lokálního code auditu.
