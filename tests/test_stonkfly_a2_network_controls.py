"""Phase A2 runner (scripts/research/stonkfly_a2_network_controls.py): the parts testable without the
model. Pure computation; no runtime file is opened and no worker is started."""
import importlib.util
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "research" / "stonkfly_a2_network_controls.py"
PINNED_VISUAL = ROOT / "_workspace" / "pinned-neural-20261012" / "stonkfly" / "neural" / "visual.py"


def _load():
    spec = importlib.util.spec_from_file_location("stonkfly_a2_network_controls", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a2 = _load()


def test_runner_lives_outside_the_hashed_package_and_protocol_is_fixed():
    assert ROOT / "src" / "services" / "stonkfly" not in SCRIPT.resolve().parents
    assert a2.FRAMES == ("blank", "flat", "rising", "falling", "v_shape", "inverted_v",
                         "random_walk", "shuffled_walk")
    assert (a2.REPEATS, a2.NOISE_HZ) == (3, 1.0)


def test_blank_frame_is_pure_live_background_and_distinct_from_every_chart():
    frames = a2.control_frames()
    pixels = np.frombuffer(frames["blank"].rgb, dtype=np.uint8).reshape(-1, 3)
    assert (pixels == a2.BACKGROUND).all() and len(pixels) == 320 * 180
    flat = np.frombuffer(frames["flat"].rgb, dtype=np.uint8).reshape(-1, 3)
    assert tuple(flat[0]) == a2.BACKGROUND   # same background as the live profile
    assert len({frame.input_sha256 for frame in frames.values()}) == len(frames)


def _manual_r8(frame, uv, channel):
    image = np.frombuffer(frame.rgb, dtype=np.uint8).reshape(180, 320, 3)
    out = []
    for (u, v), c in zip(uv, channel):
        x = min(int(u * 319), 319)
        y = min(int(v * 179), 179)
        s = image[y, x, c] / 255
        s = s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
        out.append(30 * s / (0.02 + s))
    return np.asarray(out)


def test_r8_measure_matches_the_upstream_sampling_formula():
    # Upstream rgb_step: x=min(int(u*(w-1)),w-1), channel 2 (B) for R8p, 1 (G) for R8y, linear sRGB.
    if PINNED_VISUAL.exists():
        source = PINNED_VISUAL.read_text(encoding="utf-8")
        assert "frame[y, x, self.r8_channel].astype(np.float32) / 255" in source
        assert "30 * self.r8_light / (0.02 + self.r8_light)" in source
    frames = a2.control_frames()
    rng = np.random.default_rng(5)
    uv = rng.random((400, 2)).astype(np.float32)
    channel = rng.choice([1, 2], size=400).astype(np.int32)
    result = a2.r8_measure(frames, uv, channel)
    for name in ("blank", "rising", "shuffled_walk"):
        manual = _manual_r8(frames[name], uv, channel)
        left = uv[:, 0] < 0.5
        assert result["frames"][name]["mean_drive_left"] == pytest.approx(manual[left].mean(), abs=1e-3)
    assert result["frames"]["blank"]["receptors_changed_vs_blank"] == 0
    assert result["frames"]["flat"]["receptors_changed_vs_flat"] == 0
    # a dense chart moves more R8 samples than a 1-px line (same direction as phase A)
    assert (result["frames"]["shuffled_walk"]["receptors_changed_vs_blank"]
            > result["frames"]["rising"]["receptors_changed_vs_blank"])
    assert result["r8p"] + result["r8y"] == 400


def _rows(diffs, labels=None, **activity):
    labels = labels or ["BUY"] * len(diffs)
    neural = {"left_hz": 10.0, "right_hz": 22.0, "gate_spikes": 1, "KC_spikes": 0, "total_spikes": 500}
    neural.update(activity)
    return {"observations": [{"variants": {"frozen": {"neural": {**neural, "difference_hz": d}, "label": l}}}
                             for d, l in zip(diffs, labels)]}


def _per_frame(diffs_by_frame, labels_by_frame=None, activity_by_frame=None):
    return {name: _rows(diffs, (labels_by_frame or {}).get(name), **(activity_by_frame or {}).get(name, {}))
            for name, diffs in diffs_by_frame.items()}


SAME = {name: [12.0, 12.5, 13.0] for name in a2.FRAMES}
DENSE_MOVES = {**SAME, "shuffled_walk": [-15.0, -14.0, -16.0]}
SEQUENCE = {"observations": [{}] * len(a2.FRAMES)}


def _static(r1=None, r8=None):
    base = {name: 1.0 for name in a2.FRAMES}
    base["shuffled_walk"] = 30.0
    r1, r8 = {**base, **(r1 or {})}, {**base, **(r8 or {})}
    return {"status": "OK",
            "r1_r6_crosscheck": {"frames": {n: {"drive_l1_change_vs_flat_pct": v} for n, v in r1.items()}},
            "r8": {"frames": {n: {"drive_l1_change_vs_flat_pct": v} for n, v in r8.items()}}}


def _conclude(per_frame, static, errors=None, sequence=SEQUENCE):
    out = {"per_frame": per_frame, "static_input": static, "errors": errors or {}}
    if sequence is not None:
        out["sequence"] = sequence
    return a2.conclude(out)


def _combined(*args, **kwargs):
    return _conclude(*args, **kwargs)["verdict"]["combined"]


def test_decoder_and_activity_are_reported_separately():
    out = a2.output_verdict(_per_frame(SAME))
    assert out["decoder_moved_by"] == [] and out["activity_moved_by"] == []
    assert set(out["activity_fields_compared"]) == set(a2.ACTIVITY_FIELDS)
    moved = a2.output_verdict(_per_frame({**SAME, "falling": [20.0, 21.0, 22.0]}))
    assert moved["decoder_moved_by"] == ["falling"] and "falling" in moved["activity_moved_by"]
    relabel = a2.output_verdict(_per_frame(SAME, {"rising": ["BUY", "HOLD", "BUY"]}))
    assert relabel["decoder_moved_by"] == ["rising"]
    edge = a2.output_verdict(_per_frame({**SAME, "flat": [13.9, 13.9, 13.9]}))   # inside [11.0, 14.0]
    assert edge["decoder_moved_by"] == []
    # same difference, both sides up 10 Hz, gate and KC jump: activity moved, decoder not (review A2-R1)
    both = a2.output_verdict(_per_frame(SAME, activity_by_frame={
        "shuffled_walk": {"left_hz": 20.0, "right_hz": 32.0, "gate_spikes": 100, "KC_spikes": 100}}))
    assert both["decoder_moved_by"] == [] and both["activity_moved_by"] == ["shuffled_walk"]
    # spike counts: tolerance max(1, 10 % of blank mean)
    small = a2.output_verdict(_per_frame(SAME, activity_by_frame={"rising": {"total_spikes": 540}}))
    large = a2.output_verdict(_per_frame(SAME, activity_by_frame={"rising": {"total_spikes": 560}}))
    assert small["activity_moved_by"] == [] and large["activity_moved_by"] == ["rising"]


def test_input_rule_uses_r1_r6_and_r8_and_needs_the_dense_control_to_see_coverage():
    assert a2.input_verdict(_static())["input"] == "WEAK"
    assert a2.input_verdict(_static(r8={"falling": 25.0}))["input"] == "NOT_WEAK"   # R8 alone sees the chart
    assert a2.input_verdict(_static(r1={"rising": 12.0}))["input"] == "NOT_WEAK"
    blind = _static(r1={"shuffled_walk": 2.0}, r8={"shuffled_walk": 2.0})   # metric sees nothing at all
    assert a2.input_verdict(blind)["input"] == "NOT_WEAK"
    assert a2.input_verdict(blind)["dense_control_sees_coverage"] is False
    assert a2.input_verdict(None)["input"] == "NOT_VERIFIED"


def test_combined_verdict_branches():
    assert _combined(_per_frame(DENSE_MOVES), _static()) == "SUPPORTS_WEAK_INPUT"
    varies = _per_frame({**DENSE_MOVES, "falling": [20.0, 21.0, 22.0]})
    assert _combined(varies, _static()) == "INPUT_REACHES_DECODER"
    assert _combined(_per_frame(DENSE_MOVES), _static(r8={"falling": 25.0})) == "INCONCLUSIVE"
    assert _combined(_per_frame(SAME), _static()) == "NETWORK_INSENSITIVE_TO_DENSE_INPUT"
    result = _conclude(_per_frame(DENSE_MOVES), _static())
    assert result["status"] == "MEASURED" and result["incomplete"] == []
    assert result["verdict"]["state"] == a2.STATE and "not_live_plastic_state" in a2.STATE


def test_codex_counterexamples_no_longer_claim_an_insensitive_network():
    # review A2-R1 repro 1: dense control raises both sides, gate and KC; difference unchanged
    activity = {"shuffled_walk": {"left_hz": 20.0, "right_hz": 32.0, "gate_spikes": 100, "KC_spikes": 100}}
    assert _combined(_per_frame(SAME, activity_by_frame=activity), _static()) == "DECODER_INVARIANT_NETWORK_RESPONDS"
    # review A2-R1 repro 2: blind dense control proves nothing, whatever the output does
    blind = _static(r1={"shuffled_walk": 1.0}, r8={"shuffled_walk": 1.0})
    assert _combined(_per_frame(SAME), blind) == "INCONCLUSIVE"
    assert _combined(_per_frame(SAME, activity_by_frame=activity), blind) == "INCONCLUSIVE"
    assert _combined(_per_frame(DENSE_MOVES), blind) == "INCONCLUSIVE"


def test_incomplete_runs_are_partial_with_no_substantive_verdict():
    # review A2-R3: a failed sequence, a missing R8 block, too few observations, a static error
    cases = {
        "sequence_error": _conclude(_per_frame(DENSE_MOVES), _static(), {"sequence": "RuntimeError"}),
        "sequence_missing": _conclude(_per_frame(DENSE_MOVES), _static(), sequence=None),
        "sequence_short": _conclude(_per_frame(DENSE_MOVES), _static(), sequence={"observations": [{}]}),
        "r8_missing": _conclude(_per_frame(DENSE_MOVES), {"status": "OK",
                                                          "r1_r6_crosscheck": _static()["r1_r6_crosscheck"]}),
        "r8_frame_missing": _conclude(_per_frame(DENSE_MOVES), {**_static(), "r8": {"frames": {"blank": {}}}}),
        "static_error": _conclude(_per_frame(DENSE_MOVES), {"status": "ERROR", "error": "TimeoutError"}),
        "frame_missing": _conclude({k: v for k, v in _per_frame(DENSE_MOVES).items() if k != "falling"}, _static()),
        "too_few_repeats": _conclude({**_per_frame(DENSE_MOVES), "rising": _rows([12.0])}, _static()),
    }
    for name, result in cases.items():
        assert result["status"] == "PARTIAL", name
        assert result["verdict"]["combined"] == "NOT_VERIFIED", name
        assert result["verdict"]["input"]["input"] == "NOT_VERIFIED", name
        assert result["incomplete"], name


def test_environment_check_flags_version_and_data_path_mismatches(monkeypatch, tmp_path):
    env = a2.environment(tmp_path)
    assert set(a2.EXPECTED_ENVIRONMENT) <= set(env["actual"])
    expected_mismatches = [k for k, v in a2.EXPECTED_ENVIRONMENT.items() if env["actual"][k] != v]
    assert env["mismatches"] == expected_mismatches
    assert env["actual"]["source_hash"] == a2.EXPECTED_ENVIRONMENT["source_hash"]   # local package = live
    monkeypatch.chdir(tmp_path)
    inside = a2.environment(tmp_path / "data")
    assert "data_dir_under_working_directory" in inside["mismatches"]


class _FakeProcess:
    def __init__(self, target, args, hang=False):
        self.target, self.args, self.hang = target, args, hang
        self.alive, self.calls = False, []

    def start(self):
        self.alive = True
        if not self.hang:
            self.target(*self.args)
            self.alive = False

    def join(self, timeout=None):
        self.calls.append(("join", timeout))

    def is_alive(self):
        return self.alive

    def terminate(self):
        self.calls.append(("terminate",))
        self.alive = False

    def kill(self):
        self.calls.append(("kill",))
        self.alive = False


class _FakeContext:
    def __init__(self, hang=False):
        self.hang, self.process = hang, None

    def Queue(self, maxsize=0):
        import queue
        return queue.Queue(maxsize)

    def Process(self, target, args):
        self.process = _FakeProcess(target, args, self.hang)
        return self.process


def test_static_probe_is_bounded_and_always_reaped():
    # review point 4: a hanging or failing child must not keep running
    def failing(config, source_hash, frames, channel):
        channel.put(("error", "MemoryError"))

    def ok(config, source_hash, frames, channel):
        channel.put(("ok", {"r8": {}, "r1_r6_crosscheck": {}}))

    hang = _FakeContext(hang=True)
    result = a2.static_input(None, "h", {}, context=hang, target=ok, timeout=0.01, join_timeout=0.01)
    assert result == {"status": "ERROR", "error": "TimeoutError"}
    assert ("terminate",) in hang.process.calls and not hang.process.is_alive()
    failed = _FakeContext()
    assert a2.static_input(None, "h", {}, context=failed, target=failing, timeout=1) == \
        {"status": "ERROR", "error": "MemoryError"}
    good = _FakeContext()
    assert a2.static_input(None, "h", {}, context=good, target=ok, timeout=1)["status"] == "OK"
    assert ("terminate",) not in good.process.calls


def test_refuses_the_production_host(monkeypatch, tmp_path):
    marker = tmp_path / "start.py"
    marker.write_text("")
    monkeypatch.setattr(a2, "PRODUCTION_MARKERS", (str(marker),))
    with pytest.raises(SystemExit, match="REFUSED"):
        a2.refuse_production_host()
    monkeypatch.setattr(a2, "PRODUCTION_MARKERS", (str(tmp_path / "absent"),))
    a2.refuse_production_host()
