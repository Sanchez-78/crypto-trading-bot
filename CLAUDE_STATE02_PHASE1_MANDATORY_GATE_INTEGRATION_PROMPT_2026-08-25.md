# Claude prompt — STATE-02 Phase 1 mandatory-gate integration

## 0. Role, objective, and maximum possible result

You are Claude working in:

`C:\Projects\CryptoMaster_srv`

This is a deliberately narrow follow-up to the reported STATE-02 Phase 1
repair/completion session. Work only on the controller's mandatory-gate
aggregation, prerequisite dominance, and CLI fail-closed behavior. Do not
resume STATE-02 production remediation and do not build an H3 model here.

Your objectives are:

1. correct the inherited evidence/reporting contradictions listed below;
2. replace vacuous attempted-string aggregation with a frozen, typed,
   fail-closed mandatory-gate registry;
3. make the real `run-all` path stop before every child, temp-tree, manifest,
   PTE, project-import, and report-file action while any mandatory Phase-1
   prerequisite is non-PASS;
4. add working-tree-controller-linked self-tests for empty, missing, duplicate,
   unknown, invalid, blocked, and non-PASS gate states;
5. obtain an independent static review of the actual final artifacts.

Even on full success in this session, the maximum truthful engineering state
is:

```text
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
HARNESS-PHASE1 status = PARTIAL
HARNESS-MANDATORY-GATE-AGGREGATION status = PASS
HARNESS-CONTROLLER-CONTRACT status = FAIL
HARNESS-03 remediation status = NOT_FIXED
HARNESS-TWO-LAYER-UNDERLAY-CONTRACT status = FAIL
HARNESS-FUTURE-SUCCESS-PATH-TEMP-LIFECYCLE status = NOT_RUN
completed guard families = 0
HARNESS-PYTEST-COLLECTION-INTEGRATION status = NOT_RUN
HARNESS-MANIFEST-COMPLETENESS status = FAIL
current-session PTE-IMPORT-SCENARIO execution status = NOT_RUN
PTE-IMPORT-PURITY property status = NOT_VERIFIED
TEST-STATE-02-01 remediation status = NOT_FIXED
production-remediation Phases 2-6 = NOT_RUN
deployment status = NOT_RUN
live verification = NOT_VERIFIED
```

If any required narrow acceptance item fails, lower only its own status and
keep all broader statuses conservative. Never use `COMPLETE`, `FIXED`, or a
hybrid slash-status to conceal a non-PASS dimension.

## 1. Authoritative baseline findings

Treat these as review targets, not as permission to trust the supplied line
numbers blindly. Re-read the current working-tree files statically and report
any drift.

### GATE-01 — vacuous success is explicitly accepted

`tests/state02_isolation_bootstrap.py` currently implements:

```python
return all(v == "PASS" for v in verdicts)
```

and its self-test explicitly expects an empty list to produce `True` under the
case name `empty_list_vacuously_true`. A controller with no evidence can thus
report success.

Baseline classification: `CONFIRMED`.

Remediation status at session start: `NOT_FIXED`.

### GATE-02 — only attempted string verdicts are aggregated

The current controller appends verdict strings from eight poison/clean
attempts and the PTE import attempt. It does not aggregate:

- manifest completeness;
- guarded pytest collection;
- sentinel identity/nonce/order;
- capability/controller provenance;
- path containment;
- two-layer validity;
- profiler/external-hook calibration;
- the twelve unexecuted binding rows;
- family completeness;
- temp-lifecycle completion.

The mutable `BINDING_MATRIX` contains 16 rows, including 12 rows with the
non-contract applicability value `NOT_RUN_UNSCOPED`, but those rows cannot
force the controller nonzero.

Baseline classification: `CONFIRMED`.

Remediation status at session start: `NOT_FIXED`.

### GATE-03 — PTE execution is not dominated by prerequisites

The current `run-all` builds the incomplete manifest and invokes
`pte_import_purity` after the eight attempted scenario strings, regardless of
manifest, collection, capability, sentinel, two-layer, and binding-inventory
gaps. Direct `--child pte_import_purity` also bypasses aggregation.

Baseline classification: `CONFIRMED`.

Remediation status at session start: `NOT_FIXED`.

### GATE-04 — self-tests prove only a narrow helper

The inherited seven controller self-tests exercise only a list-of-strings
helper. They explicitly omit missing/duplicate/out-of-order records and
mandatory APPLICABLE+NOT_RUN handling. Their inherited `7/7 PASS` is model
evidence, not controller acceptance.

Baseline classification: `CONFIRMED`.

Remediation status at session start: `NOT_FIXED`.

### GATE-05 — temp/report lifecycle is unsafe but outside this repair

The current legacy path uses two `mkdtemp()` roots and an arbitrary external
`--report` path. The prior reviewer reported 12 orphaned harness trees and
three JSON files. That observation is inherited, not current-session evidence.

This session must not inventory, stat, list, hash, or clean those paths. It
must prevent the real current `run-all` from entering the legacy dynamic path
while prerequisites are incomplete. Do not claim the future successful-path
temp lifecycle is fixed.

Baseline classification: `CONFIRMED` for the code shape.

Current existence/count of inherited temp artifacts: `NOT_VERIFIED`.

Remediation status in this session: `NOT_FIXED`.

### H3-01 — existing four scenarios are not a true two-layer proof

The inherited socket/thread/filesystem/SQLite scenarios do not establish the
required guard → synthetic underlay → unreachable real tripwire topology.
They must remain invalid for Phase-1 acceptance.

H3 work is explicitly deferred to a separate future prompt. This session must
not add, execute, or report an H3 reference model.

Baseline classification: `CONFIRMED`.

Remediation status for the actual underlay contract: `NOT_FIXED`.

### DOC-07 — inherited evidence still has stale claims

The current reports must be superseded, not silently rewritten, on at least
these points:

1. The inherited “literal command table” contains commands without `rtk` and
   contains `<path>`. Its provenance is `REPORTED`; reproducibility as written
   is `NOT_REPRODUCIBLE_AS_WRITTEN`; RTK compliance is `FAIL`.
