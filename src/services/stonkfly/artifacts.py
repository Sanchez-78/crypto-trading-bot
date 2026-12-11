"""Offline preparation and verification of the complete pinned MaleCNS graph.

No runtime, executor, credentials or exchange client is imported. Preparation
uses the original neural importer/compiler after verifying executable bytes.
All data lives in an explicitly selected, owned directory outside every Git
checkout. The published ``data`` directory appears only after full validation.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import BinaryIO, Callable, Mapping
import urllib.request
import zipfile

from .checkpoint import _sync_directory, atomic_json, digest_file, strict_child
from .config import CONNECTOME_VERSION, MODEL_VERSION, UPSTREAM_COMMIT
from .upstream_pins import SOURCE_PINS

RAW_BASE = f"https://raw.githubusercontent.com/nftechie/stonkfly/{UPSTREAM_COMMIT}/"
DATA_BASE = "https://storage.googleapis.com/flyem-male-cns/v1.0/connectome-data/flat-connectome/"
N_NEURONS = 166_700
N_EDGES = 25_582_938
MAX_METADATA_BYTES = 65_536
MAX_GRAPH_BYTES = 512 * 1024 ** 2
MAX_GRAPH_EXPANDED_BYTES = 384 * 1024 ** 2
MAX_NEURON_METADATA_BYTES = 128 * 1024 ** 2
MAX_HEADER_BYTES = 16_384
BLOCK_BYTES = 1024 ** 2
MIN_PREPARE_FREE_BYTES = 4 * 1024 ** 3
OWNER = {"schema_version": 1, "owner": "cryptomaster_stonkfly_artifact_preparer", "upstream_commit": UPSTREAM_COMMIT}

# Values transcribed from this pinned commit's neural/{sources,arrays,neurons}.lock.json.
RAW_FILES = {
    "annotations.feather": {"url": DATA_BASE + "body-annotations-male-cns-v1.0-minconf-0.5.feather",
        "bytes": 14_483_314, "sha256": "2177e246113e4cfbf1e7772ec37c6da1955ff22e8063d0b1f833101f99a9a3b2"},
    "neurotransmitters.feather": {"url": DATA_BASE + "body-neurotransmitters-male-cns-v1.0.feather",
        "bytes": 43_282_834, "sha256": "95c9289220663abeb3409f3ad9e5a7f8a53f8093f5139d15502cd08da8879621"},
    "edges.feather": {"url": DATA_BASE + "connectome-weights-male-cns-v1.0-minconf-0.5.feather",
        "bytes": 1_051_241_946, "sha256": "e35da783d1c686b2b58b3b87cd6a403ae43bfcfba8bff28e08ef752c1a56afc1"},
}
ARRAY_HASHES = {
    "ptr": "a29aa0296125a5daa972c12d17711360d01a1209cd9cd9d7ccb1f6959224bcaf",
    "post": "4cc5e857d3481f433576f35ddb8d580cc33cf8e22b6651fa03e08cde5d956d90",
    "weight": "d95171c2d59cfe3ebef2e5bd52be779b8f74754d718fc8941a93b8f2921c632b",
    "ids": "6b6b40c3bddf84b1281ef0b18db06927c2bf61c5f4cb32a4219ec9b7839dc2e5",
    "retina": "5ec145156d998f582e5d8f08c4174e10f7f853d34745118adab8589f192d04b4",
    "uv": "51f7dafd4355a06176418e22373ffcdf5bc066f75050da6dcbaaaccbad55a714",
    "confidence": "4ecf882056a959ebb9053f89b766eeae7cf05aab4d65beb4d3d88a034dc7061a",
    "hexes": "315ab7bd1abc1ef0307e90f8fff484020cd556b8d2d877f84773c912bcf6f2ca",
    "lamina": "22d6fa8ac7aa40700d09394aea1cf35226711d2efc78bc716882920ba180e47e",
    "sugar": "89b057c7b57d5e783f608815b4219b17b54c812c3fa229bcb78b1cafa30d37a1",
    "superclass": "3977d971fe3ef65ce97c5c9c5d6dcf0aea893bebc55311c8c886ebe0f5756d13",
}
NEUROTRANSMITTER_HASH = "6b97946b6f0304bf15f6128ca08bf39c7d863180fd59ae14afc3ca1ac6818fe6"
SOURCE_SIZES = {
    "__init__.py": 0, "neural/__init__.py": 0, "neural/brain.py": 16382,
    "neural/circuit.py": 3372, "neural/common.py": 778, "neural/connectome.py": 11076,
    "neural/controller.py": 3709, "neural/kernel.cpp": 4968, "neural/prepare.py": 5770,
    "neural/rule.py": 2605, "neural/sensory.py": 667, "neural/state.py": 3046,
    "neural/transmitters.py": 1089, "neural/visual.py": 6695,
}
LICENSE_HASH = "ae0de445f810bcf5acb8f9732163ec8834a79ed3ac1f2ea9673e19ba25b026ca"
DATA_ATTRIBUTION = (
    "MaleCNS v1.0 data: MaleCNS collaboration and upstream contributors.\n"
    "License: Creative Commons Attribution 4.0 (CC BY 4.0).\n"
    "Release: https://male-cns.janelia.org/\n"
    "Paper: https://doi.org/10.1016/j.cell.2026.08.015\n"
    "Stonkfly neural model: nftechie and DOOMFLY contributors; MIT notice in LICENSE.\n"
    f"Pinned source: https://github.com/nftechie/stonkfly/tree/{UPSTREAM_COMMIT}\n"
    "This derived simulation is not an official MaleCNS product or validated trading strategy.\n"
)
DATASET_REGISTRY = {
    "source_checked": "2026-09-05",
    "google_post": "https://research.google/blog/a-connectomics-milestone-mapping-the-complete-male-fruit-fly-brain/",
    "datasets": {"malecns_v1": {
        "sex": "male", "release": "MaleCNS v1.0", "coverage": "brain_and_ventral_nerve_cord",
        "source": "https://male-cns.janelia.org/download/", "paper": "https://doi.org/10.1016/j.cell.2026.08.015",
        "node_policy": "Every entry with an assigned superclass, including uncertain tbc classes; exclude explicit Glia status; no restriction to Traced status or typed cells.",
        "edge_policy": "All released edges between retained entries; no additional weight threshold or removal of self-connections.",
        "upstream_filters": ["Published pre/post synapse confidence threshold 0.5", "Only annotated neuronal entries become simulation nodes; other segmentation objects remain in raw data"],
        "upstream_autapses_excluded": False,
        "files": {name: spec["url"] for name, spec in RAW_FILES.items()},
    }},
}
METADATA_PINS = {
    "neural/datasets.json": DATASET_REGISTRY,
    "neural/sources.lock.json": RAW_FILES,
    "neural/arrays.lock.json": ARRAY_HASHES,
    "neural/neurons.lock.json": {"neurotransmitter_values_sha256": NEUROTRANSMITTER_HASH},
}


def _no_links(path: Path) -> None:
    for candidate in (path, *path.parents):
        if candidate.is_symlink() or (hasattr(candidate, "is_junction") and candidate.is_junction()):
            raise ValueError("linked_artifact_path_forbidden")


def external_root(path: str | Path) -> Path:
    """Never use this repository, another Git checkout, a filesystem root or links."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("absolute_external_artifact_root_required")
    _no_links(path)
    resolved = path.resolve()
    repository = Path(__file__).resolve().parents[3]
    if resolved == Path(resolved.anchor) or resolved.is_relative_to(repository) or repository.is_relative_to(resolved):
        raise ValueError("artifact_root_must_be_outside_repository")
    if any((parent / ".git").exists() for parent in (resolved, *resolved.parents)):
        raise ValueError("artifact_root_inside_git_checkout")
    return resolved


