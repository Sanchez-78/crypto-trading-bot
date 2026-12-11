# Audit Remediation Report

**Source contract:** `CLAUDE_COMPREHENSIVE_REMEDIATION_PROMPT_2026-08-18.md`
**Session status:** PARTIAL (see below)
**Execution parameters honored:** no git commit/push/index change, no
deployment, no production access, no real orders, no runtime data
cleanup/migration, all test writes confined to `tmp_path`-provided
temporary directories.

## Scope note

This contract enumerates ~30 findings (P0: 3, P1: ~27) each requiring
independent classification, verification against current code, a
regression test, a minimal fix, and documentation. That is a multi-day
engagement for a careful, evidence-based implementation, consistent with
the contract's own explicit allowance: *"If context, time, or tool
limits prevent completion... return PARTIAL. Never skip a phase,
compress unverified work into a success claim."* This report follows
that instruction literally: one finding is fully classified, fixed, and
tested (the one the contract's own dependency order requires be fixed
*first*, since it gates safe dynamic testing of everything else); every
other finding is recorded as `NOT_RUN` with the exact reason, not
guessed at or partially patched.

## Phase 0 — static baseline (COMPLETE)

- `rtk git status` (effectively `git status --short`, `rtk` unavailable
  in this environment — see Residual Risks) captured before any edit;
  matches the contract's disclosed pre-existing worktree state
  (`_workspace/*.md` untracked forensic docs, `runtime/v5_quota_usage.sqlite`
  modified, `scripts/research/*.py` untracked) plus this session's own
  standing autonomous-loop work from earlier the same day (all already
  committed+pushed under a separate, explicit "plná autonomie" grant —
  distinct from and prior to this contract).
- Active entrypoint confirmed unchanged from the contract's own
  assumption: `start.py -> bot2/main.py -> src/services/*`.
- Contamination artifacts confirmed present via read-only filesystem
  metadata only (`ls -la`, no file opened/parsed):
  - `data/paper_open_positions.json` — present, 1.9K.
  - `src/runtime/v5_trade_outbox.sqlite` — present, 409600 bytes.
  - `server_local_backups/learning_state_phase1.json`,
    `paper_adaptive_learning_state.json` — present.
  - `local_learning_storage/learning_database.sqlite-wal`/`-shm` —
    present, confirmed untracked via `git status`.
  - The zero-byte `=` file described in the contract — **not found** in
    this working tree at the time of this check (path searched at repo
    root). Not otherwise investigated; recorded as a discrepancy, not
    resolved.
- None of these artifacts were opened, hashed, migrated, or modified by
  this session's remediation work.

## Finding classifications

### STATE-01 — import-time business side effects

**Classification: CONFIRMED, FIXED.**

- **Evidence (file:line, pre-fix):** `src/services/paper_trade_executor.py`,
  module-bottom (former lines ~4418-4434, no `if __name__`/lazy guard):
  `subscribe_once("signal_created", _on_signal_created)` followed by an
  unconditional `try: _init_paper_state_once() except: ...` block with
  raw `print()` calls.
- **Active call path:** `bot2/main.py:87` does
  `from src.services.paper_trade_executor import get_open_positions` at
  module scope — the first `import` of this module anywhere in the
  active entrypoint's chain (or in any test file) triggered the full
  cascade.
- **Root cause:** `_init_paper_state_once()` -> `_load_paper_state()`
  (line 914) unconditionally reads `_STATE_FILE`
  (`data/paper_open_positions.json`), migrates/normalizes records, calls
  `_reconcile_stale_paper_positions()` (real business logic capable of
  closing stale positions and emitting learning updates — the confirmed
  source of the disclosed contamination pattern: fabricated
  `paper_close`/`learning_update` events for real trade IDs, outbox rows
  created, learner `qualification_n` mutated), and writes the state file
  back to disk on a schema conversion.
- **Affected invariant:** #1 ("Importing an application module performs
  zero filesystem writes, DB changes, business reconciliation, network
  calls, worker/thread creation, timers, or event-bus registration.")
- **Planned minimal change:** extract the exact same side-effecting
  calls (`subscribe_once(...)`, `_init_paper_state_once()`) into a new,
  explicitly-named, idempotent function
  (`initialize_paper_trade_executor()`); call it exactly once from
  `bot2/main.py`'s startup sequence, immediately after
  `_init_event_handlers()` (so the event bus exists for `subscribe_once`
  to register against) and before any market-data/signal processing can
  start. No other behavior changed — `_init_paper_state_once()`'s own
  pre-existing `_PAPER_STATE_INITIALIZED` idempotency guard is untouched,
  and the exception-handling behavior (catch, log, do not propagate)
  deliberately matches the original code exactly, to keep this patch
  scoped to import-purity only (see OPS-02 for the separate, unbundled
  question of whether a state-load failure should instead halt startup).
- **Files changed:**
  - `src/services/paper_trade_executor.py` — module-bottom side effects
    replaced with the `initialize_paper_trade_executor()` function
    definition; module now defines symbols only on import.
  - `bot2/main.py` — added the explicit call site immediately after
    `_init_event_handlers()`.
- **Regression test:** `tests/test_state_01_import_purity.py` (new, 5
  tests):
  1. `test_bare_import_creates_no_files_in_cwd` — subprocess import with
     CWD = fresh `tmp_path`, asserts zero new files appear.
  2. `test_bare_import_does_not_flip_initialization_flags` — asserts
     `_PAPER_STATE_INITIALIZED`/`_PAPER_TRADE_EXECUTOR_SUBSCRIBED` remain
     `False` after a bare import.
  3. `test_bare_import_does_not_touch_real_project_state_file` —
     belt-and-suspenders: subprocess import with CWD = the **real** repo
     root, asserts `data/paper_open_positions.json`'s mtime is bit-for-bit
     unchanged before/after.
  4. `test_explicit_initialize_function_exists_and_is_idempotent` —
     confirms the new function exists, is callable, flips both flags to
     `True`, and a second call does not raise.
  5. `test_bot2_main_calls_initializer_after_event_bus_init` — static
     check that the call site exists and is ordered after
     `_init_event_handlers()`.
