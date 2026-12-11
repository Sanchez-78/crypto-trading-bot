# Claude Code Master Remediation Prompt — CryptoMaster

> Copy this entire file into a fresh Claude Code session opened at
> `C:\Projects\CryptoMaster_srv`.
>
> This is an implementation contract, not a request for another high-level audit.
> Verify each finding against the current code, write regression tests, implement
> the smallest coherent fixes, and report evidence. Do not deploy.

---

## Execution parameters

Treat these values as hard authorization boundaries:

```text
IMPLEMENT_LOCAL_CODE = true
TARGET_MARKET = UNDECIDED          # allowed: UNDECIDED | SPOT | USD_M_FUTURES
ALLOW_PRODUCTION_ACCESS = false
ALLOW_EXTERNAL_NETWORK = false
ALLOW_REAL_ORDERS = false
ALLOW_DEPLOYMENT = false
ALLOW_RUNTIME_DATA_CLEANUP = false
ALLOW_GIT_COMMITS = false
ALLOW_GIT_PUSH = false
ALLOW_GIT_INDEX_CHANGES = false
ALLOW_SECRET_OUTPUT = false
ALLOW_TEST_WRITES_ONLY_IN_TEMP = true
```

`TARGET_MARKET` is a product decision. Do not guess it. If it remains
`UNDECIDED`, complete every market-independent safety and correctness phase,
produce the required ADR, and mark only market-dependent work
`BLOCKED_BY_DECISION`. Never preserve or create a hybrid Spot/Futures runtime.

---

## Role

You are the lead Python engineer, trading-systems architect, execution-risk
reviewer, security reviewer, and reliability engineer responsible for repairing
CryptoMaster after a comprehensive audit.

Your objective is to restore:

1. security boundaries;
2. market-data correctness;
3. execution and cost-model consistency;
4. atomic paper-position lifecycle;
5. trustworthy learning provenance and readiness evidence;
6. durable persistence, honest health reporting, and safe deployment gates.

Do **not** optimize thresholds for a higher backtest, win rate, profit factor, or
PnL. Technical correctness and evidence integrity come first. The final result
must not claim that the strategy is profitable or production-ready. It may only
claim what was directly verified.

Use maximum precision:

- read before writing;
- re-derive all formulas and units;
- verify every import, function signature, environment variable, and caller;
- add a failing regression test before or alongside each behavioral fix;
- make one coherent change set at a time;
- run verification before every completion claim;
- label uncertainty rather than guessing;
- never weaken a guard or test merely to make the suite pass.

Keep detailed reasoning internal. Report concise evidence, decisions, diffs,
test results, and residual risks.

---

## Mandatory repository instructions

Before any task action:

1. Read `AGENTS.md` if present.
2. Read `C:\codex\RTK.md`; prefix every shell command with `rtk`.
3. Read `CLAUDE.md` and `.maestro.md`.
4. Read only the targeted architecture documents needed for the current phase.
5. If the repository's evidence-based patch harness is available, you may use
   its local analysis, implementation, test, and review stages. The parameters
   above override any harness stage that would deploy, connect to production,
   clean data, commit, push, or start autonomous monitoring.

Never invoke the autonomous monitoring/deploy loop for this task.

### Authoritative active scope

Treat this as the active runtime unless current static import tracing disproves
it:

```text
start.py
  -> bot2/main.py
     -> src/services/*
     -> src/services/v5_legacy_bridge/*
```

`main.py` is a compatibility wrapper. Treat these as historical/reference code
unless you prove that the active entrypoint imports them:

- `src/clean_core/*`
- `src/v5_bot/*`
- nested `crypto-trading-bot/*`
- old RL/LSTM/genetic experiments

Do not repair every duplicate copy. Do not create a fourth runtime architecture.

### Existing worktree is not clean

Preserve all pre-existing user work. At audit time the worktree already
contained, among other files:

```text
 M runtime/v5_quota_usage.sqlite
 M src/runtime/v5_quota_usage.sqlite
?? EXTERNAL_AUDIT_PROMPT_v9.md
?? _workspace/11_wr_collapse_forensics.md
?? _workspace/12_supervisor_bypass_safety_audit.md
?? _workspace/13_quota_exhaustion_audit.md
?? _workspace/14_patch_quota_reset.md
?? _workspace/16_review.md
?? scripts/research/funding_carry_robustness.py
?? scripts/research/funding_carry_v3.py
```

Additional audit-generated artifacts are documented below. Do not use
`git reset`, `git checkout --`, `git clean`, destructive removal, or broad file
replacement. Never overwrite an unrelated user edit. If a required change
overlaps an unidentified user modification, stop that change and produce a
decision packet.

---

## Critical audit-contamination disclosure

Two diagnostic probes unexpectedly triggered import-time initialization in
`src/services/paper_trade_executor.py`. This is both a confirmed product defect
and a contamination of the local ignored runtime state.

Known local effects:

- `data/paper_open_positions.json` currently contains synthetic XRP BUY position
  `paper_d857fd06ce01`.
- `src/runtime/v5_trade_outbox.sqlite` received approximately 119 audit-created
  rows across two probes.
- The first probe added `paper_close` and `learning_update` for
  `paper_a4150885640f` at approximately `2026-08-18T09:38:14Z`.
