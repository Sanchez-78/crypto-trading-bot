"""Small integrity fixtures only: production never accepts a synthetic graph."""
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import weakref
import zipfile

import numpy as np
import pytest

from src.services.stonkfly import artifacts as a


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


@pytest.fixture
def graph(tmp_path):
    arrays = {
        "ptr": np.array([0, 2, 3, 4, 5], dtype="<i8"),
        "post": np.array([1, 2, 2, 3, 0], dtype="<i4"),
        "weight": np.array([1, 2, -1, 1, 2], dtype="<f4"),
        "ids": np.array([10, 20, 30, 40], dtype="<i8"),
        "retina": np.array([0, 1], dtype="<i4"),
        "uv": np.array([[0, 0], [1, 1]], dtype="<f4"),
        "confidence": np.array([0.9, 0.95], dtype="<f8"),
        "hexes": np.array([[-1, 2], [3, 4]], dtype="<f8"),
        "lamina": np.array([2], dtype="<i4"),
        "sugar": np.array([3], dtype="<i4"),
        "superclass": np.array(["visual", "visual", "ascending", "motor"], dtype="<U64"),
    }
    path = tmp_path / "graph.npz"
    np.savez(path, **arrays)
    hashes = {name: sha(value.tobytes()) for name, value in arrays.items()}
    return path, arrays, hashes


def test_plan_has_exact_official_counts_and_no_io(monkeypatch):
    monkeypatch.setattr(a, "_open_url", lambda *args: pytest.fail("plan performed network I/O"))
    plan = a.preparation_plan()
    assert plan["raw_download_bytes"] == 1_109_008_094
    assert plan["neurons"] == 166_700 and plan["directed_edges"] == 25_582_938
    assert plan["pruning"] is False and plan["installs_dependencies"] is False
    assert set(plan["dependencies"]) == {"numpy", "pandas", "pyarrow"}
    assert set(a.SOURCE_PINS) == set(a.SOURCE_SIZES)


def test_cli_plan_is_read_only(capsys):
    from scripts.prepare_stonkfly_data import main
    assert main(["plan"]) == 0
    assert json.loads(capsys.readouterr().out)["pruning"] is False


def test_cli_does_not_prepare_without_explicit_subcommand():
    from scripts.prepare_stonkfly_data import main
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2


def test_external_root_rejects_checkout_and_ancestors(tmp_path):
    repository = Path(a.__file__).resolve().parents[3]
    for path in (Path("relative"), repository, repository / "data", repository.parent, Path(repository.anchor)):
        with pytest.raises(ValueError):
            a.external_root(path)
    assert a.external_root(tmp_path / "artifacts") == (tmp_path / "artifacts").resolve()


def test_external_root_rejects_other_git_checkout(tmp_path):
    (tmp_path / ".git").write_text("gitdir: elsewhere")
    with pytest.raises(ValueError, match="git_checkout"):
        a.external_root(tmp_path / "artifacts")


def test_external_root_rejects_links(tmp_path):
    target = tmp_path / "actual"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError, match="linked"):
        a.external_root(link / "child")


def test_owned_directory_is_required_and_lock_is_exclusive(tmp_path):
    root = tmp_path / "artifact"
    a._initialize_root(root)
    assert a._read_json(root / "artifact-owner.json") == a.OWNER
    with a._prepare_lock(root):
        with pytest.raises(ValueError, match="lock_exists"):
            with a._prepare_lock(root):
                pytest.fail("duplicate preparation acquired lock")
    assert not (root / ".prepare.lock").exists()
    other = tmp_path / "unrelated"
    other.mkdir()
    (other / "keep.txt").write_text("existing data")
    with pytest.raises(ValueError, match="unowned"):
        a._initialize_root(other)
    assert (other / "keep.txt").read_text() == "existing data"


def test_atomic_download_checks_bytes_and_sha_before_publishing(tmp_path):
    content = b"verified bytes"
    target = tmp_path / "file"
    a._download("fixture", target, maximum_bytes=len(content), expected_bytes=len(content),
                expected_sha256=sha(content), opener=lambda _: io.BytesIO(content))
    assert target.read_bytes() == content
    assert not list(tmp_path.glob(".download-*"))


