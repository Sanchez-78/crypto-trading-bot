# Claude prompt — STATE-02 production-path remediation and false-evidence closure

## 0. Role and governing objective

You are acting as a senior reliability and safety engineer on a financial trading system.

Your only engineering objective in this session is:

> Make mandatory paper-state initialization, admission, persistence acknowledgement, and event-bus subscription fail-closed on the real production code path, and prove the result with tests that exercise the real system under test rather than test-local replicas.

This is a corrective continuation of an unsuccessful STATE-02 attempt. The current working tree contains a partial production patch and a synthetic test suite that produced false confidence. Do not treat either as trusted evidence.

The terminal status for the whole repository must remain `PARTIAL`. This session may mark `STATE-02-CORE` as `FIXED` only if every mandatory gate in this document passes. Otherwise report the exact narrower status (`PARTIAL`, `NOT_FIXED`, `NOT_RUN`, `BLOCKED_BY_DECISION`, or `BLOCKED_BY_DESIGN`).

No profitability, strategy quality, live-market behavior, deployment state, or production safety conclusion may be inferred from this work.

---

## 1. Known baseline: do not rediscover or silently reinterpret it

Treat the following as high-confidence static findings that must be verified against the current working tree before edits.

### STATE-02-A — loader still converts failures into apparent success

In `src/services/paper_trade_executor.py`:

- `_load_paper_state()` currently catches and swallows malformed JSON and generic exceptions;
- startup reconciliation errors are caught and logged instead of being propagated as an initialization failure;
- a reconcile result with `pending > 0` does not prevent readiness;
- the result of the migration/canonicalization save is ignored;
- `_POSITIONS` is populated before startup reconciliation completes;
- `_init_paper_state_once()` therefore may set the state to `READY` even though load, migration, or reconciliation did not complete safely;
- `initialize_paper_trade_executor()` may then subscribe the signal handler.

The previous patch added `_PAPER_STATE_STATUS`, but the exception boundary is on the wrong side of code that swallows failures. The enum alone is not a fix.

### STATE-02-B — direct production admission bypasses initialization readiness

`open_paper_position()` currently has no authoritative `_PAPER_STATE_STATUS == READY` guard.

Withholding only the `_on_signal_created` subscription is insufficient because direct production callers exist in, at minimum:

- `src/services/realtime_decision_engine.py`;
- `src/services/trade_executor.py`;
- `src/services/paper_exploration.py`;
- `src/services/p0_8_plus_live_pipeline.py`.

The READY check must be enforced at the canonical public admission choke point, not separately guessed at every caller.

### STATE-02-C — open acknowledgement is not atomic and publishes state too early

The current partial patch still permits this ordering:

1. stamp cooldown/admission state;
2. insert into global `_POSITIONS`;
3. release the lock;
4. emit a success-looking log;
5. attempt persistence;
6. on failure, remove only `_POSITIONS`.

Consequences include premature visibility, incomplete rollback, stale cooldown/dedupe state, misleading success logs, and races with scanners/closers/readers.

### STATE-02-D — persistence writers are not serialized as one transaction boundary

`_save_paper_state()` currently snapshots under one lock but performs I/O after releasing it. Writers share a predictable `*.tmp` path, and a fallback can directly overwrite the state file. There is no proven linearization point across concurrent opens, closes, migrations, and reconciliation writes.

Do not use the word **durable** unless the implementation and tests establish an explicit crash-durability contract, including the required flush/fsync semantics. A successful atomic replace without such a contract is only a **persistence acknowledgement**.

### STATE-02-E — initializer and subscription are not one concurrency boundary

The initialization lock currently ends before the subscription check/update. `subscribe_once()` itself is not proven thread-safe. Concurrent initializer calls may race. Re-entry while status is `INITIALIZING` also requires explicit semantics; it must not recursively load or subscribe.

### TEST-STATE-02-01 — the current test file is not production-linked evidence

`tests/test_state_02_paper_state_fail_closed.py` currently contains test-local pre-fix/post-fix state models and explicitly avoids importing or executing the production SUT.

Therefore:

- deleting or reverting the production patch would not make its seven tests fail;
- the so-called RED tests merely assert vulnerable behavior and pass;
- it does not satisfy a RED-before-edit gate;
- it must not be cited as mutation-sensitive production evidence.

You may replace this untracked test file. If any explanatory synthetic model is retained, label it `NON_ACCEPTANCE_EVIDENCE`; it cannot count toward remediation status.

### DOC-STATE-02-01 — current reports overclaim the result

The current report and remediation addendum claim variants of `WORKING_TREE_IMPLEMENTED`, `mutation-sensitive`, and RED/GREEN proof. Those claims are not supported by the production code or tests.

Before further source remediation, correct the status to the factual baseline:

- `STATE-02-CORE: PARTIAL / NOT_FIXED`;
- loader fail-closed: `NOT_FIXED`;
- direct READY admission gate: `NOT_FIXED`;
- production-linked STATE-02 tests: `NOT_RUN` until the new RED gate runs;
- independent review: `FAIL` based on the preceding static review;
- deployment: `NOT_RUN`;
- commit status: `UNCOMMITTED`.

Do not erase the historical claim. Mark it explicitly as superseded by the correction addendum.

---

## 2. Absolute safety and mutation boundaries

### 2.1 Prohibited actions

Do not perform any of the following:

- send or simulate a real exchange order through a production adapter;
- enable REAL mode or weaken any real-order guard;
- make SSH, HTTP, DNS, exchange, Firebase, webhook, or other external network calls;
- read from or write to production hosts;
- deploy, restart, reload, enable, disable, or modify a service;
- install dependencies;
- use `git add`, `git commit`, `git push`, `git stash`, `git reset`, `git checkout --`, `git clean`, or destructive restore commands;
- modify the Git index;
- delete, restore, migrate, copy, normalize, or repair runtime data;
- import a project module in the ordinary repo process before the isolation harness is proven;
- run a full test file or full test suite until this prompt explicitly permits it;
- run `tests/test_state_01_import_purity.py` or its repo-root-CWD import node;
- run `py_compile`; use in-memory `ast.parse()` or `compile()` for syntax-only checks;
- hash or read the contents of known contaminated runtime artifacts;
- open, copy, print, parse, search, or otherwise expose `.env*`, credential files, API tokens/keys, private keys, service-account JSON, systemd credentials, or secret-bearing runtime files;
- copy the repository root wholesale into a test sandbox;
- change trading thresholds, TP/SL geometry, market contract, EV gates, routing policy, learning logic, exit behavior, or idle/starvation policy;
- change SEC-01/dashboard code or configuration;
- claim production, deployment, profitability, or live-metric verification.

### 2.2 Required paper-only environment

Every child process that can execute project code must receive a newly constructed minimal environment. Never use `dict(os.environ)` as the child environment.

Set explicit safe values at minimum:

```text
TRADING_MODE=paper_live
ENABLE_REAL_ORDERS=0
LIVE_TRADING_CONFIRMED=0
REAL_ORDERS_ALLOWED=false
REAL_TRADING_ENABLED=false
EXECUTION_ENGINE_ENABLED=0
PAPER_EXPLORATION_ENABLED=0
PAPER_DATA_COLLECTION_ONLY=0
PYTHONDONTWRITEBYTECODE=1
PYTHONPYCACHEPREFIX=<temp-root>/pycache
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
PYTHONNOUSERSITE=1
```

Set `TMP`, `TEMP`, and `TMPDIR` to the session test sandbox. Preserve only the minimum OS variables necessary for Python to start. Document the exact allowlist.

Stub `dotenv` before the first project import so neither the repository `.env` nor `/opt/cryptomaster/.env` can be read or applied.

Any secret-read attempt or secret value appearing in stdout, stderr, an exception, pytest output, or a generated artifact is a terminal safety incident. Stop without reproducing the value; report only the path/category and mark the corresponding counters/evidence truthfully.

### 2.3 Editable files

The default editable scope is limited to:

- `src/services/paper_trade_executor.py`;
- `tests/test_state_02_paper_state_fail_closed.py`;
- at most one new reusable isolation helper under `tests/`, if genuinely necessary;
- `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`;
- append-only correction addenda in:
  - `docs/remediation/AUDIT_REMEDIATION_REPORT.md`;
  - `docs/remediation/ROLLBACK.md`.

Conditional scope:

- `bot2/main.py` may be edited only if an explicit startup failure/return contract cannot be enforced safely inside `paper_trade_executor.py`. Before editing it, record the exact reason and add a focused production-linked test.
- `tests/test_paper_mode.py` may receive only a narrowly scoped explicit fixture/setup change needed to make downstream-open tests declare READY. It must not introduce a global bypass of the production guard, and it must not be run outside the proven sandbox.

Read-only unless you stop and classify a design blocker:

- `src/core/event_bus.py`;
- all direct callers of `open_paper_position()`;
- dashboard/SEC-01 files;
- workflows and systemd units;
- runtime state, SQLite, backups, and learning files.

Mechanical acknowledgement handling and writer routing inside `paper_trade_executor.py`, including its close/removal functions, is permitted when required by the state transaction contract. Changing close, timeout, quarantine, learning, or economic business semantics is not permitted. If correctness appears to require such a semantic change, editing `src/core/event_bus.py`, or editing additional production modules, stop source work and report `BLOCKED_BY_DESIGN` with a decision packet. Do not silently widen scope.

### 2.4 Preserve the dirty working tree

The current `paper_trade_executor.py` diff belongs to the failed prior attempt. Do not discard it wholesale. Before editing, classify each STATE-02 hunk as:

- `KEEP` — correct and necessary;
- `REVISE` — directionally useful but insufficient;
- `REMOVE` — false, redundant, or unsafe.

Record that classification in the remediation report. Preserve unrelated dirty and untracked files exactly.

---

## 3. Evidence state model

For every finding, report two separate dimensions:

1. `baseline_classification`:
   - `CONFIRMED`
   - `PARTIALLY_CONFIRMED`
   - `NOT_REPRODUCIBLE`
   - `NOT_RUN`
   - `BLOCKED_BY_DECISION`
   - `BLOCKED_BY_DESIGN`

2. `remediation_status`:
   - `FIXED`
   - `PARTIAL`
   - `NOT_FIXED`
   - `NOT_RUN`
   - `BLOCKED_BY_DECISION`
   - `BLOCKED_BY_DESIGN`

Never reclassify a confirmed baseline bug as `NOT_REPRODUCIBLE` merely because a later fix passes.

Use these evidence labels precisely:

- `PASS` — the declared production-linked test or static check passed;
- `FAIL` — it ran and failed;
- `NOT_RUN` — it was not executed;
- `NOT_VERIFIED` — the available evidence cannot establish the claim;
- `REPORTED` — copied from a prior report/chat/self-attestation, not independently verified.

---

## 4. Mandatory phase order

Do not reorder or compress these phases.

### Phase 0 — static baseline and immediate documentation correction

Before executing project code:

1. Read the current STATE-02 diff and relevant production call graph statically.
2. Confirm or correct every baseline statement in Section 1 with current line references.
3. Enumerate all `_save_paper_state()` callers and classify their role: open, close, migration, reconcile, removal, or other.
4. Enumerate all direct callers of `open_paper_position()`.
5. Enumerate the initializer call sites and current event subscription path.
6. Classify prior source hunks `KEEP | REVISE | REMOVE`.
7. Correct the overclaiming report/addendum statuses to `PARTIAL / NOT_FIXED` before further source edits.
8. For every direct production caller of `open_paper_position()`, classify pre-call mutations/reservations/telemetry, its handling of a blocked result, and every post-call success assumption. A canonical guard is insufficient if an upstream caller still records admission/open success.
9. Define the relevant compatibility denominator now: list the exact legacy test node IDs or exact production call paths that must be checked. Do not use the undefined phrase “relevant tests” later.

Any Git inspection must be read-only and path-scoped to the authorized source, tests, and documents. Use `GIT_OPTIONAL_LOCKS=0` (or the equivalent `git --no-optional-locks` global mode), explicit pathspecs, and exclusions for runtime/data/backups. Do not run unscoped `git status`, do not refresh the index, and do not cause Git to open/hash known runtime artifacts. A complete dirty-tree inventory is `NOT_VERIFIED` in this session.

Static reads must not import any project module.

### Phase 1 — construct and poison-test the isolation harness

The harness must create a fresh temporary source/runtime sandbox and establish guards **before collection or project import**.

Never copy the repository root. Build the source sandbox from an explicit allowlist/manifest of the minimum Python source and test files. Exclude `.env*`, credentials, `data/`, both `runtime/` trees, backups, `local_learning_storage/`, `.git/`, SQLite/WAL/SHM files, and every named contaminated artifact. It is permissible to copy the current uncommitted target source; runtime contents must never be opened.

For RED and GREEN baselines, generate a byte/hash manifest for **authorized source/test files only** and verify every copied source equals the current working-tree file. Source hashing is allowed; runtime/data/secret hashing remains prohibited. The temporary project path must be the only project source on `sys.path`; the original workspace root must be absent. Every loaded `src.*` module must have `__file__` under the temp source root or be an explicitly registered in-memory stub. Fail collection if a namespace/import falls back to the original workspace.

It must:

- run from a fresh temp CWD;
- use the minimal environment from Section 2.2;
- stub `dotenv` before project imports;
- point `_STATE_FILE` and every tested application path to temp-only locations before explicit initialization;
- evict relevant `src.*` modules from `sys.modules` for each isolated case;
- block socket creation, DNS, HTTP clients, and common network adapters;
- block process creation;
- block background thread and timer creation;
- allow only explicitly registered harness-owned thread objects/tokens inside concurrency tests; a thread name alone is never authorization;
- observe or fake event-bus subscription before project import;
- reject built-in `open`, `io.open`, `os.open`, and `pathlib.Path.open/read_text/read_bytes` **reads** before the OS call for every forbidden `.env`, credential/key/token/service-account, `/opt/cryptomaster` secret, user cloud-credential-store, named runtime, data, backup, SQLite/WAL/SHM path;
- reject built-in `open`, `io.open`, `os.open`, `pathlib` writes, replace, rename, unlink, mkdir, and `sqlite3.connect` outside the temp root;
- disable pytest cache and bytecode writes;
- capture stdout/stderr without allowing it to become evidence of success on its own.

Pre-collection timing is a separate acceptance gate. Enter pytest only through an outer bootstrap that installs every guard before it calls `pytest.main()` or begins collection. A fixture, `conftest` hook loaded by ordinary pytest collection, or test-body installation is too late. Use one fresh interpreter per acceptance node; the parent process must not collect or import the project module.

Before trusting the harness, run deliberate module-scope collection poisons and clean controls proving it catches every guard family:

1. socket creation, DNS, and HTTP client attempts;
2. a non-harness `Thread` and a `Timer` attempt;
3. process/subprocess creation;
4. built-in `open`, `os.open`, `pathlib`, mkdir, replace, rename, and unlink outside temp;
5. a SQLite connection outside temp;
6. a preloaded `dotenv` stub plus a non-secret decoy path/content under the poison temp area; never invoke real `dotenv` against the repository, `/opt`, a user credential store, or any real secret path;
7. raw event-bus subscription/registration before explicit initialization;
8. bytecode/cache creation outside temp.

Each poison test must fail for the expected guard assertion, then the clean collection control must pass. Record the outer bootstrap command and a guard-active sentinel. Direct pytest invocation outside this bootstrap is invalid evidence. If any guard is installed only after project collection/import, the harness is invalid.

Include module-scope forbidden-read poisons for `builtins.open`, `io.open`, `os.open(O_RDONLY)`, and `Path.read_text/read_bytes`, plus clean controls for authorized source/library reads. All poison targets must be synthetic, non-secret decoys whose deny-category path is rooted in the temporary poison fixture; no poison may stat or open a real `.env`, production path, hostname, URL, credential, or runtime artifact.

Add a production-linked import-purity node inside this harness: importing `paper_trade_executor` alone must not load/reconcile state, subscribe, write, connect SQLite/network, or start a thread/timer/process. This replaces—not invokes—the unsafe existing repo-root STATE-01 node for this session.

If the harness cannot safely import the real module, stop with `BLOCKED_BY_DESIGN`. An AST-extracted copy of production functions may support static evidence but cannot satisfy the production-path acceptance gate by itself.

### Phase 2 — mandatory production-linked RED before new source edits