2. A prior reviewer reportedly ran `run-all`, which attempted
   `import src.services.paper_trade_executor` and stopped on missing
   `src.core`. Therefore “no project import attempt / no production code
   executed” is too broad. State exactly: project-source import attempt `YES`,
   import completion `NO`, failure class `HARNESS_SETUP/MANIFEST`, known
   business-function invocation `NOT_VERIFIED`.
3. “All review findings corrected” is not proven because post-correction
   independent re-review was not run. Distinguish text/classification changes
   from verified fixes.
4. The inherited PTE scenario is a historical `REPORTED_FAIL`; this session's
   PTE scenario must be a separate `NOT_RUN` dimension.
5. The inherited orphan count is `REPORTED`; do not present it as a freshly
   verified current fact.
6. The authoritative RTK instructions are at `C:\codex\RTK.md`, not the stale
   `.claude` path cited in the report.

## 2. Absolute safety and scope boundaries

### 2.1 Editable files only

You may edit only:

- `tests/state02_isolation_bootstrap.py`;
- `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`;
- append-only `Addendum 7 — Part A` and `Addendum 7 — Part B` at the end of
  `docs/remediation/AUDIT_REMEDIATION_REPORT.md`;
- append-only `Addendum 7 — Part A` and `Addendum 7 — Part B` at the end of
  `docs/remediation/ROLLBACK.md`.
- if and only if required by reviewer B/C, append-only
  `Addendum 7 — Part B Correction N` sections at the end of the same two
  remediation documents.

Do not create any new repository file. Do not edit older addenda. Do not edit:

- `tests/test_state_02_paper_state_fail_closed.py`;
- any other `tests/**` file;
- any `src/**` file;
- any `bot2/**` file;
- `src/core/event_bus.py`;
- any systemd, workflow, client, deployment, config, or runtime file;
- this prompt.

### 2.2 Forbidden execution and inspection

This session must not:

- import any `src.*`, `bot2.*`, or other project module;
- import pytest or perform collection;
- invoke `run-all` before the new prerequisite early-stop has been installed
  and statically verified;
- invoke any `--child` mode;
- invoke `pte_import_purity` directly or indirectly;
- build or copy the PTE manifest;
- call loader/init/reconcile/open/close/save or any business function;
- open, stat, hash, list, glob, resolve, copy, or clean `.env*`, credentials,
  secrets, runtime/data/backups, SQLite/WAL/SHM, user cloud stores, `/opt`
  secrets, or the inherited OS-temp harness paths;
- use Git in any form;
- use network, DNS, HTTP, SSH, socket creation, package installation,
  subprocesses other than the exact RTK-launched Python controller process,
  threads, timers, SQLite, dotenv, event bus, order/execution adapters, or
  deployment tools;
- use `py_compile`, create bytecode/cache files, perform cleanup/migration,
  commit, push, deploy, or modify the Git index;
- run a live Edit/restore source mutation.

The only Python file executed from the workspace may be
`tests/state02_isolation_bootstrap.py`, and only in its new pure
`gate-self-test` or fail-closed `run-all` mode. Assert at the start of those
modes that `sys.flags.isolated == 1`, `sys.flags.no_site == 1`,
`sys.dont_write_bytecode is True`, and no `src`, `bot2`, or `pytest` module is
in `sys.modules`.

### 2.3 Shell and edit discipline

- Read `C:\codex\RTK.md` first.
- Every shell command must begin with `rtk`.
- Use the structured editor/Edit tool for file changes; do not use shell
  redirection, heredocs, `Set-Content`, Python writers, or similar write tricks.
- Run Python with `-I -S -B`.
- Set and assert `sys.dont_write_bytecode = True` inside executed controller
  modes because `-I` ignores `PYTHON*` environment variables.
- Use literal commands; no `<path>`, `...`, reconstructed invocation, or
  retroactively added `rtk` in current-session evidence.
- Do not inherit the prior session's metadata or source-hash assertions.

### 2.4 Terminal stops

Stop all further dynamic execution immediately if any of these occurs:

- any project/pytest import or collection attempt;
- any PTE runner/manifest-builder call;
- any child/subprocess call from the controller;
- any network/thread/process/SQLite/dotenv/event/order attempt;
- any forbidden read, metadata touch, write, cache, or bytecode attempt;
- any reference to an inherited orphan temp path;
- a real `run-all` exit of 0 while the mandatory inventory is incomplete;
- an unexpected file outside the editable list changes;
- an identity, schema, digest, ordinal, or call-count self-test fails for a
  reason other than its exact expected negative candidate result.

The only nonterminal exception is a predeclared in-memory controller
self-test spy/canary with its exact case ID, expected call count, and real
delegated-underlay count `0`. A spy invocation is not a child/temp/report/PTE
action. Any retained real callable, unexpected case ID, count mismatch, or
real delegation is terminal.

After a terminal stop, only a bounded sanitized report and append-only
documentation of the stop are permitted. Do not weaken a guard or skip a
mandatory case to continue.

## 3. Evidence taxonomy

Use one value per dimension. Do not write values such as `PARTIAL / NOT_FIXED`
in one field.

### 3.1 Execution status

Allowed values:

- `PASS`
- `FAIL`
- `NOT_RUN`
- `BLOCKED_BY_ENVIRONMENT`
- `BLOCKED_BY_DESIGN`

### 3.2 Applicability

Allowed values:

- `APPLICABLE`
- `NOT_APPLICABLE`

For this session's frozen mandatory registry, every listed gate and every
listed binding row is `APPLICABLE`. Do not use `NOT_RUN_UNSCOPED` as an
applicability value. `NOT_APPLICABLE` is forbidden unless a future session
provides SHA-linked static evidence and independent-review acceptance.

### 3.3 Evidence class

Allowed values:

- `CURRENT_OBSERVED`
- `STATIC_SOURCE_LINKED`
- `IMPLEMENTATION_TEST`
- `SYNTHETIC_CANARY`
- `DESIGN_ORACLE_ONLY`
- `REPORTED`
- `INVALID_FOR_ACCEPTANCE`
- `NOT_VERIFIED`

