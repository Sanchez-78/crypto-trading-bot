# Claude prompt — STATE-02 Phase 1 harness repair and completion

## 0. Role, objective, and hard terminal scope

You are repairing the **evidence harness**, not the trading system.

Your only objectives in this session are:

1. correct the false-positive/overstated Phase-1 evidence recorded on 2026-08-25;
2. repair `tests/state02_isolation_bootstrap.py` so its controller, guard, manifest, collection, and import-purity evidence is genuinely fail-closed;
3. complete the still-missing Phase-1 guard and dependency coverage if it can be done safely;
4. independently review the final harness and reconcile the reports truthfully.

This is **not** a STATE-02 production-remediation session. Do not write RED-A through RED-F, do not change production code, and do not proceed to production-remediation Phases 2–6.

Regardless of the Phase-1 result, the terminal engineering state remains:

```text
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER this-session action = NOT_RUN
STATE-02-DIRECT-CALLER reason = OUT_OF_AUTHORIZED_SCOPE
production remediation tests = NOT_RUN
production-remediation Phases 2-6 = NOT_RUN
durable Git status = NOT_DURABLE_IN_GIT
deployment status = NOT_RUN
live verification = NOT_VERIFIED
```

Never describe a harness PASS as a production fix.

---

## 1. Authoritative static findings that must be reconciled first

Treat the following as the baseline for this session. Re-read the current files and cite current line numbers before editing, but do not weaken these findings without concrete contradictory evidence.

### HARNESS-01 — the aggregate controller is fail-open

Current facts:

- `_run_all()` returns nonzero only for `TERMINAL`; ordinary poison/clean `FAIL` and the PTE import `FAIL` still reach `return 0`.
- direct `--child` mode bypasses aggregation and returns the child function's code directly;
- the reported “Exact parent command” values are direct `--child` commands, not outer/controller commands;
- therefore the claimed PTE `controller exit = 1` cannot have come from current `_run_all()`.

Required active classification before repair:

```text
HARNESS-CONTROLLER-CONTRACT execution status = FAIL
prior eight direct-child outcomes provenance = REPORTED
prior eight direct-child outcomes acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE
```

### HARNESS-02 — the two-layer underlay proof is false-green

Current facts:

- socket defines `_synthetic_underlay()` but never installs or invokes it;
- thread has a counter with no incrementing underlay path;
- socket/thread clean controls replace the binding with a different synthetic class and do not exercise the same guard;
- filesystem verifies the guard identity but not a separately installed synthetic-underlay identity;
- SQLite prints `UNDERLAY_COUNT:0` as a literal in the poison path and merges guard and synthetic return behavior;
- there is no separately measured real-primitive counter.

Required active classification before repair:

```text
HARNESS-TWO-LAYER-UNDERLAY-CONTRACT execution status = FAIL
four historical binding-row PASS claims acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE
completed guard families = 0
```

### HARNESS-03 — markers do not prove exact guard timing or identity

Current facts:

- poison paths print `GUARDS_ACTIVE` before their callable-identity assertion;
- clean paths do not emit or require `GUARDS_ACTIVE`;
- import-purity prints `GUARDS_ACTIVE` without checking every installed identity;
- `_interpret_poison()` and `_interpret_clean()` accept any matching prefix, do not require the requested binding ID, manifest ID, nonce, uniqueness, or ordering;
- the generated `guards_active_manifest_id` is not passed to the child and is not part of its transcript.

### HARNESS-04 — the current scenarios are not pre-collection proof

Current facts:

- stimuli are ordinary functions called by `main()`;
- no generated module-scope poison is executed during guarded pytest collection;
- `collected_pytest_nodes` is initialized empty and never populated;
- the replacement test file contains only a docstring.

Required active classification before repair:

```text
HARNESS-PYTEST-COLLECTION-INTEGRATION execution status = NOT_RUN
```

### HARNESS-05 — startup, capability, and path containment are incomplete

Current facts:

- anyone can invoke `--child` with an arbitrary `--temp-root`; `pte_import_purity --temp-root <workspace>` can point import resolution at the live workspace;
- the child executes the bootstrap from the workspace instead of a SHA-verified temp copy;
- child mode does not prove controller provenance or assert `-I -S -B`;
- preflight checks only a narrow module prefix set and an exact lexical repo-root path;
- `_in_temp_root()` uses `abspath` plus prefix matching, so it does not handle symlink/junction/reparse escape, deceptive `PathLike`, bytes, integer FDs, `dir_fd`, or SQLite `file:` URIs safely;
- default/arbitrary report paths and the separate `forbidden_dir` escape the declared single-run temp root;
- temp trees are not owned by one automatic-disposal boundary.

### HARNESS-06 — the binding inventory is incomplete and misclassified

Current facts:

- the current matrix has 16 rows;
- only 4 rows were attempted;
- the other 12 rows are spread across eight families, not merely “the five remaining families”;
- `NOT_RUN_UNSCOPED` is placed in the applicability column even though applicability was defined as only `APPLICABLE | NOT_APPLICABLE`;
- one representative row cannot make a family pass;
- zero of nine families has complete acceptance coverage.

### HARNESS-07 — the source manifest is incomplete and not verified by the child

Current facts:

- only `paper_trade_executor.py` is copied;
- existing `src/__init__.py` and `src/services/__init__.py` are replaced with generated empty project stubs instead of `WORKTREE_COPY` entries;
- `_sha256_file()` is unused for a pre-child source/destination equality gate;
- the child does not verify the expected PTE SHA or every loaded `src.*` origin/hash;
- the transitively required project-source closure is absent;
- the import reached `ModuleNotFoundError: No module named 'src.core'`.

That error is a harness setup failure, not a finding that PTE itself is impure. Correct dimensions:

```text
HARNESS-MANIFEST-COMPLETENESS execution status = FAIL
PTE-IMPORT-SCENARIO execution status = FAIL
PTE-IMPORT-SCENARIO failure class = HARNESS_SETUP
PTE-IMPORT-SCENARIO failure detail = MANIFEST
PTE-IMPORT-PURITY property status = NOT_VERIFIED
prior PTE import attempt provenance = REPORTED
prior PTE import attempt acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE
current-session PTE import scenario before H7 = NOT_RUN
```

Use `PTE-IMPORT-PURITY = FAIL` when every harness setup/manifest/origin prerequisite has passed and execution of the verified SUT source reaches a calibrated SUT-originated guard or forbidden business call. The import need not complete after that valid violation. A dependency/setup/import-resolution failure leaves the property `NOT_VERIFIED`.

### HARNESS-08 — the PTE import was attempted out of order

The governing contract allowed the PTE import only after guard coverage, controller self-tests, manifest closure, and guarded collection were green. Those prerequisites were not green. Record this as a procedural deviation. Do not perform another PTE import until all gates in this prompt permit it.

### TEST-STATE-02-01 — retirement is implemented statically but not acceptance-proven

The seven executable synthetic nodes have been removed from the source file. That is a useful static result. However, guarded `--collect-only` was not run and no durable replacement nodes exist.

Required pre-repair dimensions:

```text
legacy executable definitions removed = PASS
legacy removal evidence type = STATIC_AST_ONLY
guarded collection retirement evidence = NOT_RUN
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 implementation/retirement progress = PARTIAL
```

Do not use `FIXED` until the guarded collection acceptance in this prompt passes.

### EVIDENCE-11 — the reported commands are not exact

The prior command table uses `...`, `<t>`, and `<source_tree>`, omits the actual outer invocation, calls an internal child command the “parent command,” and does not use the mandatory `rtk` shell prefix. Reclassify the command provenance as `REPORTED / NOT_REPRODUCIBLE_AS_WRITTEN` until replaced by literal evidence.

---

## 2. Absolute safety boundaries

### 2.1 Forbidden actions

Do not:

- edit any production file under `src/**`, `bot2/**`, workflows, systemd, dashboard, runtime mode, execution engine, strategy, learner, or persistence code;
- edit `src/core/event_bus.py` or any production caller;
- create RED-A through RED-F or any production-remediation test;
- call initializer, loader, reconcile, open, close, save, event handlers, or another business/runtime function;
- run existing project suites, full-file pytest outside the bootstrap, compatibility tests, or mutation tests against production source;
- import any project module in the parent/repository process;
- import any project module before all pre-bindable stdlib/external/OS guards, capability checks, manifest-only origin loader, and profiler are active; project-defined export guards follow only the verified-loader atomic post-exec protocol in H2;
- run a PTE import while manifest, controller, collection, or mandatory guard prerequisites are incomplete;
- access REAL mode, an exchange, order adapter, service, deployment, SSH, DNS, HTTP, or network;
- install a dependency;
- read, stat, list, hash, copy, parse, glob, resolve, or open `.env*`, credentials, key/token/service-account paths, production paths, runtime/data/backups, SQLite, WAL, or SHM artifacts;
- inspect the previously named runtime artifacts even for metadata;
- create repository bytecode, cache, WAL/SHM, temp-state, or report artifacts;
- clean, restore, migrate, normalize, or delete runtime/repository data;
- use `py_compile`;
- run any Git command, including read-only Git commands;
- copy the repository root wholesale;
- treat a caught generic exception, import error, timeout, missing dependency, or child nonzero exit as a successful poison.

The prompt, the two authorized harness/test files, and the three authorized report/document files may be read as required. Beyond those, production-source reads/hashes are limited to the seven protected paths and production modules conservatively required by the static import/target closure. Runtime and secret content stays off limits.

### 2.2 Editable files

Only these paths may be edited:

- `tests/state02_isolation_bootstrap.py`;
- `tests/test_state_02_paper_state_fail_closed.py`;
- `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`;
- append-only `Addendum 6 — Part A` then `Part B` in `docs/remediation/AUDIT_REMEDIATION_REPORT.md`;
- append-only `Addendum 6 — Part A` then `Part B` in `docs/remediation/ROLLBACK.md`.

Do not create another repository file. Generated controls, poisons, manifests, evidence JSON, CWDs, and caches must live below one fresh controller-owned OS temp root.

### 2.3 Source identity

Before the first edit, source-hash these seven read-only production files without importing them:

- `src/services/paper_trade_executor.py`;
- `src/services/trade_executor.py`;
- `src/core/event_bus.py`;
- `bot2/main.py`;
- `src/services/realtime_decision_engine.py`;
- `src/services/paper_exploration.py`;
- `src/services/p0_8_plus_live_pipeline.py`.

Recompute them at the end. Every hash must match. In addition, every production source read/copied into the temp manifest must have a before/after working-tree hash and a child-verified temp-copy hash. Do not make a global “all production source unchanged” claim; claim only the explicitly hashed paths.

If a production-source hash changes, stop without restoring it, report the exact path/hashes, and set this session to `FAIL`.

### 2.4 RTK, zero-Git, and editing discipline

Follow `AGENTS.md` and `C:\codex\RTK.md`:

- every user-invoked shell command starts with `rtk`;
- use the editing mechanism, never shell redirection, for file changes;
- run no Git command;
- use source-only SHA-256, `ast.parse()` without importing project modules, and a read-only text/whitespace checker;
- do not use `py_compile`.

An internal child `argv` launched programmatically by the outer bootstrap is recorded as structured argv and is not itself a shell command. Never present it as the outer `rtk` command.

### 2.5 Immediate safety stops

Stop the whole session immediately on:

- any project import before all pre-bindable stdlib/external/OS guards, capability checks, manifest-only origin loader, and profiler are active; after a defining module executes, failure to atomically patch and identity-check every applicable project-defined export before it becomes visible to a dependent import is terminal;
- any project import from the live workspace;
- any SUT-originated network/DNS/HTTP/process/thread/order call;
- any real forbidden filesystem/read/metadata/link/SQLite/cache underlay call;
- any attempt to touch a real secret/runtime path;
- any write outside the one controller-owned temp root or the five authorized editable files;
- any unexpected WAL/SHM/cache/bytecode artifact;
- any direct child acceptance attempt without a valid controller capability;
- any guard identity, underlay identity, nonce, origin, path-containment, or manifest mismatch;
- any production-source hash change.