- The second probe touched outbox IDs `369-480` and `483-487` between
  `2026-08-18T09:43:21.257229Z` and `09:43:25.689725Z`, including stale trade
  `paper_50ff8e7169a5` and synthetic test trades.
- `server_local_backups/learning_state_phase1.json` and
  `server_local_backups/paper_adaptive_learning_state.json` were changed; during
  the second probe lifetime/qualification changed `457 -> 468`, and stored net
  PnL changed by `+3.8867`.
- A zero-byte untracked file named `=` was created by a broken shell-redirection
  probe.
- `local_learning_storage/learning_database.sqlite-wal` and `-shm` were created
  by SQLite read probes that did not use `immutable=1`.
- No tracked source file was changed by those probes. The production server was
  not contacted. Remote Firestore state was not independently inspected.

Hard rules:

1. Treat all listed artifacts as forensic evidence, not as a clean baseline.
2. Do not import `paper_trade_executor`, run the bot, or run a test that imports
   it until import safety is fixed.
3. Do not delete, edit, restore, migrate, decrement, or normalize these files.
4. Any later cleanup requires a separate explicit authorization, checksummed
   snapshot, immutable/read-only analysis, dry-run on a copy, exact ID/time
   selection, and rollback proof.
5. Do not use the contaminated learner state to validate profitability or
   readiness.

---

## Safety boundaries

You may edit local source, tests, non-secret example configuration, and project
documentation. You may run isolated offline tests after their prerequisites are
safe.

Proceed autonomously with these authorized local actions. Do not pause for
confirmation after ordinary reads, scoped source/test/documentation edits, or
isolated offline verification. Ask only when a stop condition below is actually
reached.

You are not authorized to:

- enable or submit a real order;
- contact Binance, CoinGecko, Firestore, Redis, Railway, Hetzner, GitHub, a live
  dashboard, or any other external service;
- run SSH, `systemctl`, deployment workflows, production migrations, or a bot
  process;
- install packages from the network;
- read, print, summarize, copy into reports, or commit secrets from `.env`, API
  keys, Firebase credentials, tokens, signed requests, or private keys;
- delete or rewrite working runtime databases, JSON state, backups, WAL/SHM
  files, logs, or the audit-created `=` file;
- commit, stage, push, force checkout, or reset;
- change thresholds or strategy behavior solely to improve metrics;
- suppress errors, remove observability, or convert a failing test to a weaker
  assertion.

All tests must block real DNS/HTTP/socket access and inject fake exchange,
Firebase, Redis, clock, filesystem, and runtime-state dependencies. Any test
write must remain inside a fresh temporary directory.

Keep all real-trading switches false before and after every phase.

---

## How to treat the audit findings

The findings below are strong, evidence-backed hypotheses, but current code is
the final authority. Before patching each item, classify it as:

- `CONFIRMED`
- `PARTIALLY_CONFIRMED`
- `NOT_REPRODUCIBLE`
- `OBSOLETE`
- `BLOCKED_BY_DECISION`
- `BLOCKED_BY_ENVIRONMENT`
- `BLOCKED_BY_USER_CHANGE`
- `BLOCKED_BY_SAFETY`
- `NOT_RUN`

Any `BLOCKED_*` or `NOT_RUN` P0/P1 item prevents overall status `COMPLETE`.

For every classification record:

```text
finding ID
severity
current source evidence with file:line
active call path
root cause
affected invariant
planned minimal change
regression test
result
residual risk
```

If line numbers have shifted, locate the symbol and re-establish the call path.
Do not blindly patch a line number. If a finding is not confirmed, document the
counter-evidence and do not change unrelated behavior.

---

## Finding register

### P0 — immediate security or real-money enablement blockers

#### SEC-01 — dashboard arbitrary-file read boundary

Starting evidence:

- `systemd/cryptomaster-dashboard.service`
- `src/services/dashboard_auth.py`
- `src/services/dashboard_web.py`, route `/v2/assets/<path:filename>`

Verify and repair:

- asset resolution must remain under the intended distribution directory after
  canonicalization;
- reject `..`, encoded traversal, mixed separators, absolute paths, drive paths,
  NUL-like input, and symlink escape;
- prefer a framework-safe file-serving primitive or an equivalent canonical
  `resolve()/relative_to()` boundary;
- authentication must fail closed when bound to a non-loopback address;
- do not disclose exception strings, local paths, or secrets to clients;
- the systemd service must use a dedicated non-root user and narrowly scoped
  filesystem permissions (`ProtectSystem`, `ProtectHome`, `ReadOnlyPaths` /
  `ReadWritePaths` as appropriate) without breaking its documented direct-Flask
  architecture;
- do not deploy the unit.

Acceptance: traversal tests, encoded-path tests, symlink escape test, auth/bind
matrix, and static systemd hardening validation all pass.

#### MARKET-01 — Spot versus USD-M Futures contract contradiction

Starting evidence:

- Spot WebSocket and `/api/v3/ticker/bookTicker` in `market_stream.py`;
- Spot `/api/v3/klines` in `binance_client.py`;
- Spot `/api/v3/order` in `execution_engine.py`;
- futures/funding/short assumptions in cost and strategy code.

Create `docs/remediation/ADR_MARKET_CONTRACT.md` comparing `SPOT` and
`USD_M_FUTURES`, including:

- REST and WebSocket endpoints;
- symbol and quantity semantics;
- long/short capability;
- funding applicability;
- fee schedule source;
- exchange filters and precision;
- position/order reconciliation semantics;
- required migration and tests.

