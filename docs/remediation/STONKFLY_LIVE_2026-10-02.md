# Stonkfly in the canonical CryptoMaster runtime — 2026-10-02, updated 2026-10-06

## A. Audited and deployed system

Canonical project: `/opt/cryptomaster`; branch `main`; existing HEAD
`f3967fe8701e683347d34fe6accd511e055e1414`. Existing uncommitted changes were
preserved. Release `stonkfly-4gb-20261001` changes 14 scoped files in place;
archive SHA-256 `3b005cb4e915b113e6e91e7ce555f5f5d49718dc88df1bf801d021667cb7a507`.
Code backup: `/opt/cryptomaster_deploy_backups/stonkfly-4gb-20261001`.

One trading service remains `cryptomaster.service`, started through
`/usr/bin/python3 -u /opt/cryptomaster/start.py` (Python 3.12.3). The existing
separate dashboard was not restarted or replaced. No branch, repository clone,
trading daemon, executor or systemd unit was added.

P0 authority remains `src/services/p0_segment_ev_gate.py`, centrally enforced by
the signal router and final `paper_trade_executor.py` admission. The existing
V5 metrics publisher, Firebase quota guard and outbox carry bounded health
telemetry. Research uses the existing `shadow_excursion.sqlite`, separate from
portfolio statistics. No history, database, epoch or learning state was reset.

## B. Findings and corrections

| Severity | Evidence and resolution |
|---|---|
| P0 | `start.py` executed core startup on multiprocessing's `__mp_main__` import, potentially starting a second core. Startup is now guarded. Both simulated import and actual CPython spawn regression tests pass. |
| P1 | Existing links in an artifact build tree could redirect upstream writes. Check the whole existing tree before importing the pinned preparation code. |
| P1 | Benchmark provenance omitted dependency versions required by actual checkpoint identity. Preserve and validate the dependency map; real plastic checkpoint recovery now succeeds. |
| P1 | An operator benchmark timeout could orphan its separate worker process group. Use graceful termination, owned descendant PID/birth tracking and bounded cleanup verification. |
| P1 | Dynamic exit metadata contained a `TrendFeatures` dataclass which blocked durable settlement and flooded logs. The October 6 close hotfix preserves dataclass journal evidence and excludes only recomputable feature caches from position snapshots. |
| P1 | A research SQLite failure disabled Stonkfly without preserving its SQLite result code. The October 6 evidence release adds bounded diagnostics and transaction-only retry for explicit BUSY/LOCKED; FULL/IOERR/corruption remain fail-closed. |
| P2 | The previous 16 GiB budget was a recommendation, not a measured requirement. Full-model measurements demonstrate operation on this 3.73 GiB host with explicit limits. |
| P2 | First actual initialization exhausted its 2 GiB virtual-address limit during a temporary NumPy membership allocation. `MALLOC_ARENA_MAX=2` and `ARROW_IO_THREADS=1` resolve this without changing model equations, topology, threshold or neural timestep. |

The first failed resource test created no signal or trade. Stonkfly remained
disabled until the corrected deployment environment passed both actual model
benchmarks. Review approval covered the code and activation helper before use.

## C. Files changed in this release

| Path | Change and safety effect |
|---|---|
| `start.py` | Import-safe launcher; one canonical core on spawned workers. |
| `src/services/stonkfly/config.py` | Explicit 4 GiB profile: interval >=300 s, startup available >=2.5 GiB, worker address space <=2 GiB, host reserve >=0.75 GiB. Disabled default preserved. |
| `src/services/stonkfly/artifacts.py` | Full pinned dataset preparation/verification, safe paths and atomic publication. |
| `src/services/stonkfly/backend.py` | Official graph/NT locks independently verified; runtime dependencies bound to model/checkpoint identity. |
| `src/services/stonkfly/benchmark.py` | Finite offline real inference and sequential plastic recovery, separate temporary state, no signal/evidence/execution entry. |
| `src/services/stonkfly/runtime.py` | Real RSS/HWM/virtual memory samples and continuing host reserve guard, including idle periods. |
| `scripts/prepare_stonkfly_data.py` | Explicit plan/prepare/verify command; no dependency installation or model download during bot startup. |
| `scripts/stonkfly_research.py` | Preflight resource fields and explicit finite benchmark mode. |
| `tests/test_stonkfly_artifacts.py` | Source/data integrity, no pickle, links, traversal, graph shapes and failed downloads. |
| `tests/test_stonkfly_benchmark.py` | Resource guard, crashes/timeouts, cleanup, dependency identity and plastic recovery. |
| `tests/test_stonkfly_resource_profile.py` | Safe defaults and bounded profile configuration. |
| `tests/test_stonkfly_resources.py` | Real resource protocol, missing/invalid probes, memory pressure and stale outputs. |
| `tests/test_stonkfly_spawn_entrypoint.py` | No second core import/start in a real spawned process. |
| `docs/remediation/STONKFLY_RESOURCE_ADAPTATION_2026-10-01.md` | Resource design, installation and recovery contract. |