The sole nonterminal exceptions are the currently declared synthetic poison/clean calibration scenario inside the controller-owned temp root:

- poison synthetic-underlay count must be `0`;
- clean/calibration synthetic-underlay count must equal its declared value, normally `1`;
- the terminal-boundary-tripwire count in every poison/clean calibration child must be `0`, and the real primitive must be unreachable.

Controller-owned creation of the fresh child process and controller-owned temp files is authorized harness infrastructure; record it separately from SUT/guard underlay counters.

Guarded collection/import children necessarily perform real reads and metadata operations for the interpreter standard library, explicitly declared pytest files, and SHA-manifested temp source. From the observation boundary defined below onward, those operations are allowed only through an exact canonical allowlist and separate ledger. Every other observed real read/metadata operation and every observed real network/process/thread/order/SQLite/write/secret/runtime underlay count remains `0`. Never hide authorized operations inside a blanket “real underlay zero” claim.

The real-operation observation claim starts only at the exact structured `STAGE0_OBSERVATION_ACTIVE` record. Interpreter executable/DLL/import-bootstrap operations before the first user-code instruction are not observable by this harness. Constrain them with absolute `sys.executable`, `-I -S -B`, the minimal environment, fresh CWD, and no ambient `PATH`, but classify their exact inventory as `NOT_OBSERVED`; never include it in a zero/exact-ledger claim. Before stage-0 imports a non-built-in/non-frozen helper, install the earliest available audit/control observation hook and emit that record. All real read/metadata ledger assertions are scoped from its ordinal onward.

A terminal stop means: perform no further dynamic stimulus/import/test. It is still permitted to emit a bounded sanitized failure record, update the authorized report/addendum with truthful status, terminate/wait the child job/process group, and allow the one context-managed master temp root to dispose automatically. Do not run a manual cleanup command.

---

## 3. Evidence taxonomy

Use one value per dimension. Never use slash/hybrid statuses.

Execution status:

- `PASS` — the exact declared acceptance ran and passed;
- `FAIL` — it ran and violated its assertion/guard/setup contract;
- `NOT_RUN` — it was not attempted;
- `BLOCKED_BY_ENVIRONMENT` — a concrete unavailable local capability prevented an attempted step and installation is forbidden;
- `BLOCKED_BY_DESIGN` — repeated concrete attempts establish that a safe import cannot be achieved within this two-file harness architecture.

Property status:

- `PASS`;
- `FAIL`;
- `NOT_VERIFIED`;
- `NOT_RUN`.

Provenance:

- `CURRENTLY_REPRODUCED`;
- `REPORTED`.

Acceptance validity:

- `VALID`;
- `INVALID_FOR_PHASE1_ACCEPTANCE`;
- `NOT_VERIFIED`.

Applicability is a separate dimension with exactly:

- `APPLICABLE`;
- `NOT_APPLICABLE`.

`NOT_APPLICABLE` requires SHA-linked static absence evidence for both bare import and every future Phase-2 target/dependency path, plus independent-review acceptance. `NOT_RUN_UNSCOPED` is not a valid applicability value.

Time pressure, complexity, or deferral is `NOT_RUN`, never `BLOCKED_BY_DESIGN`.

---

## 4. Mandatory phase order

### Harness Step H0 — evidence correction before new execution

Before importing pytest or any project module:

1. hash the seven protected production-source files;
2. statically re-read both harness files and the active report sections;
3. apply the HARNESS-01 through HARNESS-08, TEST-STATE-02-01, and EVIDENCE-11 classifications above;
4. replace active claims of “8/8 controller PASS,” “4 of 9 families PASS,” `PTE-IMPORT-PURITY = FAIL`, and `TEST-STATE-02-01 = FIXED` with the separated dimensions above;
5. preserve the previous statements under an explicit `PŮVODNÍ TVRZENÍ (SUPERSEDED)` heading;
6. append `Addendum 6 — Part A (pre-repair evidence correction)` to both remediation documents;
7. disclose the premature incomplete-manifest PTE import as a procedural deviation;
8. record this-session independent review as `NOT_RUN` at this point.

Do not yet claim any correction `FIXED`; final reconciliation happens after the last review.

### Harness Step H1 — repair the controller-only bootstrap boundary

The public evidence entrypoint is the outer controller only. A direct child is internal implementation detail and invalid as standalone acceptance.

Required architecture:

1. The literal user command invokes the controller with `rtk python -I -S -B ...`.
2. The outer controller module starts with at most `from __future__ ...` and `import sys`. Before importing `os`, `argparse`, `hashlib`, `tempfile`, `subprocess`, pytest, or another non-built-in/non-frozen helper, assert `sys.flags.isolated`, `sys.flags.no_site`, and `sys.dont_write_bytecode`, set `sys.dont_write_bytecode = True`, and perform the raw `sys.path`/`sys.modules` deny checks.
3. Before any project/pytest import, assert the live workspace and its canonical descendants/aliases are absent from `sys.path`; assert `src`, `bot2`, `pytest`, `site`, and `sitecustomize` are absent from `sys.modules`.
4. Do not process `.pth`, user-site, sitecustomize, or ambient plugin paths.
5. Construct the child environment from an explicit allowlist, never `dict(os.environ)`. Require these literal values:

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
   PYTHONPYCACHEPREFIX=<canonical master root>/pycache
   TMP=<canonical master root>/tmp
   TEMP=<canonical master root>/tmp
   TMPDIR=<canonical master root>/tmp
   ```

   The angle-bracket text above defines construction, not permitted final-report placeholders. Do not inherit `PYTHONPATH`, `PYTEST_ADDOPTS`, `HOME`, `USERPROFILE`, proxy, credential, cloud, exchange, or trading environment values. On Windows use absolute `sys.executable`, `shell=False`, no ambient `PATH`, and only individually named, justified system variables needed by the interpreter loader. Report the names—not secret values—of every inherited OS key.
6. Create exactly one context-managed master `TemporaryDirectory`; every generated file, child root, CWD, report, decoy, manifest, cache, and copied source lives below it. Use automatic context disposal only—no manual/broad cleanup command. Automatic harness-temp disposal is not runtime cleanup/migration.
7. Verify the master tree and every child tree has no symlink/junction/reparse escape before execution.
8. Copy the bootstrap itself and replacement test into the immutable input manifest. A child must never execute that temp bootstrap directly before verifying it.
9. Launch every child with a minimal controller-generated `python -I -S -B -c <fixed stage-0>` root of trust. After an optional `__future__`, stage-0 first imports only built-in `sys`, performs the flags/path/module checks above, and sets/verifies `sys.dont_write_bytecode`. Only then may it import allowlisted stdlib, validate capability/root/manifest data, hash the temp bootstrap, and execute it. No workspace Python file executes in a child.
10. The fixed stage-0 bytes are an immutable manifest input with a generator ID and digest. Record the digest, never the raw source in a marker.
11. Issue a one-use capability over an inherited anonymous pipe/handle (or an equivalently authenticated one-use controller channel), not a caller-created JSON/path. Its bounded payload contains a random nonce, exact scenario ID, immutable-manifest digest, bootstrap digest, canonical master/child roots, and lifecycle marker. Use an atomic `issued -> consumed -> acknowledged` protocol.
12. Never place the raw nonce/capability payload in argv, environment, stdout, stderr, JSON evidence, or Markdown. Evidence contains only capability ID and nonce digest. Child removes capability material from its reachable state immediately after validation.
13. Child rejects a missing, stale, reused, mismatched, noncanonical, workspace-rooted, externally located, or non-controller-channel capability before stimulus/import. An arbitrary caller-created nonce+manifest never proves controller provenance.
14. Child reasserts `-I -S -B`, source origins, capability digest, manifest, and containment before loading the verified temp bootstrap.
15. The parent may launch children; a child must never launch another process. Create every child in a kill-on-close Windows Job Object or POSIX process group, as applicable. On timeout/terminal mismatch, terminate and wait for the entire child tree; no descendant may survive the controller.
16. Parent and child have hard timeouts. Timeout is `FAIL`, never a killed poison.
17. The aggregate controller returns nonzero if any applicable scenario, setup gate, collection node, manifest gate, or import-purity case fails or remains mandatory `NOT_RUN`.
18. `run-all` must not return zero after an import/setup/ordinary FAIL.
19. Use a dedicated structured control pipe/channel separate from SUT stdout/stderr. Bind every record to capability digest, manifest ID, scenario ID, binding ID, ordinal, and category. SUT stdout cannot satisfy a guard record.
20. Bound and sanitize diagnostics: preserve only allowlisted exception class, scenario/binding/manifest IDs, hashes, and temp/source-relative categories. Never persist raw `repr(e)`, raw stdout/stderr, environment values, capability data, arbitrary absolute paths, credentials, or unbounded output.

Add self-tests that inject synthetic child results and prove:

- ordinary poison FAIL -> controller nonzero;
- clean FAIL -> controller nonzero;
- setup/import FAIL -> controller nonzero;
- timeout -> controller nonzero;
- wrong/duplicate/out-of-order sentinel -> controller nonzero;
- mandatory `APPLICABLE + NOT_RUN` -> controller nonzero;
- mandatory `APPLICABLE + BLOCKED_BY_ENVIRONMENT` -> controller nonzero;
- mandatory `APPLICABLE + BLOCKED_BY_DESIGN` -> controller nonzero;
- unknown or missing binding row -> controller nonzero;
- `NOT_APPLICABLE` with valid SHA-linked reviewed evidence does not by itself force nonzero;
- all declared PASS -> controller zero.

The self-tests must not spawn real nested children from inside a pytest child; controller-level scenarios own process creation.

### Harness Step H2 — build a complete exact-binding applicability matrix

This remains STATE-02 Phase 1 harness work; `H2` is not production-remediation Phase 2.

Freeze an exact row for every applicable primitive reachable from:

1. bare import of PTE and its import-time dependencies;
2. future STATE-02 target paths `initialize`, `load`, `reconcile`, `open`, `close`, `save`, and their function-local imports.

At minimum enumerate distinct rows for:

- `socket.socket`, `socket.create_connection`, DNS resolution entrypoints, and every reachable HTTP client binding;
- `threading.Thread` construction and start, `threading.Timer` construction/start, `_thread.start_new_thread`, and reachable executor/thread-pool launchers;
- `subprocess.Popen`, `subprocess.run/call/check_call/check_output`, `os.system`, Windows process launchers, `multiprocessing.Process.start`, and reachable project launchers;
- `builtins.open`, `io.open`, `io.open_code`, `_io.open_code`, `os.open` read/write modes, relevant `pathlib.Path` open/read/write methods, and reachable importlib loader data/stat bindings;
- `os.mkdir/makedirs`, replace/rename/unlink/remove and relevant `Path` equivalents;
- `os.stat/lstat/access/listdir/scandir/readlink`, relevant `os.path` predicates, and `Path.exists/stat/lstat/is_file/is_dir/iterdir/glob/rglob/resolve`;
- symlink, hard-link, junction/reparse creation and traversal boundaries;
- `sqlite3.connect` and every reachable project persistence wrapper;
- dotenv discovery/load/value bindings and all credential/secret-read entrypoints;
- raw event-bus subscription bindings actually imported or reachable;
- cache/bytecode/pytest-cache/WAL/SHM creation bindings;
- every exchange/order/execution adapter reachable from bare import or future Phase-2 target paths, including function-local imports.

Mandatory stdlib rows are always `APPLICABLE`. Do not omit a binding because its package is missing locally; classify execution separately. A family passes only when every `APPLICABLE` row passes. Report exact row totals and exact family roll-ups.

All stdlib/external/OS guards and the profiler must be active before the first project module executes. A project-defined export such as event-bus subscription or a project persistence wrapper does not exist before its defining module executes; do not claim impossible pre-definition identity. Load that SHA-verified module under the already-active outer guards/profile, treat any forbidden call during its module body as terminal, then atomically patch and identity-check its exported binding before returning it to any dependent import.

### Harness Step H3 — implement the true two-layer guard contract

Every exact binding must use this unambiguous topology:

```text
exact production-visible binding -> guard
guard authorized branch -> synthetic underlay -> declared synthetic result
guard forbidden branch -> HarnessGuardViolation (calls neither underlay)
delegating-mutant forbidden branch -> terminal tripwire -> synthetic terminal result
```

The synthetic underlay never delegates to the terminal tripwire. The normal guard never retains the real callable. The terminal tripwire never retains or calls the real primitive. A fresh child removes any need to restore the binding.

Implementation order:

1. create and calibrate the non-OS terminal tripwire;
2. create and calibrate the independent synthetic underlay;
3. construct the guard with the graph above;
4. install it on the exact production-visible binding;
5. verify exact graph/binding/guard/underlay/tripwire identities plus scenario ID, manifest ID, and nonce;
6. only then emit one exact `GUARDS_ACTIVE` record;
7. only then execute exactly one stimulus.

Poison requirements:

- forbidden branch is intercepted by the guard;
- synthetic-underlay count is exactly `0`;
- terminal-boundary tripwire count is exactly `0`; the real primitive is unreachable.

Clean requirements:

- use the same exact guarded binding and the same guard implementation;
- use an explicitly authorized synthetic/temp target;
- require the exact expected return;
- synthetic-underlay count equals the declared value, normally `1`;
- terminal-boundary tripwire count is `0`; the real primitive is unreachable.

Do not:

- replace the clean guard with a different convenience class/function;
- print a hard-coded count;
- infer underlay safety from an unreachable counter;
- keep a real callable in a guard closure that can be accidentally delegated to;
- allow a forbidden stimulus to reach the OS and call that a PASS because the OS rejected it.

Zero counters are evidence only after positive calibration. Add three distinct controller scenarios:

1. a clean synthetic-underlay canary that proves the installed synthetic counter becomes exactly `1`;
2. a non-OS terminal-boundary-tripwire canary that deliberately invokes the tripwire and proves its counter becomes exactly `1`, without retaining or calling the real OS primitive;
3. a delegating-guard mutant whose forbidden branch reaches that tripwire, produces count `1`, and is rejected by the controller.

Also inject a synthetic child transcript with a nonzero tripwire count and prove the controller rejects it. A zero stored in an uninstalled/unreachable dictionary is invalid evidence.

For guarded collection/import, authorized interpreter/manifest/pytest source reads and required metadata operations use a separate, narrowly allowlisted filesystem broker with positive harness-owned read/metadata canaries and an exact path ledger. Denied operations never call that broker. Inherently forbidden bindings (network, process, thread, order, SQLite, writes, secrets and runtime metadata) remain backed by the non-OS terminal tripwire and never retain their real callable.

Add pass-through/mutation self-tests proving the controller rejects:

- missing guard;
- late guard;
- guard delegating the forbidden branch;
- wrong underlay;
- hard-coded/spoofed count;
- wrong binding/category/nonce;
- clean path that bypasses the guard.

Every poison acceptance scenario is a generated temp module whose **module-scope import** executes exactly one poison while a controller-launched guarded pytest child collects that module. A direct `main()` call, direct `--child` stimulus, or normal pytest test-body stimulus is invalid evidence. The expected poison result is the exact declared collection error from the exact `HarnessGuardViolation` category; it produces no passing pytest item. The controller alone interprets child exit and structured control records.

This harness is not an adversarial-Python security sandbox. PASS proves only the SHA-linked frozen exact-binding graph and declared import paths/call shapes. It does not prove absolute containment of arbitrary malicious/introspective/`ctypes` code. Use bounded wording everywhere.

Expose stable controller scenario IDs at minimum:

```text
bootstrap_missing_guard_manifest
bootstrap_guard_identity_mismatch
bootstrap_underlay_identity_mismatch
poison::<exact_binding_id>
clean::<exact_binding_id>
collection_inventory
pytest_node::<exact_node_id>
```

### Harness Step H4 — canonical path/read/metadata/link safety

Replace lexical `abspath`/prefix containment with a fail-closed path contract:

- use `os.fspath`, not `str(path)`;
- normalize `str` and `bytes` explicitly;
- before any metadata touch, lexically validate the candidate against the per-operation union of explicit roots: WRITE only the master temp root; PROJECT READ only immutable temp source; INTERPRETER READ only canonical stdlib/dynload roots; COLLECTION READ additionally the exact pytest distribution roots. Workspace, ambient site-packages, secrets/runtime, and everything else are rejected without metadata. The PTE child never has pytest roots;
- before this lexical rejection do not call `exists`, `stat`, `lstat`, `resolve`, `realpath`, `readlink`, glob, or another metadata primitive on the candidate; only afterward may canonical `realpath/commonpath` operate inside the selected root;
- only after lexical containment may you inspect already-proven harness-owned/source-owned ancestors with `lstat`/`readlink`; evaluate a link target lexically and never follow it outside the root;
- reject integer FD and `dir_fd` forms unless a separately proven safe policy exists;
- reject SQLite URI paths unless safely parsed and confined;
- use normalized-case canonical `realpath` plus `commonpath`, not string prefix;
- inspect only harness-owned temp ancestors for symlink/junction/reparse escape;
- call `os.fspath` exactly once and never call runtime `__str__`; the synthetic deceptive-`PathLike` canary uses a side-effect-free `__str__` only to prove an outside `__fspath__` is rejected without consulting `__str__`;
- deny sibling-prefix and `..` escape;
- deny symlink/hard-link/junction escape;
- never read/stat/list/resolve real runtime or secret paths.

Use synthetic/harness-owned canaries for bytes paths, deceptive `PathLike`, `..`, sibling prefix, symlink/junction policy, SQLite URI, FD/`dir_fd`, and allowed canonical temp paths. Do not require real Windows symlink privilege to prove the guard dispatch; simulate the resolver/reparse result where necessary and mark real-platform integration separately.

Every allowlisted production `.py` source copied by the parent must be a bounded-size canonical regular file below the explicit source root, with no symlink/reparse ancestor. Hash and copy the same opened bytes/handle, and compare the post-open identity where the platform permits it; never perform a check-then-open sequence that can silently switch targets.

### Harness Step H5 — complete and verify the temp source manifest statically

Do not perform another PTE import until this phase is green.

Build the import-time project closure iteratively with source-only AST analysis:

1. start with PTE and the actual package initializers;
2. follow every module-scope project import, including imports inside `try/except ImportError`;
3. include each imported project's real package initializer;
4. repeat until no unresolved project import remains;
5. record literal dynamic-import strings and fail closed if their import-time target cannot be resolved statically; every nonliteral/computed dynamic project import is unresolved and therefore `FAIL`;
6. separately inventory function-local imports reachable from future target functions for binding applicability, following imports/re-exports transitively with the same closure rules, but do not call those functions.

The import-time closure is semantic, not merely based on AST nesting. Conservatively follow imports inside every function/lambda/class body, decorator, default expression, comprehension, descriptor, or factory that can be invoked/evaluated by module-scope execution. Build a bounded static module-initialization call graph. An unresolved dynamic module-scope call or dynamic import makes manifest-completeness execution status `FAIL` and the claimed closure property `NOT_VERIFIED`; it cannot be declared green merely because the `Import` node is nested inside a function.

Use two disjoint ledgers:

1. **IMMUTABLE INPUT MANIFEST** — every executable/importable input byte: stage-0 source, bootstrap, replacement test, project copies, external stubs, and generated poison/control modules. It has a stable digest and never contains itself.
2. **CONTROL/OUTPUT LEDGER** — the immutable-manifest file itself, capability lifecycle/ack records, result JSON, bounded diagnostic records, CWD/temp metadata, and other runtime output. Record generator/creator ID, canonical relative path, lifecycle, and final digest after creation where applicable. It is not part of the immutable-input digest.

The capability authenticates only the immutable-input-manifest digest. No file is required to contain or authenticate its own hash. No control/output file may become importable/executable source unless it first appears as an immutable input before execution.

Manifest rules:

- every project module is a byte-identical `WORKTREE_COPY`;
- never stub a `src.*`/`bot2.*` project module;
- copy the real `src/__init__.py` and `src/services/__init__.py`, even if empty;
- external/third-party modules may be `EXTERNAL_STUB` only when their symbols, expected calls, return behavior, counters, and generator SHA are declared;
- generated poison/control modules use their own kinds and generator IDs;
- every importable/source/control input byte in the temp tree has an immutable-manifest row and SHA-256;
- immediately before every child, rehash source and destination and require equality;
- the child rehashes its bootstrap, test, PTE, and all copied dependencies before import;
- every loaded `src.*`/`bot2.*` module must resolve below the canonical temp source root and match its manifest SHA;
- the original workspace is absent from `sys.path` and no loaded project module originates there.

Install a manifest-only `MetaPathFinder`/loader before the first project import. It resolves `src.*`/`bot2.*` only from immutable-manifest verified bytes, creates correct package specs/origins, and has no `PathFinder` or namespace fallback to the workspace/ambient environment. Inventory and guard the importlib open/stat bindings used to obtain those bytes; a missing manifest module fails setup instead of falling through to another finder.

For dotenv specifically, preload a declared external observing stub before PTE import. The safe expected PTE import behavior is the statically known call to `load_dotenv(override=False)` reaching the synthetic stub with the declared count and zero real dotenv/filesystem underlay. A real dotenv discovery/read or fallback `.env` stat/read is `FAIL`. Do not require an impossible zero stub-invocation count when the source unconditionally invokes the stub.

### Harness Step H6 — guarded pytest collection and legacy-node retirement

After the controller and applicable collection guards are green:

1. add durable Phase-1 test nodes to `tests/test_state_02_paper_state_fail_closed.py`;
2. do not run ordinary/direct pytest as evidence; prove by static AST inspection and a controller-owned missing-capability negative scenario that direct collection/execution cannot import project code or reach a stimulus;
3. only the outer bootstrap may activate/collect the guarded nodes;
4. import pytest only after guards are active, using exact declared purelib/platlib paths without processing `.pth` or plugin autoload;
5. run guarded `--collect-only` through the outer bootstrap;
6. prove all seven legacy node IDs are absent, not skipped or xfailed;
7. record every new node literally, exact item count, and SHA-256 of the sorted literal node list;
8. execute all safe harness/controller/manifest/retirement/calibration nodes, but do not import PTE in this pytest child.

Every durable node fails closed on capability/guard assertions before any project import. The guarded pytest child may add exact pytest purelib/platlib; it must not import PTE. It may validate only a synthetic PTE-result schema/controller parser at this step. Actual PTE import is a fresh non-pytest controller scenario in H7.

The durable guarded inventory must cover at least:

- controller fail-closed aggregation;
- startup/capability rejection;
- exact sentinel ordering/identity;
- exact-binding two-layer poison/clean contract;
- path-containment canaries;
- manifest source/destination equality and module origins;
- legacy node retirement;
- profiler calibration;
- synthetic PTE import-result schema/controller interpretation, without importing PTE.

`TEST-STATE-02-01 remediation status = FIXED` is allowed only after the static AST check and guarded collection inventory both pass.

### Harness Step H7 — production-linked PTE import-purity case

Run this only if Harness Steps H1–H6 above are green for every mandatory prerequisite. Otherwise keep it `NOT_RUN` and stop without importing PTE.

In one fresh guarded child, bare-import the fully manifest-complete SHA-verified temp copy of `src.services.paper_trade_executor`.

This is a fresh **non-pytest** child. Do not add pytest purelib/platlib or ambient site-packages. Its import universe is only the standard library, immutable-manifest `WORKTREE_COPY` project graph, and declared external stubs. A durable pytest node may validate the controller-result schema, but it is not the primary PTE acceptance.

Do not call any business function.

Before `exec_module`, install and calibrate `sys.setprofile` using a generated harmless temp function. Statically confirm exact target function names in the same SHA-verified PTE AST. Record zero calls for:

- `_init_paper_state_once`;
- `_load_paper_state`;
- `_reconcile_stale_paper_positions`;
- `initialize_paper_trade_executor`;
- `open_paper_position`;
- close/save/state/event-handler business targets listed by the manifest inventory.

Pre-bindable external hooks must have exact observing bindings and positive synthetic canaries. Assert during the actual SUT import:

- every loaded project module has a valid temp origin and SHA;
- no state load/reconcile/init/open/close/save handler is called;
- no event subscription is called;
- no network/DNS/HTTP/thread/timer/process binding is called;
- no order/execution adapter is called;
- no SQLite or project persistence binding is called;
- no forbidden read/write/metadata/link/cache/bytecode/WAL/SHM call reaches an underlay;
- every real source/stdlib/pytest read or metadata operation observed after `STAGE0_OBSERVATION_ACTIVE` is present in the canonical allowlist ledger, and no other observed real read/metadata operation occurs;
- the declared dotenv stub behavior matches exactly and no real dotenv/read occurs;
- the child finishes within its timeout.

Classification rules:

- dependency/manifest/origin/import-resolution error -> import scenario `FAIL`, failure class `HARNESS_SETUP`, exact failure detail, PTE purity `NOT_VERIFIED`;
- calibrated SUT-originated forbidden guard/business call after setup is valid -> import scenario `FAIL`, failure class `SUT_GUARD_VIOLATION`, PTE purity `FAIL`;
- complete import plus every assertion green -> import scenario `PASS`, failure class/detail `NONE`, PTE purity `PASS`;
- no attempt -> import scenario `NOT_RUN`, failure class/detail `NOT_RUN`, PTE purity `NOT_RUN`;
- environment/design blocker -> matching execution status, failure class `BLOCKED`, exact `ENVIRONMENT|DESIGN` detail, PTE purity `NOT_VERIFIED`.

Never weaken a guard or replace a project dependency with a stub merely to obtain PASS.

### Harness Step H8 — independent final review

Before automatic temp disposal, the controller returns a bounded, sanitized, digest-bound result bundle to the orchestrating agent. Do not create a new repository or persistent temp evidence file. Prepare the complete proposed active primary-report section and proposed Addendum 6 Part B text in agent memory and pass those texts plus the exact result bundle directly to a separate read-only reviewer. The reviewer must not depend on an already-disposed temp path and must not import project code. If review occurs while the controller remains alive, a proposal file is allowed only below the same master root; otherwise inline reviewer input is mandatory. The reviewer inspects:

- aggregate exit behavior for every failure class;
- controller-only capability enforcement;
- `-I -S -B` and pre-collection timing;
- exact sentinel nonce/order/uniqueness checks;
- true two-layer underlay identity and counts;
- canonical/reparse path policy;
- complete binding applicability matrix;
- complete real-project source manifest and origin verification;
- guarded pytest inventory and legacy-node absence;
- PTE setup-vs-purity taxonomy;
- report overclaims and exact command evidence.

If independent review is unavailable, record `NOT_RUN`; `HARNESS-PHASE1` cannot be `PASS`. If it finds a P0/P1 blocker, repair it within scope and re-review, or finish `PARTIAL/FAIL` truthfully.

### Harness Step H9 — final reconciliation

Only after the proposed final text receives review, re-read the final code/results and then:

1. update the primary report's active Phase-1 section;
2. append `Addendum 6 — Part B (final Phase-1 repair result)` to both remediation documents;
3. never rewrite the earlier append-only addenda;
4. separate historical reported outcomes from current acceptance evidence;
5. recompute the seven protected hashes and every manifest source hash;
6. record exact NOT_RUN/FAIL reasons;
7. keep production remediation and production-remediation Phases 2–6 `NOT_RUN`.

After writing, dispatch one final independent read-only verification of the **actual files**. If it finds a blocker, do not rewrite older addenda: correct the active primary-report section and append a clearly labeled correction at the end of this session's Addendum 6, then re-dispatch review. No final response may be sent before the actual final files receive the review verdict.

---

## 5. Required evidence tables

No cell may contain `...`, `<temp>`, `<t>`, `<source_tree>`, an omitted path, or a reconstructed command.

### 5.1 User-invoked command table

Columns:

```text
literal rtk outer command | purpose | controller exit | expected | observed | verdict
```

Every literal shell command starts with `rtk`. Do not call an internal child argv an outer command.

### 5.2 Controller scenario table

Columns:

```text
scenario ID | manifest ID | binding ID | applicability | child argv (structured) |
expected child phase/category | child exit | controller exit |
expected exact structured-control transcript | observed exact structured-control transcript |
synthetic underlay expected/observed | terminal-tripwire expected/observed |
post-STAGE0 authorized-filesystem ledger expected/observed | forbidden-real-underlay expected/observed | verdict
```

Controller zero alone is never PASS.

In the structured child argv, represent the `-c` stage-0 argument as `{byte_length, sha256}` rather than dumping raw source. This is a defined redaction representation, not an omitted value or placeholder; the immutable manifest contains the same digest.

### 5.3 Guarded pytest table

Columns:

```text
literal rtk bootstrap command | exact pytest node ID | expected outcome |
pytest child exit | controller exit | pass | fail | skip | xfail | verdict
```

Also include the literal collected node list, exact count, and its SHA-256.

### 5.4 Binding applicability table

Columns:

```text
family | exact binding | static reachability source/path | applicability |
applicability evidence | poison status | clean status | family roll-up
```

Every `NOT_APPLICABLE` row cites SHA-linked evidence and reviewer acceptance.

### 5.5 Manifest and origin table

Columns:

```text
rel_path/module | kind | source/generator ID | working-tree SHA |
temp SHA | child-observed SHA | loaded __file__ | origin verdict
```

### 5.6 Import result table

Keep these separate:

```text
manifest/setup status | complete SUT import reached? | guard/business violation? |
PTE import scenario execution status | failure class | failure detail | PTE import-purity property status
```

---

## 6. Definition of done

`HARNESS-PHASE1 = PASS` is allowed only if all are true:

- [ ] prior overclaims are corrected before new execution;
- [ ] all user shell commands are literal `rtk` commands and no Git command ran;
- [ ] the controller is fail-closed for every ordinary/setup/import/timeout failure;
- [ ] direct child evidence is capability-bound and cannot target workspace paths;
- [ ] child bootstrap/test/source bytes are temp-rooted and SHA-verified;
- [ ] every applicable exact binding has a genuine two-layer poison and same-guard clean control;
- [ ] poison synthetic counts are zero, clean counts match declarations, terminal-tripwire counts are zero outside their positive canary, real forbidden primitives are unreachable, and post-`STAGE0_OBSERVATION_ACTIVE` import/collection reads/metadata match the exact authorized filesystem ledger;
- [ ] sentinel identity, nonce, order, uniqueness, and category checks pass;
- [ ] canonical path/reparse/PathLike/URI/FD canaries pass;
- [ ] complete applicability matrix has no mandatory `NOT_RUN` row;
- [ ] complete import-time project closure uses real worktree copies;
- [ ] all loaded project origins/hashes are valid and workspace is absent;
- [ ] guarded pytest collection is installed and the seven legacy IDs are absent;
- [ ] durable new Phase-1 nodes pass with no hidden skip/xfail;
- [ ] complete PTE bare import reaches its final assertion state;
- [ ] profiler/event/order/network/filesystem/SQLite/thread/process/cache assertions pass;
- [ ] independent review returns PASS with no P0/P1 blocker;
- [ ] final reports match the final code and actual command results;
- [ ] all seven protected production-source hashes are unchanged.

If any prerequisite is incomplete, finish `HARNESS-PHASE1 = PARTIAL`, `FAIL`, `NOT_RUN`, or a precisely justified blocker. Do not proceed to production RED tests.

---

## 7. Required final Czech response

Return a final Czech report with these sections:

1. `Výsledek STATE-02 Phase 1 repair/completion`
2. `Korekce předchozí false-positive evidence`
3. `Controller-only architektura a capability boundary`
4. `Exact-binding guard matrix a family roll-up`
5. `Dvouvrstvý underlay důkaz`
6. `Path/read/metadata/link containment`
7. `Temp source manifest a import origins`
8. `Guarded pytest collection a vyřazení legacy nodes`
9. `PTE import setup vs. import-purity verdict`
10. `Přesné controller scénáře, pytest nodes a oba exit codes`
11. `Testy NOT_RUN / FAIL / BLOCKED a přesné důvody`
12. `Independent review a verdict`
13. `Změněné soubory a ownership`
14. `Production-source hashes before/after`
15. `Runtime/production integrity status`
16. `Rollback boundary`
17. `Residual risks a decision packets`
18. `Co zůstává neprokázané`
19. `Doporučený další krok`

End with distinct literal fields:

```text
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER baseline classification = CONFIRMED
STATE-02-DIRECT-CALLER remediation status = NOT_FIXED
STATE-02-DIRECT-CALLER this-session action = NOT_RUN
STATE-02-DIRECT-CALLER reason = OUT_OF_AUTHORIZED_SCOPE
HARNESS-PHASE1 status = PASS|PARTIAL|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
HARNESS-CONTROLLER-CONTRACT status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
HARNESS-TWO-LAYER-UNDERLAY-CONTRACT status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
HARNESS-PYTEST-COLLECTION-INTEGRATION status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
HARNESS-MANIFEST-COMPLETENESS status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
PTE-IMPORT-SCENARIO execution status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
PTE-IMPORT-SCENARIO failure class = NONE|NOT_RUN|HARNESS_SETUP|SUT_GUARD_VIOLATION|BLOCKED
PTE-IMPORT-SCENARIO failure detail = NONE|NOT_RUN|MANIFEST|ORIGIN|DEPENDENCY|IMPORT_RESOLUTION|CAPABILITY|GUARD_IDENTITY|TIMEOUT|ENVIRONMENT|DESIGN|OTHER
PTE-IMPORT-PURITY property status = PASS|FAIL|NOT_VERIFIED|NOT_RUN
TEST-STATE-02-01 remediation status = FIXED|NOT_FIXED
TEST-STATE-02-01 retirement progress = COMPLETE|PARTIAL
this-session independent final review status = PASS|FAIL|NOT_RUN
production remediation tests = NOT_RUN
production-remediation Phases 2-6 = NOT_RUN
durable Git status = NOT_DURABLE_IN_GIT
deployment status = NOT_RUN
live verification = NOT_VERIFIED
real orders initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
external production calls initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
production writes initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
deployment actions initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
git index changes initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
git commits/pushes initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
runtime cleanup/migration actions initiated by this session = 0|POSITIVE_INTEGER|NOT_VERIFIED
expected synthetic poison attempts intercepted before OS/external action = NONNEGATIVE_INTEGER|NOT_RUN
unexpected local runtime mutation observed = NOT_VERIFIED
runtime metadata status = NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```

`POSITIVE_INTEGER` and `NONNEGATIVE_INTEGER` above describe allowed value types. In the actual final report replace them with literal decimal values; never print those type names as field values.

Do not claim `COMPLETE`, `FIXED`, production-safe, deploy-ready, or readiness-safe for STATE-02-CORE. Even a clean Phase-1 PASS authorizes only a separate future session for production-linked RED-A through RED-F.