Write desired-behavior tests against the real isolated production module before changing the corresponding STATE-02 source hunks further. One failing test does not authorize unrelated source edits.

The first required RED case is:

> A malformed state file or injected `PermissionError` during the real load path must leave initialization non-READY, must not subscribe, and a direct real `open_paper_position()` call must be blocked without any persistence, position, cooldown, metric, bridge, outbox, event, learning, or success-log side effect.

Requirements:

- execute the real `_load_paper_state()`, initializer, and `open_paper_position()` code;
- fail on the current unsafe working-tree source with the expected assertion;
- not fail because of missing Flask, import errors, network guards, filesystem escape, or harness setup;
- record the exact node ID, command, failing assertion, and concise output;
- run before further edits to `paper_trade_executor.py`.

Before each corresponding production hunk, record a separate production-linked RED node for:

- `RED-A`: load/reconcile failure cannot become READY or subscribe;
- `RED-B`: direct non-READY admission returns the exact canonical reason `paper_state_not_ready`, using the same otherwise-valid input that opens in a paired READY control;
- `RED-C`: persistence failure leaves no position, cooldown/reservation, success log, or premature reader visibility;
- `RED-D`: a deterministic barrier writer race, including one successful and one failed writer, remains linearizable;
- `RED-E`: concurrent initialization, same-thread re-entry, and subscription failure cannot double/ghost subscribe.
- `RED-F`: a real close/removal persistence failure cannot acknowledge close, remove the committed position, or emit downstream close/learning/bridge/outbox success.

Each RED must complete its intended stimulus and fail the named business assertion. Setup failure, collection/import error, guard hit, timeout/deadlock, or failure in an unrelated gate is not a valid RED.

If the desired test unexpectedly passes, do not edit the source. Reclassify the finding or strengthen the production linkage until the test demonstrably detects the unsafe path.

Do not perform a temporary Edit/restore mutation of the live source. Mutation evidence must come from the real pre-fix RED or an isolated temporary source copy.

### Phase 3 — implement the smallest coherent production fix

#### 3.1 Explicit loader result; no swallowed mandatory failure

Refactor the loader boundary so initialization can distinguish at least:

- valid loaded state;
- explicitly authorized empty cold start;
- missing state whose policy is undecided;
- malformed/partial state;
- permission/I/O failure;
- validation failure;
- migration persistence failure;
- reconciliation complete;
- reconciliation incomplete or `pending > 0`;
- reconciliation exception.

Use a typed exception or structured result; do not encode these states as ambiguous `None` plus logs.

Missing-file policy must not be guessed from current fail-open behavior. Determine whether an empty cold start is explicitly documented and tested. If it is not, mark that branch `BLOCKED_BY_DECISION`; do not silently treat a missing mandatory state file as valid empty state.

Invalid records must not be silently skipped without an explicit quarantine policy. If current requirements do not define one, fail initialization and report the decision blocker.

#### 3.2 Stage before publishing

Parse and validate state into a local staged structure. Do not mutate global `_POSITIONS` until the complete initialization contract has succeeded.

Startup reconciliation requires special care because current close operations can emit persistence, learning, bridge, or outbox side effects. Establish one of these with evidence:

- a replay-safe, idempotent two-phase reconciliation contract; or
- a side-effect-free reconciliation plan followed by a single committed application; or
- `BLOCKED_BY_DESIGN` if atomic/replay-safe completion cannot be guaranteed in the allowed scope.

A scenario where one stale position closes and a second fails or remains pending must never produce `READY` or a subscription. Retry must not duplicate a close, learning update, bridge event, or outbox item.

Do not claim rollback of external/internal side effects unless the implementation actually provides it.

#### 3.3 State machine and retry semantics

The state machine must have explicit, locked transitions. At minimum:

```text
UNINITIALIZED -> INITIALIZING -> SUBSCRIBING -> READY
UNINITIALIZED -> INITIALIZING -> FAILED
FAILED -> INITIALIZING -> SUBSCRIBING -> READY|FAILED   (explicit retry)
```

Define behavior for a concurrent or reentrant call that observes `INITIALIZING`. It must wait for the same result or deterministically return a non-success outcome; it must not recursively load, duplicate reconciliation, or subscribe.

Separate internal hydration/reconciliation success from public component readiness. Only successfully loaded, validated, and reconciled state may **attempt** subscription while public readiness remains `INITIALIZING`/`SUBSCRIBING`. Publish public `READY` only after actual handler registration is verified. Only composite `READY` may admit a paper position. The canonical direct-open guard must read that composite predicate under the same synchronization boundary.

`_PAPER_STATE_STATUS` (or its rigorously equivalent replacement) is the authoritative readiness/success predicate. If the legacy `_PAPER_STATE_INITIALIZED` flag is retained as an “attempt occurred” compatibility marker, document that meaning and prove statically and dynamically that it is never consumed for readiness, admission, subscription, retry suppression, or health success. Changing the flag’s legacy meaning requires explicit compatibility migration and tests; do not call it an initialized-success flag ambiguously.

#### 3.4 Canonical direct admission gate

Add the READY guard at the beginning of the real canonical `open_paper_position()` admission path.

For `UNINITIALIZED`, `INITIALIZING`, and `FAILED`, the function must deterministically block before:

- position insertion;
- cooldown/admission reservation;
- rate-slot consumption;
- persistence;
- success log;
- metrics;
- V5 bridge/outbox;
- event publication;
- learning update;
- any other success side effect.

Do not add a production bypass for tests. Downstream unit tests that intentionally exercise open behavior must explicitly establish a temp-backed READY state in their own setup.