@pytest.mark.parametrize("content,expected_bytes,expected_hash,maximum", [
    (b"short", 6, sha(b"short"), 6),
    (b"wrong", 5, sha(b"right"), 5),
    (b"oversized", 5, sha(b"oversized"), 5),
])
def test_failed_download_never_commits_or_leaks_partial(tmp_path, content, expected_bytes, expected_hash, maximum):
    target = tmp_path / "file"
    with pytest.raises(ValueError):
        a._download("fixture", target, maximum_bytes=maximum, expected_bytes=expected_bytes,
                    expected_sha256=expected_hash, opener=lambda _: io.BytesIO(content))
    assert not target.exists() and not list(tmp_path.glob(".download-*"))


def test_download_network_interruption_does_not_publish(tmp_path):
    class Interrupted(io.BytesIO):
        def read(self, size):
            raise OSError("simulated disconnected download")
    with pytest.raises(OSError):
        a._download("fixture", tmp_path / "file", maximum_bytes=100, expected_bytes=100,
                    expected_sha256="0" * 64, opener=lambda _: Interrupted())
    assert not list(tmp_path.iterdir())


def test_existing_locked_file_is_reused_and_corruption_is_not_overwritten(tmp_path):
    target = tmp_path / "file"
    target.write_bytes(b"abc")
    args = dict(maximum_bytes=3, expected_bytes=3, expected_sha256=sha(b"abc"),
                opener=lambda _: pytest.fail("must not redownload existing file"))
    a._download("fixture", target, **args)
    target.write_bytes(b"bad")
    with pytest.raises(ValueError):
        a._download("fixture", target, **args)
    assert target.read_bytes() == b"bad"


def test_empty_init_source_can_be_verified(tmp_path):
    target = tmp_path / "__init__.py"
    a._download("fixture", target, maximum_bytes=0, expected_bytes=0,
                expected_sha256=sha(b""), opener=lambda _: io.BytesIO())
    assert target.is_file() and target.stat().st_size == 0


def test_metadata_is_verified_semantically_before_commit(tmp_path):
    target = tmp_path / "lock.json"
    payload = {"hash": "abc", "size": 12}
    a._download("fixture", target, maximum_bytes=100, expected_bytes=None, expected_sha256=None,
                metadata=payload, opener=lambda _: io.BytesIO(b'{"size": 12, "hash": "abc"}'))
    assert a._read_json(target) == payload
    with pytest.raises(ValueError, match="metadata_pin"):
        a._download("fixture", tmp_path / "wrong.json", maximum_bytes=100, expected_bytes=None,
                    expected_sha256=None, metadata=payload, opener=lambda _: io.BytesIO(b'{"size": 0}'))


