"""Small explicit neural-state fixtures, never a production model substitute.

Real pinned-model equivalence/resource measurements belong to the bounded
deployment benchmark. These tests exercise complete state ownership/persistence.
"""
from dataclasses import replace
import io
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import numpy as np
import pytest

from src.services.stonkfly import paired_backend as paired
from src.services.stonkfly.backend import UpstreamBackend, neural_measurements
from src.services.stonkfly.config import StonkflyConfig


class FixtureBrain:
    def __init__(self):
        self.n, self.dt = 6, 0.1
        self.weight = np.linspace(.5, 2., 64, dtype=np.float32)
        self.circuit = {"edges": np.array([1, 4], dtype=np.int64)}
        self.baseline_plastic = self.weight[self.circuit["edges"]].copy()
        specs = [
            ("v", "f4", (6,)), ("g", "f4", (6,)), ("refractory", "i2", (6,)),
            ("drive", "f4", (6,)), ("previous_drive", "f4", (6,)),
            ("queue", "i4", (19, 6)), ("queue_count", "i4", (19,)),
            ("counts", "i4", (6,)), ("luminance", "f4", (2,)),
            ("active", "i4", (6,)), ("active_flag", "u1", (6,)),
            ("nactive", "i4", (1,)), ("last", "i8", (6,)),
            ("eligibility", "f8", (6,)), ("eligibility_last", "i8", (6,)),
            ("modulation", "f4", (6,)), ("modulation_last", "i8", (6,)),
            ("adaptation", "f4", (6,)), ("rate_kc", "f8", (2,)),
            ("rate_dan", "f8", (17,)), ("memory_u", "f8", (2,)),
            ("memory_w", "f8", (2,)), ("r8_light", "f4", (3,)),
        ]
        self.fields = [name for name, _, _ in specs]
        for name, dtype, shape in specs:
            setattr(self, name, np.zeros(shape, dtype=dtype))
        self.last.fill(-1)
        self.v.fill(-52)
        # Match the genuine initialization contract: a unique sensory prefix
        # with exactly corresponding flags; unused active slots remain zero.
        self.active[:2] = [1, 4]
        self.active_flag[[1, 4]] = 1
        self.nactive[0] = 2
        self.cursor = self.total_spikes = 0
        self.sim_ms = 0.
        self.weights_frozen = True

    def configuration_signature(self):
        return {"fixture_only": "complete_state_v1"}


class FixtureController:
    def __init__(self, learning=False, neural_ms=500):
        self.brain = FixtureBrain()
        self.s = SimpleNamespace(learning=learning, neural_ms=neural_ms)
        self.brain.weights_frozen = not learning
        self.fail_plastic = False

    def observe(self, rgb, reinforcement):
        assert reinforcement == "none"
        b = self.brain
        if self.fail_plastic and self.s.learning:
            raise RuntimeError("fixture_inference_failure")
        drive = (int(rgb[0, 0, 0]) + 1) / 256
        feedback = float(b.weight[b.circuit["edges"]].sum())
        # History affects the next output even with frozen weights.
        for i, name in enumerate(b.fields):
            array = getattr(b, name)
            if array.dtype.kind == "f" and name not in ("memory_u", "memory_w"):
                array += drive * (i + 1) * .001 + feedback * .001
        if self.s.learning and not b.weights_frozen:
            b.memory_u += .01 * drive
            b.memory_w[:] = b.memory_u * .8
            b.weight[b.circuit["edges"]] = b.baseline_plastic * (1 + b.memory_w)
        b.cursor += round(self.s.neural_ms / b.dt)
        b.sim_ms = b.cursor * b.dt
        step = b.cursor // round(self.s.neural_ms / b.dt)
        b.queue.fill(step % b.n)
        b.queue_count.fill(1)
        b.queue_count[(b.cursor + 18) % 19] = 0
        b.counts.fill(step)
        b.active[:] = np.roll(np.arange(b.n), step)
        b.active_flag.fill(1)
        b.nactive[:] = b.n
        b.refractory.fill(step % 23)
        b.last.fill(b.cursor - 1)
        b.eligibility_last.fill(b.cursor)
        b.modulation_last.fill(b.cursor)
        b.total_spikes += int(b.counts.sum())
        left = abs(float(b.v[0]))
        right = left + feedback + float(b.r8_light.sum())
        return {"left_hz": left, "right_hz": right, "difference_hz": right - left,
                "gate_spikes": step, "KC_spikes": step, "total_spikes": int(b.counts.sum()),
                "memory": {"changed_edges": int(np.count_nonzero(b.weight[b.circuit['edges']] != b.baseline_plastic)),
                           "mean_efficacy": float(np.mean(b.weight[b.circuit['edges']] / b.baseline_plastic))},
                "raw_neural_arrays": b.v}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    created = []
    def factory(config, source_hash, *, standalone_checkpoints):
        assert standalone_checkpoints is False
        value = SimpleNamespace(controller=FixtureController(neural_ms=config.neural_ms), provenance={
            "source_hash": source_hash, "model_hash": "a" * 64, "dataset_hash": "b" * 64,
            "connectome_version": "fixture-only", "runtime_dependencies": {"numpy": np.__version__},
            "strategy_id": config.strategy_id, "config_signature": config.signature, "checkpoint_hash": "baseline"})
        created.append(value)
        return value
    monkeypatch.setattr(paired, "UpstreamBackend", factory)
    config = StonkflyConfig(paired_enabled=True, checkpoint_dir=str(tmp_path))
    return config, created