def _child(root: Path, name: str) -> Path:
    path = strict_child(root, name)
    _no_links(path)
    return path


def _read_json(path: Path) -> dict:
    if path.stat().st_size > MAX_METADATA_BYTES:
        raise ValueError("metadata_too_large")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate_json_key")
            result[key] = value
        return result
    def reject_constant(value):
        raise ValueError("nonfinite_json")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError("metadata_object_required")
    return data


def _record(path: Path) -> dict:
    return {"bytes": path.stat().st_size, "sha256": digest_file(path)}


def _verify_file(path: Path, spec: Mapping) -> None:
    _no_links(path)
    if (not path.is_file() or path.stat().st_size != spec["bytes"]
            or digest_file(path) != spec["sha256"]):
        raise ValueError("artifact_size_or_hash_mismatch:" + path.name)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("artifact_download_redirect_forbidden")


def _open_url(url: str):
    if not (url.startswith(RAW_BASE) or url in {spec["url"] for spec in RAW_FILES.values()}):
        raise ValueError("unapproved_artifact_url")
    request = urllib.request.Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "CryptoMaster-artifact-preparer/1"})
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=30)


def _download(url: str, target: Path, *, maximum_bytes: int, expected_bytes: int | None,
              expected_sha256: str | None, metadata: Mapping | None = None,
              opener: Callable[[str], BinaryIO] = _open_url) -> None:
    """Stream bounded bytes into a private temp file; verify before atomic rename."""
    _no_links(target)
    if target.exists():
        if metadata is not None:
            if _read_json(target) != metadata:
                raise ValueError("metadata_pin_mismatch")
        else:
            _verify_file(target, {"bytes": expected_bytes, "sha256": expected_sha256})
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    started = time.monotonic()
    try:
        with opener(url) as response, tempfile.NamedTemporaryFile(dir=target.parent, prefix=".download-", delete=False) as output:
            temporary = Path(output.name)
            total = 0
            digest = hashlib.sha256()
            while True:
                block = response.read(min(BLOCK_BYTES, maximum_bytes - total + 1))
                if not block:
                    break
                total += len(block)
                if total > maximum_bytes or time.monotonic() - started > 1800:
                    raise ValueError("artifact_download_limit_exceeded")
                digest.update(block)
                output.write(block)
            if expected_bytes is not None and total != expected_bytes:
                raise ValueError("artifact_download_size_mismatch")
            if expected_sha256 is not None and digest.hexdigest() != expected_sha256:
                raise ValueError("artifact_download_hash_mismatch")
            output.flush()
            os.fsync(output.fileno())
        if metadata is not None and _read_json(temporary) != metadata:
            raise ValueError("metadata_pin_mismatch")
        os.replace(temporary, target)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()  # only this call's own temp file, never existing data


