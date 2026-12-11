# Claude prompt — External audit Kolo 10: extended funding-carry history

## 0. Objective and terminal decision boundary

You are preparing the evidence packet for **External Audit Kolo 10** in:

`C:\Projects\CryptoMaster_srv`

The source package is:

`C:\Projects\CryptoMaster_srv\EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md`

Kolo 9 already delivered a **NO-GO** for building a delta-neutral perp-carry
paper simulator. Its only named evidence-changing follow-up is the missing
pre-2023 history, especially 2021–2022. This session is therefore a narrow
research/evidence run, not an infrastructure project and not a new trading
strategy.

The sole research question is:

> Does a fixed, pre-declared 2020 warmup + 2021–2022 evaluation materially
> change the thin-sample/regime-dependence finding under the existing funding-
> carry model, without changing parameters or selecting a favorable subset?

The session must not reverse Kolo 9's NO-GO merely because the extended sample
has a positive mean. A positive result can only update the thin-sample
dimension. Kolo 9's v3 realistic-fill market-neutrality failure, modest
true-capital yield, opportunity-cost concern, and unmet six-point evidence bar
remain independent blockers until separately re-established.

Maximum truthful outcome:

```text
research scope = EXTENDED_HISTORY_ONLY
REAL trading = ABSOLUTE_NO-GO
perp-carry paper infrastructure = NOT_AUTHORIZED_BY_THIS_SESSION
Kolo-9 NO-GO = PRESERVED unless a later auditor explicitly changes it
v3 extended execution evidence = NOT_RUN unless an unchanged, exact v3 path exists
```

## 1. Inherited Kolo 9 facts (reported, not silently re-verified)

Treat these as `REPORTED` values from commit `cef00a0` and the supplied package,
not as current live facts:

- v2 OOS 2025-01..2026-06: 67 coin-month fills, 15 monthly observations,
  raw positive-month rate about 0.733, effective monthly N about 7.8;
- v2 base/stress assumed 30/40 bp round-trip costs;
- v3 realistic per-leg execution: true deployed capital about 1.48× notional,
  base/conservative down-market coin-month net about −30/−102 bp, and true-
  capital yield materially below the v2 headline;
- concrete Binance VIP0+BNB fee check about 26–29 bp round trip, with the
  no-churn roll assumption load-bearing;
- split sweep decayed from roughly 34.9 bp to 18.5 bp and then an empty basket
  by 2026-Q2;
- Kolo 9's robustness scorecard passed six of seven checks but failed the
  pre-committed ≥200-fill bar;
- Kolo 9 verdict: do not build the perp-carry simulator now; observation-only
  data collection may continue; REAL remains absolute NO-GO.

Do not relabel any of these inherited values `VERIFIED` merely because a new
script run is successful. The new run must identify its own data, code, and
calculation provenance.

## 2. Scope and safety boundaries

### 2.1 Allowed research surface

Read-only source inputs:

- `scripts/research/funding_carry_v2.py`;
- `scripts/research/funding_carry_v3.py`;
- `scripts/research/funding_carry_robustness.py`;
- `RESEARCH_PIVOT_CHARTER.md`;
- `RESEARCH_FUNDING_CARRY_FINDINGS.md`;
- `RESEARCH_LONGHORIZON_FINDINGS.md`;
- `EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md`.

The only new durable artifact permitted is:

`EXTERNAL_AUDIT_K10_REPORT_2026-09-01.md`

If raw-data manifests or JSON are needed, keep them under one explicitly
named research cache directory:

`C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901`

This directory is research-only, never a runtime/data/backups/cache path, and
must not be confused with any trading artifact. Do not write elsewhere.

Do not edit any existing research script, production source, runtime module,
systemd/workflow/client file, or Kolo 9 package. Do not edit this prompt.

### 2.2 Prohibited actions

This session must not:

- place, simulate through, or prepare any real order/exchange action;
- use exchange authentication, private APIs, WebSocket trading channels, or
  any endpoint other than public historical data downloads explicitly present
  in the research scripts;
- deploy, install packages, alter environment-wide configuration, or contact
  production hosts;
- read or write `.env`, credentials, API keys, service-account files, runtime
  state, paper outbox, SQLite/WAL/SHM, backups, or learning stores;
- modify source code to make a test pass, tune thresholds, change symbols,
  costs, funding cutoff, capital model, dates, bootstrap method, or missing-data
  treatment;