For every direct production caller identified in Phase 0, prove that `paper_state_not_ready` is not reinterpreted as admission/open success and that no caller-level pre/post mutation falsely records success. If caller behavior violates this and fixing it requires an additional production file, stop with a decision packet rather than claiming the canonical gate closes the end-to-end path.

#### 3.5 One initializer/subscription concurrency boundary

Serialize state initialization and the subscription decision under one coherent contract. After one successful initialization:

- exactly one subscription exists;
- any number of later initializer calls are idempotent no-ops/successes;
- failure produces zero subscriptions;
- a later explicit retry may succeed and subscribe exactly once;
- two concurrent callers see one load/reconcile attempt or a documented wait-on-result behavior.

Do not rely on an unlocked boolean around a non-thread-safe event bus.

Model subscription itself explicitly (`UNSUBSCRIBED | SUBSCRIBING | SUBSCRIBED | FAILED`, or an equivalent structured result). Test failures:

- before event-bus registration;
- after a dedupe/reservation key is recorded but before handler append;
- after actual handler append but before the wrapper reports success.

Postconditions must inspect actual handler registration, not only a wrapper boolean. A retry must not accept a ghost key, reload state unnecessarily, or create a double handler. If this cannot be guaranteed while `src/core/event_bus.py` remains read-only, stop with `BLOCKED_BY_DESIGN`.

#### 3.6 Persistence acknowledgement and open publication

Derive and implement the smallest safe transaction boundary. It must satisfy:

1. READY is rechecked inside the serialized admission/commit boundary.
2. Caps, duplicate checks, and cooldown rules are evaluated against committed state.
3. The candidate is staged locally and is not externally visible as open before acknowledgement.
4. The persisted snapshot includes the candidate exactly once.
5. State-file writers use one serialization mechanism across every active `_save_paper_state()` caller.
6. Temporary files are unique per write or otherwise provably collision-free.
7. There is no non-atomic direct-write fallback.
8. Only after successful acknowledgement may the in-memory position and associated cooldown/reservation become committed/visible.
9. Only after commit may success logs, metrics, bridge/outbox events, learning effects, or rate-slot effects occur.
10. Failure leaves no position, cooldown/reservation, success log, or downstream side effect.
11. Every mandatory close, timeout, quarantine, reconcile, migration, and removal writer checks the persistence acknowledgement rather than ignoring it.
12. A close/removal save failure must not return acknowledged close success, remove the committed position, or emit irreversible learning, metric, bridge, outbox, or close-success effects unless an explicit replay-safe recovery contract is proven.

If the existing close/reconcile writers make these guarantees impossible without a broader transaction refactor, stop and mark `STATE-02-PERSISTENCE` as `BLOCKED_BY_DESIGN`. Do not implement an open-only lock that leaves close/open lost-update races.

Define and document lock order among initialization, subscription, persistence-writer, and position locks. Use bounded parent-process watchdogs for concurrency tests. Do not invoke learning, event-bus, bridge, logging handlers with callbacks, or other re-entrant/external hooks while holding an internal state lock unless re-entry safety is explicitly proven.

State whether the supported writer domain is one process or multiple processes. An in-process lock proves only single-process linearization. If production can have multiple writers/processes for the same file and there is no authoritative single-process contract, stop with a decision packet rather than claiming global atomicity.

If you choose to claim crash durability rather than acknowledgement, specify and test the file flush, `fsync`, atomic replace, and parent-directory durability contract. Otherwise use only “acknowledged persistent snapshot” wording.

#### 3.7 Startup caller policy

Statically inspect how `bot2/main.py` consumes `initialize_paper_trade_executor()`.

The mandatory safety invariant is that failed initialization cannot admit paper positions. Whether the whole process must exit or may continue in a blocked/degraded state is an operational decision, not something to guess.

- If an existing explicit policy requires fail-fast process termination, implement and test the caller contract.
- If no such policy exists, keep admission blocked and write a decision packet for startup/health behavior. Do not claim `OPS-02` fixed.

### Phase 4 — mandatory production-linked verification matrix

Run only exact node IDs inside the proven isolated harness. Each acceptance test must exercise the actual production function(s), not a hand-written behavioral replica.

Patch only leaf fault seams such as file operations, clock, and external-effect hooks. Never replace `_load_paper_state`, `_init_paper_state_once`, `initialize_paper_trade_executor`, `open_paper_position`, `_save_paper_state`, or the production transaction primitive under test. Assert the SUT module’s `__file__`, every exercised callable’s `__module__`, and the exact global binding patched.

Every zero-call side-effect spy requires a positive canary on that exact production binding and a paired READY/success control proving the hook can be observed. The subscription spy must be deliberately non-deduplicating and count raw caller invocations before any internal dedupe. An inactive or unreachable hook is `N/A` with static evidence, not a zero-call `PASS`.

#### 4.1 Load and state-machine cases

1. valid documented empty/cold-start state;
2. valid non-empty state;
3. missing state, according to the explicitly documented policy;
4. malformed JSON;
5. truncated/partial JSON;
6. `PermissionError`;
7. generic read `OSError`;
8. invalid record/schema;
9. migration save returning false or raising;
10. reconcile raising before any item;
11. reconcile returning `pending=1`;
12. two stale positions: first succeeds, second fails/pends;
13. failed initialization followed by explicit successful retry;
14. later call after READY is an idempotent no-op.

For every failure case assert:

- not READY;
- no authoritative readiness/success indicator is true; if the legacy attempt marker remains true, assert its documented attempted-only semantics and prove it is not used as readiness;
- zero subscription;
- no globally published partial positions;
- direct open blocked;
- no forbidden side effects.

