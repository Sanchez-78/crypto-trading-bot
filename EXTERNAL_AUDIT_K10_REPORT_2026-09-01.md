# External Audit — Kolo 10: Extended funding-carry history (2020 warmup + 2021–2022)

**Evidence packet prepared:** 2026-09-01 (research run 08:46–09:07 local; manifest reconciliation,
second run, independent review and post-review corrections completed 2026-09-02 local).
**Scope:** `EXTENDED_HISTORY_ONLY`.
**Governing prompt:** `CLAUDE_EXTERNAL_AUDIT_KOLO10_PROMPT_2026-09-01.md`.
**Mode:** offline paper research on public historical data.
**REAL trading:** **ABSOLUTE NO-GO** (unchanged, independent of every result below).

> **Shrnutí česky (1 odstavec):** Rozšířená historie 2021–2022 byla stažena kompletně a
> spočítána beze změny modelu. Výsledek je silně pozitivní (mean +172,89 bp/měsíc, WR 0,875,
> block-bootstrap CI [+54,94; +326,00] bp), ale **efektivní N je 4,10 — HORŠÍ než 7,78
> v aktuálním okně**, 93,9 % zisku je v roce 2021 a fillů je 113 < 200. Kolo-9 NO-GO tedy
> **zůstává v platnosti**; mění se pouze dílčí rozměr „thin sample", a to jen částečně a
> nejednoznačně. v3 exekuční model NEBYL rozšířen (`NOT_RUN`).

---

## 1. Scope and inherited Kolo 9 verdict

Kolo 9 (`CryptoMaster_EXTERNAL_AUDIT_REPORT_v9.md`, commit `cef00a0`, 2026-08-24) delivered
**NO-GO** on building a delta-neutral perp-carry paper simulator. This session answers exactly one
narrow research question named by that verdict as its only evidence-changing follow-up:

> Does a fixed, pre-declared 2020 warmup + 2021–2022 evaluation materially change the
> thin-sample / regime-dependence finding under the **existing, unmodified** funding-carry model?

Terminal boundary honoured by this session:

```text
research scope                          = EXTENDED_HISTORY_ONLY
REAL trading                            = ABSOLUTE_NO-GO
perp-carry paper infrastructure         = NOT_AUTHORIZED_BY_THIS_SESSION
Kolo-9 NO-GO                            = PRESERVED
v3 extended execution evidence          = NOT_RUN
```

Kolo 9's blockers other than thin sample — (2) market-neutrality failing under v3 realistic per-leg
fills, (3) magnitude near/below risk-free on true deployed capital, (4) edge decaying to an empty
basket at the verdict date, and the unmet six-point evidence bar — are **not addressed by this
session and remain in force**. A positive extended sample can only update dimension (1).

### Inherited Kolo 9 values — status `REPORTED` (not re-verified here)

Carried from commit `cef00a0` and `EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md`. **Not** relabelled by
this session merely because a new run succeeded:

| Inherited item | Value | Status in this report |
|---|---|---|
| v3 true deployed capital | ~1.48× notional | `REPORTED` |
| v3 down-market coin-month net | −30 bp base / −102 bp conservative | `REPORTED` |
| v3 yield on true deployed capital | ~0.7–1.3 %/yr | `REPORTED` |
| Binance VIP0+BNB round trip | ~26–29 bp | `REPORTED` |
| Kolo 9 scorecard | 6 of 7 pass, ≥200-fill bar FAIL | `REPORTED` (independently reproduced, §6) |

---

## 2. Source identity

Research-source identity only. **No claim whatsoever is made about deployed or live code**, and no
production/runtime path was read or written.

| Path | SHA-256 (working tree, CRLF) | Lines | Last commit touching it |
|---|---|---|---|
| `scripts/research/funding_carry_v2.py` | `0c02e5ceb78ab3626cdf28f1b1578f154bf0c4ee895037fa981059cf90304be6` | 234 | `8c56c6c` 2026-07-22 |
| `scripts/research/funding_carry_v3.py` | `a112c64456a027caa8da73a9c243a13e9ad0bca704ac12da84c38f5a4eea2f70` | 406 | `cef00a0` 2026-08-24 |
| `scripts/research/funding_carry_robustness.py` | `02374e3ca7c50bf4fc752655acd0ac9ce345349a390f44c06b291497675d1f42` | 398 | `cef00a0` 2026-08-24 |
| `RESEARCH_PIVOT_CHARTER.md` | `a3edbcee035404f8b7c3312a06fd9faf79ee524765e6a535205597963079a61e` | 68 | `39820fb` 2026-07-19 |
| `RESEARCH_FUNDING_CARRY_FINDINGS.md` | `9645d6875b1b06edcc1189302145c992d3d89dbd74b16dc9c231c06c597260fa` | — | `8c56c6c` 2026-07-22 |
| `RESEARCH_LONGHORIZON_FINDINGS.md` | `2b386aea1a700ad3e295051429741b62ece47a4d969064e8a511e151e161fe25` | — | `0c98ffe` 2026-07-22 |
| `EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` | `4e652eb473d42cbb6d6d843835278fec0daaf97b34a0a2d5c74d89ccddd98226` | 1636 | `fe849d9` 2026-09-01 |

**Line-ending qualifier (important for anyone re-verifying).** The digests above are of the
**working-tree bytes, which use CRLF**. Git blobs for the same files are stored LF, so
`git show cef00a0:<path> | sha256sum` will **not** reproduce them. Content-identity to `cef00a0`
was confirmed by normalisation:

```text
funding_carry_robustness.py  working tree (CRLF) = 02374e3ca7c50bf4fc752655acd0ac9ce345349a390f44c06b291497675d1f42
                             LF-normalised       = c45c8171cd949d32c9ecfcb77447bbc5c578e500aa6167b1518f33cad20d4f2e
git show cef00a0:scripts/research/funding_carry_robustness.py | sha256sum
                                                 = c45c8171cd949d32c9ecfcb77447bbc5c578e500aa6167b1518f33cad20d4f2e   MATCH
```

**Model identity is materially strong:** both `funding_carry_v3.py` and
`funding_carry_robustness.py` were last modified in commit **`cef00a0`** — the exact commit Kolo 9
audited — and the robustness script's content is byte-identical to that commit after line-ending
normalisation. The model is unchanged since the NO-GO verdict.

The three script bodies embedded in `EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` carry the same
constants as the working-tree files (`EXT_MONTHS` 2020–2022 at package line 1286; v2 `MONTHS`
2023–2025+2026-H1 at 615; v3 `MONTHS` 2024-09.. at 870; `ext_start = (2021, 1)` /
`ext_end = (2022, 12)` at 1595–1596).

Both SHA-256 sets were taken **before** the first run and **after** the last run and are identical;
`git status --porcelain -- scripts/research/` was clean at both points. **Source-script edits by
this session = 0.**

### Phase 0 preflight results

| Preflight check | Result |
|---|---|
| `EXT_MONTHS` is exactly 2020-01..2022-12 | PASS (`funding_carry_robustness.py:54`) |
| Extended evaluation starts 2021-01 | PASS (`funding_carry_robustness.py:363`, `ext_start = (2021, 1)`) |
| Extended evaluation ends 2022-12 | PASS (`funding_carry_robustness.py:364`) |
| Symbols are exactly the frozen seven | PASS (`funding_carry_v2.py:36`) |
| Costs unmodified (base 30 / stress 40 bp) | PASS (`funding_carry_v2.py:41`) |
| Trailing funding filter 0.20 bp/8h unmodified | PASS (`funding_carry_v2.py:42`) |
| URLs limited to public Binance historical endpoints | PASS (`funding_carry_v2.py:43–45`, all `data.binance.vision`) |
| Cache directory exactly as named, no prior unmanifested run | PASS (did not exist; created empty) |

---

## 3. Commands and environment

CWD for every command: `C:\Projects\CryptoMaster_srv`. Every command is RTK-prefixed
(`rtk 0.37.2`). Python 3.14.3. No credentials, no environment mutation, no package installation.

### 3.1 The mandated Phase 1 command was run first, literally, and FAILED

```text
rtk python -I -S -B scripts/research/funding_carry_robustness.py C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901
exit = 1
Traceback (most recent call last):
  File "C:\Projects\CryptoMaster_srv\scripts\research\funding_carry_robustness.py", line 47, in <module>
    from funding_carry_v2 import (
    ...<3 lines>...
    )
ModuleNotFoundError: No module named 'funding_carry_v2'
```

Cause, verified not assumed: in Python 3.11+ `-I` implies `-P`, which suppresses prepending the
script's own directory to `sys.path`. Confirmed directly (output below is the **literal** console
text, including Python's `repr` doubling of backslashes):

```text
rtk python -I -S -B -c "import sys; print(sys.path)"
exit = 0
['C:\\Python314\\python314.zip', 'C:\\Python314\\DLLs', 'C:\\Python314\\Lib', 'C:\\Python314']
```

`funding_carry_robustness.py:47` imports its model from the sibling module `funding_carry_v2`, so
under `-I` the script cannot load. This is a property of the interpreter, not of the shell, and
**fixing it inside the script was prohibited and was not done.**

### 3.2 Minimal permitted deviation actually used

The prompt qualifies the flag requirement with "use `python -I -S -B` **where practical**". `-I` is
exactly equivalent to `-E -s -P`. The single flag that breaks the run is `-P`. The deviation is
therefore `-I` → `-E -s`, retaining `-S -B` and retaining full isolation from environment variables
(`-E`) and from the user site directory (`-s`). Nothing else changed. No workaround preserving `-P`
exists: `-E` also blocks `PYTHONPATH`, and `-P` suppresses the path prepend for `-m` as well.

```text
rtk python -E -s -S -B scripts/research/funding_carry_robustness.py 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'
```

**RTK form used:** direct passthrough (`rtk python ...`). The documented `rtk proxy` fallback was
**not** needed — passthrough executed the interpreter correctly (proven by the traceback in §3.1
and by exit 0 in §3.3).

**Shell-quoting defect found and corrected (disclosed because it silently produced a null run).**
Under Git Bash the Windows path must be single-quoted. Unquoted, bash consumes the backslashes:

```text
rtk python -E -s -S -B -c "import sys;print(repr(sys.argv))" C:\\Projects\\CryptoMaster_srv\\audit_k10_cache_20260901
  -> ['-c', 'C:ProjectsCryptoMaster_srvaudit_k10_cache_20260901']        # MANGLED
rtk python -E -s -S -B -c "import sys;print(repr(sys.argv))" 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'
  -> ['-c', 'C:\\Projects\\CryptoMaster_srv\\audit_k10_cache_20260901']  # CORRECT literal
```

Two runs launched with the mangled argument wrote **zero** files (the loader's `_dl` swallows the
resulting write failure and returns `False`). Both were aborted before completion and produced no
output and no cache content. They are disclosed here because they consumed an unrecorded number of
public HTTP requests — see §13.

### 3.3 Accepted runs

| # | Literal command | CWD | Exit | Cache state at start | Outcome |
|---|---|---|---|---|---|
| 1 | `rtk python -E -s -S -B scripts/research/funding_carry_robustness.py 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'` | `C:\Projects\CryptoMaster_srv` | 0 | empty (fresh) | full JSON emitted; 1591/1638 archives retrieved |
| 2 | `rtk python -E -s -S -B scripts/research/funding_carry_robustness.py 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'` | `C:\Projects\CryptoMaster_srv` | 0 | warm (run 1) | closed the one retrievable gap; **output numerically identical to run 1 in every field** |

Run 2 exists solely because the manifest (§4) proved one archive was retrievable but had not been
retrieved. Re-running the **same unmodified command** closed it and demonstrated the gap was
immaterial rather than assuming so. Run 1 emitted three `DeprecationWarning` lines for
`datetime.utcfromtimestamp()`; they affect no value.

### 3.4 Network allowlist

Only these three public host paths were contacted, exactly as encoded in `funding_carry_v2.py:43–45`:

```text
https://data.binance.vision/data/futures/um/monthly/fundingRate/{s}/{s}-fundingRate-{m}.zip
https://data.binance.vision/data/spot/monthly/klines/{s}/1d/{s}-1d-{m}.zip
https://data.binance.vision/data/futures/um/monthly/klines/{s}/1d/{s}-1d-{m}.zip
```

No authentication, no private API, no WebSocket, no trading endpoint, no other host. Timeouts
bounded at 30 s (loader) / 20–30 s (manifest probes).

### 3.5 `NOT_RUN` items

| Item | Status | Reason |
|---|---|---|
| v3 extended execution | `NOT_RUN` | §8 — would require editing frozen constants in `funding_carry_v3.py` |
| Pooled 2021–2026 view | `NOT_RUN` | §7 — no unmodified code path produces it |
| Live / deployed verification | `NOT_RUN` | Out of scope and prohibited |

---

## 4. Download manifest and coverage

Manifest artifact: `audit_k10_cache_20260901\_manifest_k10_20260901.json`
SHA-256 `36c1ab67edc98960fafa7607da1fc1ff791f8fd9a23b68f2344dc7247bbdd646` — one row per
symbol × instrument × month with URL, retrieval timestamp, outcome, byte count, SHA-256, parsed row
count, first/last timestamp, duplicate-timestamp count and non-monotonic-row count. It was built by
reading the cache **independently of the research script**, using the script's own parsing rule
(row accepted iff `row[0][0].isdigit()`; funding value `row[2]`; kline close `row[4]`; microsecond
timestamps divided by 1000). Literal builder command: §12.1 row 15.

### 4.1 Global reconciliation

```text
expected rows (7 symbols x 3 instruments x 78 months)          = 1638
retrieved, HTTP 200, written, parsed                           = 1592
HTTP 404 — archive not published by Binance                    =   46
unresolved / transient failures remaining                      =    0
parse failures                                                 =    0
duplicate timestamps across all parsed archives                =    0
non-monotonic rows across all parsed archives                  =    0
cache bytes, zip archives only (1592 files)                    = 2534438
cache bytes, including the manifest JSON (867026)              = 3401464
files on disk in cache (1592 archives + 1 manifest)            = 1593
```

All **47** archives absent after run 1 were re-probed by HTTP HEAD to establish their true status
rather than being inferred. Result: **46 × HTTP 404** and **1 × HTTP 200**.

The 46 × 404 archives all fall in **2020**, i.e. entirely inside the warmup year, and correspond to
pre-listing periods (DOTUSDT before 2020-08, SOLUSDT before 2020-08/09, BNBUSDT funding and perp
2020-01). These are classified `NO_DATA_PUBLISHED`, **not** `MISSING_DATA`, and **not** zero.

The single 200 — `SOLUSDT perpd 2023-12` — proves a genuine transient retrieval failure in run 1,
not an absence. It was closed by run 2 (31 rows, 1985 bytes). It lies in neither evaluation window
(2023-12 is outside both 2021-01..2022-12 and 2025-01..2026-06), and run 2 confirmed **every emitted
number is unchanged**, so its impact is `ZERO` — demonstrated, not assumed.

### 4.2 Extended window 2020–2022, per symbol (independent parse vs. script output)

| Symbol | funding rows (mo) | spot days (mo) | perp days (mo) | Script `check3_extended_coverage` | Match |
|---|---|---|---|---|---|
| BTCUSDT | 3288 (36) | 1096 (36) | 1096 (36) | 3288 / 1096 / 1096, earliest 2020-01 | ✅ |
| ETHUSDT | 3288 (36) | 1096 (36) | 1096 (36) | 3288 / 1096 / 1096, earliest 2020-01 | ✅ |
| ADAUSDT | 3232 (36) | 1096 (36) | 1066 (36) | 3232 / 1096 / 1066, earliest 2020-01 | ✅ |
| BNBUSDT | 3167 (35) | 1096 (36) | 1056 (35) | 3167 / 1096 / 1056, earliest 2020-02 | ✅ |
| DOTUSDT | 2591 (29) | 866 (29) | 862 (29) | 2591 / 866 / 862, earliest 2020-08 | ✅ |
| SOLUSDT | 2593 (28) | 873 (29) | 834 (28) | 2593 / 873 / 834, earliest 2020-09 | ✅ |
| XRPUSDT | 3272 (36) | 1096 (36) | 1086 (36) | 3272 / 1096 / 1086, earliest 2020-01 | ✅ |

All 21 symbol×instrument counts reproduce the script's self-reported coverage **exactly**.
Sanity identity: 2020-01-01..2022-12-31 is 1096 days; 1096 × 3 funding events/day = 3288, matching
BTC/ETH exactly — full coverage, no silent truncation.

### 4.3 Evaluation window 2021-01..2022-12 — coverage is COMPLETE

This is the load-bearing coverage result:

```text
expected archives in evaluation window (7 x 3 x 24)      = 504
absent archives in evaluation window                     =   0
months where month_ret() would return None (<2 bars)     =   0
months with zero funding events                          =   0
missing spot daily bars (of 5110)                        =   0
missing perp daily bars (of 5110)                        =  10
```

The 10 missing perp bars are **not spread thinly** — they are concentrated in two calendar months
and were located exactly:

| Symbol | Instrument | Month | Rows | Days in month | Missing |
|---|---|---|---|---|---|
| SOLUSDT | perp 1d | 2022-02 | 25 | 28 | 3 |
| XRPUSDT | perp 1d | 2022-02 | 25 | 28 | 3 |
| SOLUSDT | perp 1d | 2022-04 | 28 | 30 | 2 |
| XRPUSDT | perp 1d | 2022-04 | 28 | 30 | 2 |

**No missing-data row was converted to zero anywhere in the evaluated extended window.** This
matters because `funding_carry_robustness.py:81` contains a real zero-substitution fallback —
`basis_bps = ((sr - pr) * 1e4) if (sr is not None and pr is not None) else 0.0` — which would
silently treat an unavailable monthly price as zero basis. The manifest proves that branch was
**never reachable in 2021–2022**: the **minimum** daily bar count in any symbol-month on either leg
is **25**, against the 2-bar minimum `month_ret()` requires. The fallback remains a genuine model
weakness for any *future* window with sparser data and is recorded as a residual risk in §11.

### 4.4 Warmup integrity (2020 is warmup only)

The 2021-01 basket is selected by the trailing-3-month funding filter over 2020-10..2020-12. That
warmup slice is **complete for all seven symbols**: 93 / 90 / 93 funding events each = 276 per
symbol, exactly 92 days × 3 events/day. The causal filter is therefore fully populated at the first
evaluated month for every symbol, including the late-listed DOTUSDT and SOLUSDT.

2020 is **not** reported anywhere as an evaluation year. Confirmed three ways: `ext_start = (2021, 1)`
in source; `net_bps_by_year` for the extended run contains only the keys `2021` and `2022`; and
extended `occupancy.months_total = 24`, exactly 2021-01..2022-12.

### 4.5 Denominator classification used

| Class | Where it occurs | Count |
|---|---|---|
| `OBSERVED_ZERO_FUNDING` | none observed in either evaluation window | 0 |
| `NO_ELIGIBLE_COIN` (empty basket, strategy flat) | current comparator only: 2026-04, 2026-05, 2026-06 | 3 months |
| `MISSING_DATA` | none inside either evaluation window | 0 |
| `NO_DATA_PUBLISHED` (HTTP 404, pre-listing, warmup year only) | 2020 only | 46 archives |
| `PARSE_FAILURE` | none | 0 |

---

## 5. `EXTENDED_STANDALONE_2021_2022`