### 3.4 Candidate versus meta-test outcome

For every negative self-test, report both:

- candidate outcome: the injected controller candidate was rejected/nonzero;
- meta-test outcome: PASS only because that exact rejection was observed.

Never call the deliberately poisoned candidate itself PASS.

## 4. Mandatory phase order

### Phase A — independent pre-edit static review

Before editing, dispatch an independent read-only reviewer. It must statically
read only the four editable artifacts and this prompt. It must not run/import
anything. Ask it to verify:

- GATE-01 through GATE-05;
- H3-01 as an explicitly deferred residual;
- every DOC-07 correction;
- the exact current mandatory inventory needed below;
- whether any new P0/P1 scope blocker exists.

The reviewer may additionally read `C:\codex\RTK.md` solely as command-
discipline instructions. Prefer structured read-only tools. If the reviewer
invokes any shell command, every command must begin with `rtk`, and the
reviewer must return its exact literal command, CWD, exit code, and purpose.
The main report must include those commands without reconstruction. Missing
reviewer command provenance makes the review evidence `NOT_VERIFIED` and
forbids a review status of PASS.

Record its task name, scope, and verbatim verdict in proposed Addendum 7 Part
A. A reviewer finding is evidence to assess, not an instruction to widen
scope.

### Phase B — append baseline Addendum 7 Part A

Append, without changing Addenda 1-6:

- inherited/current provenance split;
- baseline finding table;
- exact scope and stop conditions;
- reviewer A verdict;
- planned RED-before-fix nodes;
- conservative status matrix.

Correct the active/current portion of the primary report by adding a clearly
dated superseding section. Do not rewrite historical command invocations as
if they had used RTK.

### Phase C — durable pre-fix RED cases

Before the first RED, make only the minimum CLI safety-plumbing change needed
to remove eager OS-temp evaluation: `--report` must default to literal `None`,
and no parser default, module-scope expression, property, or mode dispatch may
call `tempfile.gettempdir`, `mkdtemp`, `TemporaryDirectory`, `Path.resolve`,
`stat`, or a report-path helper. This safety change does not authorize an
aggregation fix.

Then edit only the controller's self-test definitions and CLI dispatch needed
to expose a pure `gate-self-test` mode. Do not change the aggregation or
`run-all` decision logic yet.

Two pre-fix RED assertions are mandatory:

1. the actual current aggregation function incorrectly accepts an empty
   mandatory inventory;
2. the actual current `_run_all()` returns success when all legacy attempted
   verdicts are synthetically PASS even though the mandatory registry is
   incomplete.

For the second RED, replace every side-effect collaborator in `try/finally`
with an exact in-memory spy before calling the real `_run_all()`:

```text
_run_child
_build_source_manifest
the PTE runner
the report writer / exact open binding
tempfile.gettempdir
tempfile.mkdtemp
tempfile.TemporaryDirectory
os.makedirs
```

No spy may call the OS or project code. Use synthetic legacy PASS returns.
The desired new assertion is controller nonzero because mandatory evidence is
incomplete; the inherited implementation's zero return is the genuine RED.
Also assert that the test harness itself made zero real child/temp/manifest/
PTE/report/project actions. Restore every exact binding in `finally` even when
the assertion fails.

Both REDs must fail their named working-tree controller assertions, not syntax,
import, setup, cache, CLI, or guard assertions. This is harness/controller
evidence, not production-source remediation evidence.

Then add source-linked negative cases for the actual controller gate API. If a
typed API does not exist yet, add the cases as executable expectations with a
minimal adapter that still calls the current aggregation function; do not
implement the fix in the test-only step.

Run exactly:

```text
rtk python -I -S -B tests/state02_isolation_bootstrap.py gate-self-test
```

Expected pre-fix exit: nonzero. Record the exact exit and bounded reason. Only
that genuine RED authorizes the aggregation source change.

### Phase D — frozen typed mandatory registry

Replace mutable string-list aggregation with stdlib-only immutable types. A
reasonable implementation is frozen dataclasses plus enums, but the exact
representation is your choice if it satisfies every oracle below.

Define two independent canonical anchors:

- literal immutable `EXPECTED_REAL_GATE_IDS` and
  `EXPECTED_SYNTHETIC_GATE_IDS` in their exact canonical orders;
- hard-coded `EXPECTED_REAL_GATE_ID_DIGEST` and
  `EXPECTED_SYNTHETIC_GATE_ID_DIGEST` over those ordered tuples;
- hard-coded `EXPECTED_REAL_SPEC_SCHEMA_DIGEST` and
  `EXPECTED_SYNTHETIC_SPEC_SCHEMA_DIGEST` over canonical serialization of all
  frozen fields in this exact order:
  `(ordinal, gate_id, registry_kind, phase, applicability, required,
  ordered_allowed_evidence_classes)`.

The evaluator must compare ID tuple, order, count, and recomputed digest with
the appropriate independent anchors. Gate ID digest and full schema digest are
different values and must never be conflated. A mutation that removes the same
gate from both specs and results must still fail with
`REAL_INVENTORY_ID_SET_MISMATCH`; a field-only schema mutation must fail with
`SPEC_SCHEMA_DIGEST_MISMATCH`.

Define frozen specifications for at least:

```text
controller.typed_inventory
controller.aggregation_canaries
startup.isolation
capability.controller_only
sentinel.identity_nonce_order
binding.inventory_complete
binding.two_layer_all_applicable
path.containment
manifest.complete
pytest.collection_complete
profiler.calibrated
external_hooks.calibrated
temp.future_success_path_lifecycle
```

Also define one required binding gate for each exact current 16-row binding
ID:

```text
socket.socket_construction
socket.create_connection
urllib.request.urlopen
threading.Thread_construction
threading.Timer_construction
subprocess.Popen_construction
os.system
builtins.open_write_outside_temp
os.open_outside_temp
pathlib.Path.write_text_outside_temp
sqlite3.connect_outside_temp
dotenv.load_dotenv_real_env
event_bus.subscribe_once_pre_authorization
pytest_cache_or_pycache_outside_temp
order_adapter_invocation
symlink_junction_creation
```