def rgb(value):
    return bytes([value]) * (320 * 180 * 3)


def assert_state_equal(snapshot, brain):
    for name in brain.fields:
        np.testing.assert_array_equal(snapshot.arrays[name], getattr(brain, name), err_msg=name)
    np.testing.assert_array_equal(snapshot.plastic_weight, brain.weight[brain.circuit["edges"]])
    assert (snapshot.cursor, snapshot.total_spikes, snapshot.weights_frozen) == (
        brain.cursor, brain.total_spikes, brain.weights_frozen)


def test_pair_matches_independent_histories_and_shares_only_immutable_graph(setup):
    config, created = setup
    backend = paired.PairedBackend(config, "f" * 64)
    assert len(created) == 1
    references = {v: FixtureController(learning=v == "plastic") for v in paired.VARIANTS}
    unchanged = backend._brain.weight.copy()
    for sequence, value in enumerate((10, 25, 4, 90)):
        before = backend.provenance
        results = backend.observe(rgb(value))
        assert [r[0] for r in results] == ["frozen", "plastic"]
        assert all(row[2]["pair_sequence"] == sequence for row in results)
        assert all(row[2]["checkpoint_hash"] == before["checkpoint_hash"] for row in results)
        for variant, metrics, provenance, seconds in results:
            ref = references[variant]
            expected = neural_measurements(ref.observe(np.frombuffer(rgb(value), dtype=np.uint8).reshape(180, 320, 3), "none"))
            assert metrics == expected
            assert "raw_neural_arrays" not in metrics
            assert seconds >= 0
            assert provenance["strategy_id"] == backend.configs[variant].strategy_id
            assert provenance["config_signature"] == backend.configs[variant].signature
            assert provenance["experiment_protocol"] == paired.PROTOCOL
            assert_state_equal(backend._snapshots[variant], ref.brain)
        record = backend.checkpoint()
        assert record["pair_sequence"] == sequence + 1
        assert backend.checkpoint() == record  # no second commit for the same pair
    frozen, plastic = (backend._snapshots[v] for v in paired.VARIANTS)
    for key in frozen.arrays:
        assert not np.shares_memory(frozen.arrays[key], plastic.arrays[key])
        assert not np.shares_memory(frozen.arrays[key], getattr(backend._brain, key))
    assert frozen.plastic_weight.size == plastic.plastic_weight.size == 2
    assert "weight" not in frozen.arrays  # no full weight copy in either snapshot
    np.testing.assert_array_equal(frozen.plastic_weight, backend._baseline)
    assert not np.array_equal(plastic.plastic_weight, frozen.plastic_weight)
    mask = np.ones(len(unchanged), dtype=bool)
    mask[backend._edges] = False
    np.testing.assert_array_equal(backend._brain.weight[mask], unchanged[mask])
    assert backend.provenance["model_hash"] == results[0][2]["model_hash"] == results[1][2]["model_hash"]