- use existing caches without proving their provenance and exact run identity;
- mix current-session data with an old cache silently;
- delete or broadly clean files/directories;
- use Git reset/checkout/commit/push. Git read-only inspection is optional but
  any command must start with `rtk`; if Git is unavailable, report identity as
  `NOT_VERIFIED`;
- use shell redirection or ad-hoc writers to manufacture result files;
- claim that Kolo 9's live/deployed state or metrics were verified.

Public-data network use is allowed only for the exact allowlisted Binance
historical URLs already encoded in the scripts, with bounded timeouts and no
credentials. If network access is unavailable or any URL falls outside the
allowlist, stop the download portion and classify it `NOT_RUN` rather than
weakening the boundary.

### 2.3 Command discipline

- Read `C:\codex\RTK.md` first.
- Every shell command must begin with `rtk`.
- Use `python -I -S -B` where practical; never use `py_compile`.
- Do not run pytest or import application/production modules.
- Use a fresh, explicitly named research cache. Do not inspect or enumerate
  unrelated temp/runtime directories.
- Record exact literal command, CWD, exit code, cache path, and purpose.
- A failed download, missing dependency, malformed input, or incomplete month
  coverage is evidence of `NOT_RUN`/`INCOMPLETE_DATA`, not permission to infer
  zeros or proceed with a partial sample.

## 3. Fixed analytical contract

### 3.1 Instruments, symbols, dates, and costs

Use the exact seven symbols frozen in the current scripts:

```text
BTCUSDT ETHUSDT ADAUSDT BNBUSDT DOTUSDT SOLUSDT XRPUSDT
```

Use the existing model constants without modification:

- trailing funding filter `0.20 bp / 8h`;
- base and stress v2 costs exactly as defined in the script;
- the existing optimistic/base/conservative v3 cost scenarios only for the
  already-supported v3 current window;
- no new symbol, fee tier, leverage, margin buffer, or threshold.

Use these immutable windows:

```text
extended download/warmup: 2020-01 through 2022-12
extended evaluation:      2021-01 through 2022-12
current comparator:       the script's existing 2025-01 through 2026-06
```

2020 is warmup only. Do not report 2020 as an out-of-sample evaluation year;
the three-month causal funding filter requires prior data.

### 3.2 Model identity and v2/v3 separation

The existing `funding_carry_robustness.py` extended branch reuses v2's monthly
model. It is valid for an extended **v2-history robustness observation**, not
for claiming that v3's intra-month two-leg fill model was extended.

Report two separate dimensions:

```text
V2_EXTENDED_HISTORY = PASS|FAIL|NOT_RUN|INCOMPLETE_DATA
V3_EXTENDED_EXECUTION = PASS only with an exact unchanged v3 execution path;
                        otherwise NOT_RUN
```

Do not port v2 results into a v3 claim by prose. If extending v3 requires a
source edit or a new unreviewed model, do not do it; record the gap.

### 3.3 Data coverage and integrity

Before calculation, create a manifest for every requested symbol/instrument/
month containing:

- exact allowlisted URL;
- retrieval timestamp;
- HTTP/status outcome;
- byte count and SHA-256 of downloaded content;
- parsed row/bar count;
- earliest/latest timestamp;
- missing/duplicate/non-monotonic row diagnostics.

No missing month may be silently treated as empty funding, zero return, or a
flat basket. Distinguish:

```text
OBSERVED_ZERO_FUNDING
NO_ELIGIBLE_COIN
MISSING_DATA
PARSE_FAILURE
```

If required data for a symbol or month is incomplete, keep the row in the
coverage table and exclude it only under a pre-declared explicit rule. Report
the resulting denominator and classify the corresponding conclusion
`INCOMPLETE_DATA` if coverage cannot support the declared window.

### 3.4 Statistics and denominator contract

For the exact extended window and the current comparator, report all of:

- monthly observation count;
- coin-month fill count;
- positive-month win rate, with denominator explicitly stated;
- mean and median net bp per coin-month/month;
- PF and expectancy using the same definitions as the existing script;
- block-bootstrap CI with the existing block choices;
- lag-1 autocorrelation and effective N using the existing formula;
- net by calendar year;
- up/down-market split using the existing market proxy;
- per-symbol profit share;
- rich-basket and empty-basket occupancy;
- negative-funding regime behavior.

Do not substitute iid confidence intervals for the declared block bootstrap.
Do not call repeated coin-months independent when they share a funding-month
shock. State both raw N and effective N.