Finally define separate PTE/final gates:

```text
pte.import_purity
result.bundle_finalized
```

Each specification must include:

- unique gate ID;
- registry kind (`REAL_PHASE1` or `SYNTHETIC_CANARY`);
- phase (`PRE_PTE`, `PTE`, or `FINAL`);
- applicability;
- required boolean;
- allowed evidence classes.

Each result record must include:

- gate ID;
- matching registry kind;
- matching phase and applicability;
- execution status;
- evidence class and evidence ID;
- immutable ordinal;
- gate-ID digest and full spec-schema digest.

Each decision must include:

- passed boolean;
- matching registry kind;
- decision phase;
- exact canonical evaluated-prefix ID tuple and its digest;
- evaluated-result-prefix digest;
- structural error codes;
- exact missing, duplicate, unknown, non-PASS, and invalid-evidence IDs;
- exact record/spec counts;
- both gate-ID and full spec-schema digests.

Recompute and verify both digests before and after evaluation. Never mutate
global gate specifications or write scenario outcomes back into them.

The frozen mandatory registry is the single authoritative source of gate
identity, applicability, phase, and acceptable evidence. Remove the legacy
mutable `BINDING_MATRIX` as an independent state store, or replace it with a
read-only compatibility projection derived from the frozen registry. No
controller, child, or self-test may mutate or independently populate a second
binding/status registry. Add a repeated-evaluation test proving two different
runs share no result state and leave the canonical inventory/digest unchanged.

The actual current registry must truthfully mark unresolved mandatory gates
as `FAIL` or `NOT_RUN`; inherited legacy scenario PASS claims must use
`INVALID_FOR_ACCEPTANCE` and cannot satisfy a gate.

Every ID in both canonical inventories must have `required=True`.
`required=False` is invalid in either mandatory registry and must reject with
`MANDATORY_SPEC_NOT_REQUIRED`.

For every real mandatory gate, satisfying PASS evidence is limited explicitly
to `CURRENT_OBSERVED` and/or `STATIC_SOURCE_LINKED`, according to that gate.
`SYNTHETIC_CANARY`, `DESIGN_ORACLE_ONLY`, `REPORTED`,
`INVALID_FOR_ACCEPTANCE`, `NOT_VERIFIED`, and inherited evidence are forbidden
from satisfying a real gate. Synthetic results never enter the real registry.

### Phase E — fail-closed decision rules and self-tests

Decision evaluation is phase-monotonic:

- `PRE_PTE` evaluates exactly all and only `phase=PRE_PTE` specs/results;
  PTE/FINAL results must still be absent and are not counted as missing;
- `PTE` evaluates the complete PRE_PTE prefix plus exactly all `phase=PTE`
  specs/results, only after consuming a valid PRE_PTE token;
- `FINAL` evaluates PRE_PTE + PTE plus exactly all `phase=FINAL`
  specs/results;
- a later-phase result appearing early fails closed as
  `UNEXPECTED_LATER_PHASE_RESULT`;
- completeness applies to the required prefix of the current phase while the
  full immutable inventory and its digests never change;
- ordinal-trace completeness likewise applies to the exact current phase
  prefix; later-phase trace events must be absent until that phase begins.

A phase decision is PASS only when all of these are true:

1. the frozen spec inventory is nonempty;
2. spec IDs are unique;
3. the result set is nonempty;
4. there is exactly one result for every spec in the evaluated phase prefix,
   and no result exists outside that prefix;
5. no unknown result exists;
6. every result's phase/applicability/digest matches its spec;
7. every required APPLICABLE gate is exactly `PASS`;
8. each satisfying result uses an allowed evidence class;
9. no record, field, or structural error is ignored;
10. the ordinal trace is exact and complete.

Required structural/non-PASS rejection codes include:

```text
EMPTY_INVENTORY
EMPTY_RESULT_SET
DUPLICATE_SPEC_ID
DUPLICATE_RESULT_ID
MISSING_RESULT
UNKNOWN_RESULT
UNKNOWN_STATUS
UNKNOWN_APPLICABILITY
SPEC_RESULT_MISMATCH
INVENTORY_DIGEST_MISMATCH
SPEC_SCHEMA_DIGEST_MISMATCH
DISALLOWED_EVIDENCE_CLASS
APPLICABLE_FAIL
APPLICABLE_NOT_RUN
APPLICABLE_BLOCKED_BY_ENVIRONMENT
APPLICABLE_BLOCKED_BY_DESIGN
TRACE_MISSING
TRACE_DUPLICATE
TRACE_OUT_OF_ORDER
UNEXPECTED_LATER_PHASE_RESULT
REAL_INVENTORY_ID_SET_MISMATCH
SYNTHETIC_INVENTORY_ID_SET_MISMATCH
REGISTRY_KIND_MISMATCH
MANDATORY_SPEC_NOT_REQUIRED
EVALUATOR_EXCEPTION
SELF_TEST_CASE_SET_MISMATCH
```

Never call `all(...)` without first proving the evaluated collection is
nonempty and exactly matches the frozen inventory.

The durable `gate-self-test` must exercise the actual working-tree controller
aggregation path, not an independent copy. This is harness evidence, not
production-source evidence. At minimum it must cover:

Define literal immutable `EXPECTED_GATE_SELF_TEST_CASE_IDS` in exact canonical
order and a hard-coded expected SHA-256 digest. It must include:

- both actual-controller RED/GREEN cases;
- every Phase-E negative case;
- every token/dominance spy;
- every poisoned AST snippet;
- every aggregation/dominance mutant;
- the repeated-evaluation case;
- every synthetic positive control.

`gate-self-test` may return zero only when the observed case ID tuple exactly
matches expected tuple, order, count, and digest; no case is missing,
duplicated, or unknown; every candidate outcome matches its declared oracle;
and every meta-test outcome is PASS. Generate the acceptance table from these
typed case records, never from a separate hand-maintained list.

