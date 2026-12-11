"""Benchmark orchestration fixtures; these never measure or impersonate a real model."""
from dataclasses import replace
import json
from pathlib import Path
import queue
from types import SimpleNamespace

import pytest

from src.services.stonkfly import benchmark as module
from src.services.stonkfly import runtime
from src.services.stonkfly.checkpoint import CheckpointStore
from src.services.stonkfly.config import MODEL_VERSION, StonkflyConfig, canonical_hash


class Channel(queue.Queue):
    def __init__(self):
        super().__init__(maxsize=1)
        self.on_put = None
        self.closed = False
        self.cancelled = False

    def put_nowait(self, item):
        if self.on_put:
            self.on_put(item)
        else:
            super().put_nowait(item)

    def cancel_join_thread(self):
        self.cancelled = True

    def close(self):
        self.closed = True


@pytest.fixture
def transport(tmp_path, monkeypatch):
    """Inject process/queues/probes; committed fixture bytes test real store integrity."""
    settings = SimpleNamespace(legacy=False, fail=None, compute=1.25, memory=3 * 1024 ** 3,
                               probes=0, processes=[], channels=[], received=[], renders=[], rendered_frames=[])
    checkpoint_root = tmp_path / "checkpoints"
    checkpoint_root.mkdir()
    settings.live = checkpoint_root / "production-checkpoint-sentinel"
    settings.live.write_bytes(b"unchanged live evidence")
    settings.config = StonkflyConfig(checkpoint_dir=str(checkpoint_root))

    class Process:
        pid = None  # no real process or OS process-group operation

        def __init__(self, target, args, name):
            assert target is module._worker and name == "stonkfly-benchmark"
            self.config, self.source, self.requests, self.responses = args
            self.alive = False
            self.terminated = False
            self.number = len(settings.processes)
            self.sequence = 0
            self.requests.on_put = self.infer
            self.provenance = dict(source_hash=self.source, model_hash="2" * 64, dataset_hash="3" * 64,
                                   connectome_version="fixture-connectome", config_signature=self.config.signature,
                                   strategy_id=self.config.strategy_id, checkpoint_hash="baseline",
                                   runtime_dependencies={"numpy": "2.4.4", "pandas": "3.0.2",
                                                         "pyarrow": "25.0.1", "python": "3.12.3"})
            if self.config.paired_enabled:
                self.provenance.update(strategy_id="stonkfly_paired_intrinsic_v1", experiment_protocol="paired_intrinsic_v1",
                    config_signature=canonical_hash({v: replace(self.config, variant=v).signature for v in ("frozen", "plastic")}),
                    pair_sequence=0)
                identity = {k: v for k, v in self.provenance.items() if k not in ("checkpoint_hash", "pair_sequence")}
                identity.update(model_version=MODEL_VERSION, brain_configuration_hash="4" * 64, plastic_edges_hash="5" * 64)
                directory = Path(self.config.checkpoint_dir) / "paired_intrinsic_v1"
            else:
                identity = {**self.provenance, "model_version": MODEL_VERSION}
                directory = Path(self.config.checkpoint_dir) / self.config.strategy_id
            self.store = CheckpointStore(directory, identity)
            self.observed = 0
            settings.processes.append(self)

        def checkpoint(self):
            self.sequence += 1
            record = self.store.save(lambda path: path.write_bytes(
                json.dumps({"fixture_only": True, "process": self.number, "sequence": self.sequence,
                            "observed": self.observed}).encode()))
            self.provenance["checkpoint_hash"] = record["sha256"]
            if self.config.paired_enabled:
                self.provenance["pair_sequence"] = self.observed
                record["pair_sequence"] = self.observed
            return record

        def start(self):
            assert all(not p.alive for p in settings.processes if p is not self)
            assert not self.config.enabled
            if settings.fail == "start":
                raise OSError("fixture start failure")
            self.alive = True
            if settings.fail == "initialization":
                self.responses.put_nowait(("error", "FixtureError"))
                return
            if self.config.variant == "plastic" or self.config.paired_enabled:
                saved = self.store.load()
                if saved:
                    self.provenance["checkpoint_hash"] = saved["sha256"]
                    self.observed = json.loads(saved["path"].read_text())["observed"]
                    if self.config.paired_enabled:
                        self.provenance["pair_sequence"] = self.observed
                else:
                    self.checkpoint()
            if self.number and settings.fail == "restore":
                self.provenance["checkpoint_hash"] = "f" * 64
            if self.number and settings.fail == "restore_dependencies":
                self.provenance["runtime_dependencies"] = {**self.provenance["runtime_dependencies"], "numpy": "other"}
            if self.config.paired_enabled and self.number and settings.fail == "restore_sequence":
                self.provenance["pair_sequence"] += 1
            if self.config.paired_enabled and self.number and settings.fail == "restore_frozen_history":
                self.frozen_history_reset_at = self.observed  # sequence/hash remain valid; neural history is wrong
            if self.config.paired_enabled and settings.fail == "common_signature":
                self.provenance["config_signature"] = "f" * 64
            if self.config.paired_enabled and settings.fail == "common_sequence_boolean":
                self.provenance["pair_sequence"] = False
            if not self.config.paired_enabled and self.number and settings.fail == "reference_dataset":
                self.provenance["dataset_hash"] = "f" * 64
            ready = ("ready", dict(self.provenance))
            if not settings.legacy:
                ready += ({"rss_bytes": 123, "hwm_bytes": 234, "virtual_bytes": 345},)
            self.responses.put_nowait(ready)

        def infer(self, item):
            frame, reward = item
            assert reward == "none"
            assert frame.input_sha256 in settings.rendered_frames
            self.frame_index = settings.rendered_frames.index(frame.input_sha256)
            settings.received.append((self.number, item))
            if settings.fail in ("timeout", "crash"):
                if settings.fail == "crash":
                    self.alive = False
                return
            if settings.fail == "inference":
                self.responses.put_nowait(("error", "FixtureError"))
                return
            self.observed += 1
            if self.config.paired_enabled:
                rows = []
                for variant in ("frozen", "plastic"):
                    cfg = replace(self.config, variant=variant)
                    before = {**self.provenance, "strategy_id": cfg.strategy_id, "config_signature": cfg.signature}
                    neural = self.neural(variant)
                    if settings.fail == "cross_contamination" and variant == "plastic":
                        neural["gate_spikes"] += 1
                    if settings.fail == "result_provenance":
                        before["dataset_hash"] = "f" * 64
                    if settings.fail == "variant_signature" and variant == "plastic":
                        before["config_signature"] = replace(self.config, variant="frozen").signature
                    if settings.fail == "pair_protocol":
                        before["experiment_protocol"] = "wrong-protocol"
                    if settings.fail == "shared_hash" and variant == "plastic":
                        before["checkpoint_hash"] = "e" * 64
                    rows.append((variant, neural, before, settings.compute))
                checkpoint = self.checkpoint()
                if settings.fail == "corrupt_checkpoint":
                    (self.store.directory / (checkpoint["sha256"] + ".npz")).write_bytes(b"corrupt fixture")
                if settings.fail == "corrupt_restored_checkpoint" and self.number == 1:
                    (self.store.directory / (checkpoint["sha256"] + ".npz")).write_bytes(b"corrupt restored fixture")
                if settings.fail == "missing_checkpoint":
                    checkpoint = None
                if settings.fail == "checkpoint_identity":
                    checkpoint = {**checkpoint, "identity": {**checkpoint["identity"], "model_hash": "f" * 64}}
                if settings.fail == "checkpoint_sequence":
                    checkpoint["pair_sequence"] += 1
                if settings.fail == "duplicate_variant":
                    rows[1] = rows[0]
                if settings.fail == "row_order":
                    rows.reverse()
                if settings.fail == "missing_variant":
                    rows.pop()
                wall = getattr(settings, "paired_wall", 3.0)
                self.responses.put_nowait(("paired_result", tuple(rows), wall, checkpoint,
                    {"rss_bytes": 250, "hwm_bytes": 450, "virtual_bytes": 550}))
                return
            before = dict(self.provenance)
            checkpoint = self.checkpoint() if self.config.variant == "plastic" else None
            if settings.fail == "corrupt_checkpoint":
                (self.store.directory / (checkpoint["sha256"] + ".npz")).write_bytes(b"corrupt fixture")
            if settings.fail == "missing_checkpoint":
                checkpoint = None
            if settings.fail == "result_provenance":
                before["dataset_hash"] = "bad dataset"
            neural = self.neural(self.config.variant)
            result = ("result", neural, before, settings.compute, checkpoint)
            if not settings.legacy:
                result += ({"rss_bytes": 150, "hwm_bytes": 250, "virtual_bytes": 350},)
            self.responses.put_nowait(result)

        def neural(self, variant):
            neural = {"left_hz": 1.0, "right_hz": 3.0, "difference_hz": 2.0, "gate_spikes": 2}
            if getattr(settings, "paired_fixture", False):
                # Variant-specific history catches reset-after-restore and state leakage.
                observed = self.observed - getattr(self, "frozen_history_reset_at", 0) if variant == "frozen" else self.observed
                neural["gate_spikes"] = observed * (1 if variant == "frozen" else 2) + self.frame_index * 10
            if settings.fail == "neural":
                neural["left_hz"] = float("nan")
            return neural

        def is_alive(self):
            return self.alive

        def terminate(self):
            self.alive = False
            self.terminated = True

        def kill(self):
            pytest.fail("fixture process already terminated")

        def join(self, *, timeout):
            assert timeout <= 1

    def channel(*, maxsize):
        assert maxsize == 1
        if settings.fail == "second_queue" and len(settings.channels) == 1:
            raise OSError("fixture queue allocation failure")
        result = Channel()
        settings.channels.append(result)
        return result

    def probe():
        settings.probes += 1
        return settings.memory

    def render(candles, timestamp, *, frame_profile):
        assert len(candles) == 100 and candles[-1]["close_time"] < timestamp
        settings.renders.append((timestamp, frame_profile))
        digest = canonical_hash({"candles": candles, "timestamp": timestamp}) if getattr(settings, "paired_fixture", False) else "control-input"
        settings.rendered_frames.append(digest)
        return SimpleNamespace(rgb=b"fixture-frame", input_sha256=digest)

    monkeypatch.setenv("TRADING_MODE", "paper_train")
    for name in ("ENABLE_REAL_ORDERS", "REAL_ORDERS_ALLOWED", "LIVE_TRADING_CONFIRMED"):
        monkeypatch.setenv(name, "false")
    monkeypatch.setenv("PAPER_ONLY_MODE", "true")
    monkeypatch.setattr(module, "preflight", lambda config: ())
    monkeypatch.setattr(module, "source_signature", lambda: "1" * 64)
    monkeypatch.setattr(module, "render_frame", render)
    monkeypatch.setattr(module.multiprocessing, "get_context", lambda method: SimpleNamespace(Queue=channel, Process=Process)
                        if method == "spawn" else pytest.fail("spawn required"))
    monkeypatch.setattr(runtime, "host_available_memory_bytes", probe)
    monkeypatch.setattr(runtime.StonkflyRuntime, "start", lambda *a: pytest.fail("live runtime start forbidden"))
    monkeypatch.setattr(runtime.StonkflyRuntime, "accept", lambda *a: pytest.fail("signal/evidence delivery forbidden"))
    yield settings
    assert settings.live.read_bytes() == b"unchanged live evidence"
    assert all(not process.alive for process in settings.processes)
    assert all(channel.closed and channel.cancelled for channel in settings.channels)
    root = checkpoint_root / "benchmarks"
    assert not root.exists() or list(root.iterdir()) == []