The existing unit's Stonkfly drop-in now explicitly enables **frozen shadow**,
BTCUSDT only, observation-only semantics, disabled reward, the 4 GiB profile,
external package paths and the measured allocator/thread settings. Backup of
the prior disabled configuration is in the release directory.

## D. Actual decision and evidence flow

```text
Existing Binance bookTicker / internal candle and quote cache
  → existing P0.8+ evaluation callback and regime classifier
  → bounded Stonkfly market offer (BTCUSDT, one per >=300 s)
  → deterministic 320×180 RGB frame, last <=100 closed candles
  → one process owned by cryptomaster.service, genuine full connectome
  → StrategySignal with neural scalars, input hash and provenance
  → existing signal router: shadow-only rejection for execution
  → ShadowExcursionRecorder prediction + neutral 600 s price trajectory
  → separate research evidence, existing quota-controlled summary telemetry
```

The first live decision was
`e8c21be2cbf4bae3758413852c99f2c88678a10559f5f2fd6dbee2d4b615ac82`:
BUY observation, left 14 Hz, right 24 Hz, difference 10 Hz, 14 gate spikes,
150593 total spikes, 1.253 s compute, 1.263 s signal age, `stale=false`.
The row records `shadow_only=true`, `strict_ev=false`,
`readiness_eligible=false`, `execution_allowed=false`.

BUY/SELL/HOLD remain prediction labels. SELL is not silently mapped to a
futures SHORT. No position size or exit policy comes from neural strength.
The first prediction did not change portfolio positions or trade counts.

## E. Execution and learning boundaries

The earlier durable close journal and idempotent paper decision ID handling
remain in place; this resource release makes no accounting or settlement
change. Their regressions, P0, final broker admission, quota/outbox and central
router regressions passed on Linux alongside the new tests.

`stonkfly_frozen_v1` and `stonkfly_plastic_v1` remain separate source identities.
Only frozen is continuously active. Plastic was measured offline, including
save/restart/restore. No live portfolio reward is injected. The measured
controls had zero KC spikes and zero changed edges in both variants, so they
provide **no evidence of learned memory**. Reward attribution and frozen-vs-
plastic economic comparison remain research work, not a readiness bypass.

## F. Verification

| Check | Result |
|---|---|
| Full local `tests/` suite, final source | 2707 PASS, 17 environment/platform skips |
| Focused Stonkfly/launcher suite | 277 PASS, 2 Windows platform skips |
| Actual service Python Linux regression suite | 673 PASS, 0 skips |
| Syntax and scoped diff checks | PASS |
| Original raw source SHA-256, 11 graph arrays, neuron ordering/NT mapping | PASS |
| Actual full-model frozen, 3 observations | PASS |
| Actual full-model plastic, 3 observations + sequential recovery observation | PASS, restore VERIFIED |
| First live BTC observation through main router/evidence | PASS |

Initial Linux artifact tests exposed a harness-location problem: temporary
fixtures lived inside the production Git checkout, correctly rejected by the
external-data guard. Disposable code and fixture directories were moved to
siblings under `/tmp`; production protections were not weakened. Initial
local unscoped pytest collection encountered an obsolete root test launcher;
the actual `tests/` suite above is the final validated suite.

## G. Measured resources

| Measurement | Frozen | Plastic |
|---|---:|---:|
| Model startup | 4.235 s | 6.940 s |
| Neural compute, first 3 controls | 1.167–1.304 s | 1.240–1.394 s |
| End-to-end response including checkpoint | 1.168–1.305 s | 2.929–3.091 s |
| Peak resident memory | 946065408 B | 947683328 B |
| Resident memory after inference | 659668992 B | 658055168 B |
| Virtual address space after inference | 1807556608 B | 1807507456 B |

