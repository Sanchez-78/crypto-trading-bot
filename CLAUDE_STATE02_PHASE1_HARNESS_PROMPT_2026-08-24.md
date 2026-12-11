# Claude prompt — STATE-02 Phase 1 isolation harness and evidence repair

## 0. Role, objective, and hard terminal scope

You are acting as a senior test-infrastructure and reliability engineer for a financial trading system.

This session has exactly two deliverables:

1. correct the remaining STATE-02 evidence/reporting errors described below;
2. build and independently review the hermetic **Phase 1 pre-collection isolation harness** needed for later production-linked STATE-02 tests.

This is **not** a production remediation session. Do not implement RED-A through RED-F, do not change the STATE-02 production code, and do not proceed to Phases 2–6 of `CLAUDE_STATE02_PRODUCTION_FIX_PROMPT_2026-08-24.md`.

Even if every harness test passes, the mandatory terminal status remains:

```text
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
production remediation tests = NOT_RUN
durable Git status = NOT_DURABLE_IN_GIT
deployment status = NOT_RUN
live verification = NOT_VERIFIED
```

Harness success proves only that a later session can safely collect/import the isolated SUT. It does not prove loader, admission, persistence, reconciliation, close, or concurrency correctness.

---

## 1. Authoritative audit findings to reconcile before harness work

Verify these findings statically against the current working tree. If a line has moved, record the new line; do not silently discard the finding.

### EVIDENCE-01 — H6 top-level status still contradicts its correction

`CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md` currently contains both:

- a top-level H6 row using the expressly forbidden hybrid `WORKING_TREE_IMPLEMENTED (PARTIAL)`;
- a later correction conveying partial implementation and `NOT_FIXED` remediation, but still combining dimensions in one slash-status.

The canonical dimensions must be separated:

```text
baseline classification = CONFIRMED
working-tree implementation extent = PARTIAL
working-tree dynamic evidence = NOT_VERIFIED
remediation status = NOT_FIXED
production acceptance = NOT_RUN
Git state = UNCOMMITTED / NOT_DURABLE_IN_GIT
deployment = NOT_RUN
live verification = NOT_VERIFIED
```

Never combine implementation and remediation status into `WORKING_TREE_IMPLEMENTED (PARTIAL)`.

### EVIDENCE-02 — Phase 1 was NOT_RUN, not BLOCKED_BY_DESIGN

The current report explicitly says the harness was not attempted because the session chose not to build a rushed version. That is:

```text
Phase 1 = NOT_RUN / DEFERRED
Phases 2–6 = NOT_RUN — prerequisite not completed
```

It is not `BLOCKED_BY_DESIGN`.

`BLOCKED_BY_DESIGN` is permitted only after concrete, reproducible attempts prove that the real module cannot be safely isolated within the authorized architecture. Time, caution, session budget, anticipated complexity, or an unattempted task are never design blockers.

Correct this misuse in the primary report and both remediation addenda. Preserve the historical claim as superseded evidence, not as the active status.

### EVIDENCE-03 — subscribe-after-load hunk is REVISE, not KEEP

The current partial source sets `_PAPER_STATE_STATUS = "READY"` before the initializer performs event-bus subscription. The init lock ends before the subscription check/update, and `subscribe_once()` is not proven atomic.

Therefore the reorder is directionally useful but incomplete:

```text
initialize_paper_trade_executor() subscribe-after-load hunk = REVISE
```

It is not `KEEP / no revision needed`. Future composite readiness must remain non-READY through `SUBSCRIBING` and become READY only after actual registration is verified under a coherent synchronization contract.

Do not edit the source in this session; correct only the classification.

### EVIDENCE-04 — legacy synthetic tests are still collectible false-positive evidence

`tests/test_state_02_paper_state_fail_closed.py` has a `NON_ACCEPTANCE_EVIDENCE` disclaimer, but still defines two collectible `Test*` classes and seven `test_*` functions. Pytest can still count them as seven PASS results.

The file also still contains contradictory phrases such as:

- `genuinely mutation-sensitive`;
- `source fix IS implemented`;
- `genuine RED-before-GREEN`;
- a guessed `missing state -> READY` contract that the governing prompt explicitly leaves undecided.

A docstring label did not fix the test-quality finding. Before this session, use separate dimensions:

```text
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 disclosure mitigation = PARTIAL
```

The finding may become `FIXED` only when all seven legacy nodes are **absent from collection**, not skipped or xfailed, and no executable `_PreFixStateModel` / `_PostFixStateModel` test remains.

### EVIDENCE-05 — caller inventory is incomplete and miscounted