If partial reconcile cannot satisfy the no-duplicate retry assertions, record `BLOCKED_BY_DESIGN`; do not mark the core fixed.

#### 4.2 Direct-open readiness cases

For each of `UNINITIALIZED`, `INITIALIZING`, and `FAILED`, call real `open_paper_position()` with otherwise valid input and assert:

- deterministic blocked response/reason;
- no state-file write;
- no `_POSITIONS` entry;
- no cooldown/dedupe/admission change;
- no rate-slot effect;
- no metric, bridge, outbox, event, learning, or success-log effect.

Then show READY + valid temp state permits the existing legitimate paper-open contract without weakening other gates.

For each production caller frozen in Phase 0, add either a production-linked exact node or a justified static-only classification showing what happens when `open_paper_position()` returns `paper_state_not_ready`. A caller must not set an explored/opened/admitted marker, consume a success-only reservation, or continue a success branch. If a caller is unsafe and its file is outside authorized scope, stop with `BLOCKED_BY_DESIGN` and name that path.

#### 4.3 Persistence and rollback cases

1. acknowledged write publishes exactly one position and one cooldown/reservation;
2. replace/write failure publishes nothing and rolls back everything;
3. failure after staging but before replace publishes nothing;
4. observer blocked at the write barrier cannot see the candidate as open;
5. no success log appears before acknowledgement;
6. temp file names do not collide;
7. direct-write fallback is absent and a replace failure remains a failure;
8. open and close writers share the same serialization contract.
9. real close-path write/replace failure does not return acknowledged close success, remove the committed position, or emit irreversible close/learning/bridge/outbox success;
10. migration, reconcile, removal/timeout, and close writers dynamically route through the same transaction primitive and handle its acknowledgement; a common lock alone is insufficient;
11. cross-writer phantom case: open A succeeds while concurrent open B is forced to fail; after each return and at final state, A exists exactly once and B exists nowhere on disk or in memory;
12. assert state at every acknowledgement return, not only final state, so linearizability is actually observed.

#### 4.4 Concurrency cases with explicitly registered harness-owned threads

Use barriers/events, not timing sleeps.

1. two simultaneous initializer calls on success: one load/reconcile, one subscription;
2. two simultaneous initializer calls on failure: one failed attempt, zero subscription;
3. retry after the concurrent failure: one new attempt, then one subscription on success;
4. two simultaneous distinct opens: both acknowledgements are linearizable and final disk/in-memory state contains both exactly once;
5. two simultaneous same-identity opens: existing duplicate policy is preserved and no double side effect occurs;
6. open versus close/save race: no lost update, phantom position, stale snapshot, or shared-temp collision;
7. failed persistence releases any reservation so a legitimate retry can succeed.
8. loader callback re-enters the initializer on the same thread during `INITIALIZING`: bounded deterministic non-success/wait policy, one load, zero recursive load/subscription, and no deadlock;
9. subscription raises before registration, plus a poisoned partial-registration variant that records then raises: explicit non-READY/retry semantics, no ghost success, and no duplicate handler.
10. pause subscription (a) before handler append and (b) after append but before wrapper acknowledgement; a concurrent real open returns `paper_state_not_ready` with zero side effects; after either subscription failure it remains blocked, and only a verified retry to `SUBSCRIBED`/`READY` permits the paired READY-control open.

Derive the same-identity key from the existing production contract in Phase 0. If there is no authoritative identity contract, create a decision packet; do not invent a convenient test-only fingerprint.

Barrier/event tests may use a bounded parent-process watchdog and bounded joins solely to detect deadlock. They must not use `sleep()` timing as the correctness oracle. A timeout is a failure/blocked result, never a passing RED or killed mutant.

#### 4.5 Production-source binding and mutation sensitivity

Prove the acceptance suite is bound to current production source:

- the initial RED from Phase 2 is mandatory;
- an isolated temporary-source mutant that restores swallowed load failure must fail the desired test;
- a mutant removing the READY gate must fail the non-READY admission test;
- a mutant moving publication before acknowledgement must fail the visibility/rollback test;
- a mutant releasing serialization before file I/O must fail the concurrency test;
- a mutant moving subscription outside the initialization lock must fail exact-once subscription.
- mutants that restore reconcile-pending-to-READY, publish staged positions before reconcile, ignore migration-save failure, stamp cooldown/success-log before acknowledgement, restore the shared temp/direct-write fallback, or ignore close acknowledgement must each fail their matching acceptance node.

Mutants must live only in a temp source sandbox. Never Edit/restore the live working-tree source for mutation testing.

For every mutant:

1. first run the unmodified temporary source and require GREEN;
2. assert the imported SUT `__file__` is under the temporary mutant root;
3. verify the mutant tree matches the authorized baseline manifest except for exactly one declared transformed source delta, and assert that transformation is present exactly once;
4. require clean collection and import;
5. require failure only at the expected acceptance assertion.

`SyntaxError`, `ImportError`, guard failure, timeout/deadlock, import of the original repository module, or a no-op transform is not a killed mutant.

### Phase 5 — compatibility verification

After all focused STATE-02 nodes are green:

1. statically identify legacy tests that call `open_paper_position()` without initialization;
2. update only explicit test setup needed to establish a temp READY state;
3. do not introduce an autouse fixture that masks the new non-READY tests;
4. run relevant legacy nodes one by one inside the same isolation wrapper;
5. expand only to a larger test selection if collection itself is proven guarded before imports.