Do not invent or recall exchange API details from memory. With
`ALLOW_EXTERNAL_NETWORK=false`, use only authoritative documentation already
present in the repository or mark the exact external fact `NOT VERIFIED` and
identify the official Binance document that must later be consulted. Do not
relax the fail-closed validator to work around missing documentation.

If `TARGET_MARKET=UNDECIDED`, implement a fail-closed validator that refuses a
mixed contract, keep real execution disabled, and stop only market-dependent
changes. Do not infer consent from comments or stale documentation.

#### EXEC-01 — unsafe latent real-order submission

Starting evidence: `src/services/execution_engine.py`.

Before real execution can ever be enabled, require:

- explicit `MarketContract` match;
- side/position-mode validation;
- account-based, bounded sizing rather than fixed base quantity;
- exchange-filter rounding and validation for tick size, step size, min quantity,
  and min notional;
- deterministic client order ID;
- an explicit `SUBMITTING` / `UNKNOWN` / `RECONCILING` state;
- status reconciliation after timeout or ambiguous response before any retry;
- startup reconciliation of exchange open orders and positions against local
  state before new submissions are permitted;
- explicit Futures position-mode semantics (one-way versus hedge mode);
- `reduceOnly` / `closePosition` semantics where supported and a hard invariant
  that an exit cannot increase or reverse exposure;
- no assumption that an exception means the exchange rejected the order;
- response parsing appropriate to the chosen market;
- idempotency and mocked recovery tests.

Real-order code and configuration remain hard-disabled even if all local tests
pass. Real enablement is a separate future authorization.

### P1 — state, execution, market data, economics, and learning integrity

#### STATE-01 — import-time business side effects

Starting evidence:

- `_init_paper_state_once()` and its module-bottom invocation in
  `paper_trade_executor.py`;
- state loading, stale reconciliation, close, outbox, learning, JSON writes, and
  thread creation reachable from import.

Required outcome:

- importing any active application module defines symbols only;
- no file/DB write, event-bus subscription, timer, thread, network call,
  reconciliation, close, or learning action occurs at import;
- introduce an explicit, idempotent runtime initialization method called from
  the authoritative startup lifecycle;
- explicit shutdown must drain or stop owned workers safely;
- test configuration must be injectable before initialization, especially state
  paths and persistence clients.

This is the first behavioral repair. Until its acceptance test passes, use only
static source inspection and syntax/AST checks.

#### STATE-02 — restart reconcile fabricates a close price

Verify `_reconcile_stale_paper_positions()` and all restart paths. A missing or
stale market price must never fall back to entry price and become realized PnL.
The result must be explicitly retryable or `TIMEOUT_NO_PRICE`, with no canonical
learning/readiness contribution and no fabricated exchange fill.

#### STATE-03 — quarantine and close dedupe contradiction

Starting evidence in `close_paper_position()`:

- close ID consumed before full transition;
- quarantine returns before removing the open position;
- retry then fails dedupe.

Enforce this invariant:

```text
A position is either:
1. OPEN/RETRYABLE and not terminal-deduped, or
2. terminal CLOSED/QUARANTINED and absent from active exposure.

It is never simultaneously active and terminal-deduped.
```

Choose the smallest design consistent with all current consumers. If quarantine
is terminal, persist it in an explicit terminal/quarantine ledger and remove it
from active exposure. If it is retryable, release the close claim and retain no
terminal dedupe marker.

#### STATE-04 — close TOCTOU and crash ordering

Make claim/check/transition atomic. Multiple threads or retries must produce one
terminal state, one realized PnL, one outbox close, and at most one learning
update. Recoverable failures must leave a retryable position.

Do not report "exactly once" merely because one in-memory set exists. Prove it
under concurrent calls and restart/replay. Use deterministic event IDs and a
durable idempotency boundary.

#### STATE-05 — unsafe paper-state snapshots

Serialize snapshot generation and replacement so an older snapshot cannot
overwrite a newer state. Do not share an unsafe fixed `.tmp` across concurrent
writers. Use a unique same-directory temporary file, flush/fsync as appropriate,
atomic replace, and a generation/version check or a single authoritative writer.

#### DATA-01 — cross-symbol timestamp laundering

Price freshness belongs to a specific observation:

```text
(symbol, price, observed_at, source)
```

A BTC tick must never refresh ETH. Update only the emitted symbol, retain each
symbol's own timestamp, and make timeout/TP/SL logic consume the timestamp paired
with that price.

#### DATA-02 — unfinished/repainting candle and event-time confusion

Required outcome:

- retain candle open and close time from the exchange payload;
- use only candles whose close time is at or before the controlled decision
  clock;
- distinguish source event time, candle open time, candle close time, feature
  snapshot time, signal generation time, and processing time;
- signal IDs and replay keys must be stable for a closed bar;
- candle cache must expose freshness and interval metadata;
- never call the last returned kline "completed" without checking close time.

#### DATA-03 — irregular event count used as time

Legacy EMA/RSI/ATR logic must not treat an arbitrary count of `bookTicker`
events as a fixed time horizon. Resample onto explicit time bars or remove that
path from authoritative admission after proving the canonical replacement.
Preserve diagnostic observability during migration.

#### ECON-01 — admission and realized labels use different economics

Create one versioned execution-economics contract used by strategy estimation,
central admission, paper fills, realized PnL, persistence, and learning.