def fetch_package(package: Path) -> None:
    for name, sha in SOURCE_PINS.items():
        _download(RAW_BASE + "stonkfly/" + name, _child(package, name), maximum_bytes=SOURCE_SIZES[name],
                  expected_bytes=SOURCE_SIZES[name], expected_sha256=sha)
    for name, metadata in METADATA_PINS.items():
        _download(RAW_BASE + "stonkfly/" + name, _child(package, name), maximum_bytes=MAX_METADATA_BYTES,
                  expected_bytes=None, expected_sha256=None, metadata=metadata)
    _download(RAW_BASE + "LICENSE", _child(package, "LICENSE"), maximum_bytes=1090,
              expected_bytes=1090, expected_sha256=LICENSE_HASH)
    attribution = _child(package, "DATA_ATTRIBUTION.md")
    if attribution.exists() and attribution.read_text(encoding="utf-8") != DATA_ATTRIBUTION:
        raise ValueError("data_attribution_mismatch")
    if not attribution.exists():
        attribution.write_text(DATA_ATTRIBUTION, encoding="utf-8", newline="\n")
    verify_package(package)


def verify_package(package: Path) -> dict:
    """Reject any extra file, including bytecode, native libraries and executors."""
    expected = set(SOURCE_PINS) | set(METADATA_PINS) | {"LICENSE", "DATA_ATTRIBUTION.md"}
    actual = set()
    for path in package.rglob("*"):
        _no_links(path)
        if path.is_file():
            actual.add(path.relative_to(package).as_posix())
    if actual != expected:
        raise ValueError("neural_package_inventory_mismatch")
    for name, sha in SOURCE_PINS.items():
        _verify_file(_child(package, name), {"bytes": SOURCE_SIZES[name], "sha256": sha})
    for name, content in METADATA_PINS.items():
        if _read_json(_child(package, name)) != content:
            raise ValueError("metadata_pin_mismatch")
    _verify_file(_child(package, "LICENSE"), {"bytes": 1090, "sha256": LICENSE_HASH})
    if _child(package, "DATA_ATTRIBUTION.md").read_text(encoding="utf-8") != DATA_ATTRIBUTION:
        raise ValueError("data_attribution_mismatch")
    return {name: _record(_child(package, name)) for name in sorted(expected)}