@pytest.mark.parametrize("legacy", [False, True])
def test_frozen_benchmark_reports_only_received_measurements_and_keeps_runtime_disabled(transport, legacy):
    transport.legacy = legacy
    original = transport.config
    report = module.benchmark(original)
    assert report["status"] == "MEASURED" and report["input_kind"] == "offline_control_only"
    assert len(report["observations"]) == len(transport.received) == 3
    assert report["observations"][0]["compute_seconds"] == 1.25
    assert report["observations"][0]["neural"]["difference_hz"] == 2
    assert report["startup_resources"] == (None if legacy else {"rss_bytes": 123, "hwm_bytes": 234, "virtual_bytes": 345})
    assert report["observations"][0]["resources"] == (None if legacy else {"rss_bytes": 150, "hwm_bytes": 250, "virtual_bytes": 350})
    assert report["restore_check"]["status"] == "NOT_APPLICABLE"
    assert transport.probes > 0 and not original.enabled
    assert not report["execution_allowed"] and not report["readiness_eligible"]
    assert not report["economic_performance_evaluated"] and not report["live_checkpoint_modified"]
    assert original.max_signal_age_seconds == 10 and original.max_price_move_bps == 10
    assert len(transport.processes) == 1 and transport.processes[0].terminated
    assert transport.processes[0].config.checkpoint_dir != original.checkpoint_dir
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("legacy", [False, True])
def test_plastic_restore_uses_identical_config_and_committed_bytes_in_sequential_workers(transport, legacy):
    transport.legacy = legacy
    report = module.benchmark(replace(transport.config, variant="plastic"), observations=2)
    assert len(transport.processes) == 2
    first, second = transport.processes
    assert first.config == second.config and first.source == second.source
    assert first.terminated and second.terminated
    assert [number for number, _ in transport.received] == [0, 0, 1]
    restored = report["restore_check"]
    assert restored["status"] == "VERIFIED"
    assert restored["checkpoint_hash"] == report["final_provenance"]["checkpoint_hash"]
    assert restored["provenance"] == report["final_provenance"]
    # Actual backend checkpoint identity includes this map. Omitting it from the
    # benchmark projection must fail the real CheckpointStore.load above.
    assert restored["provenance"]["runtime_dependencies"] == first.store.identity["runtime_dependencies"]
    assert report["provenance"]["runtime_dependencies"] == {
        "numpy": "2.4.4", "pandas": "3.0.2", "pyarrow": "25.0.1", "python": "3.12.3"}
    assert restored["observation"]["checkpoint_saved"]
    assert restored["observation"]["compute_seconds"] == 1.25