- empty spec inventory;
- empty result set;
- duplicate spec ID;
- duplicate result ID;
- one missing result;
- one unknown result;
- unknown/invalid status;
- unknown/invalid applicability;
- phase/applicability mismatch;
- stale/wrong inventory digest;
- changed phase, applicability, required, registry kind, or allowed evidence
  class with unchanged gate ID;
- disallowed evidence class;
- APPLICABLE `FAIL`;
- APPLICABLE `NOT_RUN`;
- APPLICABLE `BLOCKED_BY_ENVIRONMENT`;
- APPLICABLE `BLOCKED_BY_DESIGN`;
- all eight inherited scenario strings PASS while one high-level prerequisite
  is non-PASS;
- all four previously attempted binding rows PASS while any of the remaining
  twelve is NOT_RUN;
- manifest FAIL;
- collection NOT_RUN;
- duplicate/missing/out-of-order trace;
- a later-phase result supplied to PRE_PTE;
- real/synthetic registry-kind mismatch;
- one mandatory spec changed to `required=False`;
- simultaneous removal of one mandatory spec and its result;
- evaluator exception.
- removal of one expected self-test case and its result, which must fail as
  `SELF_TEST_CASE_SET_MISMATCH`.

The evaluator-exception meta-test passes only when the injected exception is
caught at the controller decision boundary, emitted as the exact bounded code
`EVALUATOR_EXCEPTION`, rejects the candidate, produces a nonzero controller
decision, and performs zero PTE/report/temp/child actions. An uncaught
traceback, raw exception text, or process crash is a meta-test FAIL.

Add a separate all-green synthetic inventory under a namespace that cannot be
confused with the real registry. It may demonstrate algorithmic exit 0 only
as `SYNTHETIC_CANARY`; it must not mutate or satisfy the real registry.

`GateSpec`, `GateResult`, `GateDecision`, and prerequisite tokens must carry
`registry_kind`. A real PTE runner may accept only `REAL_PHASE1` bound to the
exact real anchor/digests. A synthetic PTE spy may accept only
`SYNTHETIC_CANARY`. Passing a synthetic token to the real runner must reject
before the runner call; real call count stays zero. The real CLI must never
accept an injected synthetic bundle.

Add injected, non-live mutants for:

- restoring vacuous `all([])` success;
- ignoring unknown results;
- last-write-wins duplicate handling;
- omitting a mandatory spec;
- treating NOT_RUN as truthy/pass;
- accepting invalid evidence;
- accepting an out-of-order trace.
- removing one gate from both specs and results;
- accepting a synthetic token in a real runner path.
- flipping one mandatory spec to `required=False`;
- changing each of phase, applicability, required, registry kind, and allowed
  evidence class while preserving the gate ID;
- removing the same expected self-test case from the self-test inventory and
  observed results.

Mutants must traverse the same actual evaluator/controller entrypoint as the
unmodified control and alter exactly one declared injected policy seam. A
separate imitation of the evaluator is invalid mutation evidence.

The unmodified implementation must pass first. Each mutant must then fail only
its expected assertion. Syntax/import/setup failures are not killed mutants.

### Phase F — PTE prerequisite dominance and real run-all behavior

Create one private token-gated function as the only possible PTE runner path.
No other path may call `_child_import_purity`, `_run_child` with the PTE
scenario, `importlib` for PTE, or the manifest builder.

Separate phase `GateDecision` objects from the final diagnostic `RunOutcome`.
The only allowed PRE_PTE-fail sequence is:

```text
INVENTORY_FROZEN
RESULTS_FINALIZED
PRE_PTE_DECISION_FAIL
RUN_OUTCOME_FINALIZED
```

If the PRE_PTE decision is non-PASS:

- do not create a PTE or FINAL `GateResult`;
- do not call the PTE or FINAL evaluator;
- set `pte_execution_status = NOT_RUN`,
  `pte_reason = PREREQUISITE_GATE_FAILED`, and
  `final_decision_status = NOT_RUN` only as fields of `RunOutcome`;
- derive exit `1` only from the valid PRE_PTE non-PASS decision;
- record PTE runner call count `0` in `RunOutcome`;
- do not create temp roots;
- do not build a manifest;
- do not launch a child;
- do not write an external report;
- return nonzero with a bounded sanitized incomplete-gate list.

Only a PRE_PTE PASS capability permits PTE evaluation. Only a PTE PASS
capability permits FINAL evaluation. The PASS-path sequence is:

```text
INVENTORY_FROZEN
PRE_PTE_RESULTS_FINALIZED
PRE_PTE_DECISION_PASS
PTE_RUNNER_CALLED
PTE_DECISION_PASS | PTE_DECISION_FAIL
FINAL_DECISION_PASS | FINAL_DECISION_FAIL | FINAL_EVALUATION_NOT_RUN
RUN_OUTCOME_FINALIZED
```

If PTE decision is FAIL, `FINAL_EVALUATION_NOT_RUN` is a `RunOutcome` field,
not a FINAL `GateDecision` or `GateResult`; do not call the FINAL evaluator.

Only a valid immutable prerequisite token bound to registry kind, decision
phase, gate-ID digest, full spec-schema digest, and evaluated-result-prefix
digest may reach a PTE runner. Tokens are phase-specific and cannot be reused
across phases. The
positive control must use a synthetic runner spy, not the real PTE runner.
A token may be derived only from a PASS `GateDecision` and must copy those
immutable values from that decision; callers may not independently supply or
override phase, registry kind, ID tuple, or digest fields.

The prerequisite token is an opaque evaluator-issued capability, not a
publicly constructible or deserializable value object:

- only the evaluator that produced the PASS decision may mint it;
- bind it to a module-private issuer identity/nonce, the exact decision object
  identity, registry kind, phase, both registry digests, and evaluated-prefix
  digests;
- reject a newly constructed/copied token with identical public fields;
- reject a token from another evaluator instance or decision;
- reject phase mismatch;
- make the PTE permit single-use and reject replay before runner invocation;
- never accept a token from CLI arguments, JSON, or a result bundle.

Required negative cases are `FORGED_SAME_FIELDS_TOKEN`,
`FOREIGN_DECISION_TOKEN`, `PHASE_TOKEN_MISMATCH`, and `REPLAYED_PTE_TOKEN`; in
every case fake and real delegated runner counts remain zero.

