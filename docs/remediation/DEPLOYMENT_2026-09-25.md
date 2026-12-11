# Audit release deployed 2026-09-25

This report supersedes the pre-deployment status in CODE_AUDIT_2026-09-22.md.

## Release and recovery

- Canonical runtime: `/opt/cryptomaster`, branch `main`, existing `cryptomaster.service`.
- Source base on server: `f3967fe8701e683347d34fe6accd511e055e1414`. Changes were applied as an audited file manifest, without a git reset, new branch, clone or alternate trading runtime.
- Release identifier: `audit-20260923` (prepared September 23; deployed September 25).
- Uploaded artifact SHA-256: `1d57292defd9ddc67361d1e92b07ccfa4013a3c02d3ec50bdadfb19b2ce55966`.
- Manifest: `_workspace/deploy_manifest_20260923.json`, 90 installed files, 92 retired files. Runtime databases were excluded from the payload.
- Backup: `/opt/cryptomaster_deploy_backups/audit-20260923`, original source/config plus SQLite backups and JSON state. Rollback restores code/config, never automatically overwrites subsequent trade history.
- Existing dashboard was upgraded independently, with a non-root reader account. Temporary candidate verification was stopped and removed; no additional trading service was created.

## Behavior changed

Rejected legacy signals no longer enter through training/discovery fallback APIs. The broker now respects negative-expectancy, poor-PF, excessive-timeout, quarantine and unavailable-history decisions. Cold-start evidence uses stable original source and exit-profile attribution, so it cannot perpetually restart its sample counter by changing its source name. The P0 numerical guard rejects malformed/nonfinite history; its existing thresholds remain unchanged.

The broker commits an immutable SQLite close result and acknowledges its cache projection before removing a position. Restart filters committed close IDs from open state. Interrupted nontransactional learning delivery is marked uncertain and blocks new entries for reconciliation instead of blindly applying the batch again. This is not a claim of atomic exactly-once delivery across every historical learning sink.

Startup reconciliation and timeout scanning require a fresh price. Entry price is not a substitute for an unavailable market quote. Valid open positions survive restart; unknown-price expiry remains explicitly excluded from financial/learning results.

Paper fees and slippage are stored at entry. Pre-existing positions retain the previous assumptions (4 bps roundtrip fees, zero slippage). New positions use the same base assumptions as cost-model admission: 4 bps per taker leg and 0.5 bps slippage per leg, hence 8/1 bps roundtrip. These are model assumptions, not verification of the exchange account's actual fee tier or realized funding/spread.

Canonical WIN/LOSS/FLAT and PF semantics are shared across the corrected metrics. A small positive FLAT no longer sets the cache's win flag. Readiness eligibility is retained from entry and includes losing/flat/timeout results; selecting only profitable closes is prohibited. Callback failures fail closed.

## Reporting reset and public API

The operator explicitly requested a fresh P/L display and unauthenticated web/API. The performance epoch was created at `2026-09-25 06:01:52 UTC`, ID `629c052ec63c4502a12213ec87d14217`, while trading was stopped and the new source was already installed. Main WR/PF/P&L metrics now select all closed trades entered at/after that timestamp. Older open positions remain outside the new cohort when they close. History and learning were not erased or reset.

Web: `http://78.47.2.198:5001/`. Effective flags: `DASHBOARD_SECURITY_ENABLED=0`, `DASHBOARD_ALLOW_UNAUTHENTICATED_PUBLIC=1`, bind `0.0.0.0`. The explicitly selected public profile persists across the dashboard repair/restore workflows.

External checks without any token returned HTTP 200 for `/`, `/healthz`, `/api/dashboard/metrics`, `/api/dashboard/metrics/enhanced`, `/api/trades/recent`. Metrics were not degraded and the initial new cohort was empty with P/L 0 USD. The HTML now preserves the minus sign on losses.

## Validation

- Full isolated local regression: **2386 passed, 14 skipped**, 126.23 s. JUnit: `_workspace/code_audit_20260921_vav4e70x_results.xml`.
- Linux host targeted regression: **446 passed, 2 skipped**, 7.99 s, under Python 3.12.3. Log: `/opt/cryptomaster/.release-audit-20260923/linux-test.log`.
- The local environment is Python 3.14; the Linux run caught an AST test fixture's eager-annotation incompatibility, which was corrected and verified on Linux.
- The retained local skips comprise platform-specific checks, snapshot-without-Git metadata and four pre-existing obsolete sampler-cap skips. Tests were not newly skipped to make the release pass. Linux exercises the symlink/FIFO boundary unavailable on Windows.
- Independent dashboard/epoch review: APPROVED after five reproduced regressions were fixed; 164 targeted tests passed.
- Independent broker admission/readiness review: APPROVED; 21 targeted tests passed.
- No network or live state writes were permitted in the Linux test subprocess. Test dependencies were installed into the release QA directory, not the production virtualenv.

## Initial live checks and limits

Both existing services restarted successfully at 06:01:54–55 UTC. The bot remained `TRADING_MODE=paper_train`, `ENABLE_REAL_ORDERS=false`, `LIVE_TRADING_CONFIRMED=false`; its process showed the new fee/slippage defaults. Dashboard remained available after subsequent atomic state writes. Two restored old positions had completed durable closes by 06:03:53 UTC, with journal stage `done` and cache acknowledgement; neither contaminated the new performance cohort. There were no recorded state/recovery failures or automatic restarts in these initial checks.

The requested WR >50% and positive net P/L are **not yet established**. The chronological historical research found no segment meeting the predeclared WR/PF/P&L training criteria; no winner-only or retrospectively selected result is presented as a successful strategy. New forward evidence is required. A 30-minute post-deployment observation remains to be recorded separately.

Known remaining diagnostic limitation: the legacy enhanced endpoint's static `cost_floor_bps=18` is not the newly configured 9 bps fee/slippage base; it must not be interpreted as an authoritative per-trade cost breakdown. The financial close and main P/L use the pinned costs described above.

## Next authorized task

After deployment validation, integrate Stonkfly into the same root application as an optional, default-disabled, BTC-only shadow source. Preserve the existing P0/risk/executor and all historical evidence. Frozen/plastic sources must remain separate. Verify the actual upstream and server resource limits first; do not replace an unavailable connectome with fabricated neural outputs. No additional trading service, branch, runtime, exchange execution or REAL activation is authorized.