def test_optional_restore_skip_is_explicit_and_not_reported_verified(transport):
    report = module.benchmark(replace(transport.config, variant="plastic"), restore_check=False)
    assert report["restore_check"] == {"status": "SKIPPED"}
    assert len(transport.processes) == 1


@pytest.mark.parametrize("value", [True, False, 0, -1, 11, 1.0, 3.5, "3", None])
def test_observation_count_must_be_bounded_integer_before_preflight(transport, monkeypatch, value):
    monkeypatch.setattr(module, "preflight", lambda config: pytest.fail("invalid count reached preflight"))
    with pytest.raises(ValueError, match="bounded_benchmark"):
        module.benchmark(transport.config, observations=value)
    assert not transport.processes


def test_restore_option_requires_boolean(transport):
    with pytest.raises(ValueError, match="boolean_restore"):
        module.benchmark(transport.config, restore_check="false")


@pytest.mark.parametrize("change,reason", [({"enabled": True}, "disabled_runtime"),
    ({"variant": "plastic", "reward_mode": "attributable_trade_outcome"}, "reward_must_be_disabled"),
    ({"checkpoint_dir": "relative"}, "absolute_benchmark")])
def test_unsafe_configuration_is_rejected_before_worker(transport, change, reason):
    with pytest.raises(ValueError, match=reason):
        module.benchmark(replace(transport.config, **change))
    assert not transport.processes


