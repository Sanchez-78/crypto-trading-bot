"""Phase A diagnostic (scripts/research/stonkfly_input_sensitivity.py): exact upstream sampling, no
package change, deterministic controls. Pure computation; no runtime file is opened."""
import importlib.util
import io
import zipfile
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "research" / "stonkfly_input_sensitivity.py"
PINNED_SENSORY = ROOT / "_workspace" / "pinned-neural-20261012" / "stonkfly" / "neural" / "sensory.py"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sis = _load(SCRIPT, "stonkfly_input_sensitivity")


def test_diagnostic_lives_outside_the_hashed_package():
    # source_signature() hashes every .py in src/services/stonkfly/; a file there would change the
    # live checkpoint identity on the next restart.
    package = ROOT / "src" / "services" / "stonkfly"
    assert package not in SCRIPT.resolve().parents


@pytest.mark.skipif(not PINNED_SENSORY.exists(), reason="pinned upstream copy not present")
def test_sampling_is_identical_to_the_pinned_upstream_function():
    upstream = _load(PINNED_SENSORY, "pinned_sensory")
    rng = np.random.default_rng(3)
    uv = rng.random((500, 2)).astype(np.float32)
    for kind in sis.KINDS:
        frame = sis.control_frame(kind)
        image = np.frombuffer(frame.rgb, dtype=np.uint8).reshape(sis.HEIGHT, sis.WIDTH, 3)
        assert np.array_equal(sis.retinal_samples(frame.rgb, uv), upstream.retinal_samples(image, uv))


def test_controls_are_deterministic_distinct_and_mirror_is_offline_only():
    hashes = {kind: sis.control_frame(kind).input_sha256 for kind in sis.KINDS}
    assert hashes == {kind: sis.control_frame(kind).input_sha256 for kind in sis.KINDS}
    assert len(set(hashes.values())) == len(hashes)
    assert sis.control_frame("rising", "stonkfly_mirror_v1").input_sha256 != hashes["rising"]
    assert sis.control_frame("falling").input_sha256 != hashes["rising"]
    # review S1: for a linear min-max chart the mirrored rising frame IS the falling frame (duplicate control)
    assert sis.control_frame("rising", "stonkfly_mirror_v1").input_sha256 == hashes["falling"]


def test_measure_separates_sparse_point_sampling_from_dense_coverage():
    # A dense receptor grid sees the chart; a sparse one barely does: the metric must show that.
    dense = np.stack(np.meshgrid(np.linspace(0, 1, 320), np.linspace(0, 1, 180)), -1).reshape(-1, 2)
    sparse = dense[::997]
    frames = {kind: sis.control_frame(kind) for kind in ("flat", "rising", "falling")}
    dense_result = sis.measure(frames, dense.astype(np.float32))
    sparse_result = sis.measure(frames, sparse.astype(np.float32))
    assert dense_result["frames"]["flat"]["receptors_changed_vs_flat"] == 0
    assert 0.45 < dense_result["receptors_left_half"] / dense_result["receptors"] < 0.55   # display halves
    assert dense_result["frames"]["rising"]["receptors_on_line"] > 200
    assert sparse_result["frames"]["rising"]["receptors_on_line"] < 5
    # the flat chart's own line is counted as background-free only where a receptor hits it
    assert dense_result["frames"]["falling"]["receptors_changed_vs_flat"] > 200


def _sha(array):
    import hashlib
    return hashlib.sha256(array.tobytes()).hexdigest()


def _npz(path, arrays):
    with zipfile.ZipFile(path, "w") as archive:
        for name, array in arrays:
            buffer = io.BytesIO()
            np.save(buffer, array)
            archive.writestr(name, buffer.getvalue())
    return path


def test_pin_check_refuses_same_bytes_under_another_dtype(tmp_path, capsys):
    # Codex re-review 2026-11-24 (_workspace/2026-11-24_stonkfly_pin_header_repro.py): the payload
    # hash matches, but a >f4 / >i4 header turns the same bytes into other coordinates / indices.
    uv = np.array([[0.25, 0.5], [0.75, 0.5]], dtype="<f4")
    retina = np.array([1, 2], dtype="<i4")
    pins = {"uv": _sha(uv), "retina": _sha(retina)}
    swapped_uv = _npz(tmp_path / "uv_be.npz", (("uv.npy", uv.view(">f4")), ("retina.npy", retina)))
    loaded, verified = sis.load_receptors(swapped_uv, pins=pins)
    assert loaded.tobytes() == uv.tobytes() and not np.array_equal(loaded, uv)   # the repro premise
    assert verified is False
    swapped_retina = _npz(tmp_path / "ret_be.npz", (("uv.npy", uv), ("retina.npy", retina.view(">i4"))))
    assert sis.load_receptors(swapped_retina, pins=pins)[1] is False
    assert sis.load_receptors(_npz(tmp_path / "ok.npz", (("uv.npy", uv), ("retina.npy", retina))),
                              pins=pins)[1] is True
    wide = _npz(tmp_path / "f8.npz", (("uv.npy", uv.astype("<f8")), ("retina.npy", retina)))
    assert sis.load_receptors(wide, pins={"uv": _sha(uv.astype("<f8")), "retina": _sha(retina)})[1] is False
    # main() with the real pins refuses the swapped header like any other unverified data
    assert sis.main(["--graph", str(swapped_uv)]) == 2
    assert "REFUSED" in capsys.readouterr().err
    two_d_retina = _npz(tmp_path / "r2d.npz", (("uv.npy", uv), ("retina.npy", retina.reshape(2, 1))))
    with pytest.raises(ValueError):
        sis.load_receptors(two_d_retina, pins=pins)


def test_load_receptors_reads_only_uv_and_retina_and_checks_the_pin(tmp_path, capsys):
    uv = np.random.default_rng(1).random((7, 2)).astype("<f4")
    retina = np.arange(7, dtype="<i4")
    path = _npz(tmp_path / "graph.npz", (("uv.npy", uv), ("retina.npy", retina)))
    loaded, verified = sis.load_receptors(path, pins={"uv": _sha(uv), "retina": _sha(retina)})
    assert np.array_equal(loaded, uv) and verified is True
    assert sis.load_receptors(path, pins={"uv": "0" * 64, "retina": _sha(retina)})[1] is False
    # review S1: data that is not the pinned dataset is refused unless explicitly labelled
    assert sis.main(["--graph", str(path)]) == 2
    assert "REFUSED" in capsys.readouterr().err
    assert sis.main(["--graph", str(path), "--allow-unverified"]) == 0
    assert '"data_status": "UNVERIFIED_DATA"' in capsys.readouterr().out
    bad = tmp_path / "bad.npz"
    with zipfile.ZipFile(bad, "w") as archive:
        for name, array in (("uv.npy", uv), ("retina.npy", np.arange(3, dtype=np.int32))):
            buffer = io.BytesIO()
            np.save(buffer, array)
            archive.writestr(name, buffer.getvalue())
    with pytest.raises(ValueError):
        sis.load_receptors(bad, pins={})