@pytest.mark.parametrize("body", [b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":Infinity}', b'[]'])
def test_metadata_rejects_duplicate_keys_nonfinite_and_nonobjects(tmp_path, body):
    path = tmp_path / "metadata.json"
    path.write_bytes(body)
    with pytest.raises(ValueError):
        a._read_json(path)


def test_download_rejects_unknown_host_and_redirect():
    with pytest.raises(ValueError, match="unapproved"):
        a._open_url("https://attacker.invalid/model")
    with pytest.raises(ValueError, match="redirect"):
        a._NoRedirect().redirect_request(None, None, 302, None, None, "https://attacker.invalid/")


def test_graph_validates_every_array_with_no_pickle(graph, monkeypatch):
    path, arrays, hashes = graph
    original = np.load
    calls = []
    def load(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)
    monkeypatch.setattr(np, "load", load)
    verified = a._verify_graph(path, hashes, 4, 5)
    assert verified == {"neurons": 4, "directed_edges": 5, "arrays_verified": True}
    assert calls == [{"allow_pickle": False}]
    assert a._array_hash(arrays["superclass"]) == sha(arrays["superclass"].tobytes())


def test_graph_verification_releases_previous_array_before_loading_next(graph, monkeypatch):
    path, _, hashes = graph
    original = np.load
    refs = []
    class Guard:
        def __init__(self):
            self.archive = original(path, allow_pickle=False)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.archive.close()
        def __getitem__(self, key):
            assert not refs or refs[-1]() is None, "previous full array still retained"
            array = self.archive[key]
            refs.append(weakref.ref(array))
            return array
    monkeypatch.setattr(np, "load", lambda *args, **kwargs: Guard())
    a._verify_graph(path, hashes, 4, 5)
    assert len(refs) == len(hashes) and refs[-1]() is None


def test_production_graph_contract_rejects_small_fixture(graph):
    with pytest.raises(ValueError, match="shape_mismatch"):
        a.verify_graph(graph[0])


def test_graph_detects_content_change_even_with_matching_shape(graph):
    path, arrays, hashes = graph
    arrays["weight"][0] = 0.25
    np.savez(path, **arrays)
    with pytest.raises(ValueError, match="checksum_mismatch:weight"):
        a._verify_graph(path, hashes, 4, 5)


@pytest.mark.parametrize("name,mutate", [
    ("post", lambda x: x.astype("<i8")),
    ("weight", lambda x: np.array([object()], dtype=object)),
    ("ids", lambda x: x[:-1]),
    ("uv", lambda x: np.zeros((3, 2), dtype="<f4")),
])
def test_graph_rejects_dtype_object_or_shape_before_numpy_load(graph, monkeypatch, name, mutate):
    path, arrays, hashes = graph
    arrays[name] = mutate(arrays[name])
    np.savez(path, **arrays)
    monkeypatch.setattr(np, "load", lambda *args, **kwargs: pytest.fail("unsafe archive reached np.load"))
    with pytest.raises(ValueError):
        a._verify_graph(path, hashes, 4, 5)


def test_graph_rejects_duplicate_and_path_traversal_members(graph):
    path, _, hashes = graph
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("../weight.npy", b"not an array")
    with pytest.raises(ValueError, match="members_mismatch"):
        a._verify_graph(path, hashes, 4, 5)


def test_graph_rejects_declared_expansion_limits_before_array_load(graph, monkeypatch):
    path, _, hashes = graph
    monkeypatch.setattr(a, "MAX_GRAPH_EXPANDED_BYTES", 1)
    monkeypatch.setattr(np, "load", lambda *args, **kwargs: pytest.fail("oversize reached np.load"))
    with pytest.raises(ValueError, match="expansion_limit"):
        a._verify_graph(path, hashes, 4, 5)


def test_graph_header_cannot_claim_large_allocation_with_tiny_payload(graph, tmp_path, monkeypatch):
    path, _, hashes = graph
    corrupt = tmp_path / "huge-header.npz"
    header = io.BytesIO()
    np.lib.format.write_array_header_1_0(header, {"descr": "<i4", "fortran_order": False, "shape": (10**12,)})
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(corrupt, "w") as target:
        for member in source.infolist():
            target.writestr(member.filename, header.getvalue() if member.filename == "post.npy" else source.read(member.filename))
    monkeypatch.setattr(np, "load", lambda *args, **kwargs: pytest.fail("huge header reached allocation"))
    with pytest.raises(ValueError, match="payload_size"):
        a._verify_graph(corrupt, hashes, 4, 5)


@pytest.mark.parametrize("name,value", [("post", -1), ("weight", float("nan")), ("uv", 2.0)])
def test_graph_structural_validation_even_when_fixture_hash_matches(graph, name, value):
    path, arrays, hashes = graph
    arrays[name].flat[0] = value
    hashes[name] = sha(arrays[name].tobytes())
    np.savez(path, **arrays)
    with pytest.raises(ValueError):
        a._verify_graph(path, hashes, 4, 5)


def test_neuron_identity_and_transmitter_hash_are_independent_of_manifest():
    ids = np.array([10, 20, 30], dtype="<i8")
    transmitters = ["dopamine", "", "glutamate"]
    expected = sha(json.dumps(transmitters, separators=(",", ":")).encode())
    a._verify_neuron_columns(ids, transmitters, ids, expected)
    with pytest.raises(ValueError, match="order_mismatch"):
        a._verify_neuron_columns(ids[::-1], transmitters, ids, expected)
    with pytest.raises(ValueError, match="order_mismatch"):
        a._verify_neuron_columns(ids.astype(float), transmitters, ids, expected)
    with pytest.raises(ValueError, match="transmitter_checksum"):
        a._verify_neuron_columns(ids, ["serotonin", "", "glutamate"], ids, expected)


def test_runtime_integrity_does_not_trust_manifest_and_performs_no_network(tmp_path, monkeypatch):
    monkeypatch.setattr(a, "_open_url", lambda *args: pytest.fail("runtime downloaded data"))
    (tmp_path / "integration-manifest.json").write_text('{"verified":true}')
    (tmp_path / "annotations.feather").write_bytes(b"wrong source")
    with pytest.raises(ValueError, match="hash_mismatch"):
        a.verify_runtime_data(tmp_path)


def test_size_mismatch_is_rejected_without_hashing_giant_input(tmp_path, monkeypatch):
    path = tmp_path / "bad"
    path.write_bytes(b"different size")
    monkeypatch.setattr(a, "digest_file", lambda *args: pytest.fail("hashed mismatching size"))
    with pytest.raises(ValueError):
        a._verify_file(path, {"bytes": 1, "sha256": "0" * 64})


def test_package_verification_precedes_any_executable_import(tmp_path, monkeypatch):
    def reject(*args):
        raise ValueError("unverified source")
    monkeypatch.setattr(a, "verify_package", reject)
    monkeypatch.setattr(a.importlib, "import_module", lambda *args: pytest.fail("unverified upstream imported"))
    with pytest.raises(ValueError, match="unverified"):
        a._compile_upstream(tmp_path / "package", tmp_path / "build")


def test_build_tree_checked_before_executable_import(tmp_path, monkeypatch):
    build = tmp_path / "build"
    redirected = build / "normalized"
    redirected.mkdir(parents=True)
    monkeypatch.setattr(a, "verify_package", lambda *args: {})
    def no_links(path):
        if path == redirected:
            raise ValueError("linked_artifact_path_forbidden")
    monkeypatch.setattr(a, "_no_links", no_links)
    monkeypatch.setattr(a.importlib, "import_module", lambda *args: pytest.fail("unsafe build imported upstream"))
    with pytest.raises(ValueError, match="linked_artifact"):
        a._compile_upstream(tmp_path / "package", build)


def test_copy_fsync_uses_writable_handle_on_windows(tmp_path, monkeypatch):
    source, target = tmp_path / "source", tmp_path / "nested" / "target"
    source.write_bytes(b"artifact")
    real_open = Path.open
    writable = []
    def checked_open(path, mode="r", *args, **kwargs):
        if path == target and "+" in mode:
            writable.append(mode)
        return real_open(path, mode, *args, **kwargs)
    monkeypatch.setattr(Path, "open", checked_open)
    record = a._copy_verified(source, target)  # exercise actual Windows fsync
    assert writable == ["r+b"]
    assert record == {"bytes": 8, "sha256": sha(b"artifact")}
    assert target.read_bytes() == b"artifact"


def test_package_rejects_unexpected_executable_or_bytecode(tmp_path):
    package = tmp_path / "stonkfly"
    package.mkdir()
    (package / "__init__.py").write_bytes(b"")
    (package / "broker.py").write_text("raise RuntimeError('must not execute')")
    with pytest.raises(ValueError, match="inventory_mismatch"):
        a.verify_package(package)


def test_preparation_rechecks_existing_published_data_without_redownload(tmp_path, monkeypatch):
    root = tmp_path / "artifact"
    a._initialize_root(root)
    (root / "data").mkdir()
    monkeypatch.setattr(a, "verify_prepared", lambda path: {"verified": True})
    monkeypatch.setattr(a, "fetch_package", lambda *args: pytest.fail("redownloaded immutable dataset"))
    assert a.prepare_artifacts(root) == {"verified": True}


def test_preparation_disk_guard_precedes_download(tmp_path, monkeypatch):
    monkeypatch.setattr(a.shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    monkeypatch.setattr(a, "fetch_package", lambda *args: pytest.fail("download before disk check"))
    with pytest.raises(ValueError, match="disk_space"):
        a.prepare_artifacts(tmp_path / "artifact")


def test_public_runtime_verifier_uses_all_three_official_inputs(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(a, "_verify_file", lambda path, spec: calls.append((path.name, spec["sha256"])))
    monkeypatch.setattr(a, "verify_graph", lambda path: calls.append(path.name) or {"arrays_verified": True})
    monkeypatch.setattr(a, "verify_neurons", lambda path, graph: calls.append(path.name))
    verified = a.verify_runtime_data(tmp_path)
    assert calls == [("annotations.feather", a.RAW_FILES["annotations.feather"]["sha256"]), "graph.npz", "neurons.feather"]
    assert verified["graph_array_hashes"] == a.ARRAY_HASHES
    assert verified["neurotransmitter_values_sha256"] == a.NEUROTRANSMITTER_HASH