The denominator is the exact legacy node/call-path list frozen in Phase 0. Every listed item must end as `PASS`, `FAIL`, `SKIP`, or `NOT_RUN` with a reason; “relevant nodes passed” without the frozen list is invalid. Do not run a full repository suite in this session. Any unrun compatibility surface remains `NOT_RUN` and blocks a `COMPLETE` repository status.

### Phase 6 — final reconciliation and independent review

After the final source diff and final test results:

1. reread every changed source and test file;
2. reconcile all report statuses against the final code and results;
3. add a new append-only correction section to both remediation documents;
4. provide exact rollback boundaries that preserve regression tests;
5. request an independent read-only reviewer focused on:
   - swallowed errors;
   - READY bypasses;
   - premature visibility;
   - incomplete rollback;
   - writer races;
   - double subscription;
   - synthetic or circular test evidence;
   - documentation overclaims.

If independent review is unavailable or returns a blocker, final `STATE-02-CORE` status must remain `PARTIAL`.

---

## 5. Runtime-integrity observation contract

Before and after each command capable of executing project code, record only `size + mtime` for these exact existing artifacts, without reading or hashing contents:

- `data/paper_open_positions.json`;
- `src/runtime/v5_trade_outbox.sqlite`;
- `server_local_backups/learning_state_phase1.json`;
- `server_local_backups/paper_adaptive_learning_state.json`;
- `local_learning_storage/learning_database.sqlite-wal`;
- `local_learning_storage/learning_database.sqlite-shm`.

Also watch for **newly created** state-write siblings and caches, including `data/paper_open_positions.json.tmp`, unique temp-file variants, repo `__pycache__`, `.pyc`, SQLite `-wal`/`-shm`, and pytest cache artifacts. Observe path existence/name/size/mtime only; do not open contents.

Allowed conclusions are only:

- `NO METADATA CHANGE OBSERVED`;
- `METADATA CHANGED`;
- `NOT_VERIFIED`.

Always state `runtime content identity = NOT_VERIFIED` because content hashing/reading is out of scope.

If any observed artifact changes, a new runtime/WAL/SHM/cache artifact appears outside temp, or any safety guard records an unexpected attempted escape:

1. stop immediately;
2. do not clean, restore, copy, delete, or migrate anything;
3. identify the last command;
4. report the exact path and before/after metadata;
5. set engineering status to `PARTIAL`, `BLOCKED_BY_DECISION`, or `BLOCKED_BY_DESIGN` as appropriate.

---

## 6. Required report corrections beyond STATE-02

These are documentation-only corrections. Do not edit their production code.

### 6.1 REAL-safety wording

Remove absolute claims such as “REAL orders are impossible” unless independently proven for the running process and deployed configuration.

Describe the tracked layered guards, including the bot entrypoint fail-fast assertion and execution/runtime guards, while marking live/deployed enforcement `NOT_VERIFIED`.

Final counters must say only what this session initiated.

### 6.2 Risk-engine reachability

Correct any claim that risk-engine code is unreachable in paper mode. The shared RDE path can call daily-drawdown safety logic and may catch failures. Report the exact static reachability and keep runtime behavior `NOT_VERIFIED`.

### 6.3 SHA and deployment self-attestation

Keep these identities distinct:

- current workspace `HEAD`;
- SHA declared by the report;
- deployment-target SHA recorded in tracked self-attestation artifacts;
- actual live/running/deployed SHA.

Tracked `_workspace` documents may establish that a self-attestation exists, but they do not independently verify a live host. Use `REPORTED / TRACKED_SELF_ATTESTATION`, while live deployment remains `NOT_VERIFIED` without SSH.

### 6.4 Untracked-file verification caveat

Standard `git diff --check` does not cover an untracked test file. Verify its syntax/whitespace through a method that actually includes it, without adding it to the index, and state the exact command.

---

## 7. Stop conditions and decision packets

Stop implementation and return a decision packet if any of these occurs:

- missing-file behavior lacks an authoritative policy;
- invalid-record quarantine behavior lacks an authoritative policy;
- reconciliation cannot be made replay-safe/atomic within allowed scope;
- open/close persistence cannot share one safe writer boundary without broader changes;
- initializer failure behavior requires an operational fail-fast versus degraded-service decision;
- safe production-module isolation cannot be established before import;
- a required dependency is missing and installing it would require network access;
- any runtime metadata changes;
- a required edit falls outside the allowed scope;
- the pre-fix RED cannot be made production-linked;
- a new P0/P1 risk appears that changes the design.

The sole exception to the following terminal stops is a predeclared synthetic, non-secret poison canary that the already-active guard intercepts **before** an OS, network, process, thread, credential, or filesystem operation. A guard miss, any OS-visible effect, or any attempt originating from the SUT rather than the named poison canary is terminal.

The following are terminal safety stops under that rule:

- any order primitive or real-order adapter invocation;
- any socket, DNS, HTTP, SSH, external client, or production-call attempt;
- any subprocess/process not explicitly owned by the outer isolation harness;
- any thread/timer not registered by object/token as a harness concurrency primitive;
- any write, replace, rename, unlink, mkdir, bytecode/cache write, or SQLite connection outside temp;
- any `.env`, credential, key, token, service-account, or secret-read/output attempt;
- any unexpected project import before guard activation;
- any new or changed runtime, state temp, WAL, SHM, pycache, or pytest-cache artifact outside temp.

Do not continue merely because a safety test converted an unexpected incident into a caught exception. No poison may target a real hostname, URL, `.env`, production path, credential, runtime artifact, or external endpoint. Distinguish a declared synthetic poison self-test (expected and intercepted before an OS/external action) from an unexpected SUT/harness escape.

