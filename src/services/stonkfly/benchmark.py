"""Finite offline resource measurement of the real, verified neural backend.

This uses explicitly labelled control frames and never emits StrategySignals,
records evidence, subscribes to market feeds or calls a trading executor.
"""
from __future__ import annotations

from dataclasses import replace
import math
import multiprocessing
from pathlib import Path
import tempfile
import time

from .backend import neural_measurements, preflight
from .checkpoint import CheckpointStore, strict_child
from .config import MODEL_VERSION, StonkflyConfig, assert_paper_environment, canonical_hash, source_signature
from .frame import render_frame
from .runtime import StonkflyRuntime, _memory_bytes, _worker


def _provenance(value, config: StonkflyConfig, source_hash: str, *, strategy_id=None, config_signature=None) -> dict:
    fields = ("source_hash", "model_hash", "dataset_hash", "connectome_version",
              "config_signature", "strategy_id", "checkpoint_hash")
    if not isinstance(value, dict) or any(not isinstance(value.get(k), str) or not value[k] for k in fields):
        raise ValueError("benchmark_provenance_missing")
    if (value["source_hash"] != source_hash or value["config_signature"] != (config_signature or config.signature)
            or value["strategy_id"] != (strategy_id or config.strategy_id)):
        raise ValueError("benchmark_provenance_mismatch")
    dependencies = value.get("runtime_dependencies")
    if (not isinstance(dependencies, dict) or set(dependencies) != {"python", "numpy", "pandas", "pyarrow"}
            or any(not isinstance(version, str) or not version or len(version) > 128
                   for version in dependencies.values())):
        raise ValueError("benchmark_runtime_dependencies_invalid")
    # This nested map is part of the real backend's checkpoint identity. Preserve
    # it exactly and copy it so later response mutations cannot alter attribution.
    return {**{key: value[key] for key in fields}, "runtime_dependencies": dict(dependencies)}


def _resources(value) -> dict | None:
    if value is None:
        return None  # old protocols have no sample; missing never means zero
    value = value if isinstance(value, dict) else {}
    return {key: _memory_bytes(value.get(key)) for key in ("rss_bytes", "hwm_bytes", "virtual_bytes")}


_PAIR_PROTOCOL = "paired_intrinsic_v1"
_VARIANTS = ("frozen", "plastic")