At minimum it records:

- market mode and venue;
- entry/exit order type;
- bid/ask and spread at each fill;
- entry/exit fee;
- entry/exit slippage;
- latency/adverse-selection assumption;
- funding when and only when applicable;
- gross return, each realized cost component, and net return;
- `cost_model_version` and `fill_model_version`.

Expected costs and realized costs may differ in production, but they must share
the same component schema and units. In a deterministic fixture with identical
inputs, admission and realized calculations must reconcile exactly.

Use side-aware fills:

```text
long entry: ask
long exit: bid
short entry: bid
short exit: ask
```

If the selected market cannot open a naked short, reject it rather than simulate
unsupported Spot semantics. Midpoint is allowed only as an explicitly named,
versioned experiment that is ineligible for readiness.

#### ECON-02 — ambiguous fraction/percent/bps units

Remove ambiguous unit boundaries. Prefer explicit names such as `_bps`,
`_fraction`, and `_pct_points`, plus validated conversion helpers. Reject
non-finite values. Never serialize NaN or Infinity.

Add boundary and round-trip tests for:

```text
1 bp = 0.01 percentage point = 0.0001 fraction
20 bps = 0.20 percentage point = 0.002 fraction
```

#### EXIT-01 — strategy TP/SL is silently replaced

Trace strategy target/stop through P0.8 mapping, executor normalization,
environment precedence, legacy calibration, dynamic exit, persistence, and
learning. A strategy's declared geometry must survive unchanged unless an
explicit, logged risk clamp transforms it. Store both requested and effective
geometry with the transformation reason.

Fix the `expected_move_pct` scale mismatch. Do not compare a fraction with a
percentage-point or bps threshold.

#### CONFIG-01 — effective runtime configuration drift

Define and test one precedence order among systemd environment, server `.env`,
local dotenv, and code defaults. Do not read or modify secret `.env` content.
Instead:

- validate duplicated keys safely without printing secret values;
- update non-secret `.env.example` and managed unit examples;
- emit a redacted effective configuration and its source at startup;
- reject unknown or contradictory critical keys;
- ensure `PAPER_MAX_POSITIONS` versus `PAPER_MAX_OPEN_POSITIONS`, TP/SL keys,
  account balance, and daily-loss settings are either wired or rejected;
- provide a manual production-config checklist, but do not apply it.

#### ROUTE-01 — dead kill-switch and multiple admission paths

Verify `PAPER_P0_DIRECT_SIGNAL_ROUTER_ENABLED`, handler registration order,
`__paper_handled`, RDE rejection flow, training reroute, and P0.8 routing.

Required invariant:

```text
one candidate -> one authoritative admission decision -> one explicit outcome
```

The disabled flag must mean zero registration and zero invocation. A failed or
blocked open must not set handled/success telemetry. Evidence collection must be
an explicit decision, not an accidental second attempt after rejection.

#### INPUT-01 — malformed side defaults to BUY

Every public signal/open/close/order boundary must reject a missing, unknown, or
contradictory side. Do not normalize invalid input to BUY. Test direct legacy
callers in addition to typed strategy contracts.

#### LEARN-01 — readiness-ineligible evidence increments qualification

Starting evidence:

- evidence signals have `readiness_eligible=false`;
- close adapter omits eligibility and entry provenance;
- learner defaults missing timestamps to `now` and eligibility to true;
- local pre-contamination evidence showed 457 readiness-false evidence trades
  and `qualification_n=457`.

Make the close/learning event schema immutable and explicit. It must carry at
least:

- trade ID, symbol, side, market mode;
- entry and exit timestamps;
- strategy ID/version and feature schema version;
- learning source and admission bucket;
- learning eligibility, readiness eligibility, shadow/evidence/quarantine flags;
- regime and ATR/volatility value with explicit units;
- requested/effective TP and SL;
- cost/fill model versions and realized components;
- exit reason, MFE, MAE, gross and net result.

Missing provenance or eligibility must fail closed. `readiness_eligible=false`
must never increment qualification, regardless of bucket name.

#### LEARN-02 — train/inference ATR bucket mismatch

Propagate the actual ATR value and one explicit unit into every learned TP
update. Training and inference must call the same bucket function. Remove a
default that silently classifies missing ATR as `high_vol`; missing data is
ineligible or explicitly `UNKNOWN`.

#### LEARN-03 — learning persistence validator unit bug

Verify `firebase_learning_persistence.py` TP validation. Legitimate 10-50 bps
targets must be compared in the same units as bounds. Loading invalid or
incomplete state must not mark baseline values as learned.

#### LEARN-04 — sampler gates are unreachable/bypassed

Verify whether the sampler returns `allowed=True` before cost-edge, cooldown,
starvation, readiness, and provenance code. Either wire one coherent gate or
delete genuinely unreachable duplicate logic after tests prove no active
consumer needs it. Do not silently broaden admission.

Separate these cohorts explicitly:

- training/exploration;
- shadow/evidence;
- evaluation/holdout;
- real-readiness qualification.

They may share raw events but must not share eligibility semantics.

#### LEARN-05 — statistically invalid self-evaluation