Apply the charter's six pre-committed checks without changing them:

```text
PF >= 1.20
expectancy >= 2 bp after declared cost
block-bootstrap CI lower bound > 0
>= 200 OOS fills
>= 2 positive calendar years
no symbol > 50% of profit
```

Show the check result separately for 2021–2022 and for any pooled view. A
pooled view must be labeled exploratory unless its pooling rule was declared
before seeing results. Do not use pooling to erase a failed standalone bar.

### 3.5 Pooled comparison rule

Produce exactly these views:

1. `EXTENDED_STANDALONE_2021_2022`: 2020 warmup, evaluation 2021–2022;
2. `CURRENT_COMPARATOR_2025_2026`: the unchanged existing window;
3. `POOLED_EXPLORATORY_2021_2026`: only if both windows have complete,
   compatible schemas and the script can combine them without parameter or
   look-ahead changes.

The pooled view must expose the boundary, regime labels, raw/effective N, and
the contribution of each subperiod. It cannot replace either standalone view.

## 4. Required execution order

### Phase 0 — static preflight

1. Read the Kolo 9 package and current source files listed in Section 2.1.
2. Record source SHA-256 digests and a source-line inventory for the three
   scripts and charter. This is research-source identity only, not Git/live
   identity.
3. Confirm `EXT_MONTHS` is exactly 2020-01..2022-12 and that evaluation starts
   2021-01.
4. Confirm URLs are limited to public Binance historical endpoints.
5. Confirm the cache directory is exactly
   `C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901` and contains no
   prior unmanifested run. If any condition fails, stop with `NOT_RUN`.

### Phase 1 — clean data acquisition

Use one clean cache run, no credentials, no production paths. If the existing
script is invoked, use its current code without editing it.

The only permitted research execution command is:

```text
rtk python -I -S -B scripts/research/funding_carry_robustness.py C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901
```

Do not pass a runtime or application cache. Do not redirect stdout through a
shell writer; capture bounded tool output and place only sanitized results in
the report. If this command downloads outside the allowlist, times out,
imports an application module, or writes outside the named cache, stop.

### Phase 2 — independent result checks

Without changing the research scripts:

- parse the emitted JSON/result object;
- verify every reported extended coverage count against the manifest;
- verify 2020 is warmup and 2021–2022 is the only extended evaluation;
- independently recompute simple identities from the emitted monthly/coin-
  month rows where available (counts, yearly sums, occupancy totals);
- verify `sum(year buckets) == declared total` for every reported metric;
- verify positive-month and fill denominators;
- verify the six checks are mapped to the exact charter thresholds;
- verify no missing-data row was converted to zero;
- verify no `repr(e)` or secret/path-bearing diagnostics enter the report.

If the script does not emit enough rows to independently check a number,
classify that number `REPORTED/NOT_VERIFIED`; do not reconstruct it from a
different model.

### Phase 3 — decision packet

Use this fixed decision matrix:

| Extended result | Required conclusion |
|---|---|
| missing/incomplete/failed download | Kolo 9 NO-GO preserved; history question NOT_RUN or INCOMPLETE_DATA |
| 2021–2022 fails CI/effective-N/regime checks | NO-GO reinforced; thin-sample concern remains or worsens |
| 2021–2022 positive but low effective N or concentrated regime | NO-GO preserved; thin-sample concern only partially eased |
| 2021–2022 clears history checks | only thin-sample dimension improves; v3 neutrality, true-capital magnitude, risk-free comparison, and infrastructure authorization remain unresolved; no GO |

There is no branch in this prompt that authorizes building a perp simulator or
enabling REAL trading. Q1 instrument-scope authorization and Q2 goal/risk-free
interpretation remain operator/auditor decisions, not inferred decisions.

## 5. Report contract

Create `EXTERNAL_AUDIT_K10_REPORT_2026-09-01.md` with these sections:

1. **Scope and inherited Kolo 9 verdict** — NO-GO preserved, REAL absolute
   NO-GO, history-only objective.
2. **Source identity** — exact source paths and SHA-256 values, with no claim
   about deployed/live code.
3. **Commands and environment** — exact RTK command, CWD, exit, Python flags,
   cache path, network allowlist, and any NOT_RUN reason.
4. **Download manifest and coverage** — every symbol/instrument/month,
   missing/duplicate diagnostics, denominators.