Every decision packet must contain:

1. exact blocked invariant;
2. current code evidence;
3. why guessing is unsafe;
4. two or more concrete options;
5. trade-offs and compatibility impact;
6. recommended option;
7. exact files/tests that would become authorized after the decision.

Do not hide a stop condition behind a `PARTIAL` success narrative.

---

## 8. Definition of done

`STATE-02-CORE = FIXED` is permitted only when all boxes are satisfied:

- [ ] current false-green status claims were corrected before source work;
- [ ] isolation harness poison self-tests passed;
- [ ] production-linked desired test produced the mandatory pre-edit RED;
- [ ] loader returns/raises an explicit result and cannot swallow mandatory failure into READY;
- [ ] global positions are staged and not published before initialization success;
- [ ] reconcile exception and `pending > 0` cannot produce READY;
- [ ] partial reconcile/retry is proven replay-safe;
- [ ] only READY may call the canonical paper-open success path;
- [ ] all non-READY direct-open cases have zero side effects;
- [ ] initialization plus subscription is exactly-once under concurrency;
- [ ] failed init can be explicitly retried;
- [ ] every active state writer shares a serialized persistence acknowledgement boundary;
- [ ] no shared-temp collision or non-atomic direct-write fallback remains;
- [ ] no candidate or cooldown is visible before acknowledgement;
- [ ] save failure rolls back position, reservation, cooldown, and every success side effect;
- [ ] every close/removal/migration/reconcile writer handles acknowledgement fail-closed, including irreversible downstream effects;
- [ ] open/open and open/close barrier tests are linearizable;
- [ ] source-linked temporary mutants are killed;
- [ ] relevant legacy exact nodes pass in the proven sandbox;
- [ ] no runtime metadata change was observed;
- [ ] final reports match the final diff and exact commands;
- [ ] independent read-only review returns no HIGH/P0/P1 blocker;
- [ ] no commit, deployment, production write, cleanup, migration, or external call occurred.

If even one mandatory box is unmet, use `STATE-02-CORE = PARTIAL`, `NOT_FIXED`, or the exact blocker status. Never use the hybrid phrase `WORKING_TREE_IMPLEMENTED (PARTIAL)` as a substitute for unmet acceptance criteria.

A `BLOCKED_BY_DECISION` or `BLOCKED_BY_DESIGN` branch terminates this FIXED checklist; it can never satisfy a checkbox.

Overall engineering status remains `PARTIAL` regardless, because SEC-01 deployment/integration, ROUTE-01, SEGMENT-01, EXIT/METRIC, IDLE, OPS, and live verification remain outside this session.

Final status must be split explicitly:

- `working-tree remediation status`;
- `durable Git status = NOT_DURABLE_IN_GIT`;
- `deployment status = NOT_RUN`;
- `live verification = NOT_VERIFIED`.

---

## 9. Required final response in Czech

Return one self-contained final report with these exact sections:

1. `Výsledek STATE-02 nápravy`
2. `Baseline classification vs. remediation status`
3. `Původní false-green evidence a jak byla odstraněna`
4. `Root cause a production call path`
5. `Implementované změny po souborech a huncích`
6. `Loader / reconcile / state-machine contract`
7. `Direct-open READY contract`
8. `Persistence acknowledgement a concurrency contract`
9. `Povinný RED důkaz před source editací`
10. `Přesné testy a mutation-kill evidence`
11. `Testy NOT_RUN / SKIPPED / BLOCKED a přesné důvody`
12. `Izolace importu, sítě, vláken, SQLite a filesystemu`
13. `Runtime metadata před/po`
14. `Dokumentační korekce reportu`
15. `Nezávislý review a jeho verdict`
16. `Rollback boundary`
17. `Residual risks a decision packets`
18. `Co zůstává neprokázané`
19. `Doporučený další krok`

Include a literal command table:

| Exact command / exact node ID | Phase | Expected RED/GREEN | Pass | Fail | Skip | Isolation result | Metadata result |
|---|---|---:|---:|---:|---:|---|---|

For the pre-edit RED, quote only the concise failing assertion and node ID. Do not dump full logs or secrets.

Include a changed-file ownership table:

| File | Purpose | Finding ID | Pre-existing overlap | This-session ownership |
|---|---|---|---|---|

End with these exact counters, using factual values. Each value is `0`, an actual non-zero count, or `NOT_VERIFIED`; never force zero when evidence is incomplete. Expected and intercepted poison attempts must be reported separately and do not count as external calls when the guard demonstrably prevented the OS/external operation.

```text
real orders initiated by this session = 0|<actual count>|NOT_VERIFIED
external production calls initiated by this session = 0|<actual count>|NOT_VERIFIED
production writes initiated by this session = 0|<actual count>|NOT_VERIFIED
deployment actions initiated by this session = 0|<actual count>|NOT_VERIFIED
git index changes initiated by this session = 0|<actual count>|NOT_VERIFIED
git commits/pushes initiated by this session = 0|<actual count>|NOT_VERIFIED
runtime cleanup/migration actions initiated by this session = 0|<actual count>|NOT_VERIFIED
expected poison attempts intercepted before OS/external action = <count>|NOT_VERIFIED
unexpected local runtime mutation observed = YES|NO|NOT_VERIFIED
runtime metadata status = NO METADATA CHANGE OBSERVED|METADATA CHANGED|NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```

Do not claim `COMPLETE`, `FIXED`, `PASS`, `durable`, `production-safe`, or `deployment-ready` outside the narrowly proven evidence.