def test_restart_resumes_both_histories_at_one_committed_watermark(setup):
    config, _ = setup
    first = paired.PairedBackend(config, "f" * 64)
    for value in (12, 28):
        first.observe(rgb(value))
        record = first.checkpoint()
    second = paired.PairedBackend(config, "f" * 64)
    assert second.provenance == first.provenance
    assert second.provenance["checkpoint_hash"] == record["sha256"]
    a, b = first.observe(rgb(41)), second.observe(rgb(41))
    assert [(r[0], r[1], r[2]) for r in a] == [(r[0], r[1], r[2]) for r in b]
    assert first._snapshots["frozen"].cursor == second._snapshots["frozen"].cursor == 15000
    for variant in paired.VARIANTS:
        for name in first._snapshots[variant].arrays:
            np.testing.assert_array_equal(first._snapshots[variant].arrays[name], second._snapshots[variant].arrays[name])


def test_single_checkpoints_untouched_and_pair_has_own_identity(setup):
    config, _ = setup
    for variant in paired.VARIANTS:
        path = Path(config.checkpoint_dir) / replace(config, variant=variant, paired_enabled=False).strategy_id
        path.mkdir()
        (path / "checkpoint.json").write_text("invalid standalone data must not be read")
    backend = paired.PairedBackend(config, "f" * 64)
    assert backend.store.directory.name == paired.PROTOCOL
    assert backend.store.identity["experiment_protocol"] == paired.PROTOCOL
    assert all(p.read_text() == "invalid standalone data must not be read"
               for p in Path(config.checkpoint_dir).glob("stonkfly_*/checkpoint.json"))
    with pytest.raises(ValueError, match="checkpoint_identity_mismatch"):
        paired.PairedBackend(replace(config, decoder_threshold_hz=3), "f" * 64)


@pytest.mark.parametrize("reinforcement", ["reward", "aversive", "BUY", None, 0])
def test_reward_rejected_before_any_neural_mutation(setup, reinforcement):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    original = backend.provenance
    with pytest.raises(ValueError, match="paired_reward_disabled"):
        backend.observe(rgb(3), reinforcement)
    assert backend.provenance == original
    assert backend._brain.cursor == 0


def test_failed_half_pair_never_returns_or_commits_partial_state(setup):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    original = backend.provenance
    backend._controller.fail_plastic = True
    with pytest.raises(RuntimeError, match="fixture_inference_failure"):
        backend.observe(rgb(10))
    with pytest.raises(RuntimeError, match="paired_state_disabled"):
        backend.checkpoint()
    assert paired.PairedBackend(config, "f" * 64).provenance == original


def test_checkpoint_failure_keeps_previous_pair_committed(setup, monkeypatch):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    original = backend.provenance
    backend.observe(rgb(9))
    monkeypatch.setattr("src.services.stonkfly.checkpoint.atomic_json",
                        lambda *a: (_ for _ in ()).throw(OSError("fixture disk error")))
    with pytest.raises(OSError):
        backend.checkpoint()
    assert paired.PairedBackend(config, "f" * 64).provenance == original


def test_next_observation_requires_commit_and_owner_is_exclusive(setup):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    backend._lock.acquire()
    try:
        with pytest.raises(RuntimeError, match="paired_state_owner_busy"):
            backend.observe(rgb(4))
    finally:
        backend._lock.release()
    backend.observe(rgb(4))
    with pytest.raises(RuntimeError, match="paired_checkpoint_required"):
        backend.observe(rgb(5))


def _rewrite(backend, mutate):
    saved = backend.store.load()
    with np.load(saved["path"], allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in archive.files}
    mutate(arrays)
    def write(path):
        with path.open("wb") as stream:
            np.savez_compressed(stream, **arrays)
    backend.store.save(write)