def test_real_execution_environment_is_rejected(transport, monkeypatch):
    monkeypatch.setenv("ENABLE_REAL_ORDERS", "true")
    with pytest.raises(ValueError, match="real_orders"):
        module.benchmark(transport.config)
    assert not transport.processes


def test_preflight_blockers_produce_no_measurements_or_temporary_checkpoint(transport, monkeypatch):
    monkeypatch.setattr(module, "preflight", lambda config: ("dataset_missing",))
    result = module.benchmark(transport.config)
    assert result == {"status": "BLOCKED", "blockers": ("dataset_missing",), "execution_allowed": False}
    assert not transport.processes and not transport.renders
    assert not (Path(transport.config.checkpoint_dir) / "benchmarks").exists()


@pytest.mark.parametrize("available", [None, 0, 1024, float("nan")])
def test_disabled_main_config_still_enforces_benchmark_memory_guard_before_spawn(transport, available):
    transport.memory = available
    with pytest.raises(RuntimeError, match="resource_"):
        module.benchmark(transport.config)
    assert transport.probes == 1 and not transport.processes


@pytest.mark.parametrize("failure", ["start", "initialization", "inference", "neural", "result_provenance", "second_queue"])
def test_failure_cleans_process_channels_and_temporary_artifacts_without_evidence(transport, failure):
    transport.fail = failure
    with pytest.raises((OSError, RuntimeError, ValueError)):
        module.benchmark(transport.config)