Plastic restoration: 5.205 s startup, 2.994 s response, peak RSS 946409472 B.
Measurements are from the real upstream kernel and complete graph. Both
benchmarks left the running core PID unchanged. At first live observation the
server had approximately 2.31 GiB available memory and one neural worker.

These are bounded initial measurements, not a long-run performance guarantee.
Exact event-loop lag and per-message WS throughput are not instrumented here;
the existing feed's connection, new observations, source freshness, process
stability and core lifecycle are checked after activation. CPU samples under
different market loads cannot establish a causal slowdown or improvement.

## H. Safety state

```text
TRADING_MODE=paper_train
ENABLE_REAL_ORDERS=false
LIVE_TRADING_CONFIRMED=false
STONKFLY_ENABLED=true
STONKFLY_MODE=shadow
STONKFLY_VARIANT=frozen
STONKFLY_DIRECTION_MODE=observation_only
STONKFLY_REWARD_MODE=disabled
STONKFLY_EXECUTION_ALLOWED=false (code invariant)
P0/RISK: existing central path retained
```

The startup gate verified a stable new PID, genuine neural initialization,
no incomplete closes and unchanged performance-epoch SHA-256
`876f98bcb6e34a1825e3a346c73d6512b524d1a172fb4c919cb08601539c231e`.
Activation record: `/opt/cryptomaster/.release-stonkfly-4gb-20261001/activated.json`.
To disable, set `STONKFLY_ENABLED=false` in the existing drop-in and restart
only the existing service; preserve datasets, checkpoints and evidence.

## I. Open risks and limits

No post-cost Stonkfly edge or WR improvement has been established. Short
controls emitted BUY for both variants; turning bias and inactive plastic
compartments must be investigated through predefined offline controls,
not tuned away on the same evaluation data. Live plastic reward remains off.
Observation-only trajectories do not constitute executed hypothetical trades
until explicit semantics and the existing cost/exit model are applied.

At activation the separate main paper epoch had 82 closes, 28 wins, 52 losses,
2 flats: WR 34.1463%, net -0.6540375 USD, PF 0.4660. The requested WR >50%
and positive P/L are not achieved. Those results predate Stonkfly observations.

Data and upstream license notices remain outside Git at
`/var/lib/cryptomaster/stonkfly`. Provenance uses pinned upstream commit
`78ef3e05ab0fa086032098558d893667068944a0`, source/model/dataset/config hashes
and actual runtime dependency versions. Raw matrices, checkpoints and neural
arrays are not sent to Firestore.

## J. Next evidence target

Keep frozen as the reproducible live baseline. Collect complete, fresh BTC
trajectories and compare frozen/plastic on identical chronological data,
costs and exit profiles, plus mirrored, matched-frequency random and flat
controls. At 300 s sampling and 600 s horizons, observations overlap; account
for dependence instead of treating every row as an independent trade.

Current P0 minimums remain: **30 closed outcomes per full segment, positive
average post-cost P/L, PF >=1.2 and timeout <=60%**. These minimums do not
prove statistical edge or WR >50%. No sample count automatically activates
the reserved Stonkfly shadow source; eligibility requires a separate,
evidence-backed review. Results may correctly conclude NO EDGE.

## Post-activation observation window

The original process remained up for approximately 70 hours, but the neural
experiment stopped after 25 fresh BUY observations and 23 completed `ok`
trajectories. The existing cloud health retained
`stonkfly_status=evidence_error:OperationalError`, zero resource-guard trips,
zero worker errors and 2286 discarded path ticks. Therefore this was an
evidence-storage failure, not evidence of a model memory failure. The original
SQLite error code was not retained; its exact cause cannot be asserted.

On October 5 the filesystem was full and `/var/log` consumed about 11 GiB.
An unrelated dynamic-exit settlement bug was repeating on every market tick:
`TrendFeatures` in position metadata was not JSON serializable. This blocked
one ADA paper close and produced a large log flood. The failed close never
lost its position/evidence. It required an additional core repair before
continuing the experiment.

### October 6 incident repair

Release `close-metadata-20261006` changed only `paper_close_journal.py`, the
snapshot part of `paper_trade_executor.py`, and their two regression modules.
The journal preserves dataclass fields as structured JSON with strict finite
number checks. Open-position snapshots omit only the three recomputable
dynamic feature-cache fields; SL, trailing state, accounting and metadata are
preserved. Independent review approved the exact delta against deployed code.
Full suite: **2740 PASS, 17 skips**; actual Linux Python: **706 PASS, 0 skips**.
Release archive SHA-256:
`af43c46d8ec843f9081e5afd5dd3a70d9811cad5dd879278a3470f401c88e523`.

