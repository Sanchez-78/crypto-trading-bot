# Claude — autonomní postup auditu, opravy, validace a externího reportu

## Terminální cíle

1. Zjistit skutečný stav lokálního kódu a běžícího Hetzner hosta.
2. Opravit pouze potvrzené P0/P1 chyby s production-linked RED důkazem.
3. Validovat změny výhradně v PAPER režimu.
4. Provést read-only SSH reconciliation a bounded monitoring.
5. Vydat reprodukovatelný externí auditní report.

`WR > 50 % AND positive paper P&L` se nesmí předem slíbit. Výsledek může být
`PROVEN`, `NOT_PROVEN` nebo `INSUFFICIENT_EVIDENCE`. REAL trading je vždy
`ABSOLUTE NO-GO`.

## Fáze 0 — bezpečnostní preflight

**Akce:**

- potvrdit workspace, Python interpreters, dostupnost pytest/dependencies;
- zaznamenat dirty working tree bez resetu, mazání nebo čtení secrets;
- oddělit uživatelské změny od nových změn této relace;
- připravit rollback mapu po souborech;
- ověřit SSH target `root@78.47.2.198` a read-only command boundary.

**Gate:** pokud chybí dependency, baseline identity nebo bezpečná izolace, stav je
`BLOCKED_BY_DECISION` a žádný source patch se nepovolí.

## Fáze 1 — lokální statický audit

Analyzovat targeted files a call graph:

- `paper_trade_executor`: load/init/open/close/save/reconcile;
- `trade_executor`, RDE, exploration a P0/P0.8 routes;
- event bus, runtime mode, execution engine a order guards;
- exit taxonomy, timeout scanner/tick path, metrics a bucket attribution;
- dashboard/auth/startup/systemd;
- test collection, import side effects a production-linked coverage.

Každý nález musí mít ID, severity, soubor/řádky, baseline classification,
remediation status, evidence status a residual risk.

**Gate:** žádná oprava bez přesně definovaného business invariantu a rollback
boundary.

## Fáze 2 — read-only SSH audit

Použít pouze bounded `rtk ssh` příkazy:

- hostname, kernel, UTC čas;
- aktivní/failed systemd služby a přesný unit/drop-in provenance;
- procesy, PID/cwd/executable a listen ports;
- firewall policy, disk/memory/swap a velikostní snapshoty;
- host Git SHA/status pouze jako metadata;
- omezený journal konkrétních služeb bez secrets a environmentu.

**Stop:** žádný `sudo`, restart, kill, cleanup, package manager, deployment,
private API, credential read nebo databázový payload.

**Gate:** local↔host identity reconciliation musí rozlišit `CONFIRMED`,
`REPORTED` a `NOT_VERIFIED`; odlišný SHA není automaticky důkaz, že host lze
bezpečně přepsat.

## Fáze 3 — bezpečné P0/P1 containment rozhodnutí

Pro každý live P0/P1 vytvořit decision packet:

- přesný dopad;
- minimální vratný zásah;
- předpokládaný downtime/behavior change;
- rollback příkaz a ověření po rollbacku;
- zda zásah vyžaduje restart nebo deployment;
- explicitní potvrzení PAPER-only dopadu.

Aktuální kandidáti: veřejný `0.0.0.0:8080`, otevřený dashboard `:5001`, root
dashboard, 95% disk, failed logrotate a deployment SHA drift.

Bez bezpečného rollbacku zůstává nález `NOT_FIXED`; automatické mazání/kill není
přípustné.

## Fáze 4 — production-linked RED důkaz

Před každým source hunkiem vytvořit samostatný failing test proti skutečnému
production source:

- loader/reconcile failure nesmí skončit `READY` ani subscription;
- direct open v `UNINITIALIZED/INITIALIZING/FAILED` musí vrátit přesný blocked
  reason bez side effects;