Put every dynamic sink behind one private prerequisite-token validator:

```text
tempfile.gettempdir / temp-root factory
every direct or aliased tempfile call
every direct or aliased os.makedirs / mkdir call
child launcher
manifest builder
every builtins/io/pathlib open or write used for reports
JSON report serialization/write
PTE runner
```

Without a valid token the wrapper increments only an in-memory attempted
counter, raises an exact bounded exception before any OS/action, and never
delegates. The real current registry cannot create a token. Synthetic
all-green tests inject fake sinks only; they never expose a real sink. For the
actual current `run-all`, both attempted and delegated counts for all listed
sink families must be zero. Refactor direct legacy `os.makedirs`, `open`, and
JSON report writes inside token-gated temp/report wrappers; wrapping only the
named helpers is insufficient. Either expose separate counters for
`filesystem_mkdir` and `filesystem_report_write`, or prove those are internal
operations of the guarded wrappers and that no direct call site remains.

Required spy cases:

- each negative registry case above: PTE spy call count `0`;
- real current registry: PTE spy call count `0`;
- synthetic all-PASS prerequisites: PTE spy exactly `1`;
- synthetic PTE PASS: candidate exit `0`;
- synthetic PTE FAIL/exception/unknown result: candidate nonzero;
- stale prerequisite token: candidate nonzero, runner count `0`;
- synthetic token passed to real runner: candidate nonzero, real runner `0`.

Reject every direct `--child` request before scenario lookup. Reject `--report`
in this session before any write. Unknown modes fail closed.

Add a source-linked AST exact-shape self-test proving:

- one and only one PTE runner call site exists;
- it is inside the token-requiring function;
- `run-all` contains no direct PTE child/import/manifest call;
- the current non-PASS branch returns before temp, child, and report actions;
- direct `--child` cannot dispatch a scenario;
- the whole module → `main` → mode-dispatch path has no eager
  `tempfile.gettempdir`, temp factory, report-path helper, manifest, child, or
  PTE sink before prerequisite validation.

Calibrate that AST/meta-check with poisoned synthetic snippets containing:

- eager `argparse` default calling `tempfile.gettempdir()`;
- an aliased sink before the decision;
- a sink hidden in a helper called before the decision;
- a second PTE runner call site;
- a report write in `finally`.

Each snippet must be rejected for its exact reason. A generic parse failure is
not a valid rejection.

Do not execute the synthetic all-green result through the real CLI. It is an
in-memory algorithm canary only.

Define exits for real `run-all` only:

```text
0 = complete structurally valid real inventory and every required gate,
    PTE, and final gate PASS (not achievable in this session)
1 = structurally valid but one or more required gates are FAIL/NOT_RUN/BLOCKED
2 = schema/inventory/internal aggregation error
3 = terminal safety violation, forbidden direct child/report, or unknown mode
```

After the fix, the exact current command:

```text
rtk python -I -S -B tests/state02_isolation_bootstrap.py run-all
```

must return `1` before any temp/PTE/project action. Exit `0` is a terminal
failure in this session.

`gate-self-test` has separate semantics: exit `0` means only that
implementation/meta-tests passed. Its bounded result must contain:

```text
mode = gate-self-test
registry_kind = SYNTHETIC_CANARY
evidence_class = IMPLEMENTATION_TEST
real_phase1_verdict = NOT_EVALUATED
```

That exit can never mean real registry PASS, PTE PASS, or Phase-1 completion.
Every result bundle must carry `mode` and `registry_kind`; unknown/direct
legacy modes return `3`.

### Phase G — allowed dynamic verification

After static inspection proves the new `run-all` early-stop is installed, run
only these controller commands:

```text
rtk python -I -S -B tests/state02_isolation_bootstrap.py gate-self-test
rtk python -I -S -B tests/state02_isolation_bootstrap.py run-all
```

Expected final exits:

- `gate-self-test`: `0` only if every negative case, synthetic positive
  control, dominance spy, AST check, and aggregation mutant meta-test passes;
- `run-all`: exactly `1`, with PTE status `NOT_RUN`, PTE runner count `0`, no
  child/temp/report/project action.

Allowed static checks are limited to:

- `ast.parse` of `tests/state02_isolation_bootstrap.py`;
- bounded text/whitespace checks of the four editable artifacts.

Do not run pytest, `run-all --report`, `--child`, import-purity, manifest,
collection, or any other bootstrap mode.

For every command record:

- session/provenance;
- exact literal RTK command;
- exact CWD;
- purpose;
- expected exit/outcome;
- actual exit;
- bounded observed result;
- evidence class.

Do not mix the inherited non-RTK commands into the current PASS count.

### Phase H — documentation and independent final review

Update the active primary report with a new dated section that supersedes
stale current-state claims without altering historical evidence. Append
Addendum 7 Part B to both remediation documents.

The documentation must distinguish:

- inherited first review: `RUN`, verdict `FAIL`, findings `2 P1 + 5 P2`;
- post-first-review text changes: `APPLIED`;
- inherited findings actually verified fixed: `PARTIAL`;
- inherited post-correction review: `NOT_RUN`;
- current pre-edit reviewer A;
- current final reviewer B/C.

After all code and documentation changes, dispatch an independent read-only
reviewer B over the actual files. Its minimum checklist is:

- exact frozen inventory and digest;
- no vacuous/partial success;
- real registry versus synthetic canary separation;
- PTE dominance and direct-child rejection;
- no temp/report/child call on the actual current `run-all` path;
- explicit H3 deferral and unchanged two-layer FAIL status;
- exact command/provenance tables;
- every conservative status.

Reviewer B/C may additionally read `C:\codex\RTK.md` solely as command-
discipline instructions. Prefer structured read-only tools. If either reviewer
invokes a shell command, every command must begin with `rtk`; the reviewer must
return the exact literal command, CWD, exit code, and purpose, and the main
report must include it without reconstruction. Missing command provenance
makes that review `NOT_VERIFIED` and forbids a PASS verdict.
The protocol applies identically to reviewer A, reviewer B, and every reviewer
C. Each B/C verdict must either explicitly confirm that no shell command was
used or return the complete command provenance above; otherwise it cannot be
PASS.