def _array_hash(array) -> str:
    """Same C-order bytes as upstream digest, without allocating array.tobytes()."""
    if not array.flags.c_contiguous or array.dtype.hasobject:
        raise ValueError("unsafe_graph_array")
    view = memoryview(array).cast("B")
    digest = hashlib.sha256()
    for offset in range(0, len(view), BLOCK_BYTES):
        digest.update(view[offset:offset + BLOCK_BYTES])
    return digest.hexdigest()


def _graph_headers(path: Path, expected_arrays: Mapping[str, str], nodes: int, edges: int) -> dict:
    """Bound ZIP expansion and NPY shapes before NumPy can allocate arrays."""
    import numpy as np
    _no_links(path)
    if not 0 < path.stat().st_size <= MAX_GRAPH_BYTES:
        raise ValueError("graph_archive_size_limit")
    headers = {}
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        wanted = {name + ".npy" for name in expected_arrays}
        if len(entries) != len(wanted) or {entry.filename for entry in entries} != wanted:
            raise ValueError("graph_archive_members_mismatch")
        if sum(entry.file_size for entry in entries) > MAX_GRAPH_EXPANDED_BYTES:
            raise ValueError("graph_archive_expansion_limit")
        for entry in entries:
            if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ValueError("unsupported_graph_archive_encoding")
            if entry.file_size > MAX_GRAPH_EXPANDED_BYTES or entry.file_size > 1024 * max(1, entry.compress_size):
                raise ValueError("graph_archive_expansion_ratio")
            with archive.open(entry) as stream:
                version = np.lib.format.read_magic(stream)
                if version == (1, 0):
                    shape, fortran, dtype = np.lib.format.read_array_header_1_0(stream, max_header_size=MAX_HEADER_BYTES)
                elif version == (2, 0):
                    shape, fortran, dtype = np.lib.format.read_array_header_2_0(stream, max_header_size=MAX_HEADER_BYTES)
                else:
                    raise ValueError("unsupported_graph_npy_version")
                if dtype.hasobject or fortran or not shape or any(type(n) is not int or n < 0 for n in shape):
                    raise ValueError("unsafe_graph_npy_header")
                size = math.prod(shape) * dtype.itemsize
                if size > MAX_GRAPH_EXPANDED_BYTES or entry.file_size != stream.tell() + size:
                    raise ValueError("graph_npy_payload_size_mismatch")
                headers[entry.filename[:-4]] = (shape, dtype)
    dtypes = {"ptr": "<i8", "post": "<i4", "weight": "<f4", "ids": "<i8",
              "retina": "<i4", "uv": "<f4", "confidence": "<f8", "hexes": "<f8",
              "lamina": "<i4", "sugar": "<i4", "superclass": "<U64"}
    for name, (shape, dtype) in headers.items():
        if dtype != np.dtype(dtypes[name]):
            raise ValueError("graph_dtype_mismatch:" + name)
        if name in ("ptr", "ids", "superclass", "post", "weight"):
            required = nodes + 1 if name == "ptr" else edges if name in ("post", "weight") else nodes
            valid = shape == (required,)
        elif name in ("uv", "hexes"):
            valid = len(shape) == 2 and shape[1] == 2 and 0 < shape[0] <= nodes
        else:
            valid = len(shape) == 1 and 0 < shape[0] <= nodes
        if not valid:
            raise ValueError("graph_shape_mismatch:" + name)
    r = headers["retina"][0][0]
    if any(headers[name][0][0] != r for name in ("uv", "hexes", "confidence")):
        raise ValueError("graph_retinal_shape_mismatch")
    return headers


