"""Optional real upstream neural controller. Missing dependencies disable the source.

No market, account, exchange or upstream trading module is imported here.
The external installation and dataset must first pass an operator-reviewed manifest.
"""
from __future__ import annotations

from dataclasses import asdict
import importlib.util
import importlib.metadata
import json
import math
import os
from pathlib import Path
import shutil
from types import SimpleNamespace
from typing import Mapping, Protocol

from .checkpoint import CheckpointStore, digest_file, strict_child
from .config import CONNECTOME_VERSION, MODEL_VERSION, UPSTREAM_COMMIT, StonkflyConfig, canonical_hash
from .upstream_pins import SOURCE_PINS

REQUIRED_DATA = ("graph.npz", "annotations.feather", "normalized/neurons.feather")
ANNOTATIONS_SHA256 = "2177e246113e4cfbf1e7772ec37c6da1955ff22e8063d0b1f833101f99a9a3b2"
NEURAL_FIELDS = ("left_hz", "right_hz", "difference_hz", "gate_spikes", "KC_spikes",
                 "total_spikes", "reward_spikes", "aversive_spikes", "changed_edges", "mean_efficacy")


class NeuralBackend(Protocol):
    provenance: dict

    def observe(self, rgb: bytes, reinforcement: str) -> Mapping: ...
    def checkpoint(self) -> dict | None: ...