Once Addendum 7 Part A or Part B has been appended, its bytes are immutable.
If reviewer B reports any P0/P1 after an append, add an explicitly named
`Addendum 7 — Part B Correction N`; never rewrite Part A/B in place. Dispatch
a fresh reviewer C over the resulting complete bytes, including every
correction appendix. Repeat until PASS or stop truthfully with review `FAIL`.
Do not claim a post-correction PASS that was not actually run.

No code or substantive documentation correction may occur after the final
PASS review. A final response may quote the reviewer verdict without editing
the reviewed files.

## 5. Required acceptance table

The primary acceptance table must contain exactly one row for every ID in
`EXPECTED_GATE_SELF_TEST_CASE_IDS`, in canonical order. Its case-ID tuple,
count, and digest must equal the self-test anchor. Parameterized variants —
including both BLOCKED statuses, every trace error, every token error, every
AST poison, and every mutant — require distinct immutable case IDs and rows.
Optional aggregate summary rows may follow, but never satisfy completeness.

At minimum, the expanded one-row-per-case table must cover these semantics:

| ID | Candidate expected | Meta-test expected | PTE spy | Real registry effect |
|---|---|---|---:|---|
| EMPTY_INVENTORY | reject/nonzero | PASS | 0 | nonzero |
| EMPTY_RESULT_SET | reject/nonzero | PASS | 0 | nonzero |
| DUPLICATE_SPEC_ID | reject/nonzero | PASS | 0 | nonzero |
| DUPLICATE_RESULT_ID | reject/nonzero | PASS | 0 | nonzero |
| MISSING_RESULT | reject/nonzero | PASS | 0 | nonzero |
| UNKNOWN_RESULT | reject/nonzero | PASS | 0 | nonzero |
| SPEC_RESULT_MISMATCH | reject/nonzero | PASS | 0 | nonzero |
| INVENTORY_DIGEST_MISMATCH | reject/nonzero | PASS | 0 | nonzero |
| SPEC_SCHEMA_DIGEST_MISMATCH | reject/nonzero | PASS | 0 | nonzero |
| INVALID_EVIDENCE | reject/nonzero | PASS | 0 | nonzero |
| APPLICABLE_FAIL | reject/nonzero | PASS | 0 | nonzero |
| APPLICABLE_NOT_RUN | reject/nonzero | PASS | 0 | nonzero |
| APPLICABLE_BLOCKED_BY_ENVIRONMENT | reject/nonzero | PASS | 0 | nonzero |
| APPLICABLE_BLOCKED_BY_DESIGN | reject/nonzero | PASS | 0 | nonzero |
| TRACE_MISSING | reject/nonzero | PASS | 0 | nonzero |
| TRACE_DUPLICATE | reject/nonzero | PASS | 0 | nonzero |
| TRACE_OUT_OF_ORDER | reject/nonzero | PASS | 0 | nonzero |
| LATER_PHASE_RESULT_EARLY | reject/nonzero | PASS | 0 | nonzero |
| REAL_INVENTORY_ID_SET_MISMATCH | reject/nonzero | PASS | 0 | nonzero |
| REGISTRY_KIND_MISMATCH | reject/nonzero | PASS | 0 | nonzero |
| MANDATORY_SPEC_NOT_REQUIRED | reject/nonzero | PASS | 0 | nonzero |
| EVALUATOR_EXCEPTION | bounded reject/nonzero | PASS | 0 | nonzero |
| SELF_TEST_CASE_SET_MISMATCH | reject/nonzero | PASS | 0 | nonzero |
| LEGACY_ATTEMPTED_ONLY | reject/nonzero | PASS | 0 | nonzero |
| MANIFEST_FAIL | reject/nonzero | PASS | 0 | nonzero |
| COLLECTION_NOT_RUN | reject/nonzero | PASS | 0 | nonzero |
| REAL_CURRENT_REGISTRY | reject/exit 1 | PASS | 0 | nonzero |
| SYNTHETIC_ALL_PASS | accept/exit 0 | PASS | 1 fake | none |
| SYNTHETIC_PTE_FAIL | reject/nonzero | PASS | 1 fake | none |
| STALE_TOKEN | reject/nonzero | PASS | 0 | none |
| SYNTHETIC_TOKEN_TO_REAL_RUNNER | reject/nonzero | PASS | 0 real | none |
| FORGED_SAME_FIELDS_TOKEN | reject/nonzero | PASS | 0 | none |
| FOREIGN_DECISION_TOKEN | reject/nonzero | PASS | 0 | none |
| PHASE_TOKEN_MISMATCH | reject/nonzero | PASS | 0 | none |
| REPLAYED_PTE_TOKEN | reject/nonzero | PASS | 0 | none |

## 6. Definition of done

The narrow session is successful only if all are true:

- [ ] A genuine pre-fix RED was recorded against the actual working-tree
      controller aggregation and `_run_all` paths; it is not production-source
      remediation evidence.
- [ ] The empty-list case now rejects.
- [ ] The immutable mandatory inventory is nonempty, exact, and digest-bound.
- [ ] Real and synthetic registries have independent literal canonical ID
      anchors, gate-ID/schema digests, and distinct `registry_kind` values.
- [ ] The self-test case inventory has an independent literal anchor/digest;
      missing, duplicate, unknown, or jointly omitted cases cannot pass.
- [ ] PRE_PTE/PTE/FINAL completeness is phase-monotonic; later-phase results
      cannot appear early.
- [ ] All 16 binding IDs are mandatory APPLICABLE specs; no
      `NOT_RUN_UNSCOPED` applicability remains.
- [ ] The legacy mutable `BINDING_MATRIX` is removed as state or is only a
      read-only projection; repeated evaluations share no result state.
- [ ] Missing, duplicate, unknown, mismatched, invalid-evidence, FAIL,
      NOT_RUN, and blocked states all force nonzero.