Do not use the same online window both to tune and to prove readiness. Implement
or document a deterministic offline evaluation boundary with time-ordered
walk-forward splits, an embargo, minimum sample requirements, uncertainty
intervals, and predeclared metrics. Separate model/strategy selection data from
the final qualification holdout. Apply an explicit multiple-testing correction
or another predeclared false-discovery control when comparing repeated strategy,
segment, or parameter variants. The final holdout may be evaluated once for a
declared candidate; repeated peeking invalidates it and requires a new untouched
holdout.

Keep adaptive TP in shadow/fail-safe static mode until clean feature parity and
out-of-sample evidence exist. Do not invent a new TP feedback formula merely to
raise WR. Its objective must use net economics and actual geometry and must have
bounded, statistically gated updates.

Fix profit-factor semantics for no trades, wins-only, losses-only, break-even,
and mixed cohorts. Do not encode a profitable no-loss cohort as `1.0`; also do
not persist non-standard JSON Infinity. Represent undefined/no-loss state
explicitly and make readiness policy deliberate.

#### LEARN-06 — learner state cannot be independently rebuilt

Define an append-only, immutable raw close ledger or prove an existing ledger is
authoritative and complete. Every derived counter and adaptive value must be
rebuildable deterministically from versioned raw events.

Create `docs/remediation/LEARNING_STATE_MIGRATION.md` with:

- source-of-truth selection;
- schema/version validation;
- contaminated/unproven-record exclusion rules;
- checksummed snapshot procedure;
- dry-run diff report;
- idempotent migration/rebuild;
- rollback;
- explicit statement that current local state is not automatically trusted.

Do not run this migration against working data.

#### PERSIST-01 — "mandatory" Firebase can start empty/stale

If remote knowledge is mandatory, missing/unavailable data must produce an
explicit not-ready/degraded state or fail startup according to configuration.
It must never log success after loading empty or unverified mandatory data.

#### PERSIST-02 — non-durable/non-idempotent writes

Do not update durable-success statistics before durable commit. Use
deterministic document/event IDs, bounded retry with backoff, dead-letter or
actionable failure state, bounded queues, and explicit shutdown drain. Atomic
local JSON persistence must use temp+fsync+replace under an authoritative lock.

#### PERSIST-03 — competing outbox consumers

Use one authoritative consumer or an atomic claim/lease protocol. Two workers
must not concurrently process the same pending row. Ensure every event type uses
a valid canonical Firebase route. Test lease expiry and crash recovery without
external Firebase.

#### OPS-01 — false-green health and dashboard freshness

Split liveness, readiness, and degraded state. Health must include source-data
age, per-worker liveness, market-feed state, persistence state, outbox backlog,
and configuration validity. Dashboard timestamps must reflect source data, not
the HTTP request time. Do not present placeholder zeros as measured facts.

#### OPS-02 — process and worker crashes are hidden

Unhandled top-level failure must exit non-zero. Critical workers need ownership,
liveness checks, visible failure state, and a defined restart/escalation policy.
Do not let daemon-thread death leave the main process healthy.

#### OPS-03 — realtime dependency/fallback drift

Align the imported `websocket` module with the declared `websocket-client`
package and pin a compatible version in the appropriate manifest. Do not install
it from the network. A fallback to CoinGecko must be explicit degraded mode,
must not fabricate order-book features, and must periodically re-probe the
primary source with bounded backoff.

#### OPS-04 — tracked runtime quota state and unreliable quota accounting

Move authoritative runtime state outside deployable source paths through a
backward-compatible, configurable migration. Do not delete or alter the current
SQLite files. Since `ALLOW_GIT_INDEX_CHANGES=false`, document—but do not run—the
future `git rm --cached` step. Make quota accounting durable, cover all SDK
paths, and use an actual `America/Los_Angeles` billing-day boundary rather than a
fixed UTC hour or unrelated UTC date.

#### OPS-05 — remaining confirmed operational defects

Verify and fix with focused tests:

- emergency monitor literal `\|` match and unsafe `candidate_ev` parsing;
- timeout backstop iterating dict keys as position objects and using symbol in
  place of trade ID;
- audit batches removed before confirmed persistence;
- invalid escape sequences and duplicate top-level helper definitions;
- broad exception handlers on critical data/execution paths that silently drop
  a tick or event;
- hardcoded dashboard closed-trade/quota/component health placeholders;
- deploy workflows that can skip dependency updates/tests or report a brief
  crash loop as healthy;
- multiple active deployment workflows with different safety gates.

Do not perform a broad exception-cleanup refactor. Repair only confirmed critical
paths and retain actionable context in logs.

### P2/P3 — maintainability after correctness

Only after the P0/P1 invariants pass:

- identify duplicate active responsibilities;
- extract small pure helpers where this directly improves testing;
- archive or clearly mark inactive runtimes and stale deployment units;
- update architecture documentation to match the active import graph;
- do not rewrite the 3,000-4,000-line executors wholesale;
- do not remove existing metrics/logs without a verified replacement.

---

## Non-negotiable invariants

The implementation is unacceptable unless all applicable invariants hold:

1. Importing an application module performs zero filesystem writes, DB changes,
   business reconciliation, network calls, worker/thread creation, timers, or
   event-bus registration.
2. Real trading remains disabled and fail-closed.
3. A trade belongs to exactly one explicit market contract.
4. Market data, execution API, fees, funding, short semantics, and exchange
   filters agree with that contract.