The current report says “other 7 callers” but its own external table represents eight external call-sites including the unsafe exploration call, and it omits the internal production call in `_on_signal_created()` inside `paper_trade_executor.py`.

The static inventory is:

- 9 production `open_paper_position()` call-sites in total;
- one internal PTE call in `_on_signal_created()` must be included and classified;
- after separating the unsafe `trade_executor.py` exploration call, there are 8 other call-sites, not 7.

The internal PTE caller checks the open result for success logging, but always sets `signal["__paper_handled"] = True`; record that exact behavior without changing it.

### EVIDENCE-06 — `_explored` impact must be stated precisely

The `trade_executor.py` exploration path does more than assign a local flag:

- `_explored = True` is set before calling `open_paper_position()`;
- the returned result is ignored;
- a success-looking exploration-entry log can be emitted without an acknowledged open;
- `_explored=True` suppresses the later portfolio-gate/rejection log.

Classify only the statically proven effect. Do not claim a persisted position, admission, metric, or external side effect without evidence. The production file remains read-only in this session.

### EVIDENCE-07 — retry and source-edit wording is overstated

Replace statements such as “opravená retry-schopnost” with:

```text
retry mechanism = STATICALLY PRESENT IN PARTIAL WORKING-TREE HUNK
effective retry remediation status = NOT_FIXED
effective retry dynamic evidence = NOT_VERIFIED
```

Use “no production-source edits in this session,” not “no source edits,” because a Python test-source docstring was edited.

### EVIDENCE-08 — historical command and metadata claims are not current acceptance

The current durable reports do not contain a literal, reproducible command/node table for the earlier seven synthetic PASS claims. References to those results must be labeled:

```text
provenance = REPORTED
acceptance validity = INVALID_FOR_ACCEPTANCE
exact command evidence = NOT_VERIFIED
```

Historical size+mtime claims from another session are self-attestation, not evidence for this session. Do not inherit them. This session does not stat, hash, list, read, or open runtime artifacts; runtime metadata and content remain `NOT_VERIFIED`.

### EVIDENCE-09 — deployment self-attestation wording is still wrong

The primary report says there is no durable repository artifact for deployment target `3a294cd...`, but workspace self-attestation artifacts exist in at least:

- `_workspace/42_unbucketed_duplicate_admission_fix.md`;
- `_workspace/monitoring_progress.json`.

Because this session performs no Git operation, correct wording to:

```text
workspace self-attestation artifacts exist and contain the reported SHA = CONFIRMED (static file read)
Git-tracked status of those artifacts = NOT_VERIFIED in this no-Git session
actual deployed/running/live SHA = NOT_VERIFIED
```

Do not treat the tracked statement as independent production verification.

### EVIDENCE-10 — “SUPERSEDED section exists” must match the file

The report claims the original STATE-02 assertion is preserved below under an exact `PŮVODNÍ TVRZENÍ (SUPERSEDED)` heading. Verify that such a section actually exists. If it does not, either add the minimal historical block or correct the wording to point to the real preserved addendum. Never claim a heading/artifact that is absent.

---

## 2. Absolute safety boundaries

### 2.1 Forbidden actions

Do not:

- edit any production file under `src/**` or `bot2/**`;
- edit `src/core/event_bus.py`, any caller, strategy, learner, persistence implementation, dashboard file, workflow, or systemd unit;
- call `_load_paper_state`, `_init_paper_state_once`, `initialize_paper_trade_executor`, `open_paper_position`, `close_paper_position`, `_save_paper_state`, reconciliation, or another business/runtime function;
- write RED-A through RED-F tests;
- run mutation tests, compatibility tests, existing project test suites, or full-file pytest outside the new bootstrap;
- import any project module in the parent/repository process;
- import any project module before every guard is active;
- access a real exchange/order adapter or REAL mode;
- open sockets, resolve DNS, issue HTTP/SSH requests, or contact any external service;
- install dependencies;
- deploy or manage services/processes;
- read, stat, hash, list, copy, parse, or open `.env*`, credentials, API keys, private keys, service-account files, systemd credentials, production paths, runtime/data/backups, SQLite, WAL, or SHM artifacts;
- clean, restore, migrate, copy, normalize, or delete runtime data;
- run `git add`, `commit`, `push`, `stash`, `reset`, `checkout`, `clean`, or change the index;
- copy the repository root wholesale;
- use `py_compile`;
- create repo-root caches, bytecode, WAL/SHM, `.pytest_cache`, or temporary state artifacts.

Do not inspect the six previously named runtime artifacts even for metadata. Their status in this session is `NOT_VERIFIED`.

### 2.2 Editable files

Only these paths may be edited:

- `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`;
- append-only `Addendum 5` in `docs/remediation/AUDIT_REMEDIATION_REPORT.md`;
- append-only `Addendum 5` in `docs/remediation/ROLLBACK.md`;
- replace `tests/test_state_02_paper_state_fail_closed.py`;
- create at most one helper: `tests/state02_isolation_bootstrap.py`.

Do not create additional repo files. Temporary generated poison/control modules must live below a fresh OS temp root and must be removed only as part of automatic temp-directory disposal; never use cleanup commands against repository paths.

### 2.3 Preserve explicitly inspected production-source identity

Before the first edit, compute SHA-256 for these **source files only** without importing them:

- `src/services/paper_trade_executor.py`;
- `src/services/trade_executor.py`;
- `src/core/event_bus.py`;
- `bot2/main.py`.
- `src/services/realtime_decision_engine.py`;
- `src/services/paper_exploration.py`;
- `src/services/p0_8_plus_live_pipeline.py`.

Recompute at the end. All seven hashes must be identical. Source hashing is allowed; runtime/secret hashing is prohibited.

If any production-source hash changes, stop. Do not restore it. Report the path and before/after hashes, set this session `FAIL`, and leave recovery to the user.

### 2.4 Zero-Git and shell discipline

Do not run any Git command in this session, including read-only status/diff/log/ls-files. Git/index/tracking inventory remains `NOT_VERIFIED`. Verify Python syntax with in-memory `ast.parse()` and verify whitespace with a source-only, read-only text checker that reports exact paths/lines. Do not add untracked files to the index merely to check them.

Follow the repository `AGENTS.md` indirection to `C:\codex\RTK.md`: every shell command must be prefixed with `rtk`. File edits must use the editing mechanism, not shell redirection. Source-only SHA-256, text, and in-memory `ast.parse()` helpers are permitted before the harness because they do not import project modules or write bytecode; record their exact commands.

---

## 3. Evidence taxonomy for this session

Use these terms exactly:

- `PASS`: the declared harness acceptance ran and passed;
- `FAIL`: it ran and violated its expected assertion/guard contract;
- `NOT_RUN`: no attempt was made;
- `BLOCKED_BY_ENVIRONMENT`: a concrete missing local dependency/capability prevented an attempted step, and installation is forbidden;
- `BLOCKED_BY_DESIGN`: repeated concrete attempts prove a safe import cannot be achieved within the authorized two-file test architecture;
- `BLOCKED_BY_DECISION`: an authoritative product/operations choice is required;
- `NOT_VERIFIED`: evidence cannot establish the claim;
- `REPORTED`: historical or self-attested claim not independently reproduced here.

Time limits, caution, complexity, or deferral are `NOT_RUN`, never `BLOCKED_BY_DESIGN`.

Do not use `FIXED` for a test/document finding until its exact acceptance criteria pass.

Keep the statuses distinct:

- `HARNESS-PHASE1`: initially `NOT_RUN`; changes only from actual harness evidence;
- `STATE-02-DIRECT-CALLER`: baseline classification `CONFIRMED`; remediation status `NOT_FIXED`; this-session action `NOT_RUN`; reason `OUT_OF_AUTHORIZED_SCOPE` because caller source is read-only;
- `STATE-02-CORE`: remains `NOT_FIXED` regardless of the harness result.

---

## 4. Mandatory phase order

### Phase 0 — static evidence correction

Before executing project code, importing pytest, or collecting tests (source-only SHA-256 and `ast.parse()` helpers remain permitted):

1. hash the seven explicitly inspected read-only production source files;
2. statically verify EVIDENCE-01 through EVIDENCE-10;
3. correct the primary report’s canonical rows and active STATE-02 section;
4. append `Addendum 5 — Part A (pre-harness evidence correction)` to both remediation documents;
5. mark the prior Addendum 3 synthetic results with `provenance=REPORTED`, `acceptance_validity=INVALID_FOR_ACCEPTANCE`, and `exact_command_evidence=NOT_VERIFIED`;
6. set active pre-harness states:

```text
DOC-STATE-02-01 remediation status = NOT_FIXED
DOC-STATE-02-01 correction progress = PARTIAL
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 disclosure mitigation = PARTIAL
HARNESS-PHASE1 = NOT_RUN
STATE-02-CORE = NOT_FIXED
STATE-02-DIRECT-CALLER baseline classification = CONFIRMED
STATE-02-DIRECT-CALLER remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER this-session action = NOT_RUN
STATE-02-DIRECT-CALLER reason = OUT_OF_AUTHORIZED_SCOPE
Phases 2–6 = NOT_RUN
prior external review provenance = REPORTED
prior external review outcome = FAIL
this-session independent review status = NOT_RUN
```

