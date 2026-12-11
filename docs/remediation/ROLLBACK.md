# Rollback Plan

**Status:** documented, not executed. `ALLOW_GIT_COMMITS=false` and
`ALLOW_DEPLOYMENT=false` for this task — nothing below was run.

## Code rollback (this session's only change: STATE-01)

Two files changed, as one logical unit (revert together, not
independently — see rationale in `AUDIT_REMEDIATION_REPORT.md`'s
STATE-01 entry):

```text
src/services/paper_trade_executor.py
bot2/main.py
```

Since `ALLOW_GIT_COMMITS=false`, these changes exist only as uncommitted
working-tree edits at the end of this session (not staged, not
committed, not pushed, per `ALLOW_GIT_INDEX_CHANGES=false` /
`ALLOW_GIT_PUSH=false`). Rollback, if ever needed, is therefore either:

1. **Before any commit**: discard the two files' working-tree edits
   (an operator action, not performed by this session — this session
   does not run `git checkout --`/`git reset` per its own hard rules).
2. **After a future commit** (a separate, later authorization): a plain
   `git revert <that commit>` — the change is additive/refactor-only (an
   existing function's side effects moved into a new explicitly-named,
   explicitly-called function; no schema change, no data format change,
   no new dependency), so a straight revert is sufficient and low-risk.

## New test file

`tests/test_state_01_import_purity.py` is new and additive — no rollback
implication beyond the code rollback above (removing it is safe at any
time; it asserts a property of the fixed code, not a load-bearing runtime
behavior).

## New documentation

`docs/remediation/*.md` (this file and its three companions) are new,
additive documentation — no runtime rollback implication.

## State/schema rollback

**Not applicable this session.** No state or schema migration was run
(see `LEARNING_STATE_MIGRATION.md` — `NOT_RUN`). No runtime data file was
read for mutation, written, hashed for a migration, or otherwise touched
beyond the read-only `ls -la` metadata checks recorded in
`AUDIT_REMEDIATION_REPORT.md`'s Phase 0 section.

## Verification after any future rollback

Re-run the exact acceptance tests this session added:

```text
pytest tests/test_state_01_import_purity.py -v
```

All 5 must pass both before AND after any rollback of the STATE-01 fix —
before rollback they prove the fix works; after a rollback they would
correctly start failing again (proving the rollback actually reverted
the behavior, not just the visible diff), which is itself a useful
regression signal to check the rollback was complete.

## What this rollback plan explicitly does NOT cover

Every other finding in the governing contract (SEC-01 through OPS-05
except STATE-01) was `NOT_RUN` in the original session — there is no code,
schema, or data change to roll back for any of them.

## Addendum — SEC-01 (2026-08-19), two sessions

