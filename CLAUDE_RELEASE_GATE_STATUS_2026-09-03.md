# Release gate status — 2026-09-03

## Result

`NOT_READY_FOR_DEPLOYMENT`

Automatický read-only gate `tools/release_gate.py --json` nyní vrací
`ready=false` s důvody `protected_paths_dirty`,
`immutable_artifact_not_created` a `paper_smoke_evidence_not_attached`.
Gate neprovádí žádný Git zápis, copy, restart ani SSH deployment.

## Verified in working tree

- STATE-02 loader/direct-open/close/subscription targeted tests pass.
- RDE/trade-executor/P0.8 routing tests: `25 passed`, 1 deprecation warning.
- No REAL order path was enabled or invoked.
- Syntax and whitespace checks pass.

## Blocking conditions

- Working tree contains unrelated dirty production files and runtime artifacts.
- No immutable release commit/artifact exists for this change set.
- Host and workspace SHA differ; host tree is dirty.
- Live dashboard remains exposed on `0.0.0.0:5001` as root; public `http.server`
  remains on `0.0.0.0:8080`.
- Event-bus partial-registration rollback and full caller idempotence remain
  unverified.

## Deployment decision

Do not copy or restart from the current working tree. Deployment becomes
eligible only after an explicitly scoped artifact, rollback procedure, and
paper-only smoke window are available.