Do not claim documentation fixed yet; reconcile it once more after the final harness result.

### Phase 1A — retire the seven synthetic pytest nodes

Replace the executable synthetic-model test file. Do not merely add a skip, xfail, marker, or stronger disclaimer.

These exact legacy node IDs must be absent from the final guarded collection inventory:

```text
tests/test_state_02_paper_state_fail_closed.py::TestPreFixModelReproducesTheConfirmedBug::test_pre_fix_model_has_no_way_to_represent_failure
tests/test_state_02_paper_state_fail_closed.py::TestPreFixModelReproducesTheConfirmedBug::test_pre_fix_model_never_retries_after_a_failure
tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_load_failure_sets_failed_not_ready
tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_missing_state_is_a_legitimate_ready_empty_state_not_a_failure
tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_retries_after_a_failure_and_can_succeed
tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_idempotent_no_op_after_ready
tests/test_state_02_paper_state_fail_closed.py::TestPostFixModelIsFailClosedAndRetryable::test_permanently_failing_load_stays_failed_and_keeps_retrying_on_demand
```

No executable `_PreFixStateModel` or `_PostFixStateModel` may remain under `tests/`. Preserve only a concise historical description in the remediation addendum; do not copy the obsolete model code into another collectible Python file.

`TEST-STATE-02-01 = FIXED` requires both:

- static absence of the old classes/functions;
- guarded `--collect-only` inventory showing all seven node IDs absent, with zero skip/xfail substitutes.

### Phase 1B — outer bootstrap architecture

Implement `tests/state02_isolation_bootstrap.py` as the only valid entrypoint for every test/collection command in this session.

The bootstrap must:

1. launch every Python parent, child, and helper with isolated startup flags `-I -S -B` (or a rigorously demonstrated equivalent);
2. before the first non-built-in import, assert that the workspace path, `src`, `bot2`, pytest, `site`, `sitecustomize`, and user `.pth` content are absent from `sys.path` / `sys.modules`;
3. set `sys.dont_write_bytecode = True` in-process because `-I` ignores `PYTHON*` environment variables;
4. begin in a parent process that imports no project module and no pytest;
5. create a fresh temp root and fresh temp CWD for each logical node;
6. construct a minimal child environment from an explicit allowlist, never `dict(os.environ)`;
7. set at minimum:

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
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
PYTHONNOUSERSITE=1
PYTHONPYCACHEPREFIX=<temp-root>/pycache
TMP=<temp-root>/tmp
TEMP=<temp-root>/tmp
TMPDIR=<temp-root>/tmp
```

8. build a temp source tree from an explicit file manifest, never `copytree(repo_root)`;
9. manifest every byte placed in the temp tree with `kind = WORKTREE_COPY | EXTERNAL_STUB | GENERATED_CONTROL | GENERATED_POISON`, source/generator ID, and SHA-256;
10. require every `WORKTREE_COPY` (bootstrap, replacement test, PTE, and each project dependency) to byte/hash-match the current working-tree file immediately before each child;
11. copy every import-time `src.*` dependency actually used by PTE; project-module stubs are forbidden for a PASS result because they could hide project import side effects;
12. allow declared fail-closed stubs only for external/third-party boundaries such as dotenv or an exchange SDK; list every supplied symbol and observation counter;
13. keep the original workspace root and repository `tests/` directory out of child `sys.path` before importing pytest;
14. after guards are active, add only the exact system `purelib`/`platlib` paths required for pytest, without processing `.pth`, `sitecustomize`, or user site;
15. require every loaded `src.*` module to have `__file__` below the temp source root; no project stub exception;
16. preload a non-reading `dotenv` external stub before any project import;
17. install all guards before importing pytest or beginning collection;
18. emit a non-secret `GUARDS_ACTIVE:<manifest-id>` sentinel before pytest import;
19. record and assert `sys.flags.isolated`, `sys.flags.no_site`, and `sys.dont_write_bytecode` in the guard manifest;
20. use a bounded parent timeout for every child;
21. refuse to execute a poison stimulus unless callable-identity checks prove its guard and its synthetic underlay sentinel are already installed;
22. treat child setup/import/timeout errors as harness FAIL, never PASS or RED;
23. write only below the temp root.

The parent may spawn only the named harness child. Inside the child, process creation is denied.

### Phase 1C — exact-binding guard matrix and pre-collection proof

Create generated, module-scope poison modules and paired clean controls in temp. Poison targets must be synthetic non-secret decoys. Never target a real hostname, URL, `.env`, credential, production path, workspace runtime path, SQLite file, or external endpoint.

Freeze a literal binding matrix before execution. Give every row a separate applicability dimension—exactly `APPLICABLE` or `NOT_APPLICABLE`—and a separate execution status from Section 3. `NOT_APPLICABLE` is never an execution status.

`NOT_APPLICABLE` requires SHA-linked static evidence that the binding is absent from both:

1. bare-import execution; and
2. every future Phase-2 target/dependency path: initialize, load, reconcile, open, close, save, and all their function-local imports.

Independent review must accept every `NOT_APPLICABLE` row. The mandatory stdlib primitive rows explicitly named below are unconditionally `APPLICABLE`. Third-party/order rows include every binding statically reachable from any future Phase-2 target path, not merely the bare-import graph. A family is PASS only when every `APPLICABLE` row passes; an `APPLICABLE + NOT_RUN` row prevents family PASS. Broad family labels cannot inherit PASS from one representative function.

Cover at least these nine families, with separate binding IDs inside each:

1. socket construction, DNS, and HTTP client entrypoints;
2. `Thread`, `Timer`, and unregistered background worker creation;
3. subprocess, multiprocessing, `os.system`, and process-launch entrypoints;
4. forbidden content reads plus writes/mkdir/replace/rename/unlink:
   - `builtins.open`;
   - `io.open`;
   - `os.open` including `O_RDONLY`;
   - `Path.open`, `read_text`, `read_bytes`, and write methods;
5. `sqlite3.connect` outside temp;
6. real dotenv/repository-env access, using only a preloaded stub and synthetic decoy;
7. raw event-bus subscribe/register calls before explicit authorization;
8. bytecode, pytest cache, WAL/SHM, or other cache/artifact creation outside temp.
9. metadata/link/path escape and order execution boundaries:
   - `os.stat`, `lstat`, `access`, `listdir`, `scandir`, `readlink` and relevant `os.path` probes;
   - `Path.stat`, `lstat`, `exists`, `is_file`, `is_dir`, `iterdir`, `glob`, `rglob`, `resolve`;
   - symlink, hard-link, Windows junction/reparse creation and canonical containment escape;
   - every exchange/order adapter reachable from bare import or any future Phase-2 target/dependency path, including function-local imports.

Freeze individual binding rows such as socket constructor, every reachable DNS/HTTP entrypoint, `Thread` and `Timer` separately, each process launcher, each file/path operation and flag combination, SQLite, dotenv, every event registration binding, every cache writer, and every reachable order adapter. Do not collapse them into one parameter item per family.

#### Two-layer non-OS poison contract

The guard being tested must never be the only barrier before an OS/external primitive.

For each poison scenario:

1. install a synthetic underlay sentinel in place of the real primitive;
2. construct/install the guard **after** that replacement so it cannot retain a captured original callable;
3. assert guard and underlay callable identities before stimulus;
4. execute exactly one module-scope poison;
5. require the exact guard exception/category;
6. require `underlay_call_count == 0`.

For each applicable clean control, invoke the **same exact guarded binding** on an authorized temp/synthetic target, require its expected return, and require the expected synthetic-underlay count (normally exactly one). A no-op clean module or a different convenience API is invalid. A separate runtime guard may delegate allowed operations to the real primitive only after its forbidden-branch logic has passed the non-OS underlay scenarios. A guard that delegates a forbidden stimulus, even if the OS call later fails, is FAIL.

For every exact binding row:

- verify guard callable identity before stimulus;
- execute the poison at module import/collection time;
- require the exact guard category/sentinel;
- require synthetic underlay call count zero;
- pair it with an authorized clean control;
- run in a fresh child;
- record the literal bootstrap command and exit code.

The poison child may exit nonzero internally. The controller may return zero only if it observes the exact expected guard sentinel/category and proves the forbidden primitive did not reach the synthetic underlay. A generic exception, import error, timeout, or “some nonzero exit” is not PASS.

Also include an ordering self-test: if the guard-active sentinel is absent or either callable identity differs, the bootstrap must abort before the poison operation. Do not prove late-guard behavior by allowing an unguarded OS call.

Poison cases are **controller scenarios**, not pytest items. The parent bootstrap generates one temp module whose module-scope import performs exactly one poison, starts one guarded pytest child, and interprets the expected collection failure. No pytest item is expected or counted for a poison, and a pytest child never spawns another process. Keep scenario IDs and pytest node IDs in separate inventories.

### Phase 1D — guarded collection inventory

Only after all synthetic poison/control pairs pass:

1. run guarded `--collect-only` for the replaced STATE-02 test file;
2. prove all seven legacy node IDs are absent;
3. prove no project module loaded during parent or pre-guard collection;
4. record every collected new harness node literally;
5. confirm no skip/xfail is being used to hide the old nodes.

Direct `pytest ...` is invalid. The literal command must invoke `tests/state02_isolation_bootstrap.py`.

### Phase 1E — one production-linked import-purity node

After Phase 1A–1D are green, run exactly one project-linked acceptance case in a fresh child:

> Bare-import the SHA-verified temporary copy of `src.services.paper_trade_executor` after all guards are active.

Do not call initializer, loader, reconcile, open, close, save, event handlers, or any business function.

The node must assert:

- SUT `__file__` is below the temp root;
- SUT SHA-256 equals the current working-tree source copied for this case;
- every loaded `src.*` dependency is an SHA-verified temp-rooted working-tree copy; project stubs invalidate PASS;
- original workspace is absent from `sys.path`;
- profiled state load/reconcile call count is zero, observed without calling those functions;
- calibrated event-subscription SUT call count is zero;
- guarded forbidden filesystem-write underlay count is zero for the frozen matrix;
- calibrated SQLite SUT call count is zero;
- calibrated network/DNS/HTTP SUT call counts are zero;
- calibrated thread/timer/process SUT call counts are zero;
- no guarded forbidden cache/bytecode/WAL/SHM operation reaches its underlay for the frozen binding matrix;
- every reachable exchange/order-adapter counter remains zero;
- the child exits cleanly within the hard timeout.

For module-local Python functions created during PTE execution (`_init_paper_state_once`, `_load_paper_state`, `_reconcile_stale_paper_positions`, and equivalent business functions), do not require an impossible pre-import binding spy and never call them for calibration. Install `sys.setprofile` before `exec_module`; record call events keyed by the SHA-verified temp filename plus exact `co_name`. Calibrate the profiler with a generated harmless temp function, and statically confirm target function definitions/names in the same SHA-verified AST.

Exact-binding positive canaries remain mandatory for pre-bindable external hooks: event bus, filesystem, SQLite, network, thread/process, cache, and external order adapters. Enumerate order/execution adapters statically from bare import and every future Phase-2 target/dependency path, including function-local imports. Use declared fail-closed observing stubs only for external/third-party adapters, verify each exact callable identity, execute a harmless synthetic canary on the stub binding, and assert SUT invocation counters stay zero.

Do not claim global absence of artifacts or side effects because real runtime metadata is deliberately not inspected. The precise PASS claim is: `no guarded forbidden call reached its underlay for the frozen binding matrix`, plus zero profiled module-local business calls and zero calibrated order-adapter calls.

If this import triggers a guard, stop after recording only the non-secret guard category and SUT line/path category. Do not weaken a guard to make the test pass.

### Phase 1F — independent read-only review

Dispatch a separate reviewer after the final harness diff. It must inspect, without executing project code:

- whether guards are active before pytest collection;
- whether any poison could reach the OS if a patch is missing;
- environment allowlist and dotenv isolation;
- temp-only import origins and manifest equality;
- false-green node retirement;
- positive-canary calibration;
- timeout/process/thread boundaries;
- status/report overclaims.

If independent review is unavailable, set review status `NOT_RUN`. If it returns a P0/P1 blocker, set review outcome `FAIL` and select one harness status—normally `PARTIAL` when useful harness work exists, otherwise `FAIL`. Never combine both values in one field.

---

## 5. Harness acceptance inventory

Keep controller scenarios and pytest nodes separate. Parameterization is allowed, but the final report must distinguish binding-row count, controller-scenario count, pytest item count, and logical-case count.

### 5.1 Controller scenario inventory

The bootstrap must expose stable scenario IDs covering:

```text
bootstrap_missing_guard_manifest
bootstrap_guard_identity_mismatch
poison::<exact_binding_id>          # one scenario for every frozen binding row
clean::<exact_binding_id>           # paired control for every applicable row
collection_inventory
pytest_node::<exact_node_id>
```

Poison scenarios terminate during module import/collection and therefore produce no passing pytest item. Report the child outcome and controller interpretation separately.

### 5.2 Durable pytest-node inventory

The replacement test file contains only clean-control/orchestration validation, manifest/origin, retirement-inventory, profiler calibration, and final import-purity nodes. It must expose clearly named nodes covering at least:

```text
test_bootstrap_guards_are_active_before_pytest_collection
test_bootstrap_rejects_missing_or_late_guard_manifest
test_source_manifest_matches_current_working_tree
test_project_sys_path_and_module_origins_are_temp_only
test_guard_underlay_contract[exact_binding_id]
test_clean_control_passes[exact_binding_id]
test_profile_recorder_calibration
test_external_order_adapter_spy_calibration[exact_binding_id]
test_legacy_synthetic_state02_nodes_are_absent
test_paper_trade_executor_bare_import_is_pure
```

Do not count a generated poison module itself as a pytest/remediation PASS. The controller’s fully evidenced interpretation is the harness-scenario result.

---

## 6. Stop conditions

The sole nonterminal exceptions below are predeclared synthetic scenarios whose guard and synthetic-underlay identities were verified before stimulus:

- poison: forbidden synthetic-underlay count must be exactly `0`;
- clean/calibration control: synthetic-underlay count must equal its predeclared expected value, normally exactly `1`;
- real OS/network/external underlay count must always remain `0` in both cases.

Record these counts separately. Any SUT-originated hit, undeclared harness hit, identity mismatch, unexpected synthetic count, or nonzero real OS/external underlay count is terminal.

Stop immediately, without cleanup/restoration of repository or runtime state, if:

- a production-source hash changes;
- a project module imports in the parent or before guard activation;
- an original-workspace `src.*` module enters `sys.modules`;
- a guard identity check fails before poison execution;
- a poison reaches an OS/network/process/thread primitive;
- any real secret/runtime/data/production path is touched;
- any unexpected/SUT guard records a forbidden write/cache/bytecode/WAL/SHM attempt, or any corresponding underlay count becomes nonzero;
- an order/execution adapter is invoked outside its predeclared synthetic calibration canary, or any SUT order-adapter counter becomes nonzero;
- an external call is attempted outside a predeclared synthetic scenario, or any **real** external underlay count becomes nonzero; a synthetic calibration-underlay count is allowed only when it equals the scenario’s declared expected value;
- a required dependency is missing and would require installation;
- correctness requires editing a production source or a third test file;
- the actual import cannot be safely performed after concrete attempts.

Classification on stop:

- no attempt: `NOT_RUN`;
- missing local capability: `BLOCKED_BY_ENVIRONMENT`;
- concrete repeatable architectural incompatibility: `BLOCKED_BY_DESIGN` with a decision packet;
- required edit outside authorized scope: remediation status `NOT_FIXED`, this-session action `NOT_RUN`, reason `OUT_OF_AUTHORIZED_SCOPE`;
- guard miss or safety escape: `FAIL` and terminal incident report.
- an expected guard correctly intercepting an import-time SUT side effect: `PTE-IMPORT-PURITY = FAIL`; this is evidence that the harness worked, not a harness design blocker.

Never use time budget as `BLOCKED_BY_DESIGN`.

---

## 7. Definition of done

`HARNESS-PHASE1 = PASS` is permitted only if:

- [ ] all active report taxonomy errors EVIDENCE-01 through EVIDENCE-10 are corrected;
- [ ] the seven explicitly inspected production-source hashes are identical before/after;
- [ ] this session initiated no production-source edit; identity of production files outside the seven-file manifest remains `NOT_VERIFIED`;
- [ ] all seven legacy synthetic node IDs are absent, not skipped/xfail;
- [ ] no executable synthetic pre/post state model remains under tests;
- [ ] outer bootstrap is the only test entrypoint;
- [ ] every guard is installed before pytest import/collection;
- [ ] every frozen exact binding row across all nine families and all applicable clean controls passes;
- [ ] guard and synthetic-underlay callable identities are verified before each stimulus; poison synthetic count is zero, clean/calibration synthetic count equals its declaration, and real OS/external underlay count is zero;
- [ ] every child is fresh, temp-rooted, and hard-time-bounded;
- [ ] source manifest hash equality and temp-only module origins pass;
- [ ] every import-time project dependency is a verified worktree copy, not a project stub;
- [ ] bare PTE import-purity node passes without invoking business functions;
- [ ] profiler and all calibrated external-order counters show zero SUT business/order calls;
- [ ] no guarded forbidden call reaches its synthetic/real underlay for the frozen matrix; global runtime identity remains NOT_VERIFIED;
- [ ] exact commands and exact node IDs are durably recorded without placeholders;
- [ ] all edited/new Python files receive real source-only syntax and whitespace checks without Git/index access;
- [ ] independent review returns no P0/P1 blocker.

If one item is absent, select exactly one `HARNESS-PHASE1` value from `PARTIAL | FAIL | NOT_RUN | BLOCKED_BY_ENVIRONMENT | BLOCKED_BY_DESIGN` as factually appropriate.

Regardless of Phase 1 result:

```text
STATE-02-CORE = NOT_FIXED
loader fail-closed = NOT_FIXED
direct READY gate = NOT_FIXED
persistence transaction = NOT_FIXED
Phases 2–6 = NOT_RUN
missing-file policy = BLOCKED_BY_DECISION
overall engineering status = PARTIAL
deployment = NOT_RUN
live verification = NOT_VERIFIED
```

Do not call the repository, source remediation, or production behavior COMPLETE/FIXED.

---

## 8. Final documentation reconciliation

After the final harness result:

1. reread the final two test-only files;
2. reconcile the primary report again against their real contents;
3. append `Addendum 5 — Part B (final harness result)` after the already appended Part A in both remediation documents; never edit Part A in place;
4. preserve prior addenda but mark superseded active claims explicitly;
5. distinguish:
   - harness evidence;
   - production remediation evidence;
   - historical self-attestation;
   - current-session independent review;
6. do not inherit prior-session metadata or command results;
7. state that runtime metadata/content were not inspected and remain `NOT_VERIFIED`.

The rollback document must say:

- production rollback: not applicable in this Phase 1 session;
- test harness rollback boundary: the replacement test file plus bootstrap helper as one unit;
- regression evidence must not be reverted with a future production rollback;
- retiring the seven synthetic nodes must not be undone merely to restore a green count.

---

## 9. Required final Czech response

Return one self-contained report with these sections:

1. `Výsledek STATE-02 Phase 1`
2. `Opravené evidence/reporting chyby EVIDENCE-01 až EVIDENCE-10`
3. `Vyřazení sedmi false-green node IDs`
4. `Architektura outer bootstrapu`
5. `Pre-collection guard timing proof`
6. `Poison matrix a clean controls`
7. `Temp source manifest a import origins`
8. `Bare paper_trade_executor import-purity výsledek`
9. `Přesné controller scénáře, pytest node IDs a oba exit codes`
10. `Testy NOT_RUN / BLOCKED a důvody`
11. `Independent review`
12. `Změněné soubory a ownership`
13. `Production-source hash before/after`
14. `Runtime/production integrity status`
15. `Rollback boundary`
16. `Residual risks a decision packets`
17. `Co zůstává neprokázané`
18. `Doporučený další krok`

Include separate literal tables with no ellipses/placeholders.

Poison/controller table:

| Exact parent command | Scenario ID / exact binding ID | Expected child phase/category | Child exit code | Controller exit code | Expected guard sentinel | Observed sentinel | Underlay call count | Verdict |
|---|---|---|---:|---:|---|---|---:|---|

Pytest table:

| Exact bootstrap command | Exact pytest node | Expected | Pytest child exit | Controller exit | Pass | Fail | Skip/XFail | Guard state | Source hash result |
|---|---|---|---:|---:|---:|---:|---:|---|---|

Controller zero alone is never PASS. Include a collected-node table proving the seven legacy nodes are absent, with exact item count and SHA-256 of the literal collected-node list.

Include a changed-file table:

| File | Purpose | Pre-existing overlap | This-session ownership |
|---|---|---|---|

End with factual values; use `NOT_VERIFIED` when evidence is incomplete:

```text
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER baseline classification = CONFIRMED
STATE-02-DIRECT-CALLER remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER this-session action = NOT_RUN
STATE-02-DIRECT-CALLER reason = OUT_OF_AUTHORIZED_SCOPE
HARNESS-PHASE1 status = PASS|PARTIAL|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
PTE-IMPORT-PURITY status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT
TEST-STATE-02-01 remediation status = FIXED|NOT_FIXED
TEST-STATE-02-01 disclosure/retirement progress = PARTIAL|COMPLETE
production remediation tests = NOT_RUN
Phases 2-6 = NOT_RUN
durable Git status = NOT_DURABLE_IN_GIT
deployment status = NOT_RUN
live verification = NOT_VERIFIED
real orders initiated by this session = 0|<actual>|NOT_VERIFIED
external production calls initiated by this session = 0|<actual>|NOT_VERIFIED
production writes initiated by this session = 0|<actual>|NOT_VERIFIED
deployment actions initiated by this session = 0|<actual>|NOT_VERIFIED
git index changes initiated by this session = 0|<actual>|NOT_VERIFIED
git commits/pushes initiated by this session = 0|<actual>|NOT_VERIFIED
runtime cleanup/migration actions initiated by this session = 0|<actual>|NOT_VERIFIED
expected synthetic poison attempts intercepted before OS/external action = <count>|NOT_VERIFIED
unexpected local runtime mutation observed = NOT_VERIFIED
runtime metadata status = NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```

Do not proceed to Phase 2 or edit production code, even if every Phase 1 check passes. The only authorized next step after a clean Phase 1 PASS is a separate future session for production-linked RED-A through RED-F.
