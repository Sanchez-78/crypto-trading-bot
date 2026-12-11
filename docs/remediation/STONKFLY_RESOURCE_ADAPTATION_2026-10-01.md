# Stonkfly: full-model resource adaptation, 2026-10-01

## Scope and actual runtime

Canonical checkout remains `/opt/cryptomaster`, branch `main`, HEAD
`f3967fe8701e683347d34fe6accd511e055e1414`. Only `cryptomaster.service`
owns trading and its optional neural child. No new bot, checkout, service,
market connection, executor, real order path or evidence reset is introduced.

The September 30 integration was deployed disabled. The original 16 GiB
minimum was an upstream recommendation used as a deployment budget, not a
measured model requirement. Inspection found about 287 MiB of persistent
full-model arrays before interpreter, loading and temporary allocations.
This estimate does not establish peak memory or inference latency.

## Implementation

* `start.py`: move startup side effects under the `__main__` guard. The actual
  systemd launcher previously ran the entire core when multiprocessing spawn
  re-imported it as `__mp_main__`. This was a critical activation blocker;
  runpy and real CPython spawn regression tests prove no second core startup.
* `src/services/stonkfly/config.py`: explicit `hetzner_4gb_v1` resource profile:
  300 s minimum observation interval, 3.5 GiB total and 2.5 GiB available at
  startup, worker virtual-address limit 2 GiB, ongoing host reserve 0.75 GiB.
  Default remains disabled. Neural duration, original graph and decoder are unchanged.
* `artifacts.py`, `scripts/prepare_stonkfly_data.py`: offline preparation on the
  Windows build host with NumPy/Pandas and isolated hash-pinned PyArrow. Verify
  original source SHA-256, three official raw inputs, all 11 graph arrays,
  166700 neuron IDs, 25582938 edges and ordered neurotransmitter lock. Dataset
  lives outside Git. Preserve MIT and MaleCNS attribution. Reject links,
  traversal, pickle, changed source, invalid archive shapes and corrupt artifacts.
* `backend.py`: independently verify the official dataset locks in addition
  to the installation manifest. Bind model provenance/checkpoints to actual
  Python, NumPy, Pandas and PyArrow versions.
* `runtime.py`: actual worker RSS/HWM/virtual-size telemetry and bounded
  once-per-second host memory reserve checks, including between observations.
  A failed probe or exhausted reserve disables only Stonkfly and terminates
  its process group. Bounded queues and the 10 s stale threshold remain.
* `benchmark.py`, `scripts/stonkfly_research.py --benchmark`: finite genuine
  neural inference on clearly labelled offline control frames. No signals,
  evidence, live checkpoints, subscriptions or trades. Plastic checks save
  and restore in two sequential workers using the same verified identity.
* Five focused test modules cover safe spawning, resource limits, artifact integrity,
  model orchestration, cleanup, checkpoint corruption and existing safeguards.

## Decision and learning path

Existing Binance stream → internal candle/quote history → deterministic frame
→ bounded worker → genuine frozen/plastic measurements → existing StrategySignal
and router → isolated shadow prediction/evidence in ShadowExcursionRecorder.
The two sources remain `stonkfly_frozen_v1` and `stonkfly_plastic_v1`.
BUY/SELL/HOLD are observation labels; SELL is not a futures SHORT. The existing
P0 and final paper admission reject these reserved shadow sources. No neural
confidence sizing and no P0 threshold changes.

Cloud telemetry is bounded scalar health, using the existing metrics publisher,
quota and outbox. Raw neuron arrays, graph data and frames are not uploaded.
Plasticity is research-only; attributable live reward remains disabled until
unambiguous outcome attribution and frozen comparison exist. Statistical
evidence and neural learning state are separate.

## Installation and recovery

Full dataset preparation occurs outside the server; transfer only verified
runtime data, neural-only upstream package and notices to
`/var/lib/cryptomaster/stonkfly`. PyArrow is isolated in its `dependencies`
directory. Existing NumPy/Pandas and bot dependencies are not upgraded.
The existing unit needs the external package/dependency paths plus
`STONKFLY_RESOURCE_PROFILE=hetzner_4gb_v1`; enable only after real benchmarks.
`STONKFLY_ENABLED=false` disables the module. Checkpoint identity mismatch or
corruption disables Stonkfly, preserves evidence and leaves the core running.

## Validation status

Implementation tests and measured deployment results are recorded below as
they complete. Estimates and fixture tests are not real-model measurements.
No claim of profitability is made. Before this activation the separate main
paper epoch had 65 closes, WR 33.8462%, net -0.5432325 USD, PF 0.4497;
Stonkfly was disabled throughout that period.

Full artifact preparation succeeded on the build host: all official graph
array hashes match, with no pruning. The 25-file runtime transfer was
272240640 bytes; archive SHA-256
`f70acb65e2b5241f722c3764345f26ae91a29d53ca5ec74a4b96064d167369e3`.
It was verified again on Hetzner and installed outside the checkout. Isolated
PyArrow 25.0.1 Linux wheel SHA-256:
`5389cdf79447ed1515c9e31620e6e1e2302249564d603f2ad727d4f6d313e4c3`.
No service activation was part of artifact installation.

Review also corrected two integration issues: reject pre-existing links in
the preparation output tree before importing the upstream writer; preserve
runtime dependency versions when validating plastic benchmark checkpoints.
The initial full test invocation accidentally collected a legacy root helper
which calls pytest itself; scoped collection of the actual `tests/` suite
passed 2693 tests with 17 environment/platform skips. Final targeted checks
include the subsequent launcher and provenance corrections.