The archived `/var/log/syslog.1` was compressed losslessly: 2501445936 bytes
became 109203271 bytes in `syslog.1.gz`. Decompressed SHA-256 was verified:
`966ebc2d74a91d53fe0b5a2725cab7b07ca6536dffdbb9604280c11704ea364c`.
No historical database, trade or learning state was deleted. An earlier
verified duplicate model transfer archive (272240640 bytes) was also removed;
the verified installed model and build-host artifacts remain intact.

The same service restarted on October 6 at 06:19:03 UTC, PID 407209,
`NRestarts=0`. The stuck ADA decision
`paper_decision_6b4947ff4cb1047ee915209e931e8b5aa760c7146d0e4ba4da991b8af82374fb`
settled once, journal `stage=done`, `cache_done=1`, with no pending closes.
Its delayed actual paper exit was 0.26765, post-cost loss **-0.91284 USD**.
Existing quarantine policy marked the 12.08% price deviation; the complete
loss and feature evidence remain in the journal, while this quarantined close
is excluded from the normal learning/performance cohort. It is an operational
loss, not a profitable outcome or a reset of history.

Stonkfly was reinitialized with the same model/configuration and produced a
new fresh BTC observation
`39c2de7325db9e8e097038b275b06690bd5c257095f84eab7a81a0a3e285c3fe`.

### October 6 evidence persistence release

Release `stonkfly-evidence-20261006` was independently approved and applied to
the same checkout/service. Archive SHA-256:
`91bf21bebebc69f4c834b4a19c83fa72cb1bf67246a76173b08fcd9531be2aab`.
Backup: `/opt/cryptomaster_deploy_backups/stonkfly-evidence-20261006`.
Current deployment record:
`/opt/cryptomaster/.release-stonkfly-evidence-20261006/deployed.json`.

| File | Actual change and safety effect |
|---|---|
| `src/services/shadow_excursion_recorder.py` | Opt-in retry for explicit SQLite BUSY/LOCKED codes, including extended codes. Stonkfly uses a 50 ms SQLite wait and about a 1 s total retry budget. Only an atomic transaction is repeated after rollback, with the same decision/observation ID. Other recorders retain their previous 10 s timeout and no Python retry. Failed schema initialization closes its connection. |
| `src/services/stonkfly/runtime.py` | Enables that bounded policy on the existing research recorder. Records error type, phase, SQLite code/name and timestamp, plus error/retry counters. A fatal evidence error prevents a second write through shutdown flush. Queue loss marks paths unsuitable for evaluation; core trading continues independently. |
| `tests/test_stonkfly_evidence_recovery.py` | 23 regression cases, including actual SQLite BUSY locking and FULL via a temporary database page limit, transaction rollback, same-ID handling, deadline, sanitized diagnostics and prediction/evidence shutdown races. |

No SQLite journal-mode change, background writer, Firebase document stream,
market feed, model threshold or trading parameter was introduced. Schema and
evidence history remain intact. The existing live frozen configuration was
preserved byte-for-byte during deployment.

Final code verification for this release: **2763 PASS, 17 existing platform /
environment skips** in the complete isolated local `tests/` suite, and
**729 PASS, 0 skips** on the actual Linux Python. Tests use disposable code-only
snapshots without production databases, credentials or network access.
Syntax and scoped diff checks passed. Independent review approved the actual
delta against the previously deployed source archives.

The service restarted with PID **536950**, `NRestarts=0`; deployment readiness
passed at **2026-10-06 11:18:39 UTC**. It initialized the genuine frozen model,
connected the existing Binance bookTicker stream, retained the performance
epoch and had zero pending closes. The prior process had already demonstrated
nearly five hours of continuing inference after the close repair.

Immediately before this release there were **83 fresh observations, all BUY**,
with 77 completed `ok` trajectories and 2 `dropped` trajectories. The graceful
restart additionally preserved 2 `partial_shutdown` paths. Incomplete and
dropped paths must not be treated as complete trade outcomes. Mean neural
difference was 14.7229 Hz; BUY persistence 100%, direction flips 0. This is a
clear reason to investigate directional bias, not proof of predictive edge.