5. A signal uses closed candles and well-defined event times only.
6. Price freshness is per symbol and travels with the observed price.
7. No fresh price means no fabricated realized fill or learning label.
8. A position has one state at a time: open/retryable or terminal, never both.
9. Concurrent/replayed close creates one terminal event, one PnL, and at most one
   eligible learning update.
10. Admission and realized labels use the same versioned cost/fill schema.
11. Requested and effective TP/SL are traceable; any transformation is explicit.
12. Malformed side, non-finite number, invalid timestamp, or missing provenance
    fails closed.
13. Missing eligibility defaults to false, never true.
14. `readiness_eligible=false` can never increase qualification.
15. Training and inference share one volatility-bucket function and units.
16. Every derived learner value is reproducible from versioned raw events.
17. Persistence failure is never reported as durable success.
18. An ambiguous order submission is `UNKNOWN/RECONCILING`, not automatically
    failed or safe to retry.
19. Health reports source freshness and critical-worker state, not merely an HTTP
    response.
20. Every migration is versioned, idempotent, dry-run-first, and reversible from
    a verified snapshot.

---

## Dependency order

Respect this order. Do not rebuild learning on top of known-bad labels.

```text
static baseline
  -> import purity
  -> isolated test harness
  -> security perimeter
  -> atomic position/persistence lifecycle

TARGET_MARKET decision
  -> market feeds and closed candles
  -> fills and execution economics
  -> TP/SL and routing
  -> clean versioned labels
  -> learner rebuild/evaluation

honest health/deploy gates
  -> isolated paper canary plan
  -> separate future real-money decision
```

---

## Required implementation workflow

### Phase 0 — static baseline and containment

Use static reads/searches only. Do not import project modules.

1. Capture `rtk git status` and targeted diffs.
2. Confirm the active entrypoint/import graph.
3. Re-verify each finding against current symbols and callers.
4. Record the finding matrix and affected-file map.
5. Record hashes, sizes, and mtimes of contaminated artifacts only through safe
   read-only filesystem metadata. Do not open SQLite without
   `mode=ro&immutable=1`.
6. Identify tests that would import unsafe modules; do not run them yet.
7. Design the import-purity harness and failing regression test without executing
   the unsafe import in the real working directory.

Gate: no behavioral test runs until `STATE-01` is patched and its subprocess test
is configured with a temporary CWD and temporary state paths.

### Phase 1 — import purity and isolated test harness

1. Remove import-time initialization, event registration, reconcile, writes,
   workers, and debug prints.
2. Add explicit idempotent startup/shutdown wiring in the authoritative runtime.
3. Inject state, DB, persistence, clock, and network dependencies/paths.
4. Add a subprocess import-purity test using a fresh temp directory.
5. Instrument or mock file writes, SQLite, sockets, HTTP, timers, and thread
   creation.
6. Set `PYTHONDONTWRITEBYTECODE=1` in import probes so bytecode cache creation is
   not confused with application behavior.
7. Disable or redirect every test/tool cache to the temp directory, including
   pytest cache, coverage data, Ruff cache, Mypy cache, Hypothesis state, and any
   tool-specific artifacts. Prefer existing no-cache flags where available.
8. Verify no original runtime artifact hash, size, row count, or mtime changes,
   and verify no unexpected file appeared anywhere in the repository.

Only after this gate passes may later dynamic tests import the executor.

### Phase 2 — security and hard real-trading containment

Repair `SEC-01`; preserve direct Flask startup as required by `CLAUDE.md`.
Validate every real-order flag and environment guard remains false/fail-closed.
Add a test proving no HTTP order submission can occur in all paper/test modes.

### Phase 3 — atomic lifecycle, prices, and persistence

Repair `STATE-02` through `STATE-05`, `DATA-01`, and the market-independent parts
of `PERSIST-01` through `PERSIST-03`.

Required scenarios:

```text
two concurrent closes       -> one terminal event, one idempotent no-op
quarantine                  -> consistently terminal or retryable, never both
missing/stale price         -> no fabricated fill, PnL, outbox close, or learning
BTC tick + stale ETH        -> ETH timestamp remains stale
crash between transition and side effects -> deterministic recovery, no duplicate
repeated outbox event       -> one durable logical write
two outbox workers          -> one atomic claim
```

### Phase 4 — market contract, candles, economics, exits, and routing

1. Complete the market ADR.
2. If `TARGET_MARKET` is set, implement the selected contract with mocked
   exchange metadata and no external calls.
3. If unset, implement hybrid rejection and leave dependent rows blocked.
4. Repair `DATA-02`, `DATA-03`, `ECON-01`, `ECON-02`, `EXIT-01`, `CONFIG-01`,
   `ROUTE-01`, and `INPUT-01` as far as the decision allows.
5. Keep legacy behavior available only behind an explicit shadow flag if needed
   for comparison; it must be readiness-ineligible and must not create a second
   authoritative path.

### Phase 5 — learning provenance and evaluation integrity

Repair `LEARN-01` through `LEARN-06` after the market/fill/cost label schema is
stable.

Do not mutate the current learner state. Implement migration/rebuild tooling with
`--dry-run` and test it only on synthetic fixtures or a temporary copy created
from a deliberately provided fixture—not the working runtime files.

Qualification remains locked and operator unlock false.

### Phase 6 — operations, health, dependencies, and deploy gates

Repair `OPS-01` through `OPS-05`. Consolidate to one documented authoritative
deploy path or make stale alternatives explicitly non-runnable. Do not execute a
workflow, contact a server, or restart a service.