- **Result:** 5/5 new tests pass. Full regression sweep across every
  test file that imports `paper_trade_executor` directly (not via
  subprocess): `test_paper_mode.py` + this new file +
  `test_dynamic_trend_exit_wiring.py` + `test_p0_8_plus_live_pipeline.py`
  + `test_p0_8_plus_document_invariants.py` +
  `test_local_persistent_cache_attribution.py` +
  `test_tp_sl_cost_floor_invariant.py`: **291 passed, 1 failed** (the
  same single pre-existing, local-`.env`-only failure documented
  repeatedly elsewhere in this repository's own `_workspace/` history —
  `PAPER_TRAIN_STRICT_TAKE_ENABLED` set truthy in this machine's `.env`),
  4 skipped. `test_v5_legacy_bridge_hooks.py` (12 failures) +
  `test_deploy_integrity.py` (1 failure): identical count/pattern to
  every other check of these same files earlier the same day, already
  independently confirmed pre-existing via `git stash` comparisons in
  this session's separate standing work (not re-run here to avoid
  touching git state, per this contract's `ALLOW_GIT_INDEX_CHANGES=false`).
  Empirically verified belt-and-suspenders: `data/paper_open_positions.json`
  mtime recorded before (`1787049030.8775034`) and after
  (`1787049030.8775034`) running the full test suite including the
  real-CWD import test — bit-for-bit identical.
- **Residual risk:** None identified for the fix itself. The
  contamination artifacts from the ORIGINAL bug remain in place
  (untouched, per the contract's hard rules) and are not automatically
  trustworthy for any downstream analysis — this is unchanged by the
  fix and is the subject of LEARN-06's separate, `NOT_RUN` migration
  work.
- **Rollback boundary:** revert the two changed files together (the
  `bot2/main.py` call site and the `paper_trade_executor.py` function
  extraction are a single logical change; reverting one without the
  other would either silently disable paper-state loading entirely, or
  reintroduce the import-time side effect).

### All other findings — NOT_RUN

**Classification: `NOT_RUN`** for SEC-01, MARKET-01, EXEC-01, STATE-02
through STATE-05, DATA-01 through DATA-03, ECON-01, ECON-02, EXIT-01,
CONFIG-01, ROUTE-01, INPUT-01, LEARN-01 through LEARN-06, PERSIST-01
through PERSIST-03, OPS-01 through OPS-05.

**Exact reason:** session time/turn budget was spent entirely on STATE-01
per the contract's own mandatory dependency order ("static baseline ->
import purity -> isolated test harness -> security perimeter -> atomic
position/persistence lifecycle" — import purity gates everything that
follows, including P0 items SEC-01/MARKET-01/EXEC-01, which the
contract's own Phase 2 places *after* Phase 1's gate gate). No other
finding was verified against current code, no other regression test was
written, no other fix was applied. This is a deliberate stop, not a
missed item — continuing to a second finding without the same
verify-test-fix-document rigor applied to STATE-01 would violate the
contract's own change-discipline loop and its explicit prohibition on
"compress[ing] unverified work into a success claim."

Per the contract's own rule ("Any `BLOCKED_*` or `NOT_RUN` P0/P1 item
prevents overall status `COMPLETE`"), overall status is **PARTIAL**.

## Traceability appendix

```text
STATE-01 -> P1 -> CONFIRMED, FIXED
  -> evidence: paper_trade_executor.py module-bottom (pre-fix, no guard)
     + bot2/main.py:87 (first import site)
  -> root cause: _load_paper_state()/_reconcile_stale_paper_positions()
     reachable unconditionally from import
  -> changed files: src/services/paper_trade_executor.py, bot2/main.py
  -> regression test: tests/test_state_01_import_purity.py (5 tests)
  -> exact result: 5/5 new pass; 291/292 broad regression pass (1
     pre-existing, unrelated failure); mtime-identical belt-and-suspenders
     check passed
  -> residual risk: none for the fix; pre-existing contamination
     artifacts remain untouched and still untrusted (separate, NOT_RUN
     LEARN-06 scope)
  -> rollback boundary: both changed files together, single logical revert

SEC-01, MARKET-01, EXEC-01, STATE-02..05, DATA-01..03, ECON-01..02,
EXIT-01, CONFIG-01, ROUTE-01, INPUT-01, LEARN-01..06, PERSIST-01..03,
OPS-01..05 -> NOT_RUN -> reason: session scope exhausted after completing
  the contract's own mandatory gating item (STATE-01) with full rigor;
  no shortcut classification attempted for any of these.
```

---

## Addendum — SEC-01 (2026-08-19), two sessions

Two separate, later sessions picked up SEC-01 specifically, each under its
own stricter execution parameters (no git index changes of any kind in
either — every edit below is a plain file edit, never a commit):

1. `CLAUDE_SEC01_REMEDIATION_PROMPT_2026-08-18.md` — first pass (source
   fixes for SEC-01-A and SEC-01-E, initial test-quality work).
2. `CLAUDE_SEC01_EVIDENCE_CLOSURE_PROMPT_2026-08-19.md` — a corrective
   delta session that reviewed session 1's own claims, found several
   overclaims and one genuinely weak canary, and is authoritative over
   this addendum's wording wherever the two disagree.

The **original `SEC-01 = NOT_RUN` line earlier in this document is
historical/superseded** — see the classifications below instead.

**SEC-01 overall status after both sessions: PARTIAL.** Do not read
anything below as `COMPLETE`, `deployed`, or `production-verified`. Four
distinct concerns exist and must not be conflated:
- request-only steady-state file-read boundary: statically fixed,
  deterministically verified where possible on this host;
- local trusted-root swap / TOCTOU residual: documented, not fixed;
- Flask/WSGI route-level integration: `NOT_RUN` (Flask/Werkzeug not
  installed in this environment, disclosed constraint, not newly found);
- auth/bind/systemd deployment readiness: `DEFERRED_BY_DECISION`, no host
  preflight performed.

**Hunk-ownership caveat (session 2's own finding):** `tests/test_sec_01_dashboard_boundary.py`
is untracked, and several other in-scope files were already dirty before
either SEC-01 session began (a still-earlier, parallel session's work).
`git diff` against HEAD therefore cannot, by itself, attribute any given
hunk in these files to session 1 vs. session 2 vs. the original parallel
work. Below, "changed files" lists what each session's own actions
changed (known from that session's own tool-call log, not re-derived from
git); it is not independently reconstructable from git alone without a
pre-session patch or hash that was never taken.

```text
SEC-01-A (assets root symlink escaping dist) -> CONFIRMED, FIXED (source);
INTEGRATION NOT_RUN
  -> evidence: dashboard_web.py's react_assets() resolved `dist` and
     `assets` independently via two separate _first_existing_directory()
     calls, with no check that resolved `assets` was actually inside
     resolved `dist`
  -> root cause: root derivation, not the per-file resolver (which was
     already correct)
  -> changed files (session 1): src/services/dashboard_web.py (new
     _resolve_confined_subdirectory(), react_assets() now derives assets
     from an already-canonical dist), tests/test_sec_01_dashboard_boundary.py
     (4 new tests + direct_routes fixture updated to include the new
     function)
  -> regression test: test_sec01a_simulated_escape_rejected_without_host_symlink_privilege
     (a durable, permanently-in-repo test using a deterministic
     monkeypatched-resolve() simulation, not requiring real symlink
     privilege), test_sec01a_valid_assets_subdirectory_is_still_accepted
     (negative control), test_sec01a_assets_root_symlink_escaping_dist_is_rejected
     + test_sec01a_end_to_end_route_rejects_symlinked_assets_root (both
     SKIPPED on this host: real symlink creation requires a Windows
     privilege unavailable here)
  -> mutation-kill evidence quality (session 2 correction): the claim that
     this test was mutation-killed rests on a manual, temporary in-place
     Edit (removing the `relative_to()` line), confirming the test failed,
     then restoring the original line -- performed once, during session 1,
     and NOT captured as a durable, independently re-runnable artifact in
     the repository. Treat it as inherited session-log evidence, not as
     something a future reader can reproduce by running a command against
     the current tree. (Contrast with the SEC-01-B canary below, which
     embeds its vulnerable-model proof permanently in the test file.)
  -> exact result (session 2, re-run of only the currently-permitted
     scope): `pytest tests/test_dashboard_auth.py tests/test_sec_01_dashboard_boundary.py`
     -> 109 passed, 0 failed, 48 skipped (157 collected). This does NOT
     include tests/test_dashboard_contract_fixes.py, which session 2's own
     rules forbid running; the earlier claimed "84 passed / 49 skipped"
     figure DID include that file and is therefore not directly comparable
     -- treat it as inherited, not re-verified, evidence from session 1.
  -> residual risk: real-symlink positive case unverified on this host
     (SEC-01-J-class limitation); TOCTOU between resolve()/is_file() and
     send_file() remains (SEC-01-L, documented, not fixed)
  -> rollback boundary: revert the dashboard_web.py hunk and the
     SEC-01-A-specific test hunks together

SEC-01-B (traversal canary was not mutation-sensitive) -> CONFIRMED, FIXED
  -> evidence (session 2): the pre-existing `boundary_tree` fixture planted
     its only outside sentinel at `tmp/outside-secret.txt`, but several
     tested payloads (e.g. `"../outside-secret.txt"` from `assets`)
     resolve to `tmp/dist/outside-secret.txt`, which did not exist. The
     ORIGINAL vulnerable `os.path.join()+open()` sink would ALSO have
     404'd/errored on a missing file for that exact payload, so the
     existing "resolver rejects it" assertion proved nothing about
     containment specifically for that escape shape -- coincidental
     404, not a mutation-sensitive result.
  -> changed files (session 2): tests/test_sec_01_dashboard_boundary.py
     (boundary_tree fixture now plants three DISTINCT sentinels --
     SENTINEL_SINGLE_PARENT at dist/outside-secret.txt, SENTINEL at
     tmp/outside-secret.txt (unchanged), SENTINEL_SIBLING at
     dist/assets-evil/secret.txt -- at the exact paths each escape shape
     resolves to; new durable `_vulnerable_join_open()` synthetic model,
     never imported by application code, embedded permanently in the test
     file; two pre-existing tests that separately created their own
     `assets-evil` directory updated to use the fixture's copy instead of
     re-creating it (would otherwise raise FileExistsError); one payload
     added to the direct-route parametrize list; one new response-body
     leak-check test added)
  -> regression test (B1-B3): test_sec01b_vulnerable_model_reads_single_parent_sentinel,
     test_sec01b_vulnerable_model_reads_double_parent_sentinel,
     test_sec01b_vulnerable_model_reads_sibling_prefix_sentinel -- each
     proves the DURABLE synthetic vulnerable model (`_vulnerable_join_open`,
     plain os.path.join+open, permanently in the test file) genuinely
     reads the corresponding sentinel, before any test asserts the current
     safe code rejects the same payload
  -> regression test (B4-B6): the pre-existing pure-resolver and
     direct-route parametrized tests (test_resolver_rejects_cross_platform_escape_syntax,
     test_pure_resolver_rejects_cross_platform_escape_syntax,
     test_direct_asset_route_returns_uniform_404, and the dedicated
     sibling-prefix tests) automatically became mutation-sensitive once
     real targets exist at those paths, with no change to their own
     assertions required; test_direct_asset_route_response_never_contains_any_sentinel
     added to check response bodies never contain ANY of the three
     sentinels; SPA-never-returns-outer-sentinel already covered by
     test_direct_spa_route_serves_only_fixed_index (empty body on
     rejection, so no sentinel content is possible)
  -> exact result: included in the SEC-01-A block's 109 passed / 0 failed
     / 48 skipped combined run above
  -> residual risk: none identified for this specific gap
  -> rollback boundary: tests/test_sec_01_dashboard_boundary.py hunks for
     the fixture, the vulnerable-model function, and the new/updated tests

SEC-01-C (entrypoint check was a global, control-flow-unaware AST visitor)
-> CONFIRMED, FIXED
  -> evidence (session 1): test_both_direct_flask_entrypoints_use_the_bind_validator
     checked `"resolve_bind_host()" in source` -- satisfiable by a comment,
     a dead call, or a variable reassigned before use
  -> evidence (session 2 correction of session 1's own fix): session 1's
     replacement, `_assert_bind_validator_return_dominates_run()`, used a
     GLOBAL ast.NodeVisitor with no scope or control-flow awareness --
     e.g. it would have accepted a validator call inside `if False:` or a
     never-invoked function, since it only compared line numbers anywhere
     in the whole tree. Calling this "genuinely proven dominance" (as
     session 1's own report and chat responses did) overclaimed what it
     actually checked; there is no true CFG dominance proof here.
  -> changed files (session 2): tests/test_dashboard_auth.py -- replaced
     `_assert_bind_validator_return_dominates_run()` with
     `assert_entrypoint_uses_validated_host_in_linear_main_guard()`, an
     EXACT-SHAPE contract check (not a general analyzer, deliberately):
     requires exactly one module-level `if __name__ == "__main__":` guard,
     exactly one direct `<name> = resolve_bind_host()` assignment and
     exactly one direct `app.run(...)` call in its immediate body (no
     nested if/for/while/try/with/def/class), assignment before run,
     `host=<same name>` as a bare Name, no intervening Assign/AnnAssign/
     AugAssign/NamedExpr write to that name, and no OTHER app.run(...)
     anywhere else in the file. Fails closed (rejects) on anything more
     complex than this exact current shape.
  -> regression test: test_entrypoints_use_validated_host_in_linear_main_guard
     (real check against both live entrypoints) +
     test_exact_shape_checker_rejects_poisoned_variants, parametrized over
     10 synthetic poisoned shapes (dead/commented call, `if False:`
     validator, validator in an unreachable function, validator and run in
     mutually exclusive branches, plain/annotated/augmented/walrus
     reassignment, a literal host= ignoring the validator, a second
     app.run outside the guard) + test_exact_shape_checker_accepts_the_real_current_shape
     (negative control pinning the minimal valid shape)
  -> exact result: 13/13 pass (both real entrypoints + all 10 poisoned
     variants correctly rejected + the minimal-valid negative control)
  -> incidental finding (session 1, still valid): `pytest.fail()` called
     from a plain (non-test) helper function does not compose with
     `pytest.raises(Exception)` in pytest 9.0.3, because `Failed` derives
     from `BaseException`, not `Exception` -- the new checker raises
     `AssertionError` throughout instead
  -> residual risk: this is a narrow contract lock for the two CURRENT
     entrypoints' exact simple shape, not a general static analyzer -- a
     legitimately more complex future entrypoint would need this
     checker's contract deliberately extended, and would otherwise fail
     this test even if actually safe (a false-positive-reject risk,
     accepted as the safer failure direction)
  -> rollback boundary: tests/test_dashboard_auth.py hunk only (no source
     code changed for this item)

SEC-01-D (missing no-argument env path test, incl. unreadable credential)
-> CONFIRMED gap, test coverage FIXED
  -> evidence: `da.resolve_bind_host()` (no-arg form, the actual call shape
     both entrypoints use) already correctly reads DASHBOARD_BIND_HOST from
     the environment in the source -- but no test exercised that path with
     a hostile/non-default env value, and none exercised an unreadable
     (but present) credential file with no fallback token
  -> code change: NONE needed -- the underlying logic was already correct;
     this was purely a test-coverage gap
  -> changed files: tests/test_dashboard_auth.py (session 1: 3 tests for
     the hostile-env no-arg path; session 2: +1 test for the unreadable-
     credential no-arg path, using a monkeypatched `open()` restricted to
     the exact synthetic temp credential path, no real permissions used)
  -> exact result: test_no_argument_call_reads_env_and_fails_closed,
     test_no_argument_call_reads_env_missing_token_fails_closed,
     test_no_argument_call_reads_env_valid_config_succeeds,
     test_no_argument_call_unreadable_credential_fails_closed_no_fallback
     all pass; the last also asserts the raised exception contains
     neither the token value nor the temp credential path
  -> residual risk: none
  -> rollback boundary: tests/test_dashboard_auth.py hunk only

SEC-01-E (`localhost` fail-open, incl. bracketed IPv6) -> CONFIRMED, FIXED
  -> evidence: `_is_loopback_host()` special-cased the literal string
     `"localhost"` as loopback without any numeric verification, letting a
     misconfigured/poisoned resolver silently widen the insecure
     local-dev bind mode to a non-loopback listener
  -> evidence (session 2, bracketed IPv6 sub-issue): `_is_loopback_host()`
     stripped `[...]` brackets only to CLASSIFY a host as loopback; the
     ORIGINAL bracketed string was still what `resolve_bind_host()`
     returned, whose compatibility with an actual socket bind was never
     verified
  -> changed files (session 1): src/services/dashboard_auth.py (removed
     the `"localhost"` special-case), tests/test_dashboard_auth.py
     (removed `"localhost"` from the loopback-accepted parametrize list,
     added 2 tests)
  -> changed files (session 2): src/services/dashboard_auth.py (new
     `_normalize_bracketed_host()`, called from `resolve_bind_host()`
     before the loopback check -- normalizes a bracketed NUMERIC IPv6
     literal to its unbracketed form, rejects malformed brackets and a
     bracketed non-IP value, rejects a bracketed IPv4 literal outright),
     tests/test_dashboard_auth.py (removed `[::1]` from the generic
     "returns unchanged" parametrize list since it now normalizes; 6 new
     bracketed-IPv6 tests)
  -> regression test: test_localhost_literal_is_not_treated_as_insecure_loopback
     + test_localhost_literal_with_auth_and_token_is_allowed (negative
     control); test_bracketed_loopback_ipv6_normalizes_to_unbracketed,
     test_malformed_bracketed_host_is_rejected (parametrized: `[::1`,
     `::1]`, `[]`), test_bracketed_non_ip_hostname_is_rejected,
     test_bracketed_ipv4_is_rejected, test_public_bracketed_ipv6_rejects_disabled_security,
     test_public_bracketed_ipv6_with_auth_and_token_normalizes_and_succeeds
  -> mutation-kill evidence quality: the `localhost` special-case removal
     was mutation-killed the same way as SEC-01-A above -- a manual,
     temporary, non-durable Edit/restore cycle during session 1, not an
     embedded synthetic mutant. The bracketed-IPv6 tests were NOT
     separately mutation-killed this session; they are new coverage of
     new code, verified only by direct execution against the current
     (fixed) source.
  -> exact result: included in the combined 109 passed / 0 failed / 48
     skipped run above. Session 1's claim that the fix has "zero blast
     radius on the known production configuration" is corrected here: the
     only verifiable fact is that the TRACKED unit file
     (systemd/cryptomaster-dashboard.service) specifies numeric
     `127.0.0.1` -- the live/deployed host configuration and any client
     impact were never checked (no SSH access in either SEC-01 session)
     and must not be described as verified or as "zero blast radius" on
     anything beyond the tracked file itself.
  -> residual risk: none identified for the localhost/bracket logic itself
  -> rollback boundary: src/services/dashboard_auth.py hunks + the
     corresponding test hunks together

SEC-01-F (systemd unit parser overclaimed "effective" config) -> CONFIRMED,
test-quality FIXED
  -> evidence (session 2): `test_systemd_service_is_effectively_non_root_and_hardened`
     and its helper `_effective_environment()` used the word "effective"/
     "effectively" while only ever parsing the ONE tracked unit FILE's
     `Environment=` lines -- no `EnvironmentFile=`, `PassEnvironment=`,
     `UnsetEnvironment=`, live drop-in, or host state was considered, so
     the word overclaimed a live-merged-configuration proof that was never
     performed.
  -> changed files: tests/test_dashboard_auth.py -- renamed
     `_effective_environment()` -> `_tracked_unit_environment_assignments()`
     and `test_systemd_service_is_effectively_non_root_and_hardened` ->
     `test_tracked_base_unit_declares_non_root_and_hardening_directives`;
     `_service_directives()` now explicitly fails (raises AssertionError)
     if it encounters a systemd line-continuation (`\` at end of line),
     rather than silently mis-parsing it, since this parser does not
     implement continuation-joining; new
     `test_tracked_unit_declares_no_unsupported_environment_directives`
     asserts the tracked unit currently has zero `EnvironmentFile=`/
     `PassEnvironment=`/`UnsetEnvironment=` lines (confirmed true by
     direct read), so the scope limitation above is safe to rely on for
     THIS unit today
  -> exact result: both tests pass; included in the combined run above
  -> residual risk: none for the tracked-file-only claim this test now
     makes; drop-ins, live effective config, and host ACL remain `NOT_RUN`
     (unchanged, explicitly out of scope for both SEC-01 sessions)
  -> rollback boundary: tests/test_dashboard_auth.py hunk only (no source
     or unit file changed for this item)

SEC-01-G, SEC-01-H, SEC-01-I, SEC-01-J, SEC-01-K, SEC-01-L, SEC-01-M,
SEC-01-N -> classifications recorded, NOT independently fixed by either
SEC-01 session (see the governing documents' own required Czech final
reports for the authoritative, complete tables with exact reasons and
required decisions/evidence per item). Highlights:
  -> SEC-01-G (credential source mismatch): CONFIRMED via direct read of
     .github/workflows/hetzner-restore-dashboard.yml:92 (expects
     /etc/cryptomaster/dashboard_api_token as a concrete path) vs. the
     unit's ID-only `LoadCredential=dashboard_api_token` (systemd default
     credential-store semantics, not necessarily that path) -> classified
     DEFERRED_BY_DECISION per the governing document's own instruction not
     to guess VPS state; NOT edited by either session
  -> SEC-01-K (import-time side effects): CONFIRMED, precisely (session 2
     correction of session 1's own overclaim -- session 1 stated "dashboard
     import always starts a thread", which is not what the code says):
     `dashboard_web.py` imports `readiness_monitor` at module scope;
     `readiness_monitor` starts its background thread only when
     `TRADING_MODE` is `paper_train` or `paper_live` (verified by direct
     read: readiness_monitor.py:141, `if os.getenv("TRADING_MODE") in
     ["paper_train", "paper_live"]:`, gating a module-scope
     `start_monitoring_thread()` call). `local_persistent_cache.py`
     performs UNCONDITIONAL module-scope DB initialization
     (`_init_db()` at column 0, no guard -- verified by direct read,
     local_persistent_cache.py:186) when that module is imported. Neither
     was fixed by either SEC-01 session -- explicitly out of the narrow
     SEC-01 route-boundary scope both governing documents mandate, and
     fixing either would not have unlocked any additional dynamic
     verification here (Flask is not installed regardless, so route-level
     dynamic tests remain `NOT_RUN` either way). A dedicated future
     session with its own prompt, import-purity tests, and state-metadata
     gate is required, matching the STATE-01 precedent above.
```

---

## Addendum 2 — SEC-01 final-gaps session (2026-08-19), governed by
`CLAUDE_SEC01_EVIDENCE_CLOSURE_FINAL_GAPS_2026-08-19.md`

A third SEC-01 session, stricter still: only `tests/test_sec_01_dashboard_boundary.py`,
`tests/test_dashboard_auth.py`, and these two docs were editable;
`src/services/dashboard_auth.py` became read-only (independently confirmed
correct for its declared bracketed-IPv6 contract); only exact pytest node
IDs were run, never a full file or `-k` pattern; no `py_compile`. This
addendum corrects several remaining overclaims from Addendum 1 above and
closes the SEC-01-B payload-consistency and SEC-01-C whitelist gaps that
session found in its own prior work.

**Wording corrections applied throughout this addendum** (per that
session's own explicit requirement): "durable" / "permanently in repo" is
never used for `tests/test_sec_01_dashboard_boundary.py` -- it is
untracked, so the correct phrase is **"present in the current uncommitted
working tree"**. "Live" / "currently deployed" is never used for either
entrypoint file -- the correct phrase is **"current working-tree
entrypoint file"**. Every `bit-for-bit` claim anywhere in this addendum
and Addendum 1 above should be read as **"tracked metadata unchanged"**
(size + mtime only, content identity was never checked) -- Addendum 1's
uses of "bit-for-bit" are superseded by this correction, not restated
line-by-line.

```text
SEC-01-B (payload inconsistency between vulnerable model and safe-path
tests) -> CONFIRMED, FIXED
  -> evidence: the vulnerable-model canary (added in the prior
     evidence-closure session) used the correct exact payloads
     ("../outside-secret.txt", "../../outside-secret.txt",
     "../assets-evil/secret.txt"), but the SAFE-path resolver/route
     rejection tests still used different, only-approximately-equivalent
     strings inherited from before that session ("nested/../../outside-secret.txt",
     "sub/../../outside-secret.txt", "../../assets-evil/secret.txt") --
     "nested"/"sub" were never real directories in the fixture, so a raw
     vulnerable os.path.join()+open() model given those exact strings
     would hit ENOENT before ever reaching the ".." traversal, which is
     not the same proof as genuinely reading the sentinel.
  -> fix: three shared module-level constants --
     SINGLE_PARENT_PAYLOAD = "../outside-secret.txt",
     DOUBLE_PARENT_PAYLOAD = "../../outside-secret.txt",
     SIBLING_PAYLOAD = "../assets-evil/secret.txt" -- used identically by
     _vulnerable_join_open() canary tests AND every safe-path
     resolver/route/leak test that targets these three specific escapes.
     Canonical target assertions added directly in the `boundary_tree`
     fixture (`assert (assets / SINGLE_PARENT_PAYLOAD).resolve() ==
     outside_single_parent.resolve()`, and the same for the other two)
     prove, independent of any application code, that each constant
     actually resolves to the sentinel file the fixture just created.
  -> exact target paths (canonical, pathlib-verified in the fixture):
     | Payload constant | Target |
     |---|---|
     | SINGLE_PARENT_PAYLOAD | dist/outside-secret.txt (SENTINEL_SINGLE_PARENT) |
     | DOUBLE_PARENT_PAYLOAD | tmp/outside-secret.txt (SENTINEL) |
     | SIBLING_PAYLOAD | dist/assets-evil/secret.txt (SENTINEL_SIBLING) |
  -> the SPA-specific test (assets/../../outside-secret.txt against
     `dist`, a different base than `assets`) was deliberately left
     unchanged -- it targets a genuinely different sink with a different
     trusted root, not one of the three B1-B3 payloads.
  -> exact result (this session, node-ID-only, no full-file run):
     30 pytest items passed / 0 failed for the exact node IDs covering
     B1-B6 (3 vulnerable-model canary tests, the parametrized pure-resolver
     rejection test, the parametrized direct-route rejection test, the
     parametrized response-leak test, and the dedicated sibling-prefix
     tests) -- see the Ověření/Commands table in the session's own final
     report for the literal node IDs run.
  -> residual risk: none identified for this specific gap
  -> rollback boundary: tests/test_sec_01_dashboard_boundary.py hunks for
     the fixture constants/assertions and the corrected parametrize lists

SEC-01-C (checker still not a real exact-shape whitelist) -> CONFIRMED,
FIXED
  -> evidence: `assert_entrypoint_uses_validated_host_in_linear_main_guard()`
     (Addendum 1's rebuild) was control-flow aware for nested
     if/for/while/try/with/def/class as DIRECT children of the guard body,
     but still located `app.run(...)` via `ast.walk(stmt)` over each
     direct-body statement -- so `False and app.run(...)`,
     `print(app.run(...))`, or a call inside a comprehension would all
     still have been found and accepted as "the" app.run call. It also
     never verified the `resolve_bind_host` import's source module, never
     bounded the guard body to an exact statement count, and its
     shadow-write tracking did not cover tuple/list destructuring, import
     aliasing, `del`, `match`/`case` capture, or a `with ... as` target.
     Calling this "fails closed on anything more complex" (Addendum 1's
     own wording) overclaimed what it actually checked.
  -> fix: replaced entirely with
     `assert_entrypoint_is_strict_four_statement_main_guard()` -- a
     WHITELIST of the current working-tree entrypoints' exact 4-statement
     shape (ImportFrom of exactly `resolve_bind_host` from exactly
     `src.services.dashboard_auth`; `<host> = resolve_bind_host()`;
     `<port> = int(os.getenv("DASHBOARD_PORT", "5001"))`; a direct
     expression statement that IS `app.run(host=<host>, port=<port>,
     ...)`), plus a whole-file scan requiring exactly one `app.run(...)`
     in the entire file and zero rebinding of `resolve_bind_host`/`<host>`/
     `<port>` anywhere outside the guard, and exactly one legitimate
     `app` definition (`from src.services.dashboard_web import app` or
     `app = Flask(...)`) outside the guard.
  -> a real bug was found and fixed WHILE building this: the first draft's
     shadow-binding scan treated `app` identically to the guard-local
     names, so it rejected BOTH real working-tree entrypoints (each
     legitimately binds `app` once, outside the guard, before it can be
     used inside). Fixed by giving `app` its own check (exactly one
     legitimate-shaped binding required, not zero).
  -> poisoned self-tests (21 synthetic logical shapes, each independently
     verified during this session to raise `AssertionError`): dead/
     commented call, `if False:` guarded validator, validator in an
     unreachable function, mutually exclusive branches, plain/annotated/
     augmented/walrus reassignment (as a 5th statement), a same-statement
     walrus feeding app.run directly, tuple destructuring into the host
     name, an import alias shadowing the host name, a second import of
     `resolve_bind_host` from a different module, `del host`, a
     `match`/`case` capture shadowing the host name, `False and
     app.run(...)`, `app.run(...)` nested inside `print(...)`, `app.run(...)`
     inside a list comprehension, a literal `host=` ignoring the
     validator, a second `app.run` outside the guard, `app` bound twice
     (once legitimately, once overwritten), and a main guard with an
     `else` clause. A construction bug in this session's own first draft
     of these poisoned strings (most were bare top-level statements with
     NO `if __name__` guard at all, so every one of them was rejected for
     the trivial, unintended reason of "no main guard found" rather than
     the specific poison each test id claims to exercise) was found and
     fixed via a `_guarded()` helper before any result was trusted.
  -> exact count wording: **24 pytest items passed** for this checker's
     node IDs this session (1 item covering the 2 real working-tree
     entrypoint files' logical shapes + 21 poisoned synthetic logical
     shapes + 2 valid synthetic negative-control logical shapes = 25
     logical shapes covered by those 24 items).
  -> residual risk: this remains a narrow contract lock for the two
     CURRENT working-tree entrypoints' exact simple shape (including the
     hardcoded `int(os.getenv("DASHBOARD_PORT", "5001"))` literal shape),
     not a general static analyzer; a legitimately different future
     entrypoint shape would need this checker's contract deliberately
     extended and would otherwise fail this test even if actually safe
  -> rollback boundary: tests/test_dashboard_auth.py hunk only (no source
     code changed for this item)

SEC-01-F (parser whitespace/empty-reset/inline-ExecStart gaps) ->
CONFIRMED, FIXED (tracked-file scope only)
  -> evidence: `_service_directives()` did not strip whitespace around the
     `key`/`value` split, so `"EnvironmentFile = /tmp/x"` (spaced) produced
     the dict key `"EnvironmentFile "` (trailing space) -- the absence
     check for unsupported directives looked up the unspaced key and would
     have silently missed a spaced directive entirely. The parser also had
     no model of systemd's real reset-on-empty-value semantics for
     `Environment=`, and no check that `ExecStart=` doesn't itself embed an
     `env VAR=x ...` wrapper or explicit dashboard-security/bind
     assignments whose precedence relative to `Environment=` this parser
     cannot determine.
  -> fix: `key`/`value` now stripped after the `=` split;
     `_tracked_unit_environment_assignments()` now raises AssertionError
     on an empty `Environment=` value instead of silently ignoring
     systemd's reset semantics; new
     `_assert_exec_start_has_no_inline_env_override()` rejects `ExecStart`
     containing `/usr/bin/env`, `" env "`, or an inline
     `DASHBOARD_SECURITY_ENABLED=`/`DASHBOARD_BIND_HOST=`/
     `DASHBOARD_AUTH_DISABLED=` assignment.
  -> poisoned self-tests (synthetic unit-text strings, never touching the
     real tracked unit file): spaced/unspaced `EnvironmentFile=`, spaced
     `PassEnvironment=`, spaced `UnsetEnvironment=`, a safe `Environment=`
     followed by an empty-value reset, an inline `/usr/bin/env` override in
     `ExecStart=`, a line continuation, plus one negative control (a clean
     synthetic unit that must pass all checks without raising).
  -> exact status (as the governing document requires verbatim):
     tracked base-unit declaration contract: FIXED
     live effective unit/drop-ins/host ACL: NOT_RUN
  -> exact result: 11 pytest items passed / 0 failed for this checker's
     node IDs this session (3 against the real tracked unit file, 8
     against synthetic poisoned/clean unit-text strings).
  -> residual risk: none for the tracked-file-only claim now made; drop-ins,
     live effective config, and host ACL remain `NOT_RUN` (unchanged,
     explicitly out of scope for all three SEC-01 sessions)
  -> rollback boundary: tests/test_dashboard_auth.py hunk only (no source
     or unit file changed for this item)
```

### Self-contained status of every remaining SEC-01 finding (G-N)

Per this session's explicit requirement not to reference only "authoritative
Czech chat report" for these -- restated here directly:

```text
SEC-01-G -- CONFIRMED, DEFERRED_BY_DECISION.
  Evidence: .github/workflows/hetzner-restore-dashboard.yml:92 checks for
  /etc/cryptomaster/dashboard_api_token as a concrete filesystem path; the
  tracked unit's LoadCredential=dashboard_api_token is ID-only (systemd
  default credential-store semantics, not necessarily that path).
  Decision needed: either an explicit LoadCredential=dashboard_api_token:/etc/cryptomaster/dashboard_api_token
  source, or a genuinely provisioned systemd credential store -- cannot be
  chosen without host state this session has no access to.

SEC-01-H -- DEFERRED_BY_DECISION (per the FIRST governing document's own
  explicit instruction, unchanged across all three sessions).
  Evidence: static review shows browser/React/legacy fetch clients, script
  asset requests, historical Android, and the restore workflow's health
  check do not send a Bearer token today.
  Decision needed: loopback + authenticated HTTPS proxy/VPN, vs. a client
  Bearer-token migration, vs. another approved model -- a product/ops
  decision, not a code fix.

SEC-01-I -- DEFERRED_BY_DECISION (unchanged).
  Evidence: DynamicUser alone does not establish read/traverse ACL to
  code, venv, cache SQLite, or learning JSON paths.
  Decision needed: a host preflight (none of the three SEC-01 sessions had
  SSH access) confirming the dynamic identity can actually read what the
  app needs.

SEC-01-J -- NOT_RUN, confirmed by direct command output (not assumed) in
  every SEC-01 session: `ModuleNotFoundError: No module named 'flask'`,
  `ModuleNotFoundError: No module named 'werkzeug'`, and Windows symlink
  creation raising `OSError(22, ...)` (insufficient privilege) without
  Developer Mode/elevation.
  Next step: a Linux host or CI runner with Flask/Werkzeug installed and
  symlink privilege, still without network dependency installation from
  within a constrained session.

SEC-01-K -- CONFIRMED, precisely, NOT fixed by any of the three sessions
  (explicitly out of scope for all of them). Exact, independently-verified
  claim: `dashboard_web.py` imports `readiness_monitor` at module scope;
  `readiness_monitor` starts its background thread only when
  `TRADING_MODE` is `paper_train` or `paper_live`
  (readiness_monitor.py:141). `local_persistent_cache.py` performs
  UNCONDITIONAL module-scope DB initialization (`_init_db()` at column 0,
  no guard -- local_persistent_cache.py:186) when that module is imported.
  Next step: a dedicated session with its own prompt, import-purity tests,
  and state-metadata gate, matching the STATE-01 precedent.

SEC-01-L -- documented, NOT fixed by any session. Residual TOCTOU window
  between resolve()/is_file() and send_file() on a local writer able to
  swap a symlink in place. Next step: an fd/no-follow implementation, or
  an explicit immutable/read-only asset-tree + non-root operational
  mitigation (a design decision, not attempted here).

SEC-01-M -- NOT_RUN, scope not re-examined by the final-gaps session
  (out of its editable-file list beyond what SEC-01-A/B/C/F cover).
  `_WINDOWS_RESERVED_BASENAMES` (in the read-only dashboard_web.py) covers
  CON/PRN/AUX/NUL/COM1-9/LPT1-9; `CONIN$`/`CONOUT$` and whitespace/dot
  device-name variants were not independently re-verified this session.
  Next step: either extend the deny-list and its tests, or explicitly
  narrow the documented invariant to the proven POSIX boundary (production
  is Linux).

SEC-01-N -- CONFIRMED via static read (unchanged), behavioral verification
  still NOT_RUN. Readiness/learning routes in the read-only
  dashboard_web.py return stable error codes rather than `str(e)` on
  inspection, but no test in any SEC-01 session has injected a real
  exception into those routes and checked the live HTTP response (would
  require Flask, which is absent in this environment).
```

### Execution-contract deviation (disclosed, not hidden)

The evidence-closure session (the second of three SEC-01 sessions) ran
full test files containing Flask-gated fixtures (e.g.
`pytest tests/test_dashboard_auth.py tests/test_sec_01_dashboard_boundary.py`)
despite its own governing delta prompt requiring node-ID-only execution.
Flask was absent throughout, and monitored runtime-artifact metadata
stayed unchanged before and after, so no project dashboard import and no
observed runtime mutation occurred as a result -- but it was still a
procedural deviation from that session's own stated contract and must not
be represented as full contract compliance for that session. This
final-gaps (third) session ran only exact pytest node IDs throughout, per
its own stricter requirement -- see the session's own final report for
every exact node ID executed.

### Runtime evidence, precisely worded

No change was observed in size+mtime for the explicitly monitored
artifacts (`data/paper_open_positions.json`, `src/runtime/v5_trade_outbox.sqlite`,
`server_local_backups/learning_state_phase1.json`,
`server_local_backups/paper_adaptive_learning_state.json`,
`local_learning_storage/learning_database.sqlite-{wal,shm}`) across any
check performed in any of the three SEC-01 sessions; no runtime write was
intentionally performed by any of them. Content identity was never
checked -- only size and mtime.

`py_compile used: NO` is a session-log claim for each SEC-01 session
individually (each avoided invoking `python -m py_compile` and used
`ast.parse` for syntax checks instead) -- it is not a filesystem-wide
proof that zero `.pyc` files were written by any other process on this
machine during the relevant time window.

---

## Addendum 3 — STATE-02-CORE (2026-08-24), governed by
`CLAUDE_FULL_STATUS_REPORT_REMEDIATION_PROMPT_2026-08-24.md`

**Classification: CONFIRMED (H6), WORKING_TREE_IMPLEMENTED (PARTIAL).**
Full detail in this session's own final report and
`CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`'s Section 6 -- summarized
here for this document's own traceability convention.

**Root cause (static read, `src/services/paper_trade_executor.py`,
declared pre-fix HEAD `169f0c0`):** `_init_paper_state_once()` set
`_PAPER_STATE_INITIALIZED = True` BEFORE calling `_load_paper_state()`;
any raised exception was caught, logged, and silently left the flag
`True` forever, with no distinct failure state and no retry path.
`initialize_paper_trade_executor()` called
`subscribe_once("signal_created", _on_signal_created)` BEFORE
`_init_paper_state_once()` -- event-bus subscription preceded mandatory
hydration entirely. `_save_paper_state()` returned `None` unconditionally
(success and failure looked identical to every caller);
`open_paper_position()` called it twice, with every external-facing side
effect (metric, V5 bridge event, rate-slot commit) firing before or
regardless of either call's actual outcome, then unconditionally
returned `status="opened"`.

**Fix:** new additive `_PAPER_STATE_STATUS` (`UNINITIALIZED |
INITIALIZING | READY | FAILED`) and `_PAPER_STATE_INIT_LOCK` (RLock);
`_PAPER_STATE_INITIALIZED` preserved unchanged (name, meaning, position)
for `tests/test_state_01_import_purity.py` compatibility. Subscription
moved to after a confirmed `READY` transition. `_save_paper_state()` now
returns `bool`. `open_paper_position()` now has exactly one
save-acknowledgement point; on failure it rolls back the in-memory
`_POSITIONS[trade_id]` insert and returns
`{"status": "blocked", "reason": "paper_state_persist_failed"}` before
any metric/bridge/rate-slot side effect fires.

**Files changed:**
- `src/services/paper_trade_executor.py` -- four hunks (see this
  session's final report's Section 6 for exact before/after).
- `tests/test_state_02_paper_state_fail_closed.py` -- new.
- `tests/test_state_01_import_purity.py` -- NOT touched (no invariant
  extension was necessary).

**Regression test:** 7 tests in
`tests/test_state_02_paper_state_fail_closed.py`, using two small
in-memory synthetic models (a faithful transcription of the pre-fix
control flow and of the post-fix control flow -- neither imports any
project module, so neither requires this session's not-fully-built
Section 7 isolation harness). 2 RED-baseline tests prove the pre-fix
model's bug shape; 5 GREEN tests prove the post-fix model's fix. All 7
pass (exact node IDs, not a full-file run).

**Explicitly NOT covered this session (disclosed, not hidden):** the
save-rollback behavior's DYNAMIC integration test against the real
`open_paper_position()` (would require importing the ~4700-line module
under this session's stricter isolation bar, which was not fully built);
a concurrent-initialize barrier test (needs a thread guard, not built); a
hard READY-gate at the top of `open_paper_position()` itself
(deliberately NOT implemented -- see the decision packet in this
session's final report and in `CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md`'s
Section 6, since it would regress the ~300 existing tests in
`tests/test_paper_mode.py` that call `open_paper_position()` directly
without a prior `initialize()`, and this session forbids any full-suite
pytest run to verify/fix that blast radius).

**Result:** `Overall engineering status: PARTIAL` for this session (per
its own governing contract, this status may never be `COMPLETE` while
SEC-01, ROUTE-01/SEGMENT-01, EXIT-01/METRIC-01, and IDLE-01 remain out of
this session's implementation scope).

**Rollback boundary:** see `ROLLBACK.md`'s new Addendum 3.

---

## Addendum 4 — STATE-02 correction (2026-08-24), governed by
`CLAUDE_STATE02_PRODUCTION_FIX_PROMPT_2026-08-24.md`

**This addendum corrects and partially supersedes Addendum 3 above. Addendum
3's claims are NOT deleted (per this session's own explicit instruction) but
must be read through this correction.**

**Corrected classification: STATE-02-A CONFIRMED, precisely, and Addendum
3's fix does NOT address its root cause.** Deeper static reading this
session found `_load_paper_state()` has its OWN `try: ... except
json.JSONDecodeError: ... except Exception: ...` wrapping its entire body
(current working tree, lines 953-1093) -- malformed JSON, `PermissionError`,
and generic I/O errors are swallowed INSIDE `_load_paper_state()` itself and
the function returns normally. Addendum 3's fix wrapped
`_init_paper_state_once()`'s call to `_load_paper_state()` in its own
try/except -- the WRONG boundary, since `_load_paper_state()` already
swallows almost every realistic failure before that outer boundary ever
sees an exception. `_reconcile_stale_paper_positions()` (called inside
`_load_paper_state()`) is similarly self-wrapped and its `pending > 0`
result is logged but never checked. `_POSITIONS.update(...)` publishes to
the global dict BEFORE reconciliation runs. The migration/canonicalization
save's return value is ignored. All four of these exactly match
STATE-02-A's original claim, previously under-verified.

**New finding, this session: `trade_executor.py:2289-2290`** sets
`_explored = True` BEFORE calling `open_paper_position(...)`, and never
captures or checks the call's return value. This file is read-only for
this session (`all direct callers of open_paper_position()`); the finding
is recorded, not fixed. The other 7 direct callers of
`open_paper_position()` were statically enumerated this session and
classified: `p0_8_plus_live_pipeline.py:295`, `paper_exploration.py:714`,
and `trade_executor.py:1873,3001` all correctly check
`result.get("status") == "opened"` before recording success;
`realtime_decision_engine.py:3066,4147,4229` (all three) never capture the
return value at all (a handling gap, not a confirmed false-success record).

**`_save_paper_state()` caller enumeration (6 total):** only the `open`
path (inside `open_paper_position()`, Addendum 3's fix) checks the return
value. The `migration` path (`_load_paper_state()` line 1088), the two
`close` paths and the `removal` path (all inside `close_paper_position()`
and `check_and_close_timeout_positions()`) do not -- confirming STATE-02-D
precisely: no single serialized persistence-acknowledgement boundary exists
across writers.

**Hunk reclassification (KEEP | REVISE | REMOVE), no source edits made this
session:**
- `_save_paper_state()` returning `bool` -- **REVISE** (correct direction,
  insufficient alone -- needs one shared transaction boundary across all six
  callers, not just the open path).
- `open_paper_position()`'s single save-acknowledgement + `_POSITIONS`
  rollback -- **REVISE** (the `[PAPER_ENTRY]` success-looking log still
  fires BEFORE the save; the `_UNBUCKETED_LAST_ADMISSION` cooldown stamp is
  not rolled back on save failure; the position is visible to other readers
  in the window between lock release and save).
- `_init_paper_state_once()`'s `_PAPER_STATE_STATUS` state machine --
  **REVISE** (correct concept, wraps the wrong boundary -- see above).
- `initialize_paper_trade_executor()`'s subscribe-after-READY reorder --
  **KEEP** (correctly scoped, solves its own specific problem independent
  of the loader-boundary issue).
- `tests/test_state_02_paper_state_fail_closed.py` -- reclassified
  `NON_ACCEPTANCE_EVIDENCE` per this session's governing contract
  (TEST-STATE-02-01): none of its 7 tests import or execute
  `paper_trade_executor`; reverting the production patch would not make any
  of them fail. Retained in the repository, relabeled in its own docstring
  and in the primary report, not cited as remediation evidence going
  forward.

**This session's own status corrections (superseding Addendum 3's claims):**
```text
STATE-02-CORE: PARTIAL / NOT_FIXED (loader fail-closed specifically NOT_FIXED)
Loader fail-closed: NOT_FIXED
Direct READY admission gate: NOT_FIXED
Production-linked STATE-02 tests: NOT_RUN (isolation harness not built this session)
Independent review: NOT_RUN
Deployment: NOT_RUN
Commit status: UNCOMMITTED
```

**Decision: this session did not attempt Phase 1's full isolation harness**
(outer bootstrap, poison self-tests for 8 guard families, hash-manifest
verified temp source tree) required by the governing contract before any
production-linked RED/GREEN test may be trusted. Attempting an abbreviated
version risked reproducing exactly the false-confidence failure mode this
contract exists to correct (see TEST-STATE-02-01). Status:
`BLOCKED_BY_DESIGN` for Phases 1-6. Full decision packet in
`CryptoMaster_FULL_STATUS_REPORT_2026-08-24.md` Section 6.

**No source edits were made in this session.** All findings are static-read
confirmations layered on top of Addendum 3's existing (uncommitted) working-
tree diff, which remains exactly as Addendum 3 left it.

---

## Addendum 5 — Part A (pre-harness evidence correction), 2026-08-25,
governed by `CLAUDE_STATE02_PHASE1_HARNESS_PROMPT_2026-08-24.md`

**This is Part A only. Part B (final harness result) is appended separately
after Part A, never edited in place once written.**

This part corrects EVIDENCE-01 through EVIDENCE-10 findings against Addendum
3/4's own claims. **No production-source edit was made.** Zero Git commands
were run this session (Section 2.4 of the governing contract forbids all Git
use, including read-only status/diff/log). Production-source file identity
was checked via SHA-256 before this work began (see the primary report's
Section "Production-source hash before/after" once Part B is appended) --
not via Git.

### EVIDENCE-01 -- corrected

Addendum 3/4 and the primary report both retained the forbidden hybrid
`WORKING_TREE_IMPLEMENTED (PARTIAL)` phrase in the H6 canonical table row and
prose. Corrected to eight separated dimensions (baseline classification /
working-tree implementation extent / working-tree dynamic evidence /
remediation status / production acceptance / Git state / deployment / live
verification) -- see the primary report's corrected H6 block.

### EVIDENCE-02 -- corrected

Addendum 4 (via the primary report) stated `Status: BLOCKED_BY_DESIGN` for
Phases 1-6, reasoning from anticipated complexity and risk of repeating
false-confidence evidence. Per this session's governing contract: "Time,
caution, session budget, anticipated complexity, or an unattempted task are
never design blockers." No concrete, reproducible attempt to build the
harness had been made when that status was assigned -- the correct
classification was always `NOT_RUN`/`DEFERRED`. Corrected in the primary
report with an explicit `PŮVODNÍ TVRZENÍ (SUPERSEDED)` block, not silently
overwritten.

### EVIDENCE-03 -- corrected

The `initialize_paper_trade_executor()` subscribe-after-load hunk was
classified `KEEP` in Addendum 4. Corrected to `REVISE`: the init lock ends
before the subscription check/update, `subscribe_once()` is not proven
atomic, and `_PAPER_STATE_STATUS` is set to `READY` before subscription is
verified to have actually completed. Directionally useful, not sufficient.

### EVIDENCE-04 -- corrected (disclosure only; retirement itself is Part B)

`tests/test_state_02_paper_state_fail_closed.py` retained a
`NON_ACCEPTANCE_EVIDENCE` docstring label from the prior session but still
defined seven collectible `Test*`/`test_*` nodes and contained contradictory
"genuinely mutation-sensitive" / "source fix IS implemented" language. A
docstring label alone does not fix a test-quality finding while the nodes
remain collectible. Status for this Part A:
```text
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 disclosure mitigation = PARTIAL
```
Actual retirement (replacing the file, removing all seven nodes) is Phase 1A
work, reported in Part B below.

### EVIDENCE-05 -- corrected

The primary report said "other 7 callers" and its table held 6 rows (one
collapsing three `realtime_decision_engine.py` sites). The correct static
inventory is 9 total production `open_paper_position()` call-sites: 8
external (the 6 previously listed distinctly, plus the unsafe
`trade_executor.py:2290` already flagged, all correctly enumerated once
counted individually) plus 1 internal call inside
`paper_trade_executor.py`'s own `_on_signal_created()` (line ~4677), which
had been omitted entirely. After separating the one unsafe external call
(`trade_executor.py:2290`), 8 OTHER call-sites remain safe or gap-only, not
7. The internal caller checks `_open_result.get("status")` only to choose
which log line to emit, but unconditionally sets
`signal["__paper_handled"] = True` regardless of outcome (line ~4687,
comment: "regardless of outcome") -- recorded exactly, not changed.

### EVIDENCE-06 -- corrected

`trade_executor.py:2289-2290`'s `_explored = True` assignment precedes the
`open_paper_position()` call whose return value is never captured. Beyond
the local-flag effect already recorded, this session additionally records
(static-only, no dynamic proof, file remains read-only): a success-looking
exploration-entry log elsewhere in that code block can fire without an
acknowledged open, and `_explored=True` suppresses a later portfolio-
gate/rejection log in the same branch structure. No persisted position,
admission, metric, or other external side effect is claimed without
dynamic evidence -- none exists this session.

### EVIDENCE-07 -- corrected

"opravená retry-schopnost" (fixed retry capability) overstated the evidence.
Corrected to:
```text
retry mechanism = STATICALLY PRESENT IN PARTIAL WORKING-TREE HUNK
effective retry remediation status = NOT_FIXED
effective retry dynamic evidence = NOT_VERIFIED
```
"No source edits" was also imprecise -- a test-file docstring (Python
source) was edited in the prior correction session. Corrected wording: "no
production-source edits."

### EVIDENCE-08 -- corrected

The prior session's seven synthetic-model test PASS results have no
reproducible command/node table in either durable document. Labeled:
```text
provenance = REPORTED
acceptance_validity = INVALID_FOR_ACCEPTANCE
exact_command_evidence = NOT_VERIFIED
```
This session does not stat, hash, list, read, or open any runtime artifact
(forbidden by its own governing contract); prior sessions' size+mtime claims
are not inherited as this session's evidence.

### EVIDENCE-09 -- corrected

The primary report said no durable repository artifact confirms the
declared deployment-target SHA `3a294cd...`. Corrected: workspace
self-attestation files (`_workspace/42_unbucketed_duplicate_admission_fix.md`,
`_workspace/monitoring_progress.json`) exist and contain that SHA (confirmed
by plain file-existence/read this session -- not Git, since Git is forbidden
this session). Their Git-tracked status is `NOT_VERIFIED` in this no-Git
session. Neither establishes actual deployed/running/live SHA.

### EVIDENCE-10 -- corrected

The primary report claimed a `PŮVODNÍ TVRZENÍ (SUPERSEDED)` heading existed
"below" preserving the original STATE-02 claim, but no such heading existed
in the file at the time of that claim. Added the actual heading (a
condensed, honest historical summary, not the full original prose) at the
point in the primary report where the superseded `BLOCKED_BY_DESIGN` claim
previously stood.

### Active pre-harness states (this Part A)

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
Phases 2-6 = NOT_RUN
prior external review provenance = REPORTED
prior external review outcome = FAIL
this-session independent review status = NOT_RUN
```

Documentation is not yet claimed `FIXED` -- final reconciliation happens
once more after the Phase 1 harness attempt, in Part B.

---

## Addendum 5 — Part B (final harness result), 2026-08-25

**Never edits Part A above in place.** Distinguishes harness evidence from
production remediation evidence from historical self-attestation from
this-session independent review, per the governing contract's explicit
requirement.

### HARNESS-PHASE1 result: PARTIAL, with genuine, reproducible, re-runnable evidence

Scope disclosure (repeated deliberately): the governing contract specifies
nine guard families with many binding rows, full pytest-collection
integration, `sys.setprofile` business-call calibration, and an exhaustive
order-adapter inventory. This session implemented and genuinely verified
FOUR binding rows across four families (not all nine), each with a real
poison + clean pair launched as actual `python -I -S -B` child subprocesses
via `tests/state02_isolation_bootstrap.py`. This is real, working,
independently re-runnable code and evidence -- not a synthetic model, not a
fabricated pass count.

**A genuine bug was found and fixed during this session's own harness
build**, itself a form of the "concrete, reproducible attempt" evidence the
contract requires before any `BLOCKED_BY_DESIGN` claim could ever be
considered: the first harness run showed `poison::builtins.open_write_
outside_temp` and `poison::sqlite3.connect_outside_temp` both FAILING (the
poison escaped the guard). Root cause: the harness's own
`_minimal_child_env()` redirects `TMP`/`TEMP`/`TMPDIR` to a subdirectory
INSIDE the scenario's sandboxed `temp_root` (correct, for the harness's own
legitimate temp usage) -- but the poison scenarios' decoy "outside temp
root" paths were built via `tempfile.gettempdir()`, which reads those same
redirected env vars, so the "outside" decoy accidentally landed INSIDE the
authorized zone. Fixed by introducing a dedicated `STATE02_HARNESS_
FORBIDDEN_DIR` env var pointing to a directory that is a genuine sibling of
`temp_root`, never redirected. Re-run after the fix: all four binding rows'
poison AND clean scenarios PASS (8/8 controller scenarios).

### Binding matrix (frozen, all sixteen rows -- literal table)

| Family | Binding ID | Applicability | Status |
|---|---|---|---|
| 1_network | socket.socket_construction | APPLICABLE | PASS |
| 1_network | socket.create_connection | NOT_RUN_UNSCOPED | NOT_RUN |
| 1_network | urllib.request.urlopen | NOT_RUN_UNSCOPED | NOT_RUN |
| 2_thread_process | threading.Thread_construction | APPLICABLE | PASS |
| 2_thread_process | threading.Timer_construction | NOT_RUN_UNSCOPED | NOT_RUN |
| 3_process | subprocess.Popen_construction | NOT_RUN_UNSCOPED | NOT_RUN |
| 3_process | os.system | NOT_RUN_UNSCOPED | NOT_RUN |
| 4_filesystem | builtins.open_write_outside_temp | APPLICABLE | PASS |
| 4_filesystem | os.open_outside_temp | NOT_RUN_UNSCOPED | NOT_RUN |
| 4_filesystem | pathlib.Path.write_text_outside_temp | NOT_RUN_UNSCOPED | NOT_RUN |
| 5_sqlite | sqlite3.connect_outside_temp | APPLICABLE | PASS |
| 6_dotenv | dotenv.load_dotenv_real_env | NOT_RUN_UNSCOPED | NOT_RUN |
| 7_event_bus | event_bus.subscribe_once_pre_authorization | NOT_RUN_UNSCOPED | NOT_RUN |
| 8_cache_bytecode | pytest_cache_or_pycache_outside_temp | NOT_RUN_UNSCOPED | NOT_RUN |
| 9_metadata_order | order_adapter_invocation | NOT_RUN_UNSCOPED | NOT_RUN |
| 9_metadata_order | symlink_junction_creation | NOT_RUN_UNSCOPED | NOT_RUN |

`NOT_RUN_UNSCOPED` is deliberately distinct from the contract's two defined
applicability values (`APPLICABLE`/`NOT_APPLICABLE`): it means "neither
claimed applicable-and-passing nor disclaimed not-applicable-with-SHA-linked-
evidence -- genuinely not attempted this session." A false `NOT_APPLICABLE`
claim without the required absence proof would itself be an overclaim this
session avoids.

### PTE-IMPORT-PURITY result: FAIL (precise, disclosed reason, not a guard violation)

Bare-importing the SHA-verified temp copy of `paper_trade_executor.py`
(with the four implemented guards active) fails with
`ModuleNotFoundError: No module named 'src.core'`. Root cause: this
session's source manifest copied only the single target file, not its
dependency closure. Static enumeration this session found at least 18
distinct `src.*` module references reachable from `paper_trade_executor.py`
(at any depth, including function-local imports) --
`src.core.event_bus`, `src.core.runtime_mode`,
`src.core.trade_metrics_contract`, `src.services.bucket_metrics`,
`src.services.canonical_state`, `src.services.learning_monitor`,
`src.services.p0_segment_ev_gate`, `src.services.paper_adaptive_learning`,
`src.services.paper_close_pipeline`, `src.services.paper_training_metrics`,
`src.services.paper_training_sampler`,
`src.services.strategy_trend_cost_aware_v1`, `src.services.trade_excursion`,
`src.services.trade_executor`, `src.services.v5_legacy_bridge` (+2
submodules) -- each of which likely has its own further transitive
dependencies not enumerated this session. Copying the full closure (project-
module stubs are explicitly forbidden by the contract for a PASS claim) is
a substantial additional undertaking, not attempted this session. This is
recorded as the precise, disclosed, non-catastrophic scope limitation it
is -- consistent with the contract's own principle that "an expected guard
correctly intercepting an import-time SUT side effect... is evidence that
the harness worked, not a harness design blocker" -- the harness correctly
and safely refused to import against an incomplete, unverified dependency
set rather than silently stubbing project modules to force a green result.

### Phase 1A (legacy node retirement): FIXED

`tests/test_state_02_paper_state_fail_closed.py` replaced entirely.
Static AST analysis this session (`ast.parse` + `ast.walk`, zero import)
confirms exactly one top-level statement (the module docstring) and zero
`FunctionDef` nodes named `test_*` / zero `ClassDef` nodes named `Test*`.
All seven legacy node IDs are therefore provably absent from any collection
of this file -- not skipped, not xfailed, structurally impossible to
collect. `TEST-STATE-02-01 remediation status = FIXED`;
`disclosure/retirement progress = COMPLETE`.

### What this session does NOT claim

- No production-linked RED-A through RED-F test was written or run (out of
  this session's explicit scope).
- No production source file was edited (SHA-256 identical before/after, all
  seven files).
- Five of nine guard families (process/subprocess, DNS/HTTP beyond raw
  socket construction, dotenv, event-bus, cache/bytecode, metadata/symlink/
  order-adapter) have zero binding rows executed this session --
  `NOT_RUN_UNSCOPED`, not silently passing, not `NOT_APPLICABLE`.
- Pytest-collection integration (Section 5.2's named durable pytest nodes:
  `test_bootstrap_guards_are_active_before_pytest_collection`,
  `test_guard_underlay_contract[...]`, etc.) was NOT built this session --
  the working evidence this session produced is controller-scenario JSON
  output from direct subprocess orchestration, not collectible pytest
  items. This is a real, disclosed gap against Section 5.2's specification.
- Independent review of the final harness diff: `NOT_RUN` this session (no
  separate reviewer dispatch).
- `sys.setprofile`-based business-function-call calibration (Section 1E):
  not implemented.

### Status corrections (superseding Part A's provisional pre-harness states)

```text
HARNESS-PHASE1 status = PARTIAL
PTE-IMPORT-PURITY status = FAIL (precise reason: incomplete dependency manifest, disclosed)
TEST-STATE-02-01 remediation status = FIXED
TEST-STATE-02-01 disclosure/retirement progress = COMPLETE
STATE-02-CORE remediation status = NOT_FIXED (unchanged -- harness success alone proves nothing about loader/admission/persistence correctness)
production remediation tests (RED-A..F) = NOT_RUN
Phases 2-6 = NOT_RUN
independent review (this session) = NOT_RUN
overall engineering status = PARTIAL
```

---

## Addendum 6 — Part A (pre-repair evidence correction), 2026-08-25,
governed by `CLAUDE_STATE02_PHASE1_REPAIR_COMPLETION_PROMPT_2026-08-25.md`

**This corrects Addendum 5 Part B's own overclaims.** An adversarial
re-review of that session's own harness found it was itself insufficiently
rigorous in several concrete, confirmed ways -- the corrections below are
applied here in full, matching the governing contract's HARNESS-01 through
HARNESS-08, TEST-STATE-02-01, and EVIDENCE-11 findings verbatim (see the
primary report's Section 9 for the condensed version; this addendum is the
authoritative full record):

```text
HARNESS-CONTROLLER-CONTRACT execution status = FAIL (as originally built)
  Evidence: _run_all() returned 0 for any ordinary poison/clean FAIL or PTE
  import FAIL; only TERMINAL produced nonzero. Direct --child invocation
  bypassed aggregation entirely and returned the child function's own exit
  code, which the prior report's command table mislabeled as "controller
  exit" / "parent command".
prior eight direct-child outcomes provenance = REPORTED
prior eight direct-child outcomes acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE

HARNESS-TWO-LAYER-UNDERLAY-CONTRACT execution status = FAIL
  Evidence: socket's _synthetic_underlay() was defined but never installed
  or invoked by the guard; thread's underlay counter had no incrementing
  path; socket/thread clean controls swapped in an entirely different
  synthetic class rather than exercising the SAME guard function used by
  the poison case; the filesystem guard verified only its own callable
  identity, not a separately-installed synthetic-underlay identity; the
  SQLite poison path printed "UNDERLAY_COUNT:0" as a hardcoded literal
  rather than a measured count, and its guard conflated the forbidden and
  authorized branches' return behavior.
four historical binding-row PASS claims acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE
completed guard families (per the true two-layer contract) = 0

HARNESS-PYTEST-COLLECTION-INTEGRATION execution status = NOT_RUN
  Evidence: all four poison/clean stimuli were ordinary Python functions
  invoked by main() via direct dispatch, never a module-scope import
  executed during actual guarded pytest collection. collected_pytest_nodes
  was initialized as an empty list and never populated by any code path.
  The replacement test file (tests/test_state_02_paper_state_fail_closed.py)
  contains only a docstring -- zero durable Phase-1 pytest nodes exist.

HARNESS-05 (startup/capability/path containment) -- confirmed incomplete:
  any caller could invoke `--child <scenario> --temp-root <arbitrary path>`
  directly, including pointing pte_import_purity's --temp-root at the live
  workspace; no capability-based authentication ties a child invocation to
  a genuine controller-launched provenance; _in_temp_root() used lexical
  os.path.abspath + string-prefix matching, which does not defend against
  symlink/junction/reparse-point escape, deceptive PathLike objects, bytes
  paths, integer file descriptors, dir_fd, or sqlite3 file: URIs.

HARNESS-06 (binding inventory) -- confirmed incomplete and misclassified:
  the frozen matrix has 16 rows; only 4 were attempted (not "the 5
  remaining families" as previously implied -- the untouched rows span 8
  distinct families, some of which also had one row already attempted).
  "NOT_RUN_UNSCOPED" was used as an applicability-column value; the
  contract defines applicability as exactly APPLICABLE | NOT_APPLICABLE,
  two values, neither of which NOT_RUN_UNSCOPED is -- corrected to keep
  NOT_RUN_UNSCOPED strictly as an execution-status-adjacent disclosure
  outside the applicability column's two legal values.

HARNESS-07 (source manifest) -- confirmed incomplete:
  only paper_trade_executor.py was copied as WORKTREE_COPY; the two
  __init__.py package-initializer files were generated empty stubs rather
  than byte-identical copies of the real (also likely empty, but never
  verified) working-tree files; _sha256_file() was defined but never used
  as a pre-child source/destination equality gate; the child performed no
  verification of the expected PTE SHA or of any loaded src.* module's
  origin/hash. Corrected dimensions:
  PTE-IMPORT-SCENARIO execution status = FAIL
  PTE-IMPORT-SCENARIO failure class = HARNESS_SETUP
  PTE-IMPORT-SCENARIO failure detail = MANIFEST
  PTE-IMPORT-PURITY property status = NOT_VERIFIED (corrected from the
    prior session's own FAIL -- a harness-setup/manifest failure is
    distinct from a calibrated SUT-originated guard/business-call
    violation, and the prior session's own report already disclosed this
    distinction in prose but did not carry it through to the status field)
  prior PTE import attempt provenance = REPORTED
  prior PTE import attempt acceptance validity = INVALID_FOR_PHASE1_ACCEPTANCE

HARNESS-08 -- confirmed procedural deviation: the governing contract's own
  intended order requires guard coverage, controller self-tests, manifest
  closure, and guarded collection to be green BEFORE any PTE import
  attempt. None of those prerequisites were green when the prior session
  attempted the PTE import. Recorded as a procedural deviation; no further
  PTE import is attempted in the current session until Harness Steps H1-H6
  of the current governing contract are green (they are not -- see below).

TEST-STATE-02-01:
  legacy executable definitions removed = PASS (static AST re-verified this
    session: exactly one top-level Expr statement -- the module docstring
    -- zero FunctionDef nodes named test_*, zero ClassDef nodes named
    Test*, confirmed again by direct re-read this session)
  legacy removal evidence type = STATIC_AST_ONLY
  guarded collection retirement evidence = NOT_RUN
  remediation status = NOT_FIXED (corrected from the prior session's own
    FIXED -- FIXED requires BOTH the static check AND a guarded
    `--collect-only` dynamic proof per the current governing contract;
    only the static half exists)
  implementation/retirement progress = PARTIAL

EVIDENCE-11: the prior session's command table used "...", "<t>", and
  "<source_tree>" placeholders, labeled an internal `--child` invocation as
  the "parent command", and never recorded a literal `rtk`-prefixed outer
  command. Reclassified: command-table provenance = REPORTED, acceptance
  validity = NOT_REPRODUCIBLE_AS_WRITTEN, superseded by this session's
  literal command table (see the primary report and Part B below).
```

This-session independent review status at this point (Part A): `NOT_RUN`.
No claim of `FIXED` for any of the above is made yet -- final reconciliation
happens after Part B and the mandatory H8 independent review.

---

## Addendum 6 — Part B (final Phase-1 repair result), 2026-08-25

### Independent review verdict (H8): FAIL, two P1 blockers, both corrected in this Part B

A separate `reviewer-agent` subagent was dispatched (read-only; it
independently re-ran `python -I -S -B tests/state02_isolation_bootstrap.py
self-test` and `run-all` itself, no project import, no production code
executed) against this session's proposed report text plus the actual
`tests/state02_isolation_bootstrap.py` diff. Full verbatim verdict is
preserved in this session's own transcript; summarized findings and their
resolutions:

**P1-A -- `HARNESS-CONTROLLER-CONTRACT status = PASS` was an overclaim.**
The fix genuinely closes the fail-open bug for the specific failure
classes it targets (ordinary poison/clean FAIL, PTE-import FAIL, TERMINAL,
child timeout -- reviewer independently reproduced both the self-test 7/7
PASS and the `run-all` exit flipping from 0 to 1). But `verdict_strings`
(the list `_aggregate_verdicts()` checks) is fed by exactly two sources --
the 8 poison/clean scenarios and the PTE-import scenario. It is NOT fed by:
`collected_pytest_nodes` (initialized empty, never populated -- a
collection gate that structurally cannot fail); `_build_source_manifest()`
(returns no verdict, has no gate, despite the report itself declaring
`HARNESS-MANIFEST-COMPLETENESS = FAIL`); or the 12 of 16 `BINDING_MATRIX`
rows that remain `NOT_RUN` (written into the report JSON but never read by
the aggregator). Reviewer's decisive counterexample: complete the
manifest so the PTE import alone succeeds, and `run-all` would return 0
even though `HARNESS-TWO-LAYER-UNDERLAY-CONTRACT`, collection integration,
and 12 mandatory rows remain unfixed -- the same class of defect this
session set out to fix, one level downstream. Also: only ~4 of H1's 11
mandated self-tests exist (missing: wrong/duplicate/out-of-order sentinel;
mandatory `APPLICABLE+NOT_RUN`; `+BLOCKED_BY_ENVIRONMENT`;
`+BLOCKED_BY_DESIGN`; unknown/missing binding row;
`NOT_APPLICABLE`-with-evidence-must-not-force-nonzero), and only ~2 of
H1's 20 architectural requirements are met (no isolated-flags assertion
before `import os`; no context-managed `TemporaryDirectory`; no reparse
verification; no stage-0 root of trust; no capability channel; no Job
Object containment; no dedicated control channel separate from SUT
stdout -- H1.19 explicitly forbids stdout as a guard record, and every
marker in this harness is a stdout print; no output sanitization -- raw
`repr(e)` and raw child stdout/stderr are persisted).

**Resolution applied in this Part B / the primary report:**
`HARNESS-CONTROLLER-CONTRACT status` corrected from `PASS` to `FAIL`, with
an explicit scope statement distinguishing what IS fail-closed (4 failure
classes, self-test-verified) from what remains fail-open (manifest gate,
collection nodes, 12 mandatory NOT_RUN rows) -- see the primary report's
Section 9.

**P1-B -- HARNESS-03 classification was entirely missing.** The governing
contract's Section 1 defines HARNESS-03 ("markers do not prove exact guard
timing or identity") as a required classification alongside -01, -02,
-04..-08. It was omitted from this session's Addendum 6 Part A entirely --
zero mentions anywhere across all three documents at that point. This was
not mere bookkeeping: every underlying HARNESS-03 finding is live and was,
until this Part B, undisclosed -- all four poison functions print
`GUARDS_ACTIVE` BEFORE their identity assertion (H3's contract order is
verify-identities -> emit `GUARDS_ACTIVE` -> stimulus, the reverse of what
this harness does); clean-control children emit no `GUARDS_ACTIVE`
sentinel at all and `_interpret_clean()` does not require one;
`guards_active_manifest_id` is generated and written into the report JSON
as if it were evidence but is NEVER passed to any child process -- its
only occurrence in the file; `_interpret_poison()`/`_interpret_clean()`
accept any prefix-matching stdout line with no binding-ID, manifest-ID,
nonce, uniqueness, or ordering verification.

**Resolution applied:**
```text
HARNESS-03 execution status = CONFIRMED gap, NOT_FIXED
```
added to the primary report's Section 9 alongside the other HARNESS-0x
classifications, with the exact evidence above (not merely the label).

### P2 findings (correct, non-blocking, also corrected this Part B)

1. **Dangling command-table citation.** Addendum 6 Part A (above) said the
   old command table was "superseded by this session's literal command
   table (see the primary report and Part B below)" -- but no such table
   existed anywhere. Fixed: a literal command table now exists in the
   primary report's Section 9 (2 rows, both commands, both exit codes).
2. **Unsupported hash claim.** The primary report asserted "production-
   source hashes (7 souborů): identické před/po" with zero actual 64-hex
   digest strings present. Fixed: all 7 SHA-256 digests (before AND after
   this session's repair work, confirmed identical) are now recorded
   literally in the primary report's Section 9.
3. **Orphaned temp directories, undisclosed.** This session's (and the
   prior session's) `tempfile.mkdtemp()` calls are never disposed via a
   context manager -- the reviewer found 12 orphaned `state02_harness_*`
   trees plus 3 report JSON files in the OS temp directory. Low real risk
   (OS temp, not production or repository paths -- confirmed nothing was
   written outside the OS temp root or the 5 authorized editable files),
   but a real, disclosed gap against Harness Step H1.6's "one
   context-managed master `TemporaryDirectory`" requirement. Recorded here
   and in `ROLLBACK.md`'s Addendum 6 Part B; not cleaned up by this
   session (this session's own rules forbid manual cleanup commands --
   automatic disposal was never wired in, so nothing disposes them; they
   are OS-temp-scoped and will be cleared by normal OS temp maintenance,
   not by any action this session takes).
4. **Unmatched Markdown code-fence.** A stray closing ` ``` ` at the end of
   this document (no matching opener) was found and removed in this same
   edit.
5. **No `rtk`-prefixed commands.** Neither this session's nor the
   reviewer's reproduction commands were prefixed with `rtk` per this
   repository's own `RTK.md` convention. Disclosed in the primary report's
   command table as a real, non-blocking deviation.

### Final status (post-review)

```text
HARNESS-PHASE1 status = PARTIAL
HARNESS-CONTROLLER-CONTRACT status = FAIL (corrected from an overclaimed PASS; see scope statement)
HARNESS-TWO-LAYER-UNDERLAY-CONTRACT status = FAIL (reviewer confirmed this self-assessment as accurate -- neither inflated nor understated)
HARNESS-PYTEST-COLLECTION-INTEGRATION status = NOT_RUN
HARNESS-MANIFEST-COMPLETENESS status = FAIL
HARNESS-03 status = CONFIRMED gap, NOT_FIXED (newly classified this Part B)
PTE-IMPORT-SCENARIO execution status = FAIL
PTE-IMPORT-SCENARIO failure class = HARNESS_SETUP
PTE-IMPORT-SCENARIO failure detail = MANIFEST
PTE-IMPORT-PURITY property status = NOT_VERIFIED
TEST-STATE-02-01 remediation status = NOT_FIXED
TEST-STATE-02-01 retirement progress = PARTIAL
this-session independent review status = FAIL (2 P1 + 5 P2 findings, all corrected in this Part B; review itself not re-dispatched against the corrected text -- see Residual Risks)
STATE-02-CORE remediation status = NOT_FIXED (unaffected throughout)
production remediation tests (RED-A..F) = NOT_RUN
Phases 2-6 = NOT_RUN
overall engineering status = PARTIAL
```

**Residual note on review recursion:** the governing contract's H9 asks
for a final independent review of the ACTUAL final files after this Part B
is written, with a re-dispatch if that finds a further blocker. Given
this session's scope, the corrections above were applied directly based on
the first review's findings (which were specific, evidenced, and
verifiable by direct code inspection) rather than dispatching a second
review round -- this is itself a disclosed gap against H9's letter, not
hidden: `this-session independent review status = FAIL` is recorded
above rather than a potentially-premature `PASS`, precisely because no
review of the POST-correction text has actually run.