- save failure musí vrátit blocked/retry-safe stav a rollbacknout visibility;
- close/removal writers musí kontrolovat acknowledgement;
- concurrent init/open/close musí mít deterministic single-writer semantics;
- bucket/segment/exit metadata musí přežít open→close→reload.

RED je platný pouze při business assertion failure. Import/setup/timeout failure
není RED.

## Fáze 5 — minimální implementace

Implementovat pouze hunks přímo spojené s potvrzeným RED:

1. fail-closed loader/state machine;
2. canonical READY admission choke;
3. single acknowledgement persistence boundary;
4. close/removal retry and dedupe semantics;
5. canonical bucket/segment/exit taxonomy;
6. REAL-order defense-in-depth.

Každý hunk musí být samostatně revertovatelný. Nesmí se měnit strategy thresholds,
position sizing, risk appetite ani REAL enablement.

## Fáze 6 — PAPER validace

Po patchi spustit pouze izolované cílené testy:

- malformed/missing/permission/reconcile state;
- open save success/failure/rollback;
- close save failure, retry, race a exactly-once side effects;
- timeout TP/SL boundary a všechny timeout reason variants;
- bucket/segment round-trip a unknown attribution;
- runtime mode/REAL guard matrix;
- mutation-kill každého původního bug mechanismu.

Pokud pytest nebo dependencies nejsou dostupné, vytvořit izolované prostředí
nebo výsledek označit `NOT_RUN`; neinstalovat nic do production venv.

## Fáze 7 — host rollout pouze po validaci

Deployment je povolen jen pokud:

- všechny P0/P1 acceptance testy jsou GREEN;
- production source/units mají přesný manifest a rollback;
- host dirty tree je vysvětlen nebo bezpečně izolován;
- rollout je PAPER-only;
- před/po jsou ověřeny service status, SHA, ports, logs a REAL guards.

Jinak deployment zůstává `NOT_RUN`. Žádný rollout nesmí povolit REAL trading.

## Fáze 8 — bounded monitoring

Po validaci sledovat v pravidelných snapshot intervalech:

- service active state, restart count a journal errors;
- listen ports a unexpected processes;
- disk/log growth, memory/swap a failed units;
- paper entries/closes, duplicate count, timeout taxonomy;
- bucket attribution, unknown rows, WR/PF/expectancy s denominatorem;
- Firebase/read-write budget a freshness.

Monitoring nesmí číst secrets ani měnit runtime. Threshold breach vytvoří incident
packet a zastaví další autonomní rollout.

## Fáze 9 — externí auditní report

Vydat `EXTERNAL_AUDIT_CODE_SSH_REPORT_2026-09-02.md` s:

- přesným scope a autorizací;
- local/host identity reconciliation;
- P0/P1/P2 tabulkou;
- RED/GREEN/mutation evidence;
- deployment a monitoring snapshoty;
- explicitními `NOT_RUN`, `NOT_VERIFIED`, `PARTIAL` položkami;
- rollback boundary a residual risks;
- přesnými příkazy, exit codes a timestamps;
- final counters a potvrzením `REAL trading = ABSOLUTE NO-GO`.

## Aktuální stav

- Fáze 0: `PARTIAL` — dirty local tree, pytest nedostupný.
- Fáze 1: `PARTIAL` — statický audit dokončen pro hlavní P0/P1 oblasti.
- Fáze 2: `CURRENT_OBSERVED` snapshots dokončeny.
- Fáze 3: decision packets připraveny, containment neproveden.
- Fáze 4: `NOT_RUN` — chybí pytest/production-linked harness.
- Fáze 5: `NOT_RUN` — neověřený source patch nebyl ponechán.
- Fáze 6: `NOT_RUN`.
- Fáze 7: `NOT_RUN`.
- Fáze 8: bounded snapshots provedeny, kontinuální monitoring `NOT_RUN`.
- Fáze 9: průběžný report vytvořen, finální audit `PARTIAL`.
