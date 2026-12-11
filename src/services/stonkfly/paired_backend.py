"""Two isolated histories on one verified connectome, owned by one worker.

No pruning, altered neural equations or financial reward. Under the pinned
kernel/MemoryBrain.step contract only circuit['edges'] change after construction;
all other graph weights (including the upstream R8 correction) remain shared.
Every mutable neural field is switched, not merely the plasticity flag.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import threading
import time
from typing import TYPE_CHECKING
import zipfile

from .backend import UpstreamBackend, neural_measurements
from .checkpoint import CheckpointStore, strict_child
from .config import MODEL_VERSION, StonkflyConfig, canonical_hash

if TYPE_CHECKING:
    import numpy as np

PROTOCOL = "paired_intrinsic_v1"
VARIANTS = ("frozen", "plastic")
# Exact mutable-field contract of the source-pinned VisualMemoryBrain.
FIELD_DTYPES = {
    "v": "float32", "g": "float32", "refractory": "int16", "drive": "float32",
    "previous_drive": "float32", "queue": "int32", "queue_count": "int32",
    "counts": "int32", "luminance": "float32", "active": "int32",
    "active_flag": "uint8", "nactive": "int32", "last": "int64",
    "eligibility": "float64", "eligibility_last": "int64",
    "modulation": "float32", "modulation_last": "int64", "adaptation": "float32",
    "rate_kc": "float64", "rate_dan": "float64", "memory_u": "float64",
    "memory_w": "float64", "r8_light": "float32",
}


@dataclass
class _Snapshot:
    arrays: dict[str, np.ndarray]
    plastic_weight: np.ndarray
    cursor: int
    total_spikes: int
    weights_frozen: bool


class PairedBackend:
    """Opt-in adapter; call checkpoint after observe before publishing the pair.

    observe returns ((variant, neural_scalars, provenance_before, seconds), ...).
    An incomplete pair or failed persistence poisons this instance; restart can
    load only the previous complete pair. No partial result is returned.
    """

    def __init__(self, config: StonkflyConfig, source_hash: str):
        import numpy as np
        if (not getattr(config, "paired_enabled", False) or config.variant != "frozen"
                or config.reward_mode != "disabled" or config.mode != "shadow"
                or config.direction_mode != "observation_only"):
            raise ValueError("paired_frozen_base_and_disabled_reward_required")
        self.config = config
        self.configs = {v: replace(config, variant=v, reward_mode="disabled") for v in VARIANTS}
        self._backend = UpstreamBackend(config, source_hash, standalone_checkpoints=False)
        self._controller = self._backend.controller
        self._brain = b = self._controller.brain
        self._lock = threading.Lock()
        self._failed = False
        self._sequence = 0
        self._last_checkpoint = None
        if tuple(b.fields) != tuple(FIELD_DTYPES) or b.dt != 0.1:
            raise ValueError("paired_mutable_state_contract_mismatch")
        self._edges = b.circuit["edges"]
        if (self._edges.dtype != np.dtype("int64") or self._edges.ndim != 1
                or not self._edges.flags.c_contiguous or not len(self._edges)
                or np.any(self._edges < 0) or np.any(self._edges >= len(b.weight))
                or np.any(self._edges[1:] <= self._edges[:-1])
                or b.weight.dtype != np.dtype("float32") or b.weight.ndim != 1):
            raise ValueError("paired_plastic_edge_contract_mismatch")
        self._baseline = b.baseline_plastic
        if (self._baseline.dtype != np.dtype("float32") or self._baseline.shape != self._edges.shape
                or not np.isfinite(self._baseline).all() or np.any(self._baseline <= 0)
                or not np.array_equal(b.weight[self._edges], self._baseline)):
            raise ValueError("paired_baseline_weight_mismatch")
        self._shapes = {k: getattr(b, k).shape for k in FIELD_DTYPES}
        self._steps = round(config.neural_ms / b.dt)
        self._snapshot_bytes = sum(getattr(b, k).nbytes for k in FIELD_DTYPES) + self._baseline.nbytes
        if self._snapshot_bytes > 128 * 1024**2:
            raise ValueError("paired_state_budget_exceeded")
        self._snapshots = {}
        for variant in VARIANTS:
            state = _Snapshot({k: getattr(b, k).copy() for k in FIELD_DTYPES},
                              self._baseline.copy(), 0, 0, variant == "frozen")
            self._validate(state, variant, 0)
            self._snapshots[variant] = state
        base = {k: deepcopy(v) for k, v in self._backend.provenance.items()
                if k not in ("strategy_id", "config_signature", "checkpoint_hash")}
        self._common = {
            **base, "experiment_protocol": PROTOCOL, "strategy_id": "stonkfly_paired_intrinsic_v1",
            "config_signature": canonical_hash({v: self.configs[v].signature for v in VARIANTS}),
        }
        identity = {
            **self._common, "model_version": MODEL_VERSION,
            "brain_configuration_hash": canonical_hash(b.configuration_signature()),
            "plastic_edges_hash": hashlib.sha256(memoryview(self._edges).cast("B")).hexdigest(),
        }
        directory = strict_child(Path(config.checkpoint_dir), PROTOCOL)
        self.store = CheckpointStore(directory, identity,
                                     max_bytes=2 * self._snapshot_bytes + 128 * 1024)
        saved = self.store.load()
        if saved is not None:
            self._load(saved["path"])
            self._last_checkpoint = {**saved, "pair_sequence": self._sequence}
        else:
            self.checkpoint()  # one baseline commit covering BOTH histories

    @property
    def provenance(self) -> dict:
        return {**deepcopy(self._common),
                "checkpoint_hash": self._last_checkpoint["sha256"] if self._last_checkpoint else "baseline",
                "pair_sequence": self._sequence}

    def _variant_provenance(self, variant: str) -> dict:
        return {**self.provenance, "strategy_id": self.configs[variant].strategy_id,
                "config_signature": self.configs[variant].signature}

    @contextmanager
    def _owned(self):
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("paired_state_owner_busy")
        try:
            if self._failed:
                raise RuntimeError("paired_state_disabled")
            try:
                yield
            except BaseException:
                self._failed = True
                raise
        finally:
            self._lock.release()

    def _validate(self, state: _Snapshot, variant: str, sequence: int) -> None:
        import numpy as np
        if (set(state.arrays) != set(FIELD_DTYPES) or type(state.cursor) is not int
                or state.cursor != sequence * self._steps or not 0 <= state.cursor <= 2**63 - 1 - self._steps
                or type(state.total_spikes) is not int or not 0 <= state.total_spikes <= 2**63 - 1
                or type(state.weights_frozen) is not bool or state.weights_frozen != (variant == "frozen")):
            raise ValueError("paired_state_metadata_mismatch")
        for name, dtype in FIELD_DTYPES.items():
            array = state.arrays[name]
            if (not isinstance(array, np.ndarray) or array.dtype != np.dtype(dtype)
                    or array.shape != self._shapes[name] or not array.flags.c_contiguous
                    or (array.dtype.kind == "f" and not np.isfinite(array).all())):
                raise ValueError("paired_state_array_mismatch")
        weight = state.plastic_weight
        if (not isinstance(weight, np.ndarray) or weight.shape != self._baseline.shape
                or weight.dtype != np.dtype("float32") or not weight.flags.c_contiguous
                or not np.isfinite(weight).all() or np.any(weight <= 0)
                or (variant == "frozen" and not np.array_equal(weight, self._baseline))):
            raise ValueError("paired_state_weight_mismatch")
        # These values are indices/counts used by native code, not merely telemetry.
        for name in ("queue", "active"):
            if np.any(state.arrays[name] < 0) or np.any(state.arrays[name] >= self._brain.n):
                raise ValueError("paired_state_index_out_of_bounds")
        for name in ("queue_count", "nactive"):
            if np.any(state.arrays[name] < 0) or np.any(state.arrays[name] > self._brain.n):
                raise ValueError("paired_state_count_out_of_bounds")
        # With slots=delay+1, the next write slot is the previous step's
        # consumed/cleared slot. A nonempty restored slot could overflow when
        # native code appends up to n fresh spikes without a capacity check.
        delay = round(1.8 / self._brain.dt)
        future = (state.cursor + delay) % (delay + 1)
        if state.arrays["queue_count"][future] != 0:
            raise ValueError("paired_state_future_queue_not_empty")
        if (np.any(state.arrays["active_flag"] > 1) or np.any(state.arrays["counts"] < 0)
                or np.any(state.arrays["refractory"] < 0)
                or np.any(state.arrays["refractory"] > round(2.2 / self._brain.dt))):
            raise ValueError("paired_state_native_value_invalid")
        # Native awaken appends without a separate capacity check. Its safety
        # relies on flags identifying exactly the unique live active prefix.
        count = int(state.arrays["nactive"][0])
        active = state.arrays["active"][:count]
        flags = state.arrays["active_flag"]
        if (np.unique(active).size != count or np.count_nonzero(flags) != count
                or not np.all(flags[active] == 1)):
            raise ValueError("paired_state_active_prefix_invalid")
        for name in ("last", "eligibility_last", "modulation_last"):
            if np.any(state.arrays[name] < -1) or np.any(state.arrays[name] > state.cursor):
                raise ValueError("paired_state_clock_invalid")

    def _restore(self, variant: str) -> None:
        import numpy as np
        state = self._snapshots[variant]
        self._validate(state, variant, self._sequence)
        b = self._brain
        for key, array in state.arrays.items():
            np.copyto(getattr(b, key), array)
        b.weight[self._edges] = state.plastic_weight
        b.cursor, b.total_spikes = state.cursor, state.total_spikes
        b.sim_ms = b.cursor * b.dt
        b.weights_frozen = state.weights_frozen
        self._controller.s.learning = variant == "plastic"

    def _capture(self, variant: str) -> None:
        import numpy as np
        b = self._brain
        current = _Snapshot({k: getattr(b, k) for k in FIELD_DTYPES}, b.weight[self._edges],
                            b.cursor, b.total_spikes, b.weights_frozen)
        self._validate(current, variant, self._sequence + 1)
        saved = self._snapshots[variant]
        for key, array in current.arrays.items():
            np.copyto(saved.arrays[key], array)
        np.copyto(saved.plastic_weight, current.plastic_weight)
        saved.cursor, saved.total_spikes = current.cursor, current.total_spikes
        saved.weights_frozen = current.weights_frozen

    def observe(self, rgb: bytes, reinforcement: str = "none") -> tuple:
        import numpy as np
        if reinforcement != "none":
            raise ValueError("paired_reward_disabled")
        if not isinstance(rgb, bytes) or len(rgb) != 320 * 180 * 3:
            raise ValueError("invalid_rgb_frame_size")
        with self._owned():
            if self._last_checkpoint["pair_sequence"] != self._sequence:
                raise RuntimeError("paired_checkpoint_required_before_next_observation")
            rows = []
            image = np.frombuffer(rgb, dtype=np.uint8).reshape(180, 320, 3)
            for variant in VARIANTS:
                self._restore(variant)
                before = self._variant_provenance(variant)
                started = time.monotonic()
                raw = self._controller.observe(image, "none")
                seconds = time.monotonic() - started
                neural = neural_measurements(raw)
                self._capture(variant)
                rows.append((variant, neural, before, seconds))
            self._sequence += 1
            return tuple(rows)

    def _metadata(self) -> dict:
        return {
            "schema_version": 1, "experiment_protocol": PROTOCOL,
            "identity_hash": canonical_hash(self.store.identity), "completed_pairs": self._sequence,
            "variants": {v: {"cursor": s.cursor, "total_spikes": s.total_spikes,
                              "weights_frozen": s.weights_frozen} for v, s in self._snapshots.items()},
        }

    def checkpoint(self) -> dict:
        import numpy as np
        with self._owned():
            if self._last_checkpoint is not None and self._last_checkpoint["pair_sequence"] == self._sequence:
                return dict(self._last_checkpoint)
            for variant, state in self._snapshots.items():
                self._validate(state, variant, self._sequence)
            def write(path: Path) -> None:
                arrays = {v + "__" + k: a for v, s in self._snapshots.items() for k, a in s.arrays.items()}
                arrays.update({v + "__plastic_weight": s.plastic_weight for v, s in self._snapshots.items()})
                # Passing existing arrays does not allocate or copy the full graph.
                with path.open("wb") as stream:
                    np.savez_compressed(stream, metadata=json.dumps(self._metadata(), sort_keys=True), **arrays)
            saved = self.store.save(write)
            self._last_checkpoint = {**saved, "pair_sequence": self._sequence}
            return dict(self._last_checkpoint)

    def _load(self, path: Path) -> None:
        import numpy as np
        expected = {v + "__" + k: a for v, s in self._snapshots.items() for k, a in s.arrays.items()}
        expected.update({v + "__plastic_weight": s.plastic_weight for v, s in self._snapshots.items()})
        # Bound decompression before loading any member; object arrays are forbidden.
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if len(entries) != len(names) or names != {k + ".npy" for k in (*expected, "metadata")}:
                raise ValueError("paired_checkpoint_keys_mismatch")
            for entry in entries:
                limit = 65536 if entry.filename == "metadata.npy" else expected[entry.filename[:-4]].nbytes + 4096
                if entry.file_size > limit or entry.flag_bits & 1:
                    raise ValueError("paired_checkpoint_member_too_large")
                # A tiny zip member can still claim a huge NPY shape; reject its
                # header before numpy has an opportunity to allocate that shape.
                with archive.open(entry) as stream:
                    version = np.lib.format.read_magic(stream)
                    if version == (1, 0):
                        shape, fortran, dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=4096)
                    elif version == (2, 0):
                        shape, fortran, dtype = np.lib.format.read_array_header_2_0(stream, max_header_size=4096)
                    else:
                        raise ValueError("paired_checkpoint_npy_version_invalid")
                    if entry.filename == "metadata.npy":
                        valid = shape == () and dtype.kind == "U" and dtype.itemsize <= 32768
                        size = dtype.itemsize
                    else:
                        target = expected[entry.filename[:-4]]
                        valid = shape == target.shape and dtype == target.dtype
                        size = target.nbytes
                    if not valid or fortran or dtype.hasobject or entry.file_size != stream.tell() + size:
                        raise ValueError("paired_checkpoint_header_mismatch")
        with np.load(path, allow_pickle=False) as archive:
            raw = archive["metadata"]
            if raw.shape != () or raw.dtype.kind != "U":
                raise ValueError("paired_checkpoint_metadata_invalid")
            metadata = json.loads(str(raw))
            sequence = metadata.get("completed_pairs")
            if (set(metadata) != set(self._metadata()) or metadata.get("schema_version") != 1
                    or metadata.get("experiment_protocol") != PROTOCOL
                    or metadata.get("identity_hash") != canonical_hash(self.store.identity)
                    or type(sequence) is not int or not 0 <= sequence <= (2**63 - 1) // self._steps - 1
                    or set(metadata.get("variants", {})) != set(VARIANTS)):
                raise ValueError("paired_checkpoint_metadata_mismatch")
            # One decompressed field at a time into preallocated isolated buffers.
            for key, target in expected.items():
                array = archive[key]
                if array.shape != target.shape or array.dtype != target.dtype or not array.flags.c_contiguous:
                    raise ValueError("paired_checkpoint_array_mismatch")
                np.copyto(target, array)
            for variant, state in self._snapshots.items():
                values = metadata["variants"][variant]
                if set(values) != {"cursor", "total_spikes", "weights_frozen"}:
                    raise ValueError("paired_checkpoint_scalar_keys_mismatch")
                state.cursor = values["cursor"]
                state.total_spikes = values["total_spikes"]
                state.weights_frozen = values["weights_frozen"]
                self._validate(state, variant, sequence)
            self._sequence = sequence