def _verify_graph(path: Path, expected_arrays: Mapping[str, str], nodes: int, edges: int) -> dict:
    import numpy as np
    _graph_headers(path, expected_arrays, nodes, edges)
    with np.load(path, allow_pickle=False) as archive:
        for name, expected in expected_arrays.items():
            array = archive[name]
            if _array_hash(array) != expected:
                raise ValueError("graph_array_checksum_mismatch:" + name)
            if name == "ptr" and (array[0] != 0 or array[-1] != edges or np.any(np.diff(array) < 0)):
                raise ValueError("invalid_graph_csr")
            if name == "ids" and (np.any(array < 0) or np.any(array[1:] <= array[:-1])):
                raise ValueError("invalid_graph_ids")
            for offset in range(0, len(array), BLOCK_BYTES):
                part = array[offset:offset + BLOCK_BYTES]
                if array.dtype.kind == "f" and not np.isfinite(part).all():
                    raise ValueError("nonfinite_graph_array")
                if name in ("post", "retina", "lamina", "sugar") and (np.any(part < 0) or np.any(part >= nodes)):
                    raise ValueError("graph_index_out_of_bounds")
                if name in ("uv", "confidence") and (np.any(part < 0) or np.any(part > 1)):
                    raise ValueError("graph_projection_out_of_bounds")
            # A view keeps its parent alive: retire it before loading the next
            # 97.6MiB edge array, rather than transiently retaining two arrays.
            del part, array
    return {"neurons": nodes, "directed_edges": edges, "arrays_verified": True}


def verify_graph(path: Path) -> dict:
    """Production contract is fixed: no CLI/config override accepts a reduced graph."""
    return _verify_graph(path, ARRAY_HASHES, N_NEURONS, N_EDGES)


def _verify_neuron_columns(ids, transmitters: list[str], graph_ids, expected_hash: str) -> None:
    import numpy as np
    if ids.dtype.kind not in "iu" or not np.array_equal(ids, graph_ids):
        raise ValueError("normalized_neuron_order_mismatch")
    encoded = json.dumps(transmitters, separators=(",", ":")).encode()
    if len(transmitters) != len(ids) or hashlib.sha256(encoded).hexdigest() != expected_hash:
        raise ValueError("normalized_transmitter_checksum_mismatch")


def verify_neurons(path: Path, graph_path: Path) -> None:
    import numpy as np
    import pyarrow.feather as feather
    _no_links(path)
    if not 0 < path.stat().st_size <= MAX_NEURON_METADATA_BYTES:
        raise ValueError("normalized_metadata_size_limit")
    # Full graph verification must precede this read in every production caller.
    frame = feather.read_table(path, columns=["source_id", "neurotransmitter"]).to_pandas()
    with np.load(graph_path, allow_pickle=False) as archive:
        _verify_neuron_columns(frame.source_id.to_numpy(), frame.neurotransmitter.fillna("").astype(str).tolist(),
                               archive["ids"], NEUROTRANSMITTER_HASH)