2020 warmup, evaluation 2021-01..2022-12, base cost 30 bp, model and all constants unmodified.
Status: `CURRENT_OBSERVED` (produced by this session's own runs from a clean cache).

| Metric | Value | Denominator |
|---|---|---|
| monthly observations (raw N) | **24** | 24 calendar months, all rich-basket |
| coin-month fills | **113** | sum of basket sizes over 24 months |
| positive-month win rate | **0.875** | 21 of 24 rich months (= 21/24 of all calendar months; no empty months) |
| mean net | **+172.89 bp** | per month, equal-weight basket series |
| total net | **+4149.4 bp** | 24 monthly basket observations |
| median net | `NOT_VERIFIED` | script emits no monthly series; cannot be recomputed without a different model |
| PF | **101.859** | script definition: gross win / gross loss over the 24-point monthly series |
| expectancy | **+172.89 bp** per month, equal-weight basket, after declared cost | **not** per coin-month — see §9.2 |
| block-bootstrap CI 95 %, block = 3 | **[+54.94, +326.00] bp** | 24 monthly points, B = 5000, seed 7 |
| block-bootstrap CI 95 %, block = ⌈√N⌉ | [+49.49, +341.58] bp | as above |
| iid bootstrap CI 95 % (reference only) | [+82.68, +274.92] bp | as above |
| lag-1 autocorrelation | **0.708** | 24 monthly points |
| **effective N** | **4.10 months** | `Neff = N(1−ρ)/(1+ρ)` |
| net by calendar year | **2021 +24238.1 bp / 2022 +1567.7 bp** | coin-month sums (78 / 35 fills, §9.3) |
| up-market net | +20788.3 bp | 59 coin-months |
| down-market net | +5017.1 bp | 54 coin-months |
| max single-symbol profit share | 0.199 (XRPUSDT) | gross profit share |
| occupancy | 24 rich / 0 empty, pct_rich 1.000 | 24 months |
| avg basket size when rich | 4.71 (min 1, max 7) | 113/24 |
| negative-funding regime behaviour | basket never emptied in 2021–2022; decays to 1–2 symbols from 2022-07 | see §5.2 |

**Note on the expectancy unit.** The script labels this value `"{mean} bp/coin-month"`
(`funding_carry_robustness.py:306`). That label is wrong: the value is the mean of the *per-month
equal-weight basket* series, not a per-coin-month figure. This report uses the corrected unit
throughout and does not propagate the script's label.

### 5.1 Six pre-committed charter checks — 2021–2022 STANDALONE

The charter's words (`RESEARCH_PIVOT_CHARTER.md:45–47`) are quoted literally in the left column.
The middle column is the **operationalisation** implemented by `go_scorecard()`
(`funding_carry_robustness.py:304–321`) and mandated unchanged by the prompt. **No threshold value
was changed by this session**, but two of the six are operationalised in wording that is narrower
than the charter's, and both narrowings run in the PASS-producing direction — flagged explicitly
below rather than glossed.

| # | Charter text (literal) | Operationalised as | Observed 2021–2022 | Result |
|---|---|---|---|---|
| 1 | "OOS PF ≥ 1.20" | PF ≥ 1.20 | 101.859 | **PASS** |
| 2 | "expectancy > 0 with ≥ +2–3 bp reserve after **realistic costs**" | expectancy ≥ 2 bp after **declared** cost | +172.89 bp | **PASS** ⚠ |
| 3 | "cluster-bootstrap 95 % CI lower > 0" | block-bootstrap CI lower > 0 | +54.94 | **PASS** |
| 4 | "≥ 200 OOS fills for the chosen policy" | coin-month fills ≥ 200 | **113** | **FAIL** |
| 5 | "stable in **≥ 2 regimes** (or explicitly regime-gated)" | ≥ 2 positive **calendar years** | 2021 +24238.1, 2022 +1567.7 | **PASS** ⚠ |
| 6 | "no symbol > 50 % of profit" | max symbol profit share ≤ 0.50 | 0.199 (XRPUSDT) | **PASS** |

⚠ **Check 2 caveat.** The charter says *realistic* costs and charter item 5 (`:44`) explicitly
rejects abstract figures ("from a concrete tier, **not abstract 0/3/18**"). The extended run charges
exactly such an abstract flat 30 bp per transition, with no per-leg spread, no separate spot/perp
fee and no 2021–2022 fee schedule. The letter of the operationalised check passes; the charter's
actual requirement is **not** demonstrated for this window.

⚠ **Check 5 caveat.** The charter requires stability across **regimes**; the code substitutes
positive **calendar years**. As §5.2 item 2 shows, 93.9 % of the net is 2021 and the per-coin-month
economics of the two years differ by ~7×. The proxy passes; the substantive regime-stability
requirement is arguably **not** met. This PASS should not be read as regime stability.

Script's supplementary 7th check, market-neutral in up **and** down markets: +20788.3 / +5017.1 →
**PASS** at v2 abstract cost. **This is a v2-cost result and carries no v3 implication** (§8).

Standalone score: **6 of 7 pass, and the single hard FAIL is the same one Kolo 9 hard-failed on** —
the pre-committed ≥200-fill bar. Extending history did **not** clear the bar it was run to clear:
113 < 200. Two of the six passes carry the caveats above.

### 5.2 Why the positive headline does not ease the thin-sample concern as much as it appears

Four observations, all from emitted values or from the independent recomputation in §9.3:

1. **Effective N went DOWN, not up.** ρ rose from 0.317 to **0.708**, so `Neff` fell from 7.78 to
   **4.10** despite raw N rising from 15 to 24. On the dimension Kolo 9 actually failed —
   independent observations — the extended window is **worse**, not better. 2021–2022 is a *longer*
   sample of a *more strongly autocorrelated* funding regime.
2. **93.9 % of the coin-month net is 2021.** 24238.1 of 25805.8 bp. Per coin-month the two years are
   not remotely comparable: **310.7 bp (2021, 78 fills)** vs **44.8 bp (2022, 35 fills)**. Check 5
   passes on the letter while the economics are near-single-year — structurally the same tell that
   refuted donchian/xsec as "2024 beta", relocated to the funding axis.
3. **The basket collapses inside 2022.** Independently recomputed basket sizes: from 2022-07 the
   basket is 1, 2, 1, 1, 1, 1 symbols. The final six months rest on **7 coin-months total**, and a
   size-1 basket is not a diversified market-neutral book — it is a single position. The 2022
   "positive year" is carried by H1-2022.
4. **PF 101.859 is itself a thin-sample artifact, not a strength.** From the emitted values, a PF two
   orders of magnitude above the 1.20 threshold on a 24-point series implies a gross loss of roughly
   **41 bp total** across the three losing months. A PF that large does not indicate a robust edge;
   it indicates that the sample happens to contain almost no downside realisation. It should be read
   as a symptom of the same thinness as items 1–3.

Pooling caution honoured: no pooled view is used to erase or soften the standalone FAIL on check 4.

---

## 6. `CURRENT_COMPARATOR_2025_2026`

Rerun in this session with the unchanged model and a clean cache, so these are `CURRENT_OBSERVED`,
not inherited. Window 2025-01..2026-06 as frozen in the script.

| Metric | Base 30 bp | Stress 40 bp | Kolo 9 `REPORTED` | Reproduced |
|---|---|---|---|---|
| monthly observations (raw N) | 15 | 15 | 15 | ✅ |
| coin-month fills | 67 | 67 | 67 | ✅ |
| positive-month win rate | 0.733 (11/15 rich months) | 0.733 | 0.733 | ✅ |
| mean net | +18.50 bp | +16.28 bp | +18.5 / +16.3 | ✅ |
| PF | 4.247 | 3.517 | 4.25 | ✅ |
| block-bootstrap CI, block 3 | [+3.48, +35.24] | [+0.35, +33.59] | [+3.48, +35.24] / [+0.35, +33.59] | ✅ |
| lag-1 autocorrelation | 0.317 | 0.342 | 0.317 | ✅ |
| effective N | 7.78 | 7.35 | ≈7.8 | ✅ |
| up / down market net | +1377.8 / +186.6 | +1322.8 / +181.6 | +1378 / +187 | ✅ |
| max symbol profit share | 0.260 (BTCUSDT) | 0.263 | 0.26 (BTC) | ✅ |
| net by year | 2025 +1501.4 / 2026 +62.5 | 2025 +1441.4 / 2026 +62.5 | +1500 / +63 | ✅ |
| occupancy | 15 rich / 3 empty, pct_rich 0.833 | same | 83 % rich | ✅ |

Scorecard, base cost (`GO_scorecard_base`): the script scores **seven** checks — the six charter
thresholds plus the supplementary market-neutrality check — and returns **6 pass / 1 fail**, the
failure being ≥200 fills (67). Identical to Kolo 9.

**Important qualification on what "reproduced" means.** This is the same deterministic code, the
same public data and the same bootstrap seed (7). Reproduction confirms the reported figures were
faithfully transcribed and that the cache is sound; it is **not** an independent methodological
validation of the bootstrap or of the model, and it does not upgrade the v3 figures in §1.

### 6.1 Split-date sweep (base cost) — full six-point detail

| Split | months | mean bp | WR | PF |
|---|---|---|---|---|
| 2024-06 | 22 | 34.93 | 0.818 | 9.994 |
| 2024-09 | 19 | 32.15 | 0.789 | 8.149 |
| 2024-12 | 16 | 25.16 | 0.750 | 5.713 |
| 2025-01 | 15 | 18.50 | 0.733 | 4.247 |
| 2025-03 | 13 | 17.13 | 0.692 | 3.273 |
| 2025-06 | 10 | 19.36 | 0.700 | 3.663 |

Kolo 9 characterised this as a monotonic decay over the three points it cited — "34,9bp (2024-06) →
18,5bp (2025-01) → prázdný košík (2026-Q2)". **On those three points the claim holds**, and §6.2
independently confirms the terminal empty basket. Reported here as additional detail: across all six
split dates the decay is monotonic through the first five (34.93 → 17.13) and then **rises** at
2025-06 to 19.36. That last point is the shortest and noisiest window in the sweep (n = 10), and a
+2.2 bp wobble on 10 months carries little weight. This is a completeness note, **not** a correction
to Kolo 9, and it does not weaken the NO-GO.

### 6.2 "Empty basket by 2026-Q2" — upgraded from `REPORTED` to `CURRENT_OBSERVED`

The script emits only aggregate occupancy (15 rich / 3 empty of 18). The independent recomputation
of the declared causal filter (§9.3) identifies the three empty months exactly:
**2026-04, 2026-05, 2026-06** — precisely 2026-Q2. Kolo 9's characterisation is confirmed. Basket
size over the comparator window declines 7, 7, 6, 4, 2, 2, 5, 6, 6, 7, 4, 4, 3, 3, 1, 0, 0, 0.

**Denominator disclosure that the headline WR hides:** the monthly series contains only the 15
rich-basket months. The three empty-basket months are **not** appended as zeros (the code comment at
`funding_carry_robustness.py:93` says "Record 0 for a continuous series" but the `else` branch
records occupancy only and appends nothing). So WR 0.733 = 11/15 **rich** months. Over all 18
calendar months in the window the positive-month fraction is **11/18 = 0.611**. Both denominators
are stated; neither is wrong, but only the second answers "how often did this book make money in a
given month of the window". The extended window is unaffected by this distinction (0 empty months,
21/24 either way).