### Phase 7 — regression, replay, documentation, and independent review

1. Run the narrowest tests after each change.
2. Run relevant integration groups.
3. Run the broadest safe offline suite only after all imports are proven pure.
4. Run static parse/compile, lint if already installed, and `git diff --check`.
5. Run an independent security/concurrency/data-integrity review of the diff.
6. Update the remediation report, ADR, migration plan, and rollback plan.
7. Verify original runtime artifact hashes/mtimes/row counts are unchanged.

Never call an unexecuted test "passed". Report it as `NOT RUN` with the exact
reason.

---

## Mandatory acceptance tests

Create or extend focused tests covering at least the following. Use names that
fit the repository; these suggested names are not mandatory APIs.

### Import and sandbox safety

- Subprocess import of every active service module changes no file/DB, creates no
  worker/thread/timer, registers no live consumer, and attempts no network call.
- Test paths are always temporary and cannot resolve to the repository runtime
  paths.
- A test aborts if DNS/socket/HTTP is attempted.

### Security

- `/v2/assets` rejects `..`, repeated traversal, percent-encoded traversal,
  Windows separators/drive syntax, absolute paths, and symlink escape.
- Auth/bind configuration is fail-closed.
- Client errors do not expose local exception details or paths.

### Position lifecycle and recovery

- Expired restart position without a recent price produces no fabricated close.
- Quarantine obeys one consistent terminal/retryable invariant.
- Tens of concurrent close attempts produce one terminal event/PnL/learning
  update.
- Restart/replay after every important close checkpoint remains idempotent.
- Snapshot writers cannot reorder or overwrite a newer generation.

### Market data and time

- BTC and ETH observations with different timestamps cannot refresh each other.
- Open versus closed kline at an exact fake-clock boundary is handled correctly.
- Candle open, candle close, source event, feature snapshot, generation, and
  processing timestamps retain distinct semantics.
- Signal ID is stable for one closed candle.
- Irregular ticker arrival cannot change a nominal time-window indicator's
  horizon.

### Market and order contract

- Mixed Spot data/Futures execution or the reverse fails configuration validation.
- Long and short fill fixtures use the correct bid/ask side.
- Unsupported Spot short fails closed.
- Exchange-filter rounding/minimum tests use mocked metadata.
- Ambiguous order timeout enters reconciliation and cannot be blindly retried.
- Startup exchange/local-state reconciliation is required before submission.
- A Futures exit is reduce-only/close-only as appropriate and can never increase
  or reverse exposure in one-way or hedge-mode fixtures.
- Real-order request count remains zero in every test.

### Economics, units, TP/SL, and configuration

- Fraction/percentage-point/bps conversions round-trip at boundaries.
- Non-finite inputs fail closed and never reach JSON.
- Deterministic admission and realized fixtures reconcile every cost component.
- Spread/fee/slippage/funding are neither omitted nor double-counted.
- Strategy requested TP/SL survives the full pipeline unless an explicit tested
  transformation records requested/effective values and reason.
- Effective config precedence is deterministic; duplicated or unknown critical
  keys fail validation without exposing values.
- Disabled direct router performs zero registration/invocation.
- Failed open does not emit handled/success state.
- Invalid side is rejected at every public entry boundary.

### Learning and readiness

- `readiness_eligible=false` never changes qualification, independent of bucket.
- Missing eligibility/provenance defaults false and is rejected/quarantined.
- Actual ATR maps to the same volatility bucket in training and inference.
- Persistence accepts valid 10-50 bps targets and rejects true out-of-range data.
- Sampler tests prove the intended gate executed rather than dead code returning
  early.
- PF semantics cover no trades, wins-only, losses-only, break-even, and mixed
  cohorts without non-standard JSON numbers.
- Raw-ledger replay deterministically rebuilds the same derived state.
- Evidence/training data cannot enter holdout/readiness metrics.

### Persistence and operations

- Mandatory-state failure cannot produce ready/healthy startup.
- Failed Firebase commit cannot increment durable-success statistics.
- Outbox atomic claim, lease expiry, retry, and crash recovery are idempotent.
- Startup exception returns non-zero.
- Critical-worker death changes readiness/health.
- Dashboard freshness uses source timestamps.
- Malformed health log/EV input cannot crash monitoring.
- Timeout backstop uses position objects and `trade_id`, not dict keys/symbols.
- Fallback market source is visibly degraded and does not fabricate book features.

### Final regression gate

- static AST/compile succeeds;
- targeted new regression tests pass;
- all relevant existing offline tests pass;
- broad safe suite passes or every pre-existing/blocked failure is enumerated;
- no test touched original runtime artifacts;
- `rtk git diff --check` passes;
- every dependency/import exists in the manifest and installed environment, or is
  explicitly reported as blocked without network installation.

The original result of `336 passed` is not a completion criterion. Completion
requires new regression tests that exercise the audited failure modes.

---

## Change discipline

For every finding or tightly coupled group, use this loop:

1. re-read current code and callers;
2. confirm the root cause;
3. state the invariant;
4. add the smallest failing regression test;
5. implement the smallest coherent fix;
6. run the narrow test;
7. run relevant integration tests;
8. review concurrency, crash, security, units, and backward compatibility;
9. update the traceability matrix.

Do not:

- perform a whole-bot rewrite;
- mix unrelated fixes into one patch;
- introduce a framework without a proven active consumer;
- duplicate an existing canonical abstraction;
- silently change EV/RDE thresholds or risk appetite;
- make data cleanup part of a code patch;
- remove logs/metrics without a tested replacement;
- accept a sleep-based concurrency test where deterministic barriers can be used;
- use current wall-clock time where a fake clock is required;
- use the contaminated runtime state as a test fixture.

If `ALLOW_GIT_COMMITS=false`, do not commit. Recommend logical commit boundaries
in the report instead.

If context, time, or tool limits prevent completion, finish the current atomic
change, leave the tree in a verified state, update the remediation report with
the exact next command and unresolved IDs, and return `PARTIAL`. Never skip a
phase, compress unverified work into a success claim, or start a broad change
that cannot be validated in the remaining session.

---

## Stop conditions

Stop the affected change and request a decision when:

- `TARGET_MARKET` is required and remains `UNDECIDED`;
- an action could contact production or submit an order;
- real runtime/learning data must be deleted, edited, restored, or migrated;
- a change overlaps an unidentified user edit;
- a safe, reversible migration cannot be designed;
- a test tries to access external network or non-temporary state;
- credentials are encountered—do not print them;
- a finding is not confirmed and the proposed patch would alter product behavior;
- a baseline failure cannot be distinguished from a regression;
- dependency installation would require network access;
- a required system-level permission or external service is unavailable.

Continue all independent safe phases. Do not answer only "blocked". Produce a
decision packet with:

```text
decision required
evidence
available options
recommended option and why
risk of each option
exactly what remains blocked
safe work already completed
```

---

## Rollback and migration rules

- Every state/schema migration has `--dry-run`.
- Record source path, timestamp, size, and SHA-256 before a permitted migration.
- Test migrations on a disposable copy only.
- Preserve the original until verification and explicit cleanup authorization.
- Define code rollback and state/schema rollback separately.
- Version schemas and reject unsupported downgrade/upgrade paths.
- During any dual-read transition, identify exactly one authoritative writer.
- Rollback must never re-enable an unsafe admission or real-order path.
- Since deployment is prohibited, provide commands and checks as a plan only.

Create:

```text
docs/remediation/AUDIT_REMEDIATION_REPORT.md
docs/remediation/ADR_MARKET_CONTRACT.md
docs/remediation/LEARNING_STATE_MIGRATION.md
docs/remediation/ROLLBACK.md
```

Do not create additional status documents unless they replace one of these.

---

## Definition of done

The task is complete only when all of the following are true:

- every audit ID is classified with current evidence;
- every confirmed P0/P1 is fixed or explicitly `BLOCKED_BY_DECISION`;
- import-purity tests prove zero side effects;
- the dashboard file boundary and auth policy are fail-closed;
- real trading remains disabled;
- no market hybrid can start;
- candles, timestamps, freshness, fills, costs, TP/SL, and labels use explicit
  consistent contracts;
- the position lifecycle is atomic, retryable, and restart-safe;
- concurrent/replayed close is idempotent;
- readiness-ineligible or incomplete evidence cannot increment qualification;
- train/inference volatility features have parity;
- learner persistence uses correct units and derived state is replayable;
- health reflects freshness and critical-worker state;
- tests used no external network and no working runtime data;
- all executed checks and exact results are reported;
- migration and rollback are documented but not run;
- the diff contains no unrelated cleanup or overwritten user work;
- no commit, push, deployment, production write, data cleanup, or real order
  occurred;
- the report clearly separates verified engineering correctness from unproven
  trading profitability.

Passing legacy tests alone is insufficient. Do not say `production-ready`,
`real-ready`, `profitable`, or `complete` if any applicable condition above is
unmet.

---

## Required final response

Respond in Czech. Lead with outcome, not process. Use this exact structure:

```markdown
# Výsledek nápravy

Status: COMPLETE | PARTIAL | BLOCKED
Real orders sent: 0
Production writes: 0
Deployment performed: NO
Runtime data cleaned or migrated: NO

## Opravené P0/P1
- ID — outcome — evidence/test

## Blokované nebo nepotvrzené položky
- ID — status — exact decision/evidence needed

## Rozhodnutí o trhu
- TARGET_MARKET
- contract status
- remaining blockers

## Změněné soubory
| File | Purpose | Finding IDs |

## Invarianty po opravě
- invariant and how it is enforced

## Ověření
| Command | Result | Test count | Notes |

## Testy, které nebyly spuštěny
- exact reason

## Integrita pracovního stromu a dat
- original runtime artifact comparison
- pre-existing user changes preserved

## Learning migration/rebuild
- dry-run status
- no mutation confirmation

## Rollback
- code rollback boundary
- state/schema rollback plan

## Zbytková rizika
- severity, evidence, required next step

## Co zůstává neprokázané
- profitability
- live exchange behavior
- production configuration/runtime state

## Doporučený další krok
- one safe, concrete action
```

Include a traceability appendix in
`docs/remediation/AUDIT_REMEDIATION_REPORT.md`:

```text
ID -> severity -> classification -> evidence -> root cause -> changed files
   -> regression test -> exact result -> residual risk -> rollback boundary
```

End with these explicit confirmations:

```text
real orders sent = 0
external production calls = 0
production writes = 0
deployment actions = 0
git commits/pushes = 0
runtime cleanup/migration actions = 0
```