def verify_runtime_data(data_dir: str | Path) -> dict:
    """Recheck official dataset locks, independently of a local manifest.

    Importing this module has no network or preparation side effect. Runtime
    verification does not import the external Stonkfly package or its compiler.
    Graph fields are decoded and hashed one at a time, without tobytes copies.
    """
    root = external_root(data_dir)
    _verify_file(_child(root, "annotations.feather"), RAW_FILES["annotations.feather"])
    verified = verify_graph(_child(root, "graph.npz"))
    verify_neurons(_child(root, "normalized/neurons.feather"), _child(root, "graph.npz"))
    return {**verified, "neurotransmitter_values_sha256": NEUROTRANSMITTER_HASH,
            "annotation_sha256": RAW_FILES["annotations.feather"]["sha256"],
            "graph_array_hashes": dict(ARRAY_HASHES)}


def _initialize_root(root: Path) -> None:
    marker = _child(root, "artifact-owner.json")
    if root.exists() and any(root.iterdir()):
        if not marker.is_file() or _read_json(marker) != OWNER:
            raise ValueError("nonempty_unowned_artifact_directory")
    root.mkdir(parents=True, exist_ok=True)
    if not marker.exists():
        atomic_json(marker, OWNER)


@contextmanager
def _prepare_lock(root: Path):
    lock = _child(root, ".prepare.lock")
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise ValueError("artifact_preparation_lock_exists") from None
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(json.dumps({"pid": os.getpid(), "created_at": time.time()}))
        yield
    finally:
        lock.unlink()


def _compile_upstream(package: Path, build: Path) -> None:
    """Call only checksum-verified original graph preparation, never CLI/run."""
    verify_package(package)
    # The verified importer writes normalized/ itself. Reject pre-existing
    # redirected children before giving it ownership of that build directory.
    _no_links(build)
    for path in build.rglob("*"):
        _no_links(path)
    for name, spec in RAW_FILES.items():
        _verify_file(_child(build, name), spec)
    if any(name == "stonkfly" or name.startswith("stonkfly.") for name in sys.modules):
        raise ValueError("preloaded_stonkfly_package_forbidden")
    old_path = sys.path[:]
    old_bytecode, old_prefix = sys.dont_write_bytecode, sys.pycache_prefix
    old_data = os.environ.get("STONKFLY_DATA")
    try:
        sys.path.insert(0, str(package.parent))
        sys.dont_write_bytecode, sys.pycache_prefix = True, None
        os.environ["STONKFLY_DATA"] = str(build)
        importlib.invalidate_caches()
        importer = importlib.import_module("stonkfly.neural.connectome")
        compiler = importlib.import_module("stonkfly.neural.prepare")
        for module, filename in ((importer, "connectome.py"), (compiler, "prepare.py")):
            if Path(module.__file__).resolve() != _child(package, "neural/" + filename).resolve():
                raise ValueError("unexpected_imported_neural_source")
        atomic_json(_child(build, "source.lock.json"), RAW_FILES)
        importer.import_graph("malecns_v1")
        compiler.prepare("malecns_v1")
    finally:
        for name in list(sys.modules):
            if name == "stonkfly" or name.startswith("stonkfly."):
                del sys.modules[name]
        sys.path[:] = old_path
        sys.dont_write_bytecode, sys.pycache_prefix = old_bytecode, old_prefix
        if old_data is None:
            os.environ.pop("STONKFLY_DATA", None)
        else:
            os.environ["STONKFLY_DATA"] = old_data


def preparation_plan() -> dict:
    return {
        "upstream_commit": UPSTREAM_COMMIT, "connectome_version": CONNECTOME_VERSION,
        "neurons": N_NEURONS, "directed_edges": N_EDGES, "pruning": False,
        "raw_download_bytes": sum(spec["bytes"] for spec in RAW_FILES.values()),
        "minimum_free_disk_bytes": MIN_PREPARE_FREE_BYTES,
        "dependencies": ["numpy", "pandas", "pyarrow"], "installs_dependencies": False,
        "raw_sources": RAW_FILES, "runtime_files": ["graph.npz", "annotations.feather", "normalized/neurons.feather"],
        "layout": {"package": "package/stonkfly", "working_data": "build", "runtime_data": "data"},
        "network_only_during_explicit_prepare": True,
    }