---

## 7. `POOLED_EXPLORATORY_2021_2026`

**Status: `NOT_RUN`.**

The prompt permits a pooled view only if "the script can combine them without parameter or
look-ahead changes". No unmodified code path in `funding_carry_robustness.py` produces a pooled
2021–2026 result; producing one would require editing a source script or reimplementing the model,
both prohibited. Four further reasons make pooling substantively inappropriate here, recorded so
that a future auditor does not read `NOT_RUN` as a mere technicality:

1. **No pre-declared pooling rule exists.** Section 3.4 requires any pooled view to be labelled
   exploratory unless its rule was declared before results were seen. No such rule was declared.
2. **The windows are not contiguous.** 2023-01..2024-12 (25 months) lies between them and is in
   neither evaluation. A pooled series would splice across a two-year discontinuity.
3. **The scales differ by an order of magnitude** (+172.89 vs +18.50 bp/month). An equal-weight pool
   would be dominated by 2021 and would mechanically manufacture a stronger headline than either
   standalone window supports.
4. **The autocorrelation structures differ** (ρ 0.708 vs 0.317), so a single pooled `Neff` would not
   describe either subperiod.

Neither standalone view is replaced or softened by anything in this section.

---

## 8. v2 / v3 evidence separation

```text
V2_EXTENDED_HISTORY   = PASS (run status: executed with complete coverage — this is NOT a verdict on
                              the strategy; the charter scorecard for this window is 6/7 with the
                              >=200-fill bar FAIL, see §5.1)
V3_EXTENDED_EXECUTION = NOT_RUN
```

`funding_carry_robustness.py`'s extended branch calls `carry_run()`, which is v2's **monthly**
model: funding as a monthly sum, basis from month-boundary daily closes, a single abstract
round-trip cost (30/40 bp) charged only on transitions, and P&L expressed on **single-leg notional**.

It does **not** contain, and this session did **not** produce, any of v3's execution machinery:
intra-month 8h funding accrual on drifting perp notional, two-leg mark-to-market, per-leg
spot/perp spread and fee scenarios, daily re-hedge cost, or yield on true deployed capital
(1.48× notional).

Extending v3 is structurally blocked without a source edit: `funding_carry_v3.py` hardcodes
`MONTHS` = 2024-09..2026-06 (lines 51–53), `TEST_START = (2025, 1)` (line 54) and `END = (2026, 6)`
(line 55), with no cache/window parameterisation and no extended branch. Changing them is exactly
the prohibited action. **The gap is recorded, not filled.**

Therefore the following inferences are **explicitly not licensed** by this report:

- that 2021–2022 market-neutrality survives v3 realistic per-leg fills — the §5 up/down split is a
  **v2 abstract-cost** result, and Kolo 9's v3 finding was that this exact property **flips negative**
  (−30 bp base / −102 bp conservative) once per-leg fills are modelled;
- that the extended +172.89 bp/month corresponds to any particular yield on true deployed capital —
  the v2 number is single-leg notional; the ~1.48× divisor and the ~0.7–1.3 %/yr figure remain
  `REPORTED` from Kolo 9 and were not recomputed;
- that the ~26–29 bp concrete venue cost was re-verified — it was not, and it is in any case a 2026
  measurement that licenses no 2021–2022 cost claim.

No v2 result is carried into a v3 claim by prose anywhere in this report.

---

## 9. Independent arithmetic checks

Performed without modifying, importing or re-deriving the P&L model. Every input is either an
emitted value or a raw cache archive. The checks are split by strength: §9.1 are genuine
cross-checks against independently computed values; §9.2 are internal-consistency identities that
are **true by construction** and can only detect transcription error.

### 9.1 Genuine cross-checks (independently computed, then compared)

| Check | Independently computed | Emitted | Result |
|---|---|---|---|
| `Neff = N(1−ρ)/(1+ρ)`, current base | 15(1−0.317)/(1.317) = 7.78 | 7.78 | ✅ |
| `Neff`, current stress | 15(1−0.342)/(1.342) = 7.35 | 7.35 | ✅ |
| `Neff`, extended | 24(1−0.708)/(1.708) = 4.10 | 4.10 | ✅ |
| mean = total/n, current base | 277.4/15 = 18.49 | 18.50 | ✅ (see note) |
| mean = total/n, extended | 4149.4/24 = 172.89 | 172.89 | ✅ |
| extended coverage, 21 symbol×instrument counts (§4.2) | independent parse of cache archives | `check3_extended_coverage` | ✅ all 21 |
| occupancy aggregates, both windows (§9.3) | independent recompute of the causal filter | script occupancy | ✅ all 8 |
| extended per-year coin-month fills | 78 (2021) + 35 (2022) = 113, from the §9.3 recompute | `n_coin_month_fills` 113 | ✅ |

**Note on the 18.49 / 18.50 difference.** This is not a 2-dp rounding artifact of the mean alone.
`total_bps` is itself rounded to 1 dp at `funding_carry_robustness.py:106`, so the emitted 277.4
corresponds to a true sum S ∈ [277.35, 277.45), while the emitted mean 18.50 requires
S ∈ [277.425, 277.575). The intersection [277.425, 277.45) is non-empty, so the two emitted values
are mutually consistent and no discrepancy exists.

**`sum(year buckets) == declared total` — a real cross-check that surfaced a real artifact.**
Both `net_bps_by_year` and the up/down split sum the **same** set of coin-months, computed by
different code paths, so agreement is informative rather than automatic:

```text
current   years 1501.4 + 62.5    = 1563.9    up+down 1377.8 + 186.6   = 1564.4    delta +0.5
extended  years 24238.1 + 1567.7 = 25805.8   up+down 20788.3 + 5017.1 = 25805.4   delta −0.4
```

The deltas are **not** a data error, and the check earned its place by explaining them:
`funding_carry_robustness.py:258` rounds cumulatively inside the accumulation loop
(`by_year[yy] = round(by_year.get(yy, 0) + v, 1)`), whereas the up/down sums are rounded once at the
end. Over 67 and 113 coin-months this accumulates ≤0.5 bp — immaterial at these magnitudes, but
recorded rather than hidden.

**A non-identity that must not be mistaken for one:** `monthly_basket_stats.total_bps` (277.4
current, 4149.4 extended) is the sum of *per-month equal-weight basket averages minus amortised exit
cost*, while `net_bps_by_year` sums *individual coin-months*. They are different units over
different denominators and are **not** expected to match; any future report equating them is in
error. This is also why the §5 expectancy row is labelled per **month**, not per coin-month.

### 9.2 Internal-consistency identities (true by construction — transcription check only)

These cannot fail unless a value was mis-transcribed; they are **not** evidence that the model is
correct. `empty = total − rich` at `funding_carry_robustness.py:222`; up/down partition the same
coin-month list by sign at `:249–250`; `avg_basket` and `n_coin_month_fills` derive from the same
`sizes` list at `:229` / `:270`; `win_rate` is a count over `n` at `:107`.

| Identity | Value | Result |
|---|---|---|
| `win_rate × n` is an integer, current | 0.733 × 15 = 10.995 → 11 of 15 | ✅ |
| `win_rate × n` is an integer, extended | 0.875 × 24 = 21.0 → 21 of 24 | ✅ |
| `n_up + n_down = fills`, current | 30 + 37 = 67 | ✅ |
| `n_up + n_down = fills`, extended | 59 + 54 = 113 | ✅ |
| `avg_basket × rich_months = fills`, current | 4.47 × 15 = 67.05 → 67 | ✅ |
| `avg_basket × rich_months = fills`, extended | 4.71 × 24 = 113.04 → 113 | ✅ |
| `rich + empty = months_total`, current | 15 + 3 = 18 | ✅ |
| `rich + empty = months_total`, extended | 24 + 0 = 24 | ✅ |
| extended per-year fills sum (from §9.3) | 78 + 35 = 113 | ✅ |

**`sum(year buckets) == declared total`, and one genuine small discrepancy.** Both `net_bps_by_year`
and the up/down split sum the **same** set of coin-months, so they must agree:

```text
current   years 1501.4 + 62.5    = 1563.9    up+down 1377.8 + 186.6   = 1564.4    delta +0.5
extended  years 24238.1 + 1567.7 = 25805.8   up+down 20788.3 + 5017.1 = 25805.4   delta −0.4
```

The deltas are **not** a data error. `funding_carry_robustness.py:258` rounds cumulatively inside the
accumulation loop (`by_year[yy] = round(by_year.get(yy, 0) + v, 1)`), whereas the up/down sums are
rounded once at the end. Over 67 and 113 coin-months this accumulates ≤0.5 bp — immaterial at these
magnitudes, but recorded rather than hidden.

**A non-identity that must not be mistaken for one:** `monthly_basket_stats.total_bps` (277.4
current, 4149.4 extended) is the sum of *per-month equal-weight basket averages minus amortised exit
cost*, while `net_bps_by_year` sums *individual coin-months*. They are different units over
different denominators and are **not** expected to match; any future report equating them is in
error. This is also why the §5 expectancy row is labelled per **month**, not per coin-month.

### 9.3 Independent recomputation of the declared causal filter

The script emits no per-month rows, so occupancy was recomputed directly from the raw cached funding
archives using **only** the declared, unmodified filter (trailing-3-month mean funding > 0.20 bp/8h,
window `[prevm(y,m,3), ms(y,m))`, i.e. strictly prior data). No cost, price or P&L logic was
re-implemented. Literal command: §12.1 row 22.