5. **EXTENDED_STANDALONE_2021_2022** — metrics and six-check mapping.
6. **CURRENT_COMPARATOR_2025_2026** — only if rerun with the unchanged model;
   otherwise inherited values remain REPORTED.
7. **POOLED_EXPLORATORY_2021_2026** — optional and never a replacement for
   standalone views.
8. **v2/v3 evidence separation** — explicitly mark v3 extended execution
   `NOT_RUN` unless proven by an unchanged exact path.
9. **Independent arithmetic checks** — formulas, denominators, identities,
   and any unverified values.
10. **Decision** — one of `NO-GO PRESERVED`, `NO-GO REINFORCED`, or
    `NO-GO PRESERVED — THIN-SAMPLE DIMENSION PARTIALLY UPDATED`.
11. **Limitations and residual risks** — basis granularity, fill assumptions,
    liquidation/margin model, opportunity cost, regime dependence, and no live
    verification.
12. **Exact command/evidence table** — no placeholders, no retroactive RTK.
13. **Counters and integrity** — orders/calls/writes/deployments, cache-only
    writes, and source/report ownership.

Use one value per status dimension:

```text
REPORTED
CURRENT_OBSERVED
PASS
FAIL
NOT_RUN
INCOMPLETE_DATA
NOT_VERIFIED
```

Never write `PASS` for a calculation whose raw data, denominator, or source
identity is missing. Never convert a synthetic arithmetic check into live
evidence.

## 6. Independent review

After the report draft is complete, obtain an independent read-only review of
the actual report and source manifest. The reviewer must verify:

- Kolo 9 NO-GO and REAL NO-GO were not weakened;
- extended dates, warmup, symbols, costs, and thresholds are unchanged;
- every number has a denominator and provenance;
- v2 results are not mislabeled v3;
- missing data is not treated as zero;
- the decision matrix is followed;
- exact commands are literal and RTK-prefixed;
- no production/runtime/credential path was touched.

If the reviewer finds an error, correct the report and rerun the review. Do
not claim final reconciliation until the post-correction review covers the
actual final bytes.

## 7. Definition of done

- [ ] Only the named research cache and new K10 report were written.
- [ ] No source script was edited.
- [ ] No production/application module was imported.
- [ ] No order, private exchange call, deployment, or runtime write occurred.
- [ ] Data URLs were allowlisted public historical endpoints only.
- [ ] Extended download is exactly 2020 warmup plus 2021–2022 evaluation.
- [ ] Coverage and missing data are explicit per symbol/instrument/month.
- [ ] Raw N and effective N are both reported.
- [ ] Block-bootstrap CI, regime split, occupancy, and six charter checks are
      reported without threshold changes.
- [ ] v2 extended history is not labeled v3 execution evidence.
- [ ] A pooled result, if present, does not replace standalone windows.
- [ ] Inherited Kolo 9 numbers remain `REPORTED` unless independently rerun.
- [ ] The conclusion is one of the three NO-GO-preserving outcomes.
- [ ] Exact RTK command/CWD/exit evidence is recorded without placeholders.
- [ ] Independent post-correction review covers the actual final report.

If any item is not met, stop at `PARTIAL`, `NOT_RUN`, or `INCOMPLETE_DATA` and
state the precise reason. Do not fill gaps with assumptions.

## 8. Required final response to the operator

Respond in Czech with:

1. overall Kolo 10 status;
2. exact data-coverage status;
3. standalone 2021–2022 result and effective N;
4. v2/v3 evidence separation;
5. whether Kolo 9 NO-GO changed (it must not change solely here);
6. exact commands, exits, cache-only writes, and review verdict;
7. residual decision packet for any future auditor/operator.

End with explicit counters. Use literal non-negative integers or
`NOT_VERIFIED`; never use `actual`, `expected`, or angle-bracket placeholders
as counter values. At minimum include:

```text
real orders initiated by this session = 0
private exchange calls initiated by this session = 0
public historical HTTP requests = NOT_VERIFIED
production writes initiated by this session = 0
deployment actions initiated by this session = 0
research-cache writes initiated by this session = NOT_VERIFIED
source-script edits initiated by this session = 0
runtime/data/SQLite/WAL/SHM writes initiated by this session = 0
runtime metadata/content identity = NOT_VERIFIED
```

Replace every angle-bracket phrase with a literal integer or
`NOT_VERIFIED` before returning the report. REAL trading remains absolute
NO-GO.