def verify_prepared(artifact_root: str | Path) -> dict:
    root = external_root(artifact_root)
    if _read_json(_child(root, "artifact-owner.json")) != OWNER:
        raise ValueError("unowned_artifact_directory")
    sources = verify_package(_child(root, "package/stonkfly"))
    data = _child(root, "data")
    manifest = _read_json(_child(data, "integration-manifest.json"))
    if any(manifest.get(key) != value for key, value in {
        "upstream_commit": UPSTREAM_COMMIT, "model_version": MODEL_VERSION,
        "connectome_version": CONNECTOME_VERSION, "source_files": sources,
    }.items()):
        raise ValueError("integration_manifest_identity_mismatch")
    expected_files = {"graph.npz", "annotations.feather", "normalized/neurons.feather"}
    if set(manifest.get("data_files", {})) != expected_files:
        raise ValueError("integration_manifest_data_inventory_mismatch")
    verification = verify_runtime_data(data)
    for name, spec in manifest["data_files"].items():
        _verify_file(_child(data, name), spec)
    return {"verified": True, "data_dir": str(data), "package_dir": str(_child(root, "package/stonkfly")), **verification}


def _copy_verified(source: Path, target: Path) -> dict:
    _no_links(source)
    _no_links(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    # Windows fsync requires a writable handle even after copyfile has closed.
    with target.open("r+b") as stream:
        os.fsync(stream.fileno())
    spec = _record(source)
    _verify_file(target, spec)
    _sync_directory(target.parent)
    return spec


def prepare_artifacts(artifact_root: str | Path) -> dict:
    root = external_root(artifact_root)
    _initialize_root(root)
    with _prepare_lock(root):
        if _child(root, "data").exists():
            return verify_prepared(root)  # never overwrite a published dataset
        if shutil.disk_usage(root).free < MIN_PREPARE_FREE_BYTES:
            raise ValueError("insufficient_artifact_build_disk_space")
        for name in ("numpy", "pandas", "pyarrow"):
            if importlib.util.find_spec(name) is None:
                raise ValueError("missing_build_dependency:" + name)
        package, build = _child(root, "package/stonkfly"), _child(root, "build")
        fetch_package(package)
        for name, spec in RAW_FILES.items():
            print("[STONKFLY_DATA] verify_or_download " + name, flush=True)
            _download(spec["url"], _child(build, name), maximum_bytes=spec["bytes"],
                      expected_bytes=spec["bytes"], expected_sha256=spec["sha256"])
        print("[STONKFLY_DATA] compile_full_graph", flush=True)
        _compile_upstream(package, build)
        verification = verify_graph(_child(build, "graph.npz"))
        verify_neurons(_child(build, "normalized/neurons.feather"), _child(build, "graph.npz"))
        sources = verify_package(package)
        # Deliberately preserve failed staging data for inspection, never recursively
        # remove another path. Only the successful complete directory is published.
        stage = Path(tempfile.mkdtemp(prefix=".verified-data-", dir=root))
        files = {}
        for name in ("graph.npz", "annotations.feather", "normalized/neurons.feather"):
            source, target = _child(build, name), _child(stage, name)
            files[name] = _copy_verified(source, target)
        manifest = {
            "schema_version": 1, "upstream_commit": UPSTREAM_COMMIT,
            "connectome_version": CONNECTOME_VERSION, "model_version": MODEL_VERSION,
            "data_files": files, "source_files": sources, "integrity": verification,
            "prepared_at_epoch": time.time(),
            "build_dependencies": {name: importlib.metadata.version(name) for name in ("numpy", "pandas", "pyarrow")},
        }
        atomic_json(_child(stage, "integration-manifest.json"), manifest)
        os.replace(stage, _child(root, "data"))
        _sync_directory(root)
        return verify_prepared(root)