def neural_measurements(raw: Mapping) -> dict:
    """Whitelist bounded scalar telemetry; never serialize arrays or cell states."""
    source = dict(raw)
    memory = source.get("memory", {})
    if isinstance(memory, Mapping):
        for key in ("changed_edges", "mean_efficacy"):
            if key in memory:
                source[key] = memory[key]
    result = {}
    for key in NEURAL_FIELDS:
        if key not in source:
            if key in ("left_hz", "right_hz", "difference_hz", "gate_spikes"):
                raise ValueError("missing_neural_measurement")
            continue
        value = source[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("nonfinite_neural_measurement")
        if key != "difference_hz" and value < 0:
            raise ValueError("negative_neural_measurement")
        if (key.endswith("spikes") or key == "changed_edges") and int(value) != value:
            raise ValueError("fractional_neural_count")
        result[key] = value
    if not math.isclose(result["difference_hz"], result["right_hz"] - result["left_hz"], abs_tol=1e-8):
        raise ValueError("inconsistent_decoder_measurement")
    return result


def decode(metrics: Mapping, threshold_hz: float = 2.0) -> str:
    if not metrics["gate_spikes"] or abs(metrics["difference_hz"]) < threshold_hz:
        return "HOLD"
    return "BUY" if metrics["difference_hz"] > 0 else "SELL"


def memory_gib() -> tuple[float, float]:
    if not Path("/proc/meminfo").is_file():
        raise ValueError("unsupported_resource_probe")
    fields = {line.split(":")[0]: int(line.split()[1]) / 1024 ** 2
              for line in Path("/proc/meminfo").read_text().splitlines() if line.split()[1].isdigit()}
    return fields["MemTotal"], fields["MemAvailable"]


def preflight(config: StonkflyConfig) -> tuple[str, ...]:
    """Cheap checks before worker creation; integrity hashing occurs in the worker."""
    blockers = []
    try:
        total, available = memory_gib()
        if total < config.minimum_total_memory_gib or available < config.minimum_available_memory_gib:
            blockers.append("insufficient_memory_budget")
    except (OSError, ValueError, KeyError):
        blockers.append("resource_probe_unavailable")
    if shutil.which("c++") is None:
        blockers.append("cpp17_compiler_missing")
    for name in ("numpy", "pandas", "pyarrow", "stonkfly"):
        if importlib.util.find_spec(name) is None:
            blockers.append("dependency_missing:" + name)
    data = Path(config.data_dir)
    if not data.is_absolute() or data.resolve().is_relative_to(Path.cwd().resolve()):
        blockers.append("external_absolute_dataset_path_required")
    for name in (*REQUIRED_DATA, "integration-manifest.json"):
        if not strict_child(data, name).is_file():
            blockers.append("dataset_missing:" + name)
    return tuple(blockers)


def verify_manifest(config: StonkflyConfig, package_root: Path) -> dict:
    if any(package_root.rglob("*.pyc")) or any(package_root.rglob("*.pyo")):
        raise ValueError("cached_bytecode_forbidden")
    root = Path(config.data_dir)
    path = strict_child(root, "integration-manifest.json")
    if path.stat().st_size > 65536:
        raise ValueError("dataset_manifest_too_large")
    manifest = json.loads(path.read_text())
    if (manifest.get("connectome_version") != CONNECTOME_VERSION
            or manifest.get("upstream_commit") != UPSTREAM_COMMIT
            or manifest.get("model_version") != MODEL_VERSION):
        raise ValueError("dataset_version_mismatch")
    datasets = manifest.get("data_files", {})
    sources = manifest.get("source_files", {})
    if not set(REQUIRED_DATA) <= datasets.keys() or not {
        "__init__.py", "neural/__init__.py", "neural/controller.py", "neural/brain.py",
        "neural/state.py", "neural/visual.py", "neural/common.py", "neural/kernel.cpp",
        "neural/sensory.py", "neural/circuit.py", "neural/rule.py",
    } <= sources.keys():
        raise ValueError("incomplete_artifact_manifest")
    # Every importable source/native kernel inside the external package must be covered.
    actual = {p.relative_to(package_root).as_posix() for p in package_root.rglob("*")
              if p.is_file() and p.suffix in (".py", ".cpp", ".so", ".pyd", ".dylib")}
    if not actual <= sources.keys():
        raise ValueError("unverified_package_source")
    if not actual <= SOURCE_PINS.keys():
        raise ValueError("neural_only_pinned_package_required")
    for name in actual:
        if sources[name]["sha256"] != SOURCE_PINS[name]:
            raise ValueError("untrusted_source_manifest")
    for base, files in ((root, datasets), (package_root, sources)):
        for name, spec in files.items():
            artifact = strict_child(base, name)
            if artifact.stat().st_size != spec["bytes"] or digest_file(artifact) != spec["sha256"]:
                raise ValueError("artifact_integrity_mismatch")
    if datasets["annotations.feather"]["sha256"] != ANNOTATIONS_SHA256:
        raise ValueError("unexpected_malecns_annotations")
    # A self-authored manifest cannot authorize another graph/transmitter mapping.
    # Validate the official array locks before importing or running native code.
    from .artifacts import verify_runtime_data
    verify_runtime_data(root)
    return manifest


class UpstreamBackend:
    def __init__(self, config: StonkflyConfig, source_hash: str, *, standalone_checkpoints: bool = True):
        if type(standalone_checkpoints) is not bool:
            raise ValueError("invalid_standalone_checkpoint_mode")
        spec = importlib.util.find_spec("stonkfly")
        if spec is None or not spec.origin:
            raise ValueError("neural_package_missing")
        manifest = verify_manifest(config, Path(spec.origin).parent)
        import sys
        if any(name == "stonkfly" or name.startswith("stonkfly.") for name in sys.modules):
            raise ValueError("preloaded_neural_package_forbidden")
        sys.dont_write_bytecode = True
        sys.pycache_prefix = None  # do not load a cache outside the inspected package
        os.environ["STONKFLY_DATA"] = config.data_dir
        # Imports only after external source/dataset verification, in the child process.
        # Never load an existing untrusted native cache based on its self-authored hash.
        # Compile the pinned kernel in a fresh private artifact directory instead.
        import tempfile
        native_root = strict_child(Path(config.checkpoint_dir), "native")
        native_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._native_directory = tempfile.TemporaryDirectory(prefix="kernel-", dir=native_root)
        import stonkfly.neural.brain as brain_module
        brain_module.LIBRARY = Path(self._native_directory.name) / "libmemory.so"
        from stonkfly.neural.controller import FlyController
        from stonkfly.neural.brain import MODEL
        if MODEL != MODEL_VERSION:
            raise ValueError("unsupported_neural_model")
        settings = SimpleNamespace(**asdict(config), learning=config.variant == "plastic")
        self.controller = FlyController(settings)
        self.config = config
        dependencies = {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "pyarrow")}
        dependencies["python"] = ".".join(str(part) for part in sys.version_info[:3])
        self.provenance = {
            "source_hash": source_hash,
            "model_hash": canonical_hash({"sources": manifest["source_files"], "dependencies": dependencies}),
            "runtime_dependencies": dependencies,
            "connectome_version": CONNECTOME_VERSION,
            "dataset_hash": canonical_hash(manifest["data_files"]),
            "config_signature": config.signature, "strategy_id": config.strategy_id,
            "checkpoint_hash": "baseline",
        }
        self.store = None
        if not standalone_checkpoints:
            # The paired adapter owns one atomic checkpoint for both histories.
            # In particular, never restore or initialize a standalone plastic state.
            return
        self.store = CheckpointStore(Path(config.checkpoint_dir) / config.strategy_id,
                                     {**self.provenance, "model_version": MODEL_VERSION})
        saved = self.store.load()
        if saved:
            self.controller.restore(saved["path"])
            if self.controller.brain.weights_frozen != (config.variant == "frozen"):
                raise ValueError("checkpoint_plasticity_mismatch")
            self.provenance["checkpoint_hash"] = saved["sha256"]
        elif config.variant == "plastic":
            self.checkpoint()

    def observe(self, rgb: bytes, reinforcement: str) -> Mapping:
        import numpy as np
        if len(rgb) != 320 * 180 * 3:
            raise ValueError("invalid_rgb_frame_size")
        if self.config.variant == "frozen" and reinforcement != "none":
            raise ValueError("frozen_reward_forbidden")
        return self.controller.observe(np.frombuffer(rgb, dtype=np.uint8).reshape(180, 320, 3), reinforcement)

    def checkpoint(self) -> dict | None:
        if self.config.variant != "plastic":
            return None
        if self.store is None:
            raise ValueError("standalone_checkpoints_disabled")
        record = self.store.save(self.controller.save)
        self.provenance["checkpoint_hash"] = record["sha256"]
        return record