@pytest.mark.parametrize("case", [
    "shape", "dtype", "nan", "inf", "missing", "extra", "flag", "cursor", "queue", "clock", "object",
    "weight_zero", "weight_negative", "frozen_weight_changed", "active_flag", "queue_count",
    "nactive", "counts", "refractory", "spikes_negative", "spikes_bool", "sequence_bool",
    "active_duplicate", "active_missing_flag", "active_extra_flag", "future_queue",
])
def test_integrity_correct_but_invalid_state_never_restores(setup, case):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    def mutate(arrays):
        key = "plastic__v"
        if case == "shape": arrays[key] = np.zeros((1,), dtype=np.float32)
        elif case == "dtype": arrays[key] = arrays[key].astype(np.float64)
        elif case == "nan": arrays[key][0] = np.nan
        elif case == "inf": arrays[key][0] = np.inf
        elif case == "missing": arrays.pop(key)
        elif case == "extra": arrays["weight"] = np.ones(3)
        elif case == "queue": arrays["plastic__queue"][0, 0] = 6
        elif case == "clock": arrays["plastic__last"][0] = 100000
        elif case == "object": arrays[key] = np.array([object()], dtype=object)
        elif case == "weight_zero": arrays["plastic__plastic_weight"][0] = 0
        elif case == "weight_negative": arrays["plastic__plastic_weight"][0] = -1
        elif case == "frozen_weight_changed": arrays["frozen__plastic_weight"][0] += 1
        elif case == "active_flag": arrays["plastic__active_flag"][0] = 2
        elif case == "active_duplicate": arrays["plastic__active"][1] = arrays["plastic__active"][0]
        elif case == "active_missing_flag": arrays["plastic__active_flag"][1] = 0
        elif case == "active_extra_flag": arrays["plastic__active_flag"][0] = 1
        elif case == "queue_count": arrays["plastic__queue_count"][0] = 7
        elif case == "future_queue": arrays["plastic__queue_count"][18] = 6
        elif case == "nactive": arrays["plastic__nactive"][0] = -1
        elif case == "counts": arrays["plastic__counts"][0] = -1
        elif case == "refractory": arrays["plastic__refractory"][0] = 23
        else:
            metadata = json.loads(str(arrays["metadata"]))
            if case == "sequence_bool":
                metadata["completed_pairs"] = False
            elif case.startswith("spikes_"):
                metadata["variants"]["plastic"]["total_spikes"] = -1 if case == "spikes_negative" else False
            else:
                metadata["variants"]["plastic"]["weights_frozen" if case == "flag" else "cursor"] = True if case == "flag" else 1
            arrays["metadata"] = json.dumps(metadata)
    _rewrite(backend, mutate)
    with pytest.raises(ValueError):
        paired.PairedBackend(config, "f" * 64)


def test_file_corruption_fails_sha_before_loading_numpy(setup, monkeypatch):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    path = backend.store.load()["path"]
    path.write_bytes(b"broken")
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("corrupt hash reached numpy"))
    with pytest.raises(ValueError, match="checkpoint_corrupt"):
        paired.PairedBackend(config, "f" * 64)


def test_tiny_archive_cannot_declare_huge_numpy_allocation(setup, monkeypatch):
    config, _ = setup
    backend = paired.PairedBackend(config, "f" * 64)
    path = backend.store.load()["path"]
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    header = io.BytesIO()
    np.lib.format.write_array_header_1_0(header, {"descr": "<f4", "fortran_order": False, "shape": (2**40,)})
    members["plastic__v.npy"] = header.getvalue()
    def write(target):
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, value in members.items(): archive.writestr(name, value)
    backend.store.save(write)
    monkeypatch.setattr(np, "load", lambda *a, **k: pytest.fail("unsafe header reached numpy"))
    with pytest.raises(ValueError, match="paired_checkpoint_header_mismatch"):
        paired.PairedBackend(config, "f" * 64)


def test_upstream_standalone_optout_cannot_write_plastic_checkpoint():
    backend = UpstreamBackend.__new__(UpstreamBackend)
    backend.config = StonkflyConfig(variant="plastic")
    backend.store = None
    with pytest.raises(ValueError, match="standalone_checkpoints_disabled"):
        backend.checkpoint()


@pytest.mark.parametrize("change", [{"paired_enabled": False}, {"variant": "plastic"}])
def test_paired_requires_explicit_frozen_base(setup, change):
    config, created = setup
    with pytest.raises(ValueError, match="paired_frozen_base"):
        paired.PairedBackend(replace(config, **change), "f" * 64)
    assert not created