@pytest.mark.parametrize("failure,reason", [("timeout", "worker_timeout_or_shutdown"), ("crash", "worker_crashed")])
def test_stalled_or_crashed_inference_has_bounded_wait_and_cleans_up(transport, failure, reason):
    transport.fail = failure
    config = replace(transport.config, inference_timeout_seconds=0.01)
    with pytest.raises((TimeoutError, RuntimeError), match=reason):
        module.benchmark(config)
    assert len(transport.processes) == 1 and not transport.processes[0].alive


@pytest.mark.parametrize("seconds", [float("nan"), float("inf"), -1, True, "1"])
def test_invalid_compute_measurement_cannot_be_reported_as_real(transport, seconds):
    transport.compute = seconds
    with pytest.raises(ValueError, match="compute_measurement_invalid"):
        module.benchmark(transport.config)


@pytest.mark.parametrize("failure,reason", [("restore", "restore_mismatch"), ("restore_dependencies", "restore_mismatch"),
    ("corrupt_checkpoint", "checkpoint_corrupt"), ("missing_checkpoint", "checkpoint_missing")])
def test_failed_plastic_restore_or_corrupt_checkpoint_never_claims_verified(transport, failure, reason):
    transport.fail = failure
    with pytest.raises(ValueError, match=reason):
        module.benchmark(replace(transport.config, variant="plastic"))


def test_unknown_or_invalid_resource_fields_remain_unknown_and_raw_arrays_are_excluded():
    assert module._resources(None) is None
    assert module._resources({"rss_bytes": float("nan"), "hwm_bytes": -1, "virtual_bytes": True, "array": [1]}) == {
        "rss_bytes": None, "hwm_bytes": None, "virtual_bytes": None}


@pytest.mark.parametrize("dependencies", [None, {}, {"numpy": "2.4.4"},
    {"numpy": 2, "pandas": "3", "pyarrow": "25", "python": "3"},
    {"numpy": "", "pandas": "3", "pyarrow": "25", "python": "3"},
    {"numpy": "2", "pandas": "3", "pyarrow": "25", "python": "3", "raw": [1]}])