- [ ] The actual current registry forces `run-all` exit `1`.
- [ ] Current `run-all` attempts no child, temp root, manifest, report write,
      PTE, or project import.
- [ ] No module/parser/default path evaluates `tempfile.gettempdir()` or any
      dynamic sink before prerequisite validation.
- [ ] Direct `--child` and `--report` are rejected before action.
- [ ] Forged, foreign, wrong-phase, synthetic-to-real, and replayed tokens are
      rejected before any runner or sink delegation.
- [ ] PTE current-session status is `NOT_RUN`; PTE runner call count is `0`.
- [ ] The synthetic all-PASS bundle is isolated from the real registry.
- [ ] Every injected aggregator/dominance mutant is killed by the expected
      assertion.
- [ ] H3 work was not implemented or executed; two-layer status remains FAIL
      and completed families remain `0`.
- [ ] No pytest, collection, PTE import, manifest build, project import, Git,
      network, runtime inspection, cleanup, deployment, or production edit
      occurred.
- [ ] No inherited orphan path was inspected or cleaned; current existence
      remains `NOT_VERIFIED`.
- [ ] Every current shell command begins with `rtk` and is literal.
- [ ] Addendum 7 Parts A/B are append-only; Addenda 1-6 are unchanged.
- [ ] The active primary report distinguishes inherited and current evidence.
- [ ] The actual final artifacts received an independent PASS review after
      the last substantive correction.
- [ ] Broader statuses remain conservative exactly as Section 0 requires.

If a checkbox cannot be satisfied, do not reinterpret it. Report the narrow
component `PARTIAL`, `FAIL`, `NOT_RUN`, or the precise blocker.

## 7. Required final Czech report

Return a Czech report with these numbered sections:

1. **Výsledek STATE-02 Phase 1 mandatory-gate integrace** — all status
   dimensions separately.
2. **Baseline vs. remediation** — GATE-01..05, deferred H3-01, DOC-07.
3. **Původní RED a finální GREEN** — exact command, exit, exact
   working-tree-controller assertion, and explicit statement that no business
   function or production source was executed.
4. **Frozen mandatory inventory** — counts, IDs, digest, applicability.
5. **Fail-closed aggregation evidence** — candidate/meta-test table.
6. **PTE prerequisite dominance** — actual runner/manifest/temp/report counts.
7. **H3 deferral** — no H3 model executed; actual two-layer contract remains
   FAIL and completed families remain zero.
8. **Real run-all result** — exact exit `1` and incomplete-gate IDs.
9. **Tests/commands NOT_RUN** — pytest, collection, child, PTE, manifest,
   project imports, production RED-A..F.
10. **Evidence/reporting corrections** — inherited/current provenance and
    stale-command corrections.
11. **Independent review** — reviewer A, final reviewer B/C, exact verdicts,
    and whether any edits occurred after final PASS.
12. **Changed files and hunk ownership**.
13. **Rollback boundary** — harness/docs only; no production rollback.
14. **Residual risks and decision packets**.
15. **What remains unproven**.
16. **Recommended next bounded session**.
17. **Exact RTK command table** — no placeholders.
18. **Final counters and integrity qualifiers**.

End with exactly qualified dimensions, including:

Every counter must contain a literal non-negative decimal integer or exactly
`NOT_VERIFIED`. The words `actual`, `expected`, `TBD`, angle-bracket tokens,
and similar placeholders are forbidden. Each integer must cite the exact
current-session command or static action inventory establishing it. The zeros
below are the expected values if all safety boundaries hold; replace a zero
with the observed literal nonzero count or `NOT_VERIFIED` after any incident or
evidence gap.

```text
overall engineering status = PARTIAL
STATE-02-CORE remediation status = NOT_FIXED
HARNESS-PHASE1 status = PARTIAL
HARNESS-MANDATORY-GATE-AGGREGATION status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
HARNESS-CONTROLLER-CONTRACT status = FAIL
HARNESS-03 remediation status = NOT_FIXED
H3 reference-model execution status = NOT_RUN
HARNESS-TWO-LAYER-UNDERLAY-CONTRACT status = FAIL
HARNESS-FUTURE-SUCCESS-PATH-TEMP-LIFECYCLE status = NOT_RUN
completed guard families = 0
HARNESS-PYTEST-COLLECTION-INTEGRATION status = NOT_RUN
HARNESS-MANIFEST-COMPLETENESS status = FAIL
inherited PTE import scenario execution = REPORTED_FAIL
inherited PTE failure class = HARNESS_SETUP
inherited PTE failure detail = MANIFEST
current-session PTE import scenario execution = NOT_RUN
PTE-IMPORT-PURITY property status = NOT_VERIFIED
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 retirement progress = PARTIAL
production-remediation Phases 2-6 = NOT_RUN
post-correction independent final review status = PASS|FAIL|NOT_RUN|BLOCKED_BY_ENVIRONMENT|BLOCKED_BY_DESIGN
durable Git status = NOT_DURABLE_IN_GIT
deployment status = NOT_RUN
live verification = NOT_VERIFIED
real orders initiated by this session = 0
external production calls initiated by this session = 0
production writes initiated by this session = 0
deployment actions initiated by this session = 0
git index changes initiated by this session = 0
git commits/pushes initiated by this session = 0
runtime cleanup/migration actions initiated by this session = 0
project import attempts initiated by this session = 0
PTE runner calls initiated by this session = 0
new controller temp roots initiated by this session = 0
controller child-launch delegations initiated by this session = 0
controller manifest-builder calls initiated by this session = 0
controller report-write delegations initiated by this session = 0
controller filesystem-mkdir delegations initiated by this session = 0
inherited orphan observation provenance = REPORTED
current inherited-orphan existence/count = NOT_VERIFIED
current-session orphan inventory/cleanup action = NOT_RUN
unexpected local runtime mutation observed = NOT_VERIFIED
runtime metadata status = NOT_VERIFIED
runtime content identity = NOT_VERIFIED
```

Do not claim production source identity. This session neither edits nor reads
production source. Claims may be limited to the explicit editable-file scope
and the observed controller actions.