At that checkpoint the main paper cohort had **87 closes: 29 wins, 56 losses,
2 flats; WR 33.3333%, net -0.7196325 USD, PF 0.450754**. The separate quarantined
operational loss of -0.91284 USD described above remains outside that cohort.
The WR/P&L target is unmet. No Stonkfly hypothetical trade P&L or live plastic
learning benefit is claimed.

The operator's `isolated_safe_default_preflight` deliberately runs with the
disabled default environment, without the live model paths/profile. Its
missing-dependency/default-budget diagnostics are not the running process's
health. Live health uses the deployed PID/environment, actual neural output,
bounded telemetry and persisted evidence.

### Raw feature audit and remaining research boundary

A bounded, read-only primary-key audit at 11:22:41 UTC separated observations
by strategy, source hash and configuration. For the original 83-observation
cohort, difference ranged 8–20 Hz; gate spikes 8–14; KC spikes and changed
edges were zero. Median compute time was 1.345 s, maximum 5.961 s; maximum
decision age 5.984 s, below the unchanged 10 s freshness limit. Regimes were
62 SIDEWAYS, 18 BULL_TREND and 3 BEAR_TREND, all with BUY labels.

Among 77 complete paths, the descriptive Pearson correlation between neural
difference and the approximately 600 s gross midpoint return was 0.1203.
This is neither post-cost P&L nor an out-of-sample result: paths overlap and
the observations are serially dependent. No threshold was fitted. A random
control preserving an all-BUY label frequency necessarily produces the same
labels, so the current label stream offers no demonstrated advantage over
that control. Plastic learning benefit cannot be inferred from frozen data.

The new release produced a fresh decision with source hash
`8d613ffda52ad09c45ef49d3675dafcd3f83ba14f097ccc089789e9aa589d478` and unchanged
model/dataset/config identities. The audit keeps the two source versions
separate. Artifact: `_workspace/stonkfly-feature-audit-1791285761.json`.

Live integration feeds the central decision **evaluation** path and research
evidence. It does not yet authorize Stonkfly entries, adjust the core model's
weights or inject live rewards. The dynamic exit replay interface requires
the original time-ordered flow/trend contexts; neutral price paths alone
cannot reconstruct them faithfully. Therefore the current live dataset has
zero claimed closed hypothetical trades under that dynamic profile. Further
evidence collection/replay is required before an economic or learning claim.

## Stav při předání lokálnímu zadání 2026-10-07

Třicetiminutové pozorovací okno po nasazení prošlo (24 kontrol, 1802,95 s,
stejný PID, nové predikce a dokončené cesty, bez chyb). Následná kontrola
7. října však potvrdila další zastavení Stonkfly: **SQLITE_BUSY (5)** při
`path_tick`, čas chyby `1791292708.0027628`, sedm omezených retry. Zdroj se
správně vypnul bez executor vstupu; nejde o vyřešenou dlouhodobou dostupnost.
Konkrétní držitel zámku nebyl určen. Nelze tvrdit, že příčinou této chyby byl
plný disk, ani že stačí prodloužit timeout.

Hlavní služba zůstala aktivní s PID 536950 a NRestarts=0, bez rozpracovaných
close záznamů. Celkem bylo zachováno 106 predikcí, 98 `ok` cest, 2 `dropped`,
2 `partial_shutdown` a 4 nefinalizované predikce; Stonkfly portfolio closes=0.
Z nové verze pochází 23 predikcí a 21 `ok` cest. Paper kohorta měla 92 closes,
WR 32,6087 %, net -0,7995975 USD; dříve uvedená karanténní ztráta je zvlášť.

Systémová noční rotace mezitím sama přesunula původní velký log do
`/var/log/syslog.1` (9597106300 B); dostupných bylo 916496384 B. Připravený
operátorský helper pro zachování/kompresi aktivního logu **NEBYL spuštěn**.
Další serverové zásahy ani upload tohoto reportu nebyly provedeny: nově
vyžádané zadání `docs/codex_prompts/CODEX_STRATEGY_LEARNING_TASKS_2026-10-02.md`
a aktuální `AGENTS.md` omezují další práci na lokální kód bez SSH/deploy.
SQLITE_BUSY a prostor na serveru zůstávají otevřené provozní položky; nejsou
součástí čtyř lokálních úkolů strategie/učení.