def test_checkpoint_dependency_provenance_cannot_be_missing_partial_or_raw(transport, dependencies):
    value = {"source_hash": "1" * 64, "model_hash": "2" * 64, "dataset_hash": "3" * 64,
             "connectome_version": "fixture", "config_signature": transport.config.signature,
             "strategy_id": transport.config.strategy_id, "checkpoint_hash": "baseline",
             "runtime_dependencies": dependencies}
    with pytest.raises(ValueError, match="runtime_dependencies_invalid"):
        module._provenance(value, transport.config, "1" * 64)


def test_dependency_provenance_is_copied_from_worker_response(transport):
    report = module.benchmark(transport.config, observations=1)
    worker = transport.processes[0]
    worker.provenance["runtime_dependencies"]["numpy"] = "changed"
    assert report["provenance"]["runtime_dependencies"]["numpy"] == "2.4.4"


def test_cli_benchmark_is_separate_from_database_evidence_report(transport, monkeypatch, capsys):
    from scripts import stonkfly_research as cli
    monkeypatch.setattr(cli.StonkflyConfig, "from_env", lambda: transport.config)
    monkeypatch.setattr(cli, "report", lambda *a: pytest.fail("benchmark must not read evidence"))
    monkeypatch.setattr("sys.argv", ["stonkfly_research.py", "--benchmark", "--observations", "2"])
    cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "MEASURED" and len(result["observations"]) == 2
    assert result["input_kind"] == "offline_control_only"