Two later sessions worked on SEC-01 under progressively stricter rules (no
git index changes at all in either — every change below exists only as an
uncommitted working-tree edit, same as this file's own edit):
`CLAUDE_SEC01_REMEDIATION_PROMPT_2026-08-18.md` (session 1: SEC-01-A,
SEC-01-C initial pass, SEC-01-D initial pass, SEC-01-E) and
`CLAUDE_SEC01_EVIDENCE_CLOSURE_PROMPT_2026-08-19.md` (session 2, a
corrective delta: SEC-01-B, a rebuild of SEC-01-C, a bracketed-IPv6
addition to SEC-01-E, an unreadable-credential addition to SEC-01-D,
SEC-01-F, and documentation corrections to this file and
`AUDIT_REMEDIATION_REPORT.md`).

This section is split into two DIFFERENT procedures per session 2's own
correction: the earlier version of this addendum recommended reverting
code+test hunks together and then claimed the SEC-01 regression tests
"must start failing" after that revert — which is incoherent once the
tests themselves are part of what gets reverted; a deleted test cannot
fail, it simply stops existing. **A: safe operational rollback** and
**B: mutation/regression demonstration** below are separate procedures
with separate audiences and must not be merged into one.

### A. Safe operational rollback

If a change here is ever implicated in a production incident (were it
ever deployed — it has not been):

- **never** restore the request-controlled `open(join(...))` pattern the
  original SEC-01 sinks used, in `react_assets()` or anywhere else;
- if the `/v2/assets/<filename>` route itself needs to be pulled, the safe
  fallback is to disable/404 that route or narrow the listener, or revert
  to the LAST KNOWN SAFE implementation -- never to the pre-SEC-01
  vulnerable one;
- auth/bind/systemd rollout is a separate, independent config boundary
  (still `DEFERRED_BY_DECISION`) and must never be bundled with an
  application-path rollback decision;
- no rollback command of any kind was run in either SEC-01 session --
  this is a plan only.

### B. Mutation/regression demonstration (how the fixes were shown to work)

- Regression tests themselves are **kept**, always -- they are not part of
  any application-code rollback.
- Where a mutant was needed to prove a test actually catches the bug it
  claims to, it was created either in-memory/synthetic within the test
  file itself (SEC-01-B's `_vulnerable_join_open()`, SEC-01-C's poisoned
  source-string parametrize cases -- both **durable, permanently in the
  repo, independently re-runnable**) or via a temporary, manual, in-place
  Edit of the real source followed by a restore (SEC-01-A's
  `relative_to()` removal, SEC-01-E's `"localhost"` special-case
  restoration -- both done ONCE during session 1, confirmed failing, then
  restored, but **NOT captured as a durable artifact**; a future reader
  cannot reproduce this specific proof from the repository alone, only
  trust the session log that reported it).
- Live working-tree source was never left in a mutated state between tool
  calls in either session -- every manual Edit-based mutation was
  immediately followed by a restoring Edit before any other action.
- Test-only changes (SEC-01-C's rebuilt checker, SEC-01-D's added tests)
  are not "operational rollback" items in section A -- removing them only
  reduces assurance/coverage, it does not reintroduce a vulnerability by
  itself (the underlying source fixes are independent of their tests).

**Code rollback boundary** (if these edits are later committed and a
revert is ever needed) -- session 1 and session 2 changes to the same
file are listed together since they touch the same functions:

```text
src/services/dashboard_web.py    -- SEC-01-A (_resolve_confined_subdirectory,
                                     react_assets() root derivation) [session 1]
src/services/dashboard_auth.py   -- SEC-01-E (_is_loopback_host, removed the
                                     "localhost" special-case) [session 1];
                                     SEC-01-E bracketed IPv6
                                     (_normalize_bracketed_host,
                                     resolve_bind_host() call site) [session 2]
tests/test_sec_01_dashboard_boundary.py -- SEC-01-A tests + direct_routes
                                     fixture update + the _NamespaceProxy
                                     test-quality fix (a false-negative /
                                     broken test harness -- monkeypatching a
                                     SimpleNamespace copy had no effect on
                                     the exec'd functions' actual globals;
                                     NOT a demonstrated case of vulnerable
                                     code passing as green) [session 1];
                                     SEC-01-B fixture/canary rework, new
                                     vulnerable-model tests, sibling-prefix
                                     test de-duplication, sentinel-leak test
                                     [session 2]
tests/test_dashboard_auth.py     -- SEC-01-C initial substring-test removal,
                                     SEC-01-D initial no-arg tests, SEC-01-E
                                     tests [session 1]; SEC-01-C checker
                                     rebuild + poisoned self-tests, SEC-01-D
                                     unreadable-credential test, SEC-01-E
                                     bracketed-IPv6 tests, SEC-01-F rename +
                                     new unsupported-directives test
                                     [session 2]
```

Hunk-level ownership within these files is not independently
reconstructable from `git diff` alone: `tests/test_sec_01_dashboard_boundary.py`
is untracked, and the other files were already dirty (from a still-earlier,
parallel, non-SEC-01 session) before session 1 began. The breakdown above
reflects each session's own tool-call log, not a git-derived proof.

**Verification after any future rollback of the SOURCE changes** (not the
tests, per the note above): re-run
`pytest tests/test_dashboard_auth.py tests/test_sec_01_dashboard_boundary.py`
(both currently-editable files together, still excluding
`tests/test_dashboard_contract_fixes.py` per this session's own rule) --
the SEC-01-A/B/C/D/E/F-specific tests must go from passing back to
failing/erroring after a SOURCE revert, PROVIDED the tests themselves are
not also reverted in the same action. If both code and tests are reverted
together, no such failing-test evidence is possible or should be claimed.

**State/schema rollback:** not applicable in either session — no runtime
data, schema, or production state was touched (source and test files
only).

**What must NOT be reverted to the vulnerable variant:** `react_assets()`
must never again resolve `dist` and `assets` independently without the
`canonical_assets.relative_to(canonical_dist)` containment check
(SEC-01-A); `_is_loopback_host()` must never again treat the literal
string `"localhost"` as automatically loopback without numeric
verification (SEC-01-E); `resolve_bind_host()` must never again return a
bracketed IPv6 host unchanged without normalizing or rejecting it
(SEC-01-E bracketed sub-issue).

**Not fixed, no rollback needed (nothing changed):** SEC-01-G, H, I, J, K,
L, M, N — see `AUDIT_REMEDIATION_REPORT.md`'s addendum and both sessions'
Czech final reports for exact classification and reasons.

## Addendum 2 — final-gaps session (2026-08-19), source-specific rollback

A third SEC-01 session found and corrected a blanket claim above that was
too strong: an earlier version of this file said the SEC-01-A/B/C/D/E/F
regression tests "must go from passing back to failing" after ANY source
revert. That is false for the test-only findings (B, C, D, F) -- they have
no production-source hunk to revert at all, so their tests would keep
passing regardless of any code rollback. The corrected, source-specific
rollback matrix:

| Finding | Has a source hunk? | What a source revert actually does |
|---|---|---|
| SEC-01-A | Yes, `dashboard_web.py` (read-only in the final-gaps session, changed only in the first SEC-01 session) | Reverting it: only the SEC-01-A-specific confinement tests fail; the real-symlink positive tests stay SKIPPED regardless (host limitation, not this fix) |
| SEC-01-B | No -- evidence/canary only, `tests/test_sec_01_dashboard_boundary.py` | No production-source rollback exists for this item. The vulnerable-model positive-canary tests (`test_sec01b_vulnerable_model_reads_*`) stay PASS no matter what -- they test a synthetic model embedded in the test file, not application code. The safe-path rejection tests fail ONLY if SEC-01-A's `dashboard_web.py` fix is ALSO reverted (a separate action) |
| SEC-01-C | No -- checker/test-quality only, `tests/test_dashboard_auth.py` | No production-source rollback. Removing the checker/its tests only reduces assurance; it does not reintroduce any vulnerability by itself |
| SEC-01-D | No -- coverage only, `tests/test_dashboard_auth.py` | No production-source rollback; the underlying `resolve_bind_host()` logic was already correct before any SEC-01 session touched it |
| SEC-01-E (localhost + brackets) | Yes, `src/services/dashboard_auth.py` (read-only in the final-gaps session) | Reverting it: only the corresponding auth-normalization/bind-policy tests fail |
| SEC-01-F | No -- parser/test-quality only, `tests/test_dashboard_auth.py` | No production-source rollback (the tracked unit file itself was never edited by any SEC-01 session); parser self-tests stay PASS regardless of any application-code action |

A safe operational rollback (section A above) must never restore the
vulnerable `open(join(...))` sink regardless of which of the above is
being rolled back.

**Test artifacts are not committed.** `tests/test_sec_01_dashboard_boundary.py`
is untracked; describe it as **"present in the current uncommitted
working tree"**, never as "permanently versioned" or "durable" in the
sense of being safely committed anywhere.

**Mutation demonstration correction:** this session's own new mutation
proofs (SEC-01-B's `_vulnerable_join_open()`, SEC-01-C's poisoned source
strings, SEC-01-F's poisoned unit-text strings) all use in-memory/synthetic
source embedded permanently in the test file -- never a live Edit/restore
cycle on real application source. The earlier two sessions' SEC-01-A/E
mutation-kill claims remain what they were: a manual, non-durable
Edit/restore cycle, inherited evidence only (see Addendum 1 above).

**STATE rollback wording check (separate document, `AUDIT_REMEDIATION_REPORT.md`'s
STATE-01 section, not touched by any SEC-01 session):** that section's own
"Result" already states both the new-test pass count AND that the same 5
tests are what would need to fail after a revert -- it does not claim
tests currently in the repository will both "pass and fail" simultaneously;
it describes two different points in time (before vs. after a hypothetical
future revert). No change made to that section by this SEC-01 session;
noted here only because this delta prompt asked this rollback document to
check for that exact class of contradiction.

**"State/schema rollback not applicable" is a session-observation claim**,
supported by the explicitly monitored size+mtime metadata staying
unchanged across every check performed -- it is not an absolute proof that
no filesystem path anywhere on the machine was touched, only that the
specific artifacts this contract requires watching were not.

## Addendum 3 — STATE-02-CORE (2026-08-24), governed by
`CLAUDE_FULL_STATUS_REPORT_REMEDIATION_PROMPT_2026-08-24.md`

**Status:** documented, not executed. `ALLOW_GIT_COMMITS=false` for this
session -- nothing below was run; the source change exists only as an
uncommitted working-tree edit at the end of this session.

### Code rollback

One file changed for STATE-02-CORE, four hunks within it (treat as one
logical unit -- the state-machine, the subscription-ordering change, the
save-return-value change, and the open_paper_position() save-rollback
change are interdependent: reverting the state-machine hunk alone while
keeping the subscription-ordering hunk would leave
`initialize_paper_trade_executor()` checking a `_PAPER_STATE_STATUS` that
no longer exists):

```text
src/services/paper_trade_executor.py
```

Since `ALLOW_GIT_COMMITS=false`, this exists only as an uncommitted
working-tree edit (not staged, not committed, not pushed, per
`ALLOW_GIT_INDEX_CHANGES=false`/`ALLOW_GIT_PUSH=false`). Rollback, if
ever needed:

1. **Before any commit:** discard the working-tree edit to this one file
   (an operator action -- this session does not run `git checkout --`/
   `git reset` per its own hard rules).
2. **After a future commit:** a plain `git revert <that commit>` --
   the change is additive/refactor-only within existing functions (a new
   module-level status variable + lock, a reordered subscription call, a
   new `bool` return value on a previously-`None`-returning function, and
   a reordered/de-duplicated save call inside `open_paper_position()`) --
   no schema change, no new dependency, no data format change -- so a
   straight revert is sufficient and low-risk.

### What must NOT be reverted to the pre-fix variant

`_init_paper_state_once()` must never again set `_PAPER_STATE_INITIALIZED`
(or any readiness signal) to a value indistinguishable between "load
succeeded" and "load raised an exception" -- that conflation is the
confirmed H6 root cause. `initialize_paper_trade_executor()` must never
again call `subscribe_once("signal_created", ...)` before a confirmed
successful state load.

### New test file

`tests/test_state_02_paper_state_fail_closed.py` is new and additive --
no rollback implication beyond the code rollback above (removing it is
safe at any time; it exercises two small in-memory synthetic models, not
a load-bearing runtime behavior, and imports no project module).

### New/modified documentation

This file and `docs/remediation/AUDIT_REMEDIATION_REPORT.md`'s
corresponding addendum are append-only edits for this session -- no
runtime rollback implication. `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`
was fully rewritten (not append-only) by this session's governing
contract's own instruction (it is the primary, required-editable
deliverable, not append-only-restricted) -- its own prior revision
remains recoverable only via this session's own tool-call log or a prior
git commit of that same filename, not via this rollback document.

### State/schema rollback

**Not applicable this session.** No migration was run. No runtime data
file (`data/paper_open_positions.json`, `src/runtime/v5_trade_outbox.sqlite`,
the two `server_local_backups/*.json` files, or the two
`local_learning_storage/learning_database.sqlite-{wal,shm}` files) was
opened, hashed, or mutated -- only size+mtime metadata was read, before
and after this session's work, per the governing contract's explicit
restriction.

### Verification after any future rollback

Re-run the exact synthetic-model node IDs this session added (see this
session's own final report for the literal list) both BEFORE and AFTER
any future rollback of the source change: before rollback they prove the
fix's control-flow shape; after a rollback of `paper_trade_executor.py`,
the `TestPostFixModelIsFailClosedAndRetryable` class's assertions would
no longer correspond to the reverted source (the synthetic model itself
doesn't change, but it would no longer be a faithful transcription of the
live code) -- that mismatch, not a test failure, is the correct signal
that a rollback happened; a stale synthetic-model test passing against
reverted source proves nothing about the reverted source's behavior.

### Not fixed, no rollback needed (nothing changed) this session

SEC-01 (all sub-items, see Addendum 2 above and this session's own final
report's SEC-01 section), SAFE-01/ARCH-01, ROUTE-01/SEGMENT-01,
EXIT-01/METRIC-01, IDLE-01, OPS-02-HEALTH, OPS-03/DOC-01 -- report-only or
`NOT_RUN` this session, no source or test hunk exists for any of them from
this session.

## Addendum 4 — STATE-02 correction (2026-08-24), governed by
`CLAUDE_STATE02_PRODUCTION_FIX_PROMPT_2026-08-24.md`

**No source edits were made in this correction session.** The
`src/services/paper_trade_executor.py` diff from Addendum 3 is preserved
exactly as-is (per this session's own explicit instruction: "Do not
discard it wholesale"). This addendum only adds classification and a
corrected status on top of it.

### Hunk classification (KEEP | REVISE | REMOVE) -- informational for a
future rollback/revise session, not itself a code change

- `_save_paper_state()` returns `bool` -- REVISE (keep the concept, extend
  to all six callers under one shared transaction boundary).
- `open_paper_position()`'s single save-acknowledgement + rollback --
  REVISE (fix log-before-save ordering; roll back the
  `_UNBUCKETED_LAST_ADMISSION` cooldown stamp too, not just `_POSITIONS`;
  close the lock-release-then-save visibility window).
- `_init_paper_state_once()`'s `_PAPER_STATE_STATUS` state machine --
  REVISE (wrap `_load_paper_state()`'s own internal try/except boundary
  instead of/in addition to the outer one -- see
  `AUDIT_REMEDIATION_REPORT.md`'s Addendum 4 for the exact evidence).
- `initialize_paper_trade_executor()`'s subscribe-after-READY reorder --
  KEEP, no revision needed.

A future session revising these hunks should treat them as a unit with
Addendum 3's original code rollback boundary (still
`src/services/paper_trade_executor.py`, one file) -- REVISE means editing
in place, not reverting first.

### Test file reclassification

`tests/test_state_02_paper_state_fail_closed.py` is now labeled
`NON_ACCEPTANCE_EVIDENCE` in its own docstring (edited this session, one
hunk: a new disclosure paragraph prepended to the module docstring, no
test logic changed). Its own rollback note from Addendum 3 ("removing it
is safe at any time... imports no project module") remains accurate and
unaffected by the relabeling.

### Documentation-only changes this session

`CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md` Section 6 was rewritten
(the prior STATE-02-CORE claims preserved under a "PŮVODNÍ TVRZENÍ
(SUPERSEDED)" framing per the governing contract's explicit "do not erase
the historical claim" instruction -- see that file directly).
`docs/remediation/AUDIT_REMEDIATION_REPORT.md` received this session's own
Addendum 4 (append-only). This file received this addendum (append-only).

### State/schema rollback

Not applicable. No migration, no runtime data mutation this session --
only size+mtime metadata was read, before and after, confirming
`NO METADATA CHANGE OBSERVED` across all six monitored artifacts.

### What must NOT be reverted to the pre-Addendum-3 variant

Even though Addendum 3's fix is now known to be insufficient (REVISE, not
KEEP, for three of its four hunks), none of it should be reverted to the
ORIGINAL pre-Addendum-3 code: `_save_paper_state()` returning `None`
always, `_init_paper_state_once()` conflating load failure with success
forever, and `initialize_paper_trade_executor()` subscribing before state
load are all strictly worse than the current (still-insufficient)
in-between state. REVISE means "extend/correct in place," never "revert
first."

## Addendum 5 — Part A (pre-harness evidence correction), 2026-08-25,
governed by `CLAUDE_STATE02_PHASE1_HARNESS_PROMPT_2026-08-24.md`

**No production rollback content changes here.** This part only corrects
evidence/classification wording from Addendum 4, matching
`AUDIT_REMEDIATION_REPORT.md`'s own Addendum 5 Part A one-for-one:

- The `initialize_paper_trade_executor()` subscribe-after-load hunk's
  rollback-relevant classification is corrected from `KEEP` to `REVISE`
  (EVIDENCE-03) -- it remains part of the same single-file rollback
  boundary (`src/services/paper_trade_executor.py`) as every other STATE-02
  hunk; this correction does not change which files would be reverted,
  only how the hunk itself should eventually be revised in a future
  production-remediation session.
- `tests/test_state_02_paper_state_fail_closed.py`'s rollback note ("safe
  to remove at any time... imports no project module") remains accurate.
  Its actual retirement (replacement with a new file) is Phase 1A work,
  recorded in Part B below, not in this Part A.
- No Git command was run to produce this addendum (Section 2.4 of the
  governing contract forbids all Git use this session, including read-only
  status/diff/log). Any prior addendum's Git-derived claims are inherited
  as historical record only, not re-verified here.
- Zero production-source edits this session. Seven production source files
  were SHA-256 hashed before and will be re-hashed after this session's
  work (source-only, no import) -- see the primary report for the exact
  values once Part B is appended.

Part B (final harness result, including the actual test-file replacement's
rollback boundary) is appended separately below, after Part A, never
editing Part A in place.

## Addendum 5 — Part B (final harness result), 2026-08-25

**Production rollback: not applicable in this Phase 1 session.** No
production source file was edited (SHA-256 identical before/after for all
seven inspected files, confirmed via a source-only recompute at session
end).

### Test harness rollback boundary

Treat as one unit:
```text
tests/test_state_02_paper_state_fail_closed.py   (replaced, retirement notice only)
tests/state02_isolation_bootstrap.py             (new)
```
Both are additive/replacement test infrastructure, not production code.
Removing either is safe at any time from a production standpoint; removing
`state02_isolation_bootstrap.py` deletes the only genuine, reproducible
Phase-1 evidence this session produced (the JSON controller-scenario
results are not separately persisted in the repository -- they were
written to a session-local, non-repository temp path per this session's
own constraint against creating repo-root artifacts).

### Regression evidence must not be reverted with a future production rollback

If a future session implements STATE-02-CORE's actual production fix
(loader boundary, direct-open READY gate, persistence transaction
boundary) and that fix is later rolled back for any reason, the retirement
of the seven false-green synthetic nodes in this session's replacement
test file must NOT be undone merely to "restore a green count" -- those
seven node IDs must stay absent regardless of any future production
rollback decision. A production rollback and a test-quality retirement are
independent actions.

### What must never be reintroduced

- The synthetic `_PreFixStateModel`/`_PostFixStateModel` classes (or any
  executable equivalent) as collectible pytest nodes under `tests/`, even
  under a different filename -- they never imported or exercised the
  production module and produced false-green evidence.
- The `tempfile.gettempdir()`-based decoy-path construction pattern the
  harness bootstrap itself originally used and then fixed this session (see
  `AUDIT_REMEDIATION_REPORT.md`'s Addendum 5 Part B) -- any future guard
  family added to `tests/state02_isolation_bootstrap.py` must use the
  `STATE02_HARNESS_FORBIDDEN_DIR` pattern (or an equivalent genuinely-
  independent-of-sandboxed-TMP/TEMP/TMPDIR mechanism) for its "outside
  temp root" decoy targets, not `tempfile.gettempdir()`.

### State/schema rollback

Not applicable. This session performs no runtime data inspection of any
kind (forbidden by its own governing contract, Section 2.1 -- "do not
inspect the six previously named runtime artifacts even for metadata");
runtime metadata and content remain `NOT_VERIFIED`, not `NO METADATA
CHANGE OBSERVED` (that stronger claim requires the before/after check this
session's own contract forbids performing).

## Addendum 6 — Part A (pre-repair evidence correction), 2026-08-25,
governed by `CLAUDE_STATE02_PHASE1_REPAIR_COMPLETION_PROMPT_2026-08-25.md`

**No production rollback content changes here.** This part corrects
Addendum 5 Part B's overclaimed harness-evidence classifications, matching
`AUDIT_REMEDIATION_REPORT.md`'s own Addendum 6 Part A:

- The prior session's "8/8 controller scenarios PASS" claim rested on a
  fail-open aggregate controller (`HARNESS-CONTROLLER-CONTRACT = FAIL`) and
  a two-layer underlay contract that was not actually implemented
  (`HARNESS-TWO-LAYER-UNDERLAY-CONTRACT = FAIL`, `completed guard families
  = 0`). Both the source claim and the eight direct-child outcomes it was
  based on are `INVALID_FOR_PHASE1_ACCEPTANCE`.
- `TEST-STATE-02-01 remediation status` corrected from `FIXED` back to
  `NOT_FIXED` -- the static AST removal is real and re-verified, but the
  contract's own `FIXED` bar also requires a guarded `--collect-only`
  dynamic proof, which was never run.
- `PTE-IMPORT-PURITY property status` corrected from `FAIL` to
  `NOT_VERIFIED` -- a harness-setup/manifest failure
  (`ModuleNotFoundError`) is a different, weaker claim than a calibrated
  SUT-originated guard violation; the prior session's prose already said
  this but its status field did not reflect it.
- No Git command was run to produce this addendum, matching every prior
  STATE-02 session's constraint.
- Zero production-source edits at this point in the session (Part A is
  evidence-correction only, before any harness repair work). Seven
  protected files SHA-256 hashed at session start; recomputed and compared
  in Part B below.

Rollback boundary for the harness files themselves is unchanged from
Addendum 5's note (`tests/state02_isolation_bootstrap.py` +
`tests/test_state_02_paper_state_fail_closed.py` as one unit) -- this
addendum only corrects what evidence that unit's PRIOR state actually
supports, not what should be reverted.

Part B (final harness repair result) is appended separately below, after
Part A, never editing Part A in place.

## Addendum 6 — Part B (final Phase-1 repair result), 2026-08-25

**No production rollback content changes here.**

### Independent review found and this Part B corrected two P1 blockers

See `AUDIT_REMEDIATION_REPORT.md`'s Addendum 6 Part B for the full record.
Summary: `HARNESS-CONTROLLER-CONTRACT status` was overclaimed as `PASS`
(the genuine fix only closes 4 of the relevant failure classes -- ordinary
poison/clean FAIL, PTE-import FAIL, TERMINAL, timeout -- while the
manifest gate, collection-node gate, and 12 mandatory `NOT_RUN` binding
rows remain unwired into the aggregate verdict); corrected to `FAIL` with
an explicit scope statement. `HARNESS-03` (sentinel identity/nonce/order)
classification was missing entirely; added as `CONFIRMED gap, NOT_FIXED`.

### Test harness rollback boundary (updated)

Treat as one unit, unchanged from Addendum 5:
```text
tests/test_state_02_paper_state_fail_closed.py   (unchanged this session -- still retirement notice only)
tests/state02_isolation_bootstrap.py             (modified this session -- _aggregate_verdicts()
                                                    extraction, controller self-tests, verdict_strings
                                                    threading through _run_all())
```

### What must never be reintroduced

- The fail-open aggregate-controller pattern this session fixed (`_run_all()`
  returning 0 for any outcome other than `TERMINAL`) must never be
  reintroduced. Any future extension of `_run_all()` that adds a new
  scenario/gate MUST feed that scenario's verdict into the same
  `verdict_strings` list `_aggregate_verdicts()` reads, per this session's
  own reviewer-identified gap: adding a new gate WITHOUT wiring it into
  `verdict_strings` reproduces the identical defect class one level
  downstream (the reviewer's own decisive counterexample: completing the
  manifest alone, without also wiring `collected_pytest_nodes` and the 12
  `NOT_RUN` binding rows into the aggregate, would make `run-all` return 0
  while those remain unfixed).
- The `STATE02_HARNESS_FORBIDDEN_DIR` pattern (fixed two sessions ago) must
  stay independent of any sandboxed `TMP`/`TEMP`/`TMPDIR` redirection --
  reviewer independently re-confirmed this fix is still correctly in place
  and still working (live `GUARD_HIT:` transcripts reproduced, not
  `POISON_ESCAPED:`).

### Orphaned temp directories (P2, disclosed, not cleaned up)

12 orphaned `state02_harness_*` temp trees and 3 report JSON files exist
in the OS temp directory from this session's and the prior session's runs
(neither session wired automatic `TemporaryDirectory` disposal). This
session does not clean them up (manual cleanup commands are forbidden by
this session's own rules; nothing outside the OS temp root or the 5
authorized editable files was touched, so this is not a repository/
production rollback concern) -- recorded here for a future session that
does implement Harness Step H1.6's context-managed master temp root, which
would make this class of artifact impossible by construction.

### State/schema rollback

Not applicable. Unchanged from Addendum 5/6 Part A -- this session
performs no runtime data inspection of any kind; runtime metadata and
content remain `NOT_VERIFIED`.

### Production-source integrity (recomputed)

All seven protected files' SHA-256 hashes recomputed at the end of this
session and confirmed identical to the values recorded at session start
(see `AUDIT_REMEDIATION_REPORT.md`'s Addendum 6 Part B and the primary
report's Section 9 for the literal digests). Zero production-source edits
this session.
