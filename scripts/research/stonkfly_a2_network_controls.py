"""Stonkfly phase A2: network output and R8 input on preregistered control frames.

Research only, for a temporary ISOLATED machine (never the production host). Lives outside
src/services/stonkfly/ so the live checkpoint identity (source_signature) is untouched.

Preregistered protocol (fixed before any run; do not tune after seeing results):
  frames   : blank (background only, no line); charts flat, rising, falling, v_shape, inverted_v,
             random_walk; dense positive control shuffled_walk (all stonkfly_clean_v1, the live profile)
  part 1   : per frame a FRESH paired worker (frozen + plastic, the live mode, no reward), REPEATS
             identical observations: left/right/difference_hz, gate, KC, total spikes,
             changed_edges, decoded label, compute time, worker memory.
  part 2   : one paired worker over all frames in order (state carried within the run).
  part 3   : static input of the real model: R8 (brain.r8_uv / r8_channel, linear sRGB channel,
             drive 30*L/(0.02+L)) and R1-R6 (brain.uv), drive L1 change vs the flat chart.

  STATE    : every worker starts from a fresh BASELINE checkpoint. This is a baseline experiment, not
             a reproduction of the live plastic checkpoint (review 2026-11-24 point 3).

  Verdicts (reviews 2026-11-24: weak input, an unchanged decoder and an insensitive network are three
  different things):
  input    : WEAK if, for every direction chart (CHARTS minus flat), both the R1-R6 and the R8 drive
             change vs flat stay below INPUT_WEAK_PCT, while the dense control reaches it in at least
             one of them (the measurement can see coverage); NOT_WEAK otherwise. The threshold is a
             fixed descriptive rule chosen between the phase-A R1-R6 values (charts 0.19-5.22 %,
             dense 30.2 %) before R8 or any network output was seen; it must NOT be moved after A2.
             Raw R1-R6 and R8 values are always published. WEAK does not prove absent information.
  decoder  : a frame "moves the decoder" if its mean frozen difference_hz leaves the blank repeat
             range +/- NOISE_HZ or its label set differs from blank's.
  activity : a frame "moves the network" if any frozen ACTIVITY_FIELDS mean leaves the blank repeat
             range +/- tolerance (NOISE_HZ for Hz fields; max(COUNT_ABS_TOL, COUNT_REL_TOL * blank
             mean) for spike counts), or it moves the decoder.
  combined : NOT_VERIFIED            any part incomplete (status PARTIAL)
             INPUT_REACHES_DECODER   some chart moves the decoder
             INCONCLUSIVE            the dense control does not reach INPUT_WEAK_PCT in R1-R6 or R8
                                     (a blind positive control proves nothing)
             SUPPORTS_WEAK_INPUT     input WEAK, charts leave the decoder alone, dense control moves it
             DECODER_INVARIANT_NETWORK_RESPONDS
                                     no frame moves the decoder, but the dense control or a chart
                                     moves network activity (look at the readout/decoder)
             NETWORK_INSENSITIVE_TO_DENSE_INPUT
                                     effective dense input moves neither decoder nor activity
             INCONCLUSIVE            anything else
  MEASURED requires both static metrics for every frame, REPEATS observations for every frame, the
  complete sequence and no error; otherwise PARTIAL and combined NOT_VERIFIED (fail-closed).
  Economic performance is not evaluated.

Usage (isolated host; --data-dir must NOT lie under the working directory, preflight refuses it):
  cd /srv/a2/code && TRADING_MODE=paper_train \
  PYTHONPATH=/srv/a2/stonkfly/package:/srv/a2/stonkfly/dependencies \
  python3 -B scripts/research/stonkfly_a2_network_controls.py --smoke \
      --data-dir /srv/a2/data --work-dir /srv/a2/work --out /srv/a2/smoke.json
  (then the same without --smoke and with --out /srv/a2/a2_result.json)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import platform
import queue as queue_module
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import stonkfly_input_sensitivity as sis  # noqa: E402
from src.services.stonkfly.frame import MarketFrame  # noqa: E402

FRAMES = ("blank", *sis.KINDS)
DENSE_CONTROL = "shuffled_walk"
CHARTS = tuple(name for name in FRAMES if name not in ("blank", DENSE_CONTROL))
DIRECTION_CHARTS = tuple(name for name in CHARTS if name != "flat")
REPEATS = 3
NOISE_HZ = 1.0
INPUT_WEAK_PCT = 10.0
STATIC_TIMEOUT_S = 900.0
JOIN_TIMEOUT_S = 30.0
BACKGROUND = (16, 18, 24)   # stonkfly_clean_v1 background
PRODUCTION_MARKERS = ("/opt/cryptomaster/start.py", "/etc/systemd/system/cryptomaster.service")
STATE = "baseline_fresh_checkpoint_per_worker_not_live_plastic_state"
ACTIVITY_FIELDS = ("left_hz", "right_hz", "gate_spikes", "KC_spikes", "total_spikes")
COUNT_ABS_TOL = 1.0
COUNT_REL_TOL = 0.10
# Production environment, read-only from the server on 2026-11-24 (runbook). A mismatch refuses the run.
EXPECTED_ENVIRONMENT = {"python": "3.12.3", "numpy": "2.4.4", "pandas": "3.0.2", "pyarrow": "25.0.1",
                        "machine": "x86_64",
                        "source_hash": "03c51fcf0960967a82bd140929163f0928001e39f442f21b2d94210f55dee7b4"}


def blank_frame() -> MarketFrame:
    rgb = bytes(BACKGROUND) * (sis.WIDTH * sis.HEIGHT)
    return MarketFrame(rgb, hashlib.sha256(rgb).hexdigest(), "control_blank", 0, 0, 1, 1.0, 0)


def control_frames() -> dict:
    return {"blank": blank_frame(), **{kind: sis.control_frame(kind) for kind in sis.KINDS}}


def r8_measure(frames: dict, r8_uv, r8_channel) -> dict:
    """Static R8 input exactly as upstream VisualMemoryBrain.rgb_step samples it."""
    import numpy as np
    x = np.minimum((r8_uv[:, 0] * (sis.WIDTH - 1)).astype(int), sis.WIDTH - 1)
    y = np.minimum((r8_uv[:, 1] * (sis.HEIGHT - 1)).astype(int), sis.HEIGHT - 1)
    left = r8_uv[:, 0] < 0.5

    def light(frame):
        image = np.frombuffer(frame.rgb, dtype=np.uint8).reshape(sis.HEIGHT, sis.WIDTH, 3)
        v = image[y, x, r8_channel].astype(np.float32) / 255
        return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)

    reference = {name: sis.drive(light(frames[name])) for name in ("blank", "flat")}
    out = {"receptors": int(len(r8_uv)), "receptors_left_half": int(left.sum()),
           "r8p": int((r8_channel == 2).sum()), "r8y": int((r8_channel == 1).sum()), "frames": {}}
    for name, frame in frames.items():
        d = sis.drive(light(frame))
        row = {"mean_drive_left": round(float(d[left].mean()), 4) if left.any() else None,
               "mean_drive_right": round(float(d[~left].mean()), 4) if (~left).any() else None}
        for ref, base in reference.items():
            delta = np.abs(d - base)
            row[f"receptors_changed_vs_{ref}"] = int((delta > 1e-3).sum())
            row[f"drive_l1_change_vs_{ref}_pct"] = round(100 * float(delta.sum() / max(base.sum(), 1e-12)), 4)
        out["frames"][name] = row
    return out


def input_verdict(static: dict | None) -> dict:
    """Weak sensory input, judged only from the static R1-R6 and R8 metrics."""
    try:
        r1 = {n: static["r1_r6_crosscheck"]["frames"][n]["drive_l1_change_vs_flat_pct"] for n in FRAMES}
        r8 = {n: static["r8"]["frames"][n]["drive_l1_change_vs_flat_pct"] for n in FRAMES}
    except (KeyError, TypeError):
        return {"input": "NOT_VERIFIED", "reason": "static_input_missing"}
    charts_small = all(r1[n] < INPUT_WEAK_PCT and r8[n] < INPUT_WEAK_PCT for n in DIRECTION_CHARTS)
    dense_large = r1[DENSE_CONTROL] >= INPUT_WEAK_PCT or r8[DENSE_CONTROL] >= INPUT_WEAK_PCT
    return {"rule": f"direction charts < {INPUT_WEAK_PCT} % R1-R6 and R8 drive change vs flat, dense control >=",
            "r1_r6_change_pct": r1, "r8_change_pct": r8, "dense_control_sees_coverage": dense_large,
            "input": "WEAK" if charts_small and dense_large else "NOT_WEAK"}


def _frozen(per_frame: dict, name: str, field: str) -> list:
    rows = per_frame[name]["observations"]
    if field == "label":
        return [row["variants"]["frozen"]["label"] for row in rows]
    return [row["variants"]["frozen"]["neural"].get(field) for row in rows]


def output_verdict(per_frame: dict) -> dict:
    """Frozen output (the live context source): decoder (difference_hz, label) and network activity
    reported separately. Neither is a proof about the sensory input."""
    if any(name not in per_frame for name in FRAMES):
        return {"decoder_moved_by": None, "activity_moved_by": None, "reason": "frame_missing"}

    def band(field):
        blank = _frozen(per_frame, "blank", field)
        if any(value is None for value in blank):
            return None
        tolerance = NOISE_HZ if field.endswith("_hz") else max(COUNT_ABS_TOL, COUNT_REL_TOL * sum(blank) / len(blank))
        return min(blank) - tolerance, max(blank) + tolerance

    def outside(name, field):
        limits, values = band(field), _frozen(per_frame, name, field)
        if limits is None or any(value is None for value in values):
            return False   # field not reported by this backend: not compared, listed below
        return not limits[0] <= sum(values) / len(values) <= limits[1]

    def decoder(name):
        return outside(name, "difference_hz") or set(_frozen(per_frame, name, "label")) != set(
            _frozen(per_frame, "blank", "label"))

    def activity(name):
        return decoder(name) or any(outside(name, field) for field in ACTIVITY_FIELDS)

    moved_frames = [name for name in FRAMES if name != "blank"]
    return {"rule": f"frozen means vs blank repeat range; Hz +/- {NOISE_HZ}, counts +/- "
                    f"max({COUNT_ABS_TOL}, {COUNT_REL_TOL} * blank mean); labels must match",
            "difference_band_hz": [round(v, 4) for v in band("difference_hz") or ()],
            "activity_fields_compared": [f for f in ACTIVITY_FIELDS if band(f) is not None],
            "decoder_moved_by": [name for name in moved_frames if decoder(name)],
            "activity_moved_by": [name for name in moved_frames if activity(name)]}


def completeness(out: dict) -> list:
    """Every reason the run is not a complete A2 measurement (review A2-R3)."""
    problems = [f"error:{name}" for name in sorted(out.get("errors") or {})]
    static = out.get("static_input")
    if not isinstance(static, dict) or static.get("status") != "OK":
        problems.append("static_input_not_ok")
    else:
        for part in ("r1_r6_crosscheck", "r8"):
            frames = (static.get(part) or {}).get("frames") or {}
            if any(not isinstance((frames.get(n) or {}).get("drive_l1_change_vs_flat_pct"), (int, float))
                   for n in FRAMES):
                problems.append(f"static_{part}_incomplete")
    per_frame = out.get("per_frame") or {}
    for name in FRAMES:
        rows = (per_frame.get(name) or {}).get("observations")
        if not isinstance(rows, list) or len(rows) != REPEATS:
            problems.append(f"frame_{name}_incomplete")
    sequence = (out.get("sequence") or {}).get("observations")
    if not isinstance(sequence, list) or len(sequence) != len(FRAMES):
        problems.append("sequence_incomplete")
    return problems


def conclude(out: dict) -> dict:
    """Fail-closed: any incomplete part gives PARTIAL and a NOT_VERIFIED combined verdict."""
    problems = completeness(out)
    inputs = input_verdict(out.get("static_input") if not problems else None)
    outputs = output_verdict(out.get("per_frame") or {}) if not problems else {"reason": "incomplete"}
    if problems:
        combined = "NOT_VERIFIED"
    elif any(name in CHARTS for name in outputs["decoder_moved_by"]):
        combined = "INPUT_REACHES_DECODER"
    elif not inputs["dense_control_sees_coverage"]:
        combined = "INCONCLUSIVE"   # blind positive control
    elif DENSE_CONTROL in outputs["decoder_moved_by"]:
        combined = "SUPPORTS_WEAK_INPUT" if inputs["input"] == "WEAK" else "INCONCLUSIVE"
    elif outputs["activity_moved_by"]:
        combined = "DECODER_INVARIANT_NETWORK_RESPONDS"
    else:
        combined = "NETWORK_INSENSITIVE_TO_DENSE_INPUT"
    out["status"] = "PARTIAL" if problems else "MEASURED"
    out["incomplete"] = problems
    out["verdict"] = {"input": inputs, "output": outputs, "combined": combined, "state": STATE}
    return out


def _labelled(result: dict, threshold: float) -> dict:
    from src.services.stonkfly.backend import decode
    for row in result["observations"]:
        for variant in row["variants"].values():
            variant["label"] = decode(variant["neural"], threshold)
    return result


def _static_child(config, source_hash, frames, queue):
    try:
        from src.services.stonkfly.backend import UpstreamBackend
        backend = UpstreamBackend(replace(config, paired_enabled=False, variant="frozen"), source_hash,
                                  standalone_checkpoints=False)
        brain = backend.controller.brain
        queue.put(("ok", {"r8": r8_measure(frames, brain.r8_uv, brain.r8_channel),
                          "r8_uv_sha256": hashlib.sha256(brain.r8_uv.tobytes()).hexdigest(),
                          "r1_r6_crosscheck": sis.measure(frames, brain.uv),
                          "r1_r6_uv_sha256": hashlib.sha256(brain.uv.tobytes()).hexdigest(),
                          "visual_report": {k: v for k, v in brain.visual_report.items()
                                            if isinstance(v, (int, float, str))}}))
    except Exception as exc:   # names only, like the live worker
        queue.put(("error", type(exc).__name__))


def static_input(config, source_hash, frames, *, context=None, target=_static_child,
                 timeout=STATIC_TIMEOUT_S, join_timeout=JOIN_TIMEOUT_S) -> dict:
    """Run the static probe in its own process; always reap it (review point 4)."""
    context = context or multiprocessing.get_context("spawn")
    channel = context.Queue(maxsize=1)
    child = context.Process(target=target, args=(config, source_hash, frames, channel))
    child.start()
    try:
        status, payload = channel.get(timeout=timeout)
    except queue_module.Empty:
        status, payload = "error", "TimeoutError"
    finally:
        child.join(join_timeout)
        if child.is_alive():
            child.terminate()
            child.join(join_timeout)
        if child.is_alive():
            child.kill()
            child.join(join_timeout)
    if status != "ok":
        return {"status": "ERROR", "error": str(payload)}
    return {"status": "OK", **payload}


def refuse_production_host() -> None:
    for marker in PRODUCTION_MARKERS:
        if Path(marker).exists():
            raise SystemExit(f"REFUSED: production marker {marker} present; A2 runs only on an isolated host")


def environment(data_dir: Path) -> dict:
    """Actual versions next to the production set, plus the data path rule of preflight()."""
    import importlib.metadata
    from src.services.stonkfly.config import source_signature
    actual = {"python": platform.python_version(), "machine": platform.machine(),
              "source_hash": source_signature()}
    for name in ("numpy", "pandas", "pyarrow"):
        try:
            actual[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual[name] = None
    mismatches = [key for key, expected in EXPECTED_ENVIRONMENT.items() if actual.get(key) != expected]
    if data_dir.resolve().is_relative_to(Path.cwd().resolve()):
        mismatches.append("data_dir_under_working_directory")
    return {"actual": actual, "expected": dict(EXPECTED_ENVIRONMENT), "mismatches": mismatches}


def _live_config(data_dir: Path, work_dir: Path):
    from src.services.stonkfly.config import RESOURCE_PROFILES, StonkflyConfig
    # Live settings (server env 2026-11-24): paired frozen+plastic, hetzner_4gb_v1, reward disabled.
    return StonkflyConfig(**RESOURCE_PROFILES["hetzner_4gb_v1"], resource_profile="hetzner_4gb_v1",
                          paired_enabled=True, variant="frozen", reward_mode="disabled",
                          data_dir=str(data_dir), checkpoint_dir=str(work_dir))


def smoke(data_dir: Path, work_dir: Path) -> dict:
    """Cheap check before the expensive run: every import, versions, data path, preflight()."""
    from src.services.stonkfly import benchmark, backend, paired_backend, runtime  # noqa: F401
    env = environment(data_dir)
    blockers = list(backend.preflight(_live_config(data_dir, work_dir)))
    ok = not env["mismatches"] and not blockers
    return {"status": "SMOKE_OK" if ok else "BLOCKED", "environment": env, "preflight_blockers": blockers}


def run(data_dir: Path, work_dir: Path) -> dict:
    from src.services.stonkfly.benchmark import _measure_worker, _resource_summary
    from src.services.stonkfly.config import source_signature
    from src.services.stonkfly.backend import memory_gib, preflight
    started = time.monotonic()
    work_dir.mkdir(parents=True, exist_ok=True)
    base = _live_config(data_dir, work_dir)
    env = environment(data_dir)
    blockers = [*(f"environment:{m}" for m in env["mismatches"]), *preflight(base)]
    if blockers:
        return {"status": "BLOCKED", "blockers": blockers, "environment": env}
    frames = control_frames()
    source_hash = source_signature()
    total, available = memory_gib()
    out = {"protocol": {"frames": list(FRAMES), "charts": list(CHARTS), "dense_control": DENSE_CONTROL,
                        "repeats": REPEATS, "noise_hz": NOISE_HZ, "input_weak_pct": INPUT_WEAK_PCT,
                        "mode": "paired frozen+plastic, reward none, fresh worker per frame", "state": STATE},
           "source_hash": source_hash, "config_signature": base.signature, "environment": env,
           "input_sha256": {name: frame.input_sha256 for name, frame in frames.items()},
           "host": {"machine": platform.machine(), "python": platform.python_version(),
                    "mem_total_gib": round(total, 3), "mem_available_gib_at_start": round(available, 3),
                    "cpus": os.cpu_count()},
           "per_frame": {}, "errors": {}}
    for name in FRAMES:
        with tempfile.TemporaryDirectory(prefix=f"a2-{name}-", dir=work_dir) as temporary:
            config = replace(base, checkpoint_dir=temporary)
            try:
                result = _measure_worker(config, source_hash, frames[name], REPEATS, frames=(frames[name],) * REPEATS)
            except Exception as exc:
                out["errors"][name] = type(exc).__name__
                continue
            result.pop("checkpoint_record", None)
            out["per_frame"][name] = {**_labelled(result, base.decoder_threshold_hz),
                                      "resource_summary": _resource_summary(result)}
    with tempfile.TemporaryDirectory(prefix="a2-sequence-", dir=work_dir) as temporary:
        config = replace(base, checkpoint_dir=temporary)
        sequence = tuple(frames[name] for name in FRAMES)
        try:
            result = _measure_worker(config, source_hash, sequence[0], len(sequence), frames=sequence)
            result.pop("checkpoint_record", None)
            out["sequence"] = {"order": list(FRAMES), **_labelled(result, base.decoder_threshold_hz),
                               "resource_summary": _resource_summary(result)}
        except Exception as exc:
            out["errors"]["sequence"] = type(exc).__name__
    with tempfile.TemporaryDirectory(prefix="a2-static-", dir=work_dir) as temporary:
        try:
            out["static_input"] = static_input(replace(base, checkpoint_dir=temporary), source_hash, frames)
        except Exception as exc:   # e.g. child.start() failing: structured PARTIAL, not a crash
            out["static_input"] = {"status": "ERROR", "error": type(exc).__name__}
    out["total_wall_seconds"] = round(time.monotonic() - started, 3)
    out.update({"execution_allowed": False, "economic_performance_evaluated": False,
                "live_checkpoint_modified": False, "external_reward_enabled": False})
    return conclude(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Stonkfly A2: network output and R8 on control frames")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--smoke", action="store_true", help="imports, versions, data path, preflight only")
    args = parser.parse_args(argv)
    refuse_production_host()
    os.environ.setdefault("TRADING_MODE", "paper_train")
    if args.smoke:
        result = smoke(args.data_dir.resolve(), args.work_dir.resolve())
    else:
        result = run(args.data_dir.resolve(), args.work_dir.resolve())
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    print(json.dumps({key: result.get(key) for key in ("status", "verdict", "incomplete", "blockers",
                                                         "errors", "environment", "preflight_blockers")
                      if key in result}, indent=2))
    return 0 if result["status"] in ("MEASURED", "SMOKE_OK") else 3


if __name__ == "__main__":
    raise SystemExit(main())