def _sha256(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _seconds(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("benchmark_compute_measurement_invalid")
    return value


def _paired_provenance(value, config, source_hash, *, variant=None) -> dict:
    configs = {v: replace(config, variant=v) for v in _VARIANTS}
    result = _provenance(value, config, source_hash,
        strategy_id=configs[variant].strategy_id if variant else "stonkfly_paired_intrinsic_v1",
        config_signature=configs[variant].signature if variant else canonical_hash({v: c.signature for v, c in configs.items()}))
    sequence = value.get("pair_sequence")
    if (value.get("experiment_protocol") != _PAIR_PROTOCOL or type(sequence) is not int
            or not 0 <= sequence < 2**63 or not _sha256(result["checkpoint_hash"])
            or any(not _sha256(result[k]) for k in ("source_hash", "model_hash", "dataset_hash", "config_signature"))):
        raise ValueError("benchmark_paired_provenance_invalid")
    return {**result, "experiment_protocol": _PAIR_PROTOCOL, "pair_sequence": sequence}


def _paired_checkpoint(value, provenance) -> dict:
    if (not isinstance(value, dict) or not _sha256(value.get("sha256"))
            or type(value.get("pair_sequence")) is not int
            or value["pair_sequence"] != provenance["pair_sequence"] + 1
            or value["sha256"] == provenance["checkpoint_hash"]
            or type(value.get("schema_version")) is not int or value["schema_version"] != 1
            or type(value.get("bytes")) is not int or not 0 < value["bytes"] <= 256 * 1024**2 + 128 * 1024):
        raise ValueError("benchmark_paired_checkpoint_invalid")
    _seconds(value.get("created_at"))
    identity = value.get("identity")
    expected = {k: v for k, v in provenance.items() if k not in ("checkpoint_hash", "pair_sequence")}
    expected["model_version"] = MODEL_VERSION
    extra = {"brain_configuration_hash", "plastic_edges_hash"}
    if (not isinstance(identity, dict) or set(identity) != set(expected) | extra
            or any(identity.get(k) != v for k, v in expected.items())
            or any(not _sha256(identity.get(k)) for k in extra)):
        raise ValueError("benchmark_paired_checkpoint_identity_mismatch")
    return {k: value[k] for k in ("sha256", "pair_sequence", "schema_version", "bytes", "created_at", "identity")}


def _paired_result(result, config, source_hash, current_provenance):
    if (not isinstance(result, tuple) or len(result) != 5 or result[0] != "paired_result"
            or not isinstance(result[1], tuple) or len(result[1]) != 2):
        raise RuntimeError("benchmark_paired_inference_failed")
    wall = _seconds(result[2])
    variants = {}
    for variant, row in zip(_VARIANTS, result[1]):
        if not isinstance(row, tuple) or len(row) != 4 or row[0] != variant:
            raise ValueError("benchmark_paired_variant_mismatch")
        provenance = _paired_provenance(row[2], config, source_hash, variant=variant)
        expected = {**current_provenance, "strategy_id": replace(config, variant=variant).strategy_id,
                    "config_signature": replace(config, variant=variant).signature}
        if provenance != expected:
            raise ValueError("benchmark_result_provenance_mismatch")
        variants[variant] = {"neural": neural_measurements(row[1]), "compute_seconds": _seconds(row[3]),
                             "provenance": provenance}
    total_compute = _seconds(sum(row["compute_seconds"] for row in variants.values()))
    if wall + 1e-9 < total_compute:
        raise ValueError("benchmark_paired_timing_mismatch")
    checkpoint = _paired_checkpoint(result[3], current_provenance)
    after = {**current_provenance, "checkpoint_hash": checkpoint["sha256"], "pair_sequence": checkpoint["pair_sequence"]}
    row = {"variants": variants, "compute_seconds": total_compute, "worker_wall_with_checkpoint_seconds": wall,
           "resources": _resources(result[4]), "checkpoint_saved": True,
           "checkpoint_hash": checkpoint["sha256"], "pair_sequence": checkpoint["pair_sequence"]}
    return row, after, checkpoint


def _measure_worker(config: StonkflyConfig, source_hash: str, frame, observations: int,
                    expected_provenance: dict | None = None, *, frames: tuple | None = None) -> dict:
    # Only this private transport enables the existing resource guard. Do not call
    # start()/accept(): the real worker and checkpoint identity remain disabled.
    runtime = StonkflyRuntime(replace(config, enabled=True))
    context = multiprocessing.get_context("spawn")
    started = time.monotonic()
    process = None
    try:
        runtime._requests = context.Queue(maxsize=1)
        runtime._responses = context.Queue(maxsize=1)
        runtime._check_host_memory()
        process = context.Process(target=_worker, args=(config, source_hash,
                                  runtime._requests, runtime._responses), name="stonkfly-benchmark")
        runtime._process = process
        process.daemon = True
        process.start()
        ready = runtime._receive(120)
        if not isinstance(ready, tuple) or len(ready) not in (2, 3) or ready[0] != "ready":
            raise RuntimeError("benchmark_backend_initialization_failed")
        if config.paired_enabled and len(ready) != 3:
            raise RuntimeError("benchmark_paired_initialization_failed")
        provenance = (_paired_provenance if config.paired_enabled else _provenance)(ready[1], config, source_hash)
        if expected_provenance is not None and provenance != expected_provenance:
            raise ValueError("benchmark_checkpoint_restore_mismatch")
        if config.paired_enabled and expected_provenance is None and provenance["pair_sequence"] != 0:
            raise ValueError("benchmark_paired_fresh_state_required")
        startup_seconds = time.monotonic() - started
        current_provenance = provenance
        rows = []
        checkpoint = None
        for index in range(observations):
            before = time.monotonic()
            runtime._requests.put_nowait((frames[index] if frames is not None else frame, "none"))
            result = runtime._receive(config.inference_timeout_seconds)
            if config.paired_enabled:
                row, current_provenance, checkpoint = _paired_result(result, config, source_hash, current_provenance)
                rows.append({"index": index, "wall_seconds": _seconds(time.monotonic() - before), **row})
                continue
            if not isinstance(result, tuple) or len(result) not in (5, 6) or result[0] != "result":
                raise RuntimeError("benchmark_inference_failed")
            if _provenance(result[2], config, source_hash) != current_provenance:
                raise ValueError("benchmark_result_provenance_mismatch")
            seconds = result[3]
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds < 0:
                raise ValueError("benchmark_compute_measurement_invalid")
            checkpoint = result[4]
            if config.variant == "plastic":
                if (not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("sha256"), str)
                        or len(checkpoint["sha256"]) != 64
                        or any(c not in "0123456789abcdef" for c in checkpoint["sha256"])):
                    raise ValueError("benchmark_checkpoint_missing")
                current_provenance = {**current_provenance, "checkpoint_hash": checkpoint["sha256"]}
            elif checkpoint is not None:
                raise ValueError("benchmark_frozen_checkpoint_unexpected")
            rows.append({"index": index, "wall_seconds": time.monotonic()-before,
                         "compute_seconds": seconds, "neural": neural_measurements(result[1]),
                         "resources": _resources(result[5] if len(result) > 5 else None),
                         "checkpoint_saved": checkpoint is not None})
        return {"startup_seconds": startup_seconds,
                "startup_resources": _resources(ready[2] if len(ready) > 2 else None),
                "observations": rows, "provenance": provenance, "final_provenance": current_provenance,
                **({"checkpoint_record": checkpoint} if config.paired_enabled else {})}
    finally:
        try:
            runtime.stop()
            if process is not None and process.is_alive():
                raise RuntimeError("benchmark_worker_shutdown_failed")
        finally:
            for channel in (runtime._requests, runtime._responses):
                if channel is not None:
                    channel.cancel_join_thread()
                    channel.close()


def _resource_summary(result):
    samples = [result["startup_resources"], *(row["resources"] for row in result["observations"])]
    def maximum(key):
        values = [sample[key] for sample in samples if sample is not None and sample.get(key) is not None]
        return max(values) if values else None
    return {"peak_reported_hwm_bytes": maximum("hwm_bytes"),
            "max_sampled_rss_bytes": maximum("rss_bytes"), "max_sampled_virtual_bytes": maximum("virtual_bytes"),
            "max_wall_seconds": max(row["wall_seconds"] for row in result["observations"]),
            "max_compute_seconds": max(row["compute_seconds"] for row in result["observations"])}


def _verify_paired_commit(config, record):
    saved = CheckpointStore(strict_child(Path(config.checkpoint_dir), _PAIR_PROTOCOL), record["identity"]).load()
    if saved is None or any(saved[key] != record[key] for key in ("sha256", "bytes", "identity", "created_at")):
        raise ValueError("benchmark_checkpoint_commit_mismatch")
    return saved


def _paired_benchmark(config, temporary, observations, restore_check):
    if not restore_check:
        raise ValueError("paired_benchmark_requires_restore_check")
    source_hash = source_signature()
    frames = []
    for index in range(observations + 1):
        timestamp = 1_700_000_000_000 + index * 60_000
        candles = [{"open_time": timestamp - (100 - i) * 60_000,
                    "close_time": timestamp - (99 - i) * 60_000 - 1,
                    "close": 50_000 + (i * 2 if index % 3 == 0 else -i * 2 if index % 3 == 1 else i % 2 * 2)}
                   for i in range(100)]
        frames.append(render_frame(candles, timestamp, frame_profile=config.frame_profile))
    frames = tuple(frames)
    paired_config = replace(config, checkpoint_dir=str(strict_child(Path(temporary), "paired")))
    paired = _measure_worker(paired_config, source_hash, frames[0], observations, frames=frames)
    checkpoint = paired.pop("checkpoint_record")
    saved = _verify_paired_commit(paired_config, checkpoint)
    expected = paired["final_provenance"]
    if saved is None or saved["sha256"] != expected["checkpoint_hash"]:
        raise ValueError("benchmark_checkpoint_commit_mismatch")
    restored = _measure_worker(paired_config, source_hash, frames[-1], 1, expected_provenance=expected)
    restored_checkpoint = restored.pop("checkpoint_record")
    _verify_paired_commit(paired_config, restored_checkpoint)
    # Each worker is fully terminated by _measure_worker before the next starts.
    # Independent histories use fresh checkpoints, the same dataset and all N+1
    # control frames; the extra frame verifies actual continuity after restore.
    references = {}
    for variant in _VARIANTS:
        reference_config = replace(config, paired_enabled=False, variant=variant,
            checkpoint_dir=str(strict_child(Path(temporary), "single-" + variant)))
        reference = _measure_worker(reference_config, source_hash, frames[0], len(frames), frames=frames)
        for key in ("source_hash", "model_hash", "dataset_hash", "connectome_version", "runtime_dependencies"):
            if reference["provenance"][key] != paired["provenance"][key]:
                raise ValueError("benchmark_reference_provenance_mismatch")
        expected_rows = [*paired["observations"], restored["observations"][0]]
        for index, row in enumerate(reference["observations"]):
            if row["neural"] != expected_rows[index]["variants"][variant]["neural"]:
                raise ValueError("benchmark_paired_neural_mismatch")
        references[variant] = {**reference, "resource_summary": _resource_summary(reference)}
    return {"status": "MEASURED", "benchmark_mode": "paired", "input_kind": "offline_control_only",
            "input_sha256s": [frame.input_sha256 for frame in frames[:-1]],
            "continuation_input_sha256": frames[-1].input_sha256, "experiment_protocol": _PAIR_PROTOCOL,
            "strategy_id": "stonkfly_paired_intrinsic_v1", "resource_profile": config.resource_profile,
            **paired, "resource_summary": _resource_summary(paired),
            "restore_check": {"status": "VERIFIED", "checkpoint_hash": saved["sha256"],
                "pair_sequence": checkpoint["pair_sequence"], "final_pair_sequence": restored_checkpoint["pair_sequence"],
                **restored, "resource_summary": _resource_summary(restored)},
            "single_references": references,
            "equivalence": {"status": "VERIFIED", "comparison": "exact_neural_scalars",
                            "paired_observations": observations, "continuation_observations": 1},
            "execution_allowed": False, "readiness_eligible": False, "economic_performance_evaluated": False,
            "live_checkpoint_modified": False, "external_reward_enabled": False}


def benchmark(config: StonkflyConfig, *, observations: int = 3, restore_check: bool = True) -> dict:
    import os
    if config.enabled:
        raise ValueError("benchmark_requires_disabled_runtime_config")
    if isinstance(observations, bool) or not isinstance(observations, int) or not 1 <= observations <= 10:
        raise ValueError("bounded_benchmark_required")
    if not isinstance(restore_check, bool):
        raise ValueError("boolean_restore_check_required")
    if config.reward_mode != "disabled":
        raise ValueError("benchmark_reward_must_be_disabled")
    if config.paired_enabled and (config.variant != "frozen" or not restore_check):
        raise ValueError("paired_benchmark_requires_frozen_base_and_restore_check")
    assert_paper_environment(os.environ)
    blockers = preflight(config)
    if blockers:
        return {"status": "BLOCKED", "blockers": blockers, "execution_allowed": False}
    # Separate fresh benchmark state; never reset or load a live plastic checkpoint.
    if not Path(config.checkpoint_dir).is_absolute():
        raise ValueError("absolute_benchmark_checkpoint_path_required")
    root = strict_child(Path(config.checkpoint_dir), "benchmarks")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="measure-", dir=root) as temporary:
        if not Path(temporary).resolve().is_relative_to(root.resolve()):
            raise ValueError("benchmark_temporary_path_escape")
        if config.paired_enabled:
            return _paired_benchmark(config, temporary, observations, restore_check)
        measured = replace(config, checkpoint_dir=temporary)
        # Identical deterministic market-shaped control input; no claims of edge.
        observation_ms = 1_700_000_000_000
        candles = [{"open_time": observation_ms-(100-i)*60_000, "close_time": observation_ms-(99-i)*60_000-1,
                    "close": 50_000 + i*2} for i in range(100)]
        frame = render_frame(candles, observation_ms, frame_profile=config.frame_profile)
        source_hash = source_signature()  # identical provenance for both sequential workers
        result = _measure_worker(measured, source_hash, frame, observations)
        restoration = {"status": "NOT_APPLICABLE" if config.variant == "frozen" else "SKIPPED"}
        if config.variant == "plastic" and restore_check:
            # The first process has terminated before bytes are checked or another
            # model is allocated. Verify the actual committed file, not just a flag.
            identity = {**result["provenance"], "checkpoint_hash": "baseline", "model_version": MODEL_VERSION}
            saved = CheckpointStore(Path(temporary) / measured.strategy_id, identity).load()
            expected = result["final_provenance"]
            if saved is None or saved["sha256"] != expected["checkpoint_hash"]:
                raise ValueError("benchmark_checkpoint_commit_mismatch")
            restored = _measure_worker(measured, source_hash, frame, 1, expected_provenance=expected)
            restoration = {"status": "VERIFIED", "checkpoint_hash": saved["sha256"],
                           "startup_seconds": restored["startup_seconds"],
                           "startup_resources": restored["startup_resources"],
                           "provenance": restored["provenance"], "observation": restored["observations"][0]}
        return {"status": "MEASURED", "input_kind": "offline_control_only", "input_sha256": frame.input_sha256,
                "strategy_id": config.strategy_id, "resource_profile": config.resource_profile,
                **result, "restore_check": restoration, "execution_allowed": False, "readiness_eligible": False,
                "economic_performance_evaluated": False, "live_checkpoint_modified": False}