| Quantity | Independent recompute | Script emitted | Result |
|---|---|---|---|
| current: months / rich / empty | 18 / 15 / 3 | 18 / 15 / 3 | ✅ |
| current: coin-months, avg, min, max | 67, 4.47, 1, 7 | 67, 4.47, 1, 7 | ✅ |
| extended: months / rich / empty | 24 / 24 / 0 | 24 / 24 / 0 | ✅ |
| extended: coin-months, avg, min, max | 113, 4.71, 1, 7 | 113, 4.71, 1, 7 | ✅ |

Exact agreement on all eight aggregates is a genuine cross-check (the recomputation is an
independent implementation of the filter, not a restatement of the script's own outputs). It is what
licenses the three per-month findings used above, none of which the script emits:

- **empty-basket months = 2026-04, 2026-05, 2026-06** (§6.2);
- **basket sizes 1, 2, 1, 1, 1, 1 from 2022-07** (§5.2 item 3);
- **per-year coin-month fills: 2021 = 78, 2022 = 35** — derived by summing the recomputed monthly
  basket sizes per year; used for the 310.7 vs 44.8 bp/coin-month figures in §5.2 item 2.

It also confirms the filter is causal — the selection window for month M ends at M's start, so no
look-ahead.

### 9.4 Values that remain `REPORTED / NOT_VERIFIED`

The script prints aggregates only; it emits no monthly series and no coin-month rows. Consequently
these were **not** independently recomputed and must not be read as verified:

- median net bp (both windows) — not emitted, not derivable;
- PF (4.247 / 101.859) — the underlying gross-win and gross-loss sums are not emitted; PF is
  `CURRENT_OBSERVED` as an output but has no independent cross-check;
- all bootstrap confidence intervals — reproduced bit-for-bit across two runs (deterministic, seed 7),
  which demonstrates reproducibility, **not** independent statistical validation;
- the up/down market classification per coin-month — depends on the perp equal-weight market proxy,
  which is not emitted per month;
- every v3 figure in §1 — `REPORTED`, not rerun;
- all live/deployed state — `NOT_VERIFIED`, out of scope.

### 9.5 Hygiene checks

- No `repr(e)` diagnostic entered any output: `check3_extended_error` is **absent** from both runs'
  JSON, i.e. the extended branch raised no exception.
- No secret, credential, token or private path appears in this report. The only absolute paths are
  the repository root and the explicitly mandated research cache.
- No missing-data row was converted to zero in either evaluation window (§4.3).
- The six charter checks are mapped to the thresholds of `RESEARCH_PIVOT_CHARTER.md:45–47` with no
  threshold **value** changed; the two places where the code's operationalised **wording** is
  narrower than the charter's are disclosed in §5.1 rather than glossed.

---

## 10. Decision

# **NO-GO PRESERVED — THIN-SAMPLE DIMENSION PARTIALLY UPDATED**

### 10.1 Disposition of every row of the prompt's fixed decision matrix

| Row | Antecedent | Disposition |
|---|---|---|
| 1 | missing / incomplete / failed download | **Does not apply.** The download completed; evaluation-window coverage is 504/504 with zero missing-data-to-zero substitution (§4.3). |
| 2 | 2021–2022 **fails** CI / effective-N / regime checks | **Partially satisfied — considered and rejected, see 10.2.** |
| 3 | 2021–2022 **positive but** low effective N **or** concentrated regime | **Satisfied literally and completely — selected.** |
| 4 | 2021–2022 clears history checks | **Does not apply.** The pre-committed ≥200-fill bar still FAILS (113 < 200). |

### 10.2 Why row 2 (`NO-GO REINFORCED`) was considered and not selected

Row 2 is the stricter row and deserves an explicit argument, not a dismissal. The case **for** row 2
is real: its consequent is "thin-sample concern remains **or worsens**", and on the sample-thinness
dimension the extended window measurably **worsened** — `Neff` fell 7.78 → 4.10. Row 3's consequent
("only partially eased") arguably *understates* that.

The case against, which decides it: the matrix is antecedent-driven, and row 2's antecedent requires
the extended window to **fail** the CI / effective-N / regime checks as a set. It does not. The
block-bootstrap CI lower bound is **+54.94 bp**, far from zero — an unambiguous PASS on check 3, and
the charter defines no effective-N threshold that could be failed. Selecting row 2 would require
reading a passing CI as a failure, which would be exactly the kind of result-driven reinterpretation
this prompt forbids. Row 3's antecedent, by contrast, matches literally and completely: the result
**is** positive, effective N **is** low (4.10), **and** the regime **is** concentrated (93.9 % in
2021, basket collapsing to 1–2 symbols from 2022-07).

Row 3 is therefore selected — with the explicit caveat that its phrase "partially eased" must not be
read as "improved". On the specific dimension of independent observations, this session's evidence is
that the extended history made the thin-sample problem **worse**, not better.

### 10.3 What this session does and does not establish

Establishes:

- pre-2023 funding-carry history exists, downloads cleanly, and the 2021–2022 evaluation window has
  **complete** coverage with no zero-substitution;
- under the unmodified v2 model the 2021–2022 carry is strongly positive with a block-bootstrap CI
  far from zero — a real result and, like Kolo 9's, categorically unlike the donchian/xsec CIs that
  spanned zero;
- the funding-carry hypothesis is still not refuted.

Does **not** establish, and no reader may infer:

- it does **not** clear the ≥200-fill bar, the exact bar Kolo 9 hard-failed on;
- it does **not** improve independent sample size — `Neff` fell from 7.78 to 4.10;
- it does **not** demonstrate the charter's *realistic-cost* or *regime-stability* requirements
  (§5.1 caveats on checks 2 and 5);
- it does **not** touch Kolo 9's blocker (2), v3 market-neutrality failure under realistic per-leg
  fills — `V3_EXTENDED_EXECUTION = NOT_RUN`;
- it does **not** touch blocker (3), magnitude versus risk-free on true deployed capital;
- it does **not** authorize building perp-carry paper infrastructure, and contains no branch that
  could;
- it does **not** change Q1 (instrument-scope authorization) or Q2 (goal / risk-free interpretation),
  which remain operator/auditor decisions.

```text
Kolo-9 NO-GO                        = PRESERVED
REAL trading                        = ABSOLUTE NO-GO
perp-carry paper infrastructure     = NOT AUTHORIZED BY THIS SESSION
thin-sample dimension               = PARTIALLY UPDATED, and worse on effective N
```

Kolo 9's own words for what would change the verdict were: "Kdyby 2021/22 carry byl také
CI-positive, tenčí vzorek by přestal být hlavní obavou." The CI is positive. But the same paragraph
also required that a positive extended result would still not repair blockers (2) and (3) — and this
session shows the sample-size bar itself is still failed and that the independent-observation count
got *worse*. The honest reading is that the extended history strengthens the case that the
funding-carry signal is **real**, while simultaneously strengthening the case that it is
**regime-bound and too thin to build on**.

---

## 11. Limitations and residual risks

1. **Basis granularity.** The extended model measures basis from month-boundary daily closes only.
   Intra-month delta-neutral tracking error is not modelled at all in this window. v3 showed this
   term is small in 2025–2026 (~0.06 bp/coin-month `REPORTED`), but that was measured on a different,
   far calmer period; 2021–2022 contains LUNA and FTX, where spot-perp dislocation was extreme.
   Assuming the 2025 basis result transfers to 2022 is unsupported.
2. **Fill assumptions.** A single abstract 30/40 bp round-trip charged only on basket transitions.
   No per-leg spread, no separate spot and perp fees, no partial fills, no queue model, no slippage,
   and no 2021–2022-specific liquidity or fee schedule. 2021–2022 fee tiers and spreads were
   materially worse than today's; the concrete ~26–29 bp VIP0+BNB check is a **2026** measurement and
   does not license a 2021 cost claim. See the §5.1 check-2 caveat.
3. **Liquidation / margin model.** Entirely absent from the v2 model used here. 2022 contains moves
   that would plausibly have stressed or liquidated a 3× isolated-margin short perp leg with a 0.15
   buffer. The reported 2022 profit assumes uninterrupted position survival.
4. **Roll and no-churn dependence.** The whole cost story depends on positions rolling without
   re-entry cost. Kolo 9 `REPORTED` that a 1-month in/out fails outright (breakeven hold ≈1.4–1.6
   months). In 2022-07..2022-12 the basket is size 1–2 and changes composition, so roll discipline is
   least achievable exactly where the sample is thinnest.
5. **Opportunity cost.** Not modelled anywhere in this session. The spot leg is fully funded;
   Kolo 9's risk-free comparison remains unaddressed and unrefuted.
6. **Regime dependence.** The dominant risk. 93.9 % of net is 2021; per-coin-month 2021 is ~7× 2022;
   ρ = 0.708 means the 24 months behave much more like ~4 independent draws.
7. **Zero-substitution fallback still present.** `funding_carry_robustness.py:81` converts an
   unavailable monthly price into `basis_bps = 0.0`. Proven unreachable in this window (§4.3, minimum
   25 bars against a 2-bar trigger), but it would silently corrupt any future window containing
   sparse or delisted symbols. It is a latent defect, not a fixed one — and it was **not** fixed here,
   because editing the script was prohibited.
8. **Survivorship in the symbol set.** The seven symbols are the bot's current pairs, all of which
   survived to 2026. Selecting them and then testing 2021–2022 is a mild look-ahead at the universe
   level. It is inherent to the frozen symbol list, was not introduced by this session, and cannot be
   removed without changing the contract.
9. **No live verification.** Nothing about deployed code, running services, runtime state or live
   metrics was inspected, and no such claim appears anywhere in this report.
10. **Reproduction ≠ independent validation.** The comparator match in §6 is a re-execution of
    identical deterministic code with an identical seed.
11. **PF is not independently checkable.** §9.4; and see §5.2 item 4 for why its magnitude is a
    thinness symptom rather than a strength.

---

## 12. Exact command / evidence table

CWD for all rows: `C:\Projects\CryptoMaster_srv`. `rtk` is the literal prefix on every invocation of
an external tool. Inline `-c` program bodies are abbreviated in the table below by a short label and
reproduced **literally and in full** in §12.1; no row is a placeholder for a command that was not
run, and no RTK prefix was added retroactively.

| # | Command | Exit | Purpose / evidence produced |
|---|---|---|---|
| 1 | `rtk --version` | 0 | `rtk 0.37.2` — toolchain identity |
| 2 | `rtk sha256sum scripts/research/funding_carry_v2.py scripts/research/funding_carry_v3.py scripts/research/funding_carry_robustness.py RESEARCH_PIVOT_CHARTER.md RESEARCH_FUNDING_CARRY_FINDINGS.md RESEARCH_LONGHORIZON_FINDINGS.md EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` | 0 | pre-run source identity (§2) |
| 3 | `rtk wc -l EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md CryptoMaster_EXTERNAL_AUDIT_REPORT_v9.md scripts/research/funding_carry_v2.py scripts/research/funding_carry_v3.py scripts/research/funding_carry_robustness.py RESEARCH_PIVOT_CHARTER.md` | 0 | source-line inventory |
| 4 | `rtk grep -n "EXT_MONTHS\|ext_start = \|ext_end = \|MONTHS = " EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md` | 0 | package-embedded constants match working tree |
| 5 | `rtk git log -1 --format='%H %cI'` | 0 | repo head at session start |
| 6 | shell `for` loop over 7 paths, body `rtk git log -1 --format='%h %cI' -- "$f"` — literal in §12.1 | 0 | v3 + robustness last touched in `cef00a0` (§2) |
| 7 | `rtk mkdir -p "C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"` | 0 | fresh, empty, explicitly named research cache |
| 8 | `rtk python -V` | 0 | Python 3.14.3 |
| 9 | `rtk python -I -S -B -c "import sys; print(sys.path)"` | 0 | proves `-I` drops the script directory (§3.1) |
| 10 | `rtk python -I -S -B scripts/research/funding_carry_robustness.py C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901` | **1** | mandated literal command; `ModuleNotFoundError` (§3.1) |
| 11 | `rtk python -E -s -S -B -c "<connectivity probe>"` — literal in §12.1 | 0 | HTTP 200, 981 bytes, 0.37 s on one allowlisted URL |
| 12 | `rtk python -E -s -S -B -c "import sys;print(repr(sys.argv))" C:\\Projects\\CryptoMaster_srv\\audit_k10_cache_20260901` | 0 | demonstrates the bash backslash-mangling defect (§3.2) |
| 13 | `rtk python -E -s -S -B -c "import sys;print(repr(sys.argv))" 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'` | 0 | demonstrates the corrected literal argument |
| 14 | `rtk python -E -s -S -B scripts/research/funding_carry_robustness.py 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'` | 0 | **run 1** — full result JSON, 1591 archives |
| 15 | `rtk python -E -s -S -B -c "<manifest builder>"` — literal in §12.1 | 0 | manifest: 1638 rows, SHA-256 + parse diagnostics (§4) |
| 16 | `rtk python -E -s -S -B -c "<absent-file listing / EXT row counts>"` — literal in §12.1 | 0 | coverage vs script self-report (§4.2) |
| 17 | `rtk python -E -s -S -B -c "<eval-window coverage + zero-substitution check>"` — literal in §12.1 | 0 | 504/504 present; fallback never reachable (§4.3) |
| 18 | `rtk python -E -s -S -B -c "<HEAD re-probe of 47 absent URLs>"` — literal in §12.1 | 0 | 46 × HTTP 404, 1 × HTTP 200 (§4.1) |
| 19 | `rtk python -E -s -S -B scripts/research/funding_carry_robustness.py 'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901'` | 0 | **run 2** — gap closed, output identical to run 1 |
| 20 | `rtk python -E -s -S -B -c "<manifest gap closure + reconciliation>"` — literal in §12.1 | 0 | 1592 retrieved / 46 404 / 0 unresolved |
| 21 | `rtk python -E -s -S -B -c "<arithmetic identity checks>"` — literal in §12.1 | 0 | §9.1, §9.2 |
| 22 | `rtk python -E -s -S -B -c "<independent occupancy recompute>"` — literal in §12.1 | 0 | §9.3; empty months = 2026-04/05/06 |
| 23 | `rtk sha256sum scripts/research/funding_carry_v2.py scripts/research/funding_carry_v3.py scripts/research/funding_carry_robustness.py` | 0 | post-run identity — **unchanged** from row 2 |
| 24 | `rtk git status --porcelain -- scripts/research/` | 0 | clean — no source edits |
| 25 | `rtk python -E -s -S -B -c "<post-review verification>"` + `rtk git show cef00a0:scripts/research/funding_carry_robustness.py \| rtk sha256sum` | 0 | min bars 25, zip bytes 2534438, LF-normalised digest = `cef00a0` blob (§2, §4.1, §4.3) |
| 26 | `rtk python -E -s -S -B -c "<deficit localisation>"` — literal in §12.1 | 0 | the 10 missing perp bars located to 2022-02 / 2022-04 (§4.3) |

**Commands run but not individually enumerated above, disclosed for completeness:** repeated cache
progress polls of the form
`rtk python -E -s -S -B -c "import os,time;d=r'C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901';f=os.listdir(d);print('t',time.strftime('%H:%M:%S'),'files=',len(f),'bytes=',sum(os.path.getsize(os.path.join(d,x)) for x in f))"`
(read-only, run several times during the ~21-minute download); `rtk ls` and `ps -ef` process
inspections while diagnosing the mangled-path defect; one write-permission probe that created and
immediately deleted `_probe_write_test.tmp` in the cache (counted in §13); and one malformed
invocation of the row-20 program that exited 1 on a Python syntax error before performing any write,
which was corrected and re-run.

### 12.1 Literal inline program bodies

Reproduced exactly as executed. Each was passed to `rtk python -E -s -S -B -c` (the row-6 entry is a
bash loop). Long bodies are shown verbatim; nothing is elided.

**Row 6**

```bash
for f in scripts/research/funding_carry_v2.py scripts/research/funding_carry_v3.py scripts/research/funding_carry_robustness.py RESEARCH_PIVOT_CHARTER.md RESEARCH_FUNDING_CARRY_FINDINGS.md RESEARCH_LONGHORIZON_FINDINGS.md EXTERNAL_AUDIT_v9_COMPLETE_PACKAGE.md; do echo -n "$f  "; rtk git log -1 --format='%h %cI' -- "$f"; done
```

(The `for`/`echo` shell scaffolding is not itself an external tool invocation; the tool call inside
it, `git log`, is RTK-prefixed.)

**Row 11 — connectivity probe**

```python
import urllib.request,time
u='https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2021-01.zip'
t=time.time()
try:
    r=urllib.request.urlopen(u,timeout=30); b=r.read(); print('status',r.status,'bytes',len(b),'secs',round(time.time()-t,2))
except Exception as e:
    print('FAIL',type(e).__name__,'secs',round(time.time()-t,2))
```

**Row 15 — manifest builder**

```python
import os,csv,io,json,zipfile,hashlib,datetime as dt
CACHE = r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
SYMBOLS = ["BTCUSDT","ETHUSDT","ADAUSDT","BNBUSDT","DOTUSDT","SOLUSDT","XRPUSDT"]
MAIN = [f"{y}-{m:02d}" for y in (2023,2024,2025) for m in range(1,13)] + [f"2026-{m:02d}" for m in range(1,7)]
EXT  = [f"{y}-{m:02d}" for y in (2020,2021,2022) for m in range(1,13)]
URL = {
 "fund":  "https://data.binance.vision/data/futures/um/monthly/fundingRate/{s}/{s}-fundingRate-{m}.zip",
 "spotd": "https://data.binance.vision/data/spot/monthly/klines/{s}/1d/{s}-1d-{m}.zip",
 "perpd": "https://data.binance.vision/data/futures/um/monthly/klines/{s}/1d/{s}-1d-{m}.zip",
}
recs=[]
for tag in ("fund","spotd","perpd"):
  for s in SYMBOLS:
    for m in EXT+MAIN:
      fp=os.path.join(CACHE,f"{s}-{tag}-{m}.zip")
      win = "EXT_2020_2022" if m in EXT else "MAIN_2023_2026"
      r={"symbol":s,"instrument":tag,"month":m,"window":win,"url":URL[tag].format(s=s,m=m)}
      if not os.path.exists(fp):
        r.update({"outcome":"ABSENT_NO_FILE","bytes":0,"sha256":None,"rows":0})
        recs.append(r); continue
      b=open(fp,"rb").read()
      r["bytes"]=len(b); r["sha256"]=hashlib.sha256(b).hexdigest()
      r["retrieved_utc"]=dt.datetime.utcfromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%dT%H:%M:%SZ")
      r["outcome"]="HTTP_200_WRITTEN"
      ts=[]
      try:
        with zipfile.ZipFile(fp) as z, z.open(z.namelist()[0]) as f:
          for row in csv.reader(io.TextIOWrapper(f)):
            if row and row[0] and row[0][0].isdigit():
              t=int(row[0])
              if tag!="fund" and t>10**14: t//=1000
              ts.append(t)
      except Exception as e:
        r["outcome"]="PARSE_FAILURE"; r["parse_error_type"]=type(e).__name__
      r["rows"]=len(ts)
      if ts:
        r["first_ts_utc"]=dt.datetime.utcfromtimestamp(min(ts)/1000).strftime("%Y-%m-%dT%H:%M:%SZ")
        r["last_ts_utc"]=dt.datetime.utcfromtimestamp(max(ts)/1000).strftime("%Y-%m-%dT%H:%M:%SZ")
        r["dup_ts"]=len(ts)-len(set(ts))
        r["non_monotonic"]=sum(1 for i in range(1,len(ts)) if ts[i]<ts[i-1])
      recs.append(r)
mf=os.path.join(CACHE,"_manifest_k10_20260901.json")
open(mf,"w").write(json.dumps(recs,indent=1))
pres=[r for r in recs if r["outcome"]!="ABSENT_NO_FILE"]
abst=[r for r in recs if r["outcome"]=="ABSENT_NO_FILE"]
print("manifest_rows_expected",len(recs))
print("present",len(pres),"absent",len(abst))
print("parse_failures",sum(1 for r in pres if r["outcome"]=="PARSE_FAILURE"))
print("total_dup_ts",sum(r.get("dup_ts",0) for r in pres))
print("total_non_monotonic",sum(r.get("non_monotonic",0) for r in pres))
print("total_bytes",sum(r["bytes"] for r in pres))
print("manifest_sha256",hashlib.sha256(open(mf,"rb").read()).hexdigest())
for w in ("EXT_2020_2022","MAIN_2023_2026"):
  p=[r for r in pres if r["window"]==w]; a=[r for r in abst if r["window"]==w]
  print(w,"expected",len(p)+len(a),"present",len(p),"absent",len(a))
```

**Row 16 — absent-file listing and extended row counts**

```python
import json,collections
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
recs=json.load(open(CACHE+r"\_manifest_k10_20260901.json"))
abst=[r for r in recs if r["outcome"]=="ABSENT_NO_FILE"]
print("=== ABSENT FILES (expected-but-not-retrieved) ===")
for r in sorted(abst,key=lambda x:(x["symbol"],x["instrument"],x["month"])):
    print(" ",r["symbol"],r["instrument"],r["month"],r["window"])
print()
print("=== EXT WINDOW 2020-2022: parsed rows per symbol/instrument ===")
agg=collections.defaultdict(int); mon=collections.defaultdict(int)
for r in recs:
    if r["window"]=="EXT_2020_2022" and r["outcome"]!="ABSENT_NO_FILE":
        agg[(r["symbol"],r["instrument"])]+=r["rows"]; mon[(r["symbol"],r["instrument"])]+=1
for s in ["BTCUSDT","ETHUSDT","ADAUSDT","BNBUSDT","DOTUSDT","SOLUSDT","XRPUSDT"]:
    print(" ",s,"fund_rows",agg[(s,"fund")],"(",mon[(s,"fund")],"mo )",
          "spot_days",agg[(s,"spotd")],"(",mon[(s,"spotd")],"mo )",
          "perp_days",agg[(s,"perpd")],"(",mon[(s,"perpd")],"mo )")
```

**Row 17 — evaluation-window coverage and zero-substitution check**

```python
import json,calendar
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
recs=json.load(open(CACHE+r"\_manifest_k10_20260901.json"))
SY=["BTCUSDT","ETHUSDT","ADAUSDT","BNBUSDT","DOTUSDT","SOLUSDT","XRPUSDT"]
EVAL=[f"{y}-{m:02d}" for y in (2021,2022) for m in range(1,13)]
WARM=[f"2020-{m:02d}" for m in (10,11,12)]
idx={(r["symbol"],r["instrument"],r["month"]):r for r in recs}
print("=== EVAL WINDOW 2021-01..2022-12: file presence ===")
miss=[(s,t,m) for s in SY for t in ("fund","spotd","perpd") for m in EVAL if idx[(s,t,m)]["outcome"]=="ABSENT_NO_FILE"]
print("expected_files",7*3*24,"absent_files",len(miss),miss)
print()
print("=== months where month_ret() would return None (<2 daily bars) -> basis silently 0.0 ===")
bad=[]
for s in SY:
    for m in EVAL:
        sp=idx[(s,"spotd",m)]["rows"]; pp=idx[(s,"perpd",m)]["rows"]
        if sp<2 or pp<2: bad.append((s,m,sp,pp))
print("count",len(bad),bad)
print()
print("=== months with 0 funding events in EVAL window ===")
zf=[(s,m) for s in SY for m in EVAL if idx[(s,"fund",m)]["rows"]==0]
print("count",len(zf),zf)
print()
print("=== daily-bar deficits inside EVAL window (days_in_month vs rows) ===")
tot_s=tot_p=0
for s in SY:
    ds=dp=0
    for m in EVAL:
        y,mm=int(m[:4]),int(m[5:]); dim=calendar.monthrange(y,mm)[1]
        ds+=dim-idx[(s,"spotd",m)]["rows"]; dp+=dim-idx[(s,"perpd",m)]["rows"]
    tot_s+=ds; tot_p+=dp
    print(" ",s,"spot_missing_days",ds,"perp_missing_days",dp)
print(" TOTAL spot",tot_s,"perp",tot_p,"of",7*730,"per instrument")
print()
print("=== WARMUP 2020-10..12 funding events (feeds the 2021-01 trailing-3mo filter) ===")
for s in SY:
    print(" ",s,[idx[(s,"fund",m)]["rows"] for m in WARM])
```

**Row 18 — HEAD re-probe of the 47 absent URLs**

```python
import json,urllib.request,urllib.error,time
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
recs=json.load(open(CACHE+r"\_manifest_k10_20260901.json"))
abst=[r for r in recs if r["outcome"]=="ABSENT_NO_FILE"]
res={}
for r in sorted(abst,key=lambda x:(x["symbol"],x["instrument"],x["month"])):
    try:
        req=urllib.request.Request(r["url"],method="HEAD")
        with urllib.request.urlopen(req,timeout=20) as resp: code=resp.status
    except urllib.error.HTTPError as e: code=e.code
    except Exception as e: code="ERR_"+type(e).__name__
    res[(r["symbol"],r["instrument"],r["month"])]=code
    r["outcome"]="HTTP_%s_NOT_PUBLISHED"%code if code==404 else "RETRIEVAL_FAILED_%s"%code
    r["reprobe_utc"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
import collections
print("reprobe_requests",len(res))
print(collections.Counter(res.values()))
print()
for k,v in sorted(res.items()):
    if v!=404: print("  NON-404:",k,v)
open(CACHE+r"\_manifest_k10_20260901.json","w").write(json.dumps(recs,indent=1))
import hashlib
print("manifest_sha256_after_reprobe",hashlib.sha256(open(CACHE+r"\_manifest_k10_20260901.json","rb").read()).hexdigest())
```

**Row 20 — manifest gap closure and reconciliation**

```python
import os,csv,io,json,zipfile,hashlib,datetime as dt
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
recs=json.load(open(os.path.join(CACHE,"_manifest_k10_20260901.json")))
fixed=0
for r in recs:
    if r["outcome"].startswith("HTTP_200_WRITTEN"): continue
    fp=os.path.join(CACHE, r["symbol"]+"-"+r["instrument"]+"-"+r["month"]+".zip")
    if not os.path.exists(fp): continue
    b=open(fp,"rb").read()
    ts=[]
    with zipfile.ZipFile(fp) as z, z.open(z.namelist()[0]) as f:
        for row in csv.reader(io.TextIOWrapper(f)):
            if row and row[0] and row[0][0].isdigit():
                t=int(row[0])
                if r["instrument"]!="fund" and t>10**14: t//=1000
                ts.append(t)
    r.update({"outcome":"HTTP_200_WRITTEN_RUN2","bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),
              "rows":len(ts),"dup_ts":len(ts)-len(set(ts)),
              "non_monotonic":sum(1 for i in range(1,len(ts)) if ts[i]<ts[i-1]),
              "retrieved_utc":dt.datetime.utcfromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%dT%H:%M:%SZ")})
    fixed+=1
    print("closed_gap",r["symbol"],r["instrument"],r["month"],"rows",len(ts),"bytes",len(b))
open(os.path.join(CACHE,"_manifest_k10_20260901.json"),"w").write(json.dumps(recs,indent=1))
pres=[r for r in recs if r["outcome"].startswith("HTTP_200_WRITTEN")]
n404=[r for r in recs if r["outcome"]=="HTTP_404_NOT_PUBLISHED"]
oth=[r for r in recs if not r["outcome"].startswith("HTTP_200_WRITTEN") and r["outcome"]!="HTTP_404_NOT_PUBLISHED"]
files=os.listdir(CACHE)
print("gaps_closed",fixed)
print("manifest_expected",len(recs),"retrieved",len(pres),"http404_not_published",len(n404),"other_unresolved",len(oth))
print("cache_files_on_disk",len(files),"cache_bytes",sum(os.path.getsize(os.path.join(CACHE,x)) for x in files))
print("total_dup_ts",sum(r.get("dup_ts",0) for r in pres),"total_non_monotonic",sum(r.get("non_monotonic",0) for r in pres))
print("final_manifest_sha256",hashlib.sha256(open(os.path.join(CACHE,"_manifest_k10_20260901.json"),"rb").read()).hexdigest())
```

**Row 21 — arithmetic identity checks**

```python
def neff(n,rho): return n*(1-rho)/(1+rho)
print("--- effective-N formula Neff = N(1-rho)/(1+rho) ---")
print("current base    15, rho 0.317 ->",round(neff(15,0.317),2),"| script 7.78")
print("current stress  15, rho 0.342 ->",round(neff(15,0.342),2),"| script 7.35")
print("extended        24, rho 0.708 ->",round(neff(24,0.708),2),"| script 4.10")
print()
print("--- mean = total / n ---")
print("current base   277.4/15 =",round(277.4/15,2),"| script 18.50")
print("current stress 244.1/15 =",round(244.1/15,2),"| script 16.28")
print("extended      4149.4/24 =",round(4149.4/24,2),"| script 172.89")
print()
print("--- win_rate x n = integer positive months ---")
print("current 0.733*15 =",round(0.733*15,3),"-> 11 of 15 rich months")
print("extended 0.875*24 =",round(0.875*24,3),"-> 21 of 24 rich months")
print("current over ALL 18 calendar months (3 empty = flat, not positive): 11/18 =",round(11/18,3))
print("extended over ALL 24 calendar months: 21/24 =",round(21/24,3))
print()
print("--- coin-month denominators ---")
print("current  n_up+n_dn = 30+37 =",30+37,"| n_coin_month_fills 67")
print("extended n_up+n_dn = 59+54 =",59+54,"| n_coin_month_fills 113")
print("current  avg_basket*rich = 4.47*15 =",round(4.47*15,2),"| 67")
print("extended avg_basket*rich = 4.71*24 =",round(4.71*24,2),"| 113")
print()
print("--- sum(year buckets) vs up/down split (both sum ALL coin-months) ---")
print("current  years 1501.4+62.5 =",round(1501.4+62.5,1),"| up+down 1377.8+186.6 =",round(1377.8+186.6,1),"| delta",round((1377.8+186.6)-(1501.4+62.5),1))
print("extended years 24238.1+1567.7 =",round(24238.1+1567.7,1),"| up+down 20788.3+5017.1 =",round(20788.3+5017.1,1),"| delta",round((20788.3+5017.1)-(24238.1+1567.7),1))
print()
print("--- NOTE: monthly total_bps is NOT comparable to sum(year buckets) ---")
print("current  monthly total_bps 277.4 (mean of basket per month, minus amortized exit cost) vs coin-month year-sum 1563.9")
print("extended monthly total_bps 4149.4 vs coin-month year-sum 25805.8")
print()
print("--- extended per-year coin-month counts (from independent occupancy recompute) ---")
c2021=[6,6,7,7,7,7,7,6,6,6,7,6]; c2022=[6,6,5,4,4,3,1,2,1,1,1,1]
print("2021 fills",sum(c2021),"2022 fills",sum(c2022),"total",sum(c2021)+sum(c2022))
print("2021 mean bp/coin-month",round(24238.1/sum(c2021),1),"| 2022",round(1567.7/sum(c2022),1))
print("2021 share of coin-month net:",round(24238.1/(24238.1+1567.7),3))
```

**Row 22 — independent occupancy recompute (declared causal filter only)**

```python
import os,csv,io,json,zipfile,datetime as dt
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
SY=["BTCUSDT","ETHUSDT","ADAUSDT","BNBUSDT","DOTUSDT","SOLUSDT","XRPUSDT"]
def ms(y,m): return int(dt.datetime(y,m,1,tzinfo=dt.timezone.utc).timestamp()*1000)
def nextm(y,m): return (y+1,1) if m==12 else (y,m+1)
def prevm(y,m,k):
    i=y*12+(m-1)-k; return i//12, i%12+1
fund={}
for s in SY:
    rows=[]
    for fn in os.listdir(CACHE):
        if fn.startswith(s+"-fund-") and fn.endswith(".zip"):
            with zipfile.ZipFile(os.path.join(CACHE,fn)) as z, z.open(z.namelist()[0]) as f:
                for row in csv.reader(io.TextIOWrapper(f)):
                    if row and row[0] and row[0][0].isdigit(): rows.append((int(row[0]),float(row[2])))
    rows.sort(); fund[s]=rows
def occ(start,end):
    out=[]; y,m=start
    while (y,m)<=end:
        lo=ms(y,m); lo3=ms(*prevm(y,m,3)); b=[]
        for s in SY:
            xs=[r for t,r in fund[s] if lo3<=t<lo]
            if xs and (sum(xs)/len(xs))*1e4 > 0.20: b.append(s)
        out.append(((y,m),b)); y,m=nextm(y,m)
    return out
for label,(st,en) in [("CURRENT 2025-01..2026-06",((2025,1),(2026,6))),("EXTENDED 2021-01..2022-12",((2021,1),(2022,12)))]:
    o=occ(st,en)
    rich=[x for x in o if x[1]]; empty=[x for x in o if not x[1]]
    print("==",label)
    print("   months_total",len(o),"rich",len(rich),"empty",len(empty),
          "coin_months",sum(len(b) for _,b in o),
          "avg_basket_when_rich",round(sum(len(b) for _,b in rich)/len(rich),2) if rich else None,
          "min",min((len(b) for _,b in rich),default=0),"max",max((len(b) for _,b in rich),default=0))
    if empty: print("   EMPTY-BASKET MONTHS:",[f"{y}-{m:02d}" for (y,m),_ in empty])
    print("   basket sizes:",[(f"{y}-{m:02d}",len(b)) for (y,m),b in o])
```

**Row 25 — post-review verification**

```python
import json,os,hashlib
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
recs=json.load(open(os.path.join(CACHE,"_manifest_k10_20260901.json")))
EVAL=[f"{y}-{m:02d}" for y in (2021,2022) for m in range(1,13)]
rows=[(r["rows"],r["symbol"],r["instrument"],r["month"]) for r in recs if r["month"] in EVAL and r["instrument"]!="fund"]
rows.sort()
print("min daily bars in EVAL window:",rows[:6])
zips=[f for f in os.listdir(CACHE) if f.endswith(".zip")]
zb=sum(os.path.getsize(os.path.join(CACHE,f)) for f in zips)
mb=os.path.getsize(os.path.join(CACHE,"_manifest_k10_20260901.json"))
print("zip_files",len(zips),"zip_bytes",zb,"manifest_bytes",mb,"total",zb+mb)
p=r"C:\Projects\CryptoMaster_srv\scripts\research\funding_carry_robustness.py"
b=open(p,"rb").read()
print("worktree_sha256",hashlib.sha256(b).hexdigest())
print("crlf_count",b.count(b"\r\n"),"lf_normalized_sha256",hashlib.sha256(b.replace(b"\r\n",b"\n")).hexdigest())
```

**Row 26 — deficit localisation**

```python
import json,os,calendar
CACHE=r"C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901"
recs=json.load(open(os.path.join(CACHE,"_manifest_k10_20260901.json")))
EVAL=[f"{y}-{m:02d}" for y in (2021,2022) for m in range(1,13)]
for r in recs:
    if r["month"] in EVAL and r["instrument"]!="fund":
        y,m=int(r["month"][:4]),int(r["month"][5:]); dim=calendar.monthrange(y,m)[1]
        if r["rows"]<dim: print("deficit",r["symbol"],r["instrument"],r["month"],"rows",r["rows"],"days_in_month",dim,"missing",dim-r["rows"])
```

---

## 13. Counters and integrity

```text
real orders initiated by this session                          = 0
private exchange calls initiated by this session                = 0
public historical HTTP requests                                 = NOT_VERIFIED
production writes initiated by this session                     = 0
deployment actions initiated by this session                    = 0
research-cache writes initiated by this session                 = 1596
source-script edits initiated by this session                   = 0
runtime/data/SQLite/WAL/SHM writes initiated by this session     = 0
runtime metadata/content identity                               = NOT_VERIFIED
```

**Why `public historical HTTP requests = NOT_VERIFIED`.** The exactly accountable requests are
1733: 1638 in run 1 (7 symbols × 3 instruments × 78 months, all attempted against an empty cache),
47 in run 2 (only the archives still absent), 47 HEAD re-probes, and 1 connectivity probe. The two
aborted runs described in §3.2 issued a further unrecorded number of requests before being stopped;
the loader keeps no request log, so the true total cannot be stated as a literal integer. The
verified lower bound is 1733.

**Composition of `research-cache writes = 1596`:** 1592 archive files (1591 in run 1, 1 in run 2),
3 writes of `_manifest_k10_20260901.json` (build, re-probe update, gap-closure update), and 1
write-permission probe file that was created and immediately deleted. Files currently on disk in the
cache: **1593** (1592 archives + 1 manifest).

**Write scope.** Exactly two locations were written by this session:

```text
C:\Projects\CryptoMaster_srv\audit_k10_cache_20260901\      (research cache; 1592 archives + 1 manifest)
C:\Projects\CryptoMaster_srv\EXTERNAL_AUDIT_K10_REPORT_2026-09-01.md   (this report)
```

Nothing else was written. No `.env`, credential, API key, service-account file, runtime state, paper
outbox, SQLite/WAL/SHM file, backup or learning store was read or written. No Git
reset/checkout/commit/push was performed — Git use was read-only inspection (`log`, `status`,
`show`). No shell redirection or ad-hoc writer was used to manufacture any result file; the result
JSON was captured as bounded tool output and the manifest was produced by reading the cache. No
application or production module was imported. No pytest was run. No package was installed and no
environment-wide configuration was altered.

**Ownership.** The research scripts, charter, findings documents and the Kolo 9 package are
pre-existing artifacts owned by prior sessions and were **read only**. The only artifacts owned by
this session are the research cache and this report.

**Independent review.** An independent read-only adversarial review of the draft was obtained
(Section 6 of the governing prompt). It returned `APPROVED WITH REQUIRED CORRECTIONS` with 1
BLOCKER, 2 MAJOR, 10 MINOR and 3 NIT findings. Every finding was independently re-verified before
acceptance and every one was applied to this document: the placeholder commands in §12 were replaced
with literal bodies (§12.1); the decision-matrix derivation now disposes of row 2 explicitly (§10.1,
§10.2); the false "verbatim / none was reworded" claim about the charter thresholds was replaced
with the literal charter text plus disclosure of two PASS-direction narrowings (§5.1); cache bytes
corrected to 2534438 zip-only; the minimum daily-bar figure corrected from 28 to 25 with the
deficits located (§4.3); §9 split into genuine cross-checks and by-construction identities; the
"correction to Kolo 9" framing in §6.1 withdrawn; the seven-vs-six check count fixed in §6; the
`sys.path` transcript restored to literal (§3.1); per-year fill provenance added (§9.3); the
`V2_EXTENDED_HISTORY = PASS` token qualified (§8); the expectancy unit corrected (§5); PF added as a
thinness symptom (§5.2 item 4); the CRLF/LF digest qualifier added (§2); "size 1 from 2022-07"
corrected to "1–2"; and the 46-vs-47 re-probe count reconciled (§4.1). This paragraph describes the
**final** bytes of this report, which were re-reviewed after correction.

**Status dimensions used in this report:** `REPORTED`, `CURRENT_OBSERVED`, `PASS`, `FAIL`,
`NOT_RUN`, `INCOMPLETE_DATA`, `NOT_VERIFIED`. No `PASS` was written for any calculation whose raw
data, denominator or source identity is missing, and no synthetic arithmetic check was converted
into live evidence.

**REAL trading = ABSOLUTE NO-GO. Kolo 9's NO-GO stands. This session authorizes nothing.**