def test_cli_rejects_ambiguous_modes_before_any_worker(transport, monkeypatch):
    from scripts import stonkfly_research as cli
    monkeypatch.setattr("sys.argv", ["stonkfly_research.py", "--benchmark", "--preflight"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2 and not transport.processes


def paired_config(transport):
    transport.paired_fixture = True
    return replace(transport.config, paired_enabled=True)


def test_paired_benchmark_verifies_restore_and_both_independent_histories_sequentially(transport, monkeypatch):
    import sqlite3
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: pytest.fail("benchmark must never open evidence DB"))
    config = paired_config(transport)
    report = module.benchmark(config)
    assert report["status"] == "MEASURED" and report["benchmark_mode"] == "paired"
    assert len(report["observations"]) == 3 and len(set(report["input_sha256s"])) == 3
    assert report["equivalence"] == {"status": "VERIFIED", "comparison": "exact_neural_scalars",
                                    "paired_observations": 3, "continuation_observations": 1}
    restored = report["restore_check"]
    assert restored["status"] == "VERIFIED" and restored["pair_sequence"] == 3 and restored["final_pair_sequence"] == 4
    assert restored["provenance"] == report["final_provenance"]
    assert restored["checkpoint_hash"] == report["final_provenance"]["checkpoint_hash"]
    assert len(transport.processes) == 4
    first, second, frozen, plastic = transport.processes
    assert first.config == second.config and first.config.paired_enabled
    assert not frozen.config.paired_enabled and not plastic.config.paired_enabled
    assert (frozen.config.variant, plastic.config.variant) == ("frozen", "plastic")
    assert len({p.config.checkpoint_dir for p in transport.processes}) == 3
    assert {p.config.data_dir for p in transport.processes} == {config.data_dir}
    assert all(p.terminated and not p.config.enabled for p in transport.processes)
    assert transport.probes > 0
    received = {number: [item[0].input_sha256 for n, item in transport.received if n == number] for number in range(4)}
    expected = [*report["input_sha256s"], report["continuation_input_sha256"]]
    assert received == {0: expected[:3], 1: expected[3:], 2: expected, 3: expected}
    for variant in ("frozen", "plastic"):
        actual = [row["variants"][variant]["neural"] for row in report["observations"]]
        actual.append(restored["observations"][0]["variants"][variant]["neural"])
        assert actual == [row["neural"] for row in report["single_references"][variant]["observations"]]
        assert actual[-1]["gate_spikes"] > actual[-2]["gate_spikes"]
    assert report["resource_summary"]["peak_reported_hwm_bytes"] == 450
    assert report["resource_summary"]["max_sampled_virtual_bytes"] == 550
    assert report["observations"][0]["worker_wall_with_checkpoint_seconds"] == 3
    assert report["observations"][0]["compute_seconds"] == 2.5
    assert config.max_signal_age_seconds == 10 and config.max_price_move_bps == 10
    for name in ("execution_allowed", "readiness_eligible", "economic_performance_evaluated",
                 "live_checkpoint_modified", "external_reward_enabled"):
        assert report[name] is False
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize("failure,reason", [
    ("restore", "restore_mismatch"), ("restore_dependencies", "restore_mismatch"),
    ("restore_sequence", "restore_mismatch"), ("restore_frozen_history", "paired_neural_mismatch"),
    ("corrupt_checkpoint", "checkpoint_corrupt"), ("missing_checkpoint", "paired_checkpoint_invalid"),
    ("corrupt_restored_checkpoint", "checkpoint_corrupt"),
    ("checkpoint_identity", "paired_checkpoint_identity_mismatch"), ("checkpoint_sequence", "paired_checkpoint_invalid"),
    ("cross_contamination", "paired_neural_mismatch"), ("reference_dataset", "reference_provenance_mismatch"),
    ("variant_signature", "provenance_mismatch"), ("pair_protocol", "paired_provenance_invalid"),
    ("shared_hash", "result_provenance_mismatch"), ("duplicate_variant", "paired_variant_mismatch"),
    ("row_order", "paired_variant_mismatch"), ("missing_variant", "paired_inference_failed"),
    ("common_signature", "provenance_mismatch"), ("common_sequence_boolean", "paired_provenance_invalid"),
    ("neural", "neural_measurement"),
])
def test_paired_protocol_restore_and_history_failures_never_claim_equivalence(transport, failure, reason):
    config = paired_config(transport)
    transport.fail = failure
    with pytest.raises((ValueError, RuntimeError), match=reason):
        module.benchmark(config)


@pytest.mark.parametrize("field,value", [("compute", float("nan")), ("compute", float("inf")),
    ("compute", True), ("paired_wall", float("nan")), ("paired_wall", -1),
    ("paired_wall", True), ("paired_wall", 2.0)])
def test_paired_timing_must_be_finite_and_cover_both_variant_computations(transport, field, value):
    config = paired_config(transport)
    setattr(transport, field, value)
    with pytest.raises(ValueError, match="measurement_invalid|timing_mismatch"):
        module.benchmark(config)


@pytest.mark.parametrize("failure", ["start", "initialization", "inference", "second_queue", "timeout", "crash"])
def test_paired_worker_failures_are_bounded_and_clean_up(transport, failure):
    config = replace(paired_config(transport), inference_timeout_seconds=0.01)
    transport.fail = failure
    with pytest.raises((ValueError, RuntimeError, OSError)):
        module.benchmark(config)


def test_paired_restore_cannot_be_skipped_or_base_variant_changed(transport):
    config = paired_config(transport)
    with pytest.raises(ValueError, match="frozen_base_and_restore_check"):
        module.benchmark(config, restore_check=False)
    with pytest.raises(ValueError, match="frozen_base_and_restore_check"):
        module.benchmark(replace(config, variant="plastic"))
    assert not transport.processes


def test_paired_cli_uses_existing_benchmark_route_without_reading_evidence(transport, monkeypatch, capsys):
    from scripts import stonkfly_research as cli
    config = paired_config(transport)
    monkeypatch.setattr(cli.StonkflyConfig, "from_env", lambda: config)
    monkeypatch.setattr(cli, "report", lambda *a: pytest.fail("evidence report forbidden"))
    monkeypatch.setattr("sys.argv", ["stonkfly_research.py", "--benchmark", "--observations", "2"])
    cli.main()
    report = json.loads(capsys.readouterr().out)
    assert report["benchmark_mode"] == "paired" and len(report["observations"]) == 2
    assert report["equivalence"]["status"] == "VERIFIED" and not report["execution_allowed"]
