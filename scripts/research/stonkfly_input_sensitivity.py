"""Stonkfly phase A diagnostic: does the rendered chart reach the retina at all?

Research only. Lives outside src/services/stonkfly/ on purpose: source_signature() hashes every .py
in that package, so a diagnostic there would change the live checkpoint identity.

Without running the network it measures, for deterministic control charts (rising, falling, flat,
V, inverted V, random walk, shuffled walk, plus the mirror and gray offline profiles), what the
compound eye actually receives:
  - the frame itself (SHA-256, fraction of pixels that differ from the flat control),
  - the R1-R6 photoreceptor luminance sampled exactly like upstream sensory.retinal_samples()
    (one pixel per receptor at the graph's `uv` coordinate), and the resulting steady-state drive
    30*L/(0.02+L) used by brain._neural_step(),
  - per eye (left/right half of the display, upstream projection maps left eye to x<=0.6), how many
    receptors see the line and how much the drive vector differs from the flat control.

This measures only the static steady-state R1-R6 component. It does not measure the separate R8
input (visual.py, own colour channel and low-pass state), the 10 ms luminance filter, the lamina
bias, nor any network output (KC, gate, DNp20). A small R1-R6 change is therefore a CANDIDATE
explanation of the constant BUY, not a proven cause: sparse input changes can still matter in a
nonlinear network (review 2026-11-24 S1). For a linear min-max chart the mirror profile of a rising
chart is pixel-identical to the falling chart, so it is a duplicate control, not an extra one.

Reads only `uv.npy` and `retina.npy` from graph.npz (a few tens of KB) and refuses arrays whose
SHA-256 differs from the pinned src/services/stonkfly/artifacts.ARRAY_HASHES or whose dtype differs
from the live loader's (uv <f4, retina <i4; same bytes under another header are other numbers) (or labels the result
UNVERIFIED_DATA with --allow-unverified); never loads the connectome, never writes anything.

Usage (read-only): python3 -I -B scripts/research/stonkfly_input_sensitivity.py --graph <graph.npz>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.stonkfly.frame import render_frame  # noqa: E402  (read-only import, no package change)

WIDTH, HEIGHT = 320, 180
KINDS = ("flat", "rising", "falling", "v_shape", "inverted_v", "random_walk", "shuffled_walk")


def control_closes(kind: str, n: int = 100, seed: int = 7) -> list[float]:
    base = 60_000.0
    if kind == "flat":
        return [base] * n
    if kind == "rising":
        return [base + 3.0 * i for i in range(n)]
    if kind == "falling":
        return [base - 3.0 * i for i in range(n)]
    if kind == "v_shape":
        return [base + 3.0 * abs(i - n // 2) for i in range(n)]
    if kind == "inverted_v":
        return [base - 3.0 * abs(i - n // 2) for i in range(n)]
    rnd = random.Random(seed)
    walk, price = [], base
    for _ in range(n):
        price += rnd.gauss(0.0, 20.0)
        walk.append(price)
    if kind == "random_walk":
        return walk
    if kind == "shuffled_walk":
        rnd.shuffle(walk)
        return walk
    raise ValueError(kind)


def control_frame(kind: str, profile: str = "stonkfly_clean_v1", seed: int = 7):
    observation_ms = 1_700_000_000_000
    closes = control_closes(kind, seed=seed)
    candles = [{"open_time": observation_ms - (len(closes) - i) * 60_000,
                "close_time": observation_ms - (len(closes) - 1 - i) * 60_000 - 1, "close": c}
               for i, c in enumerate(closes)]
    return render_frame(candles, observation_ms, frame_profile=profile, offline=True)


# Same dtypes as src/services/stonkfly/artifacts.py (graph header check); review 2026-11-24.
PINNED_DTYPES = {"uv": "<f4", "retina": "<i4"}


def load_receptors(graph: Path, *, pins: dict | None = None):
    """uv (N, 2) of the R1-R6 receptors from graph.npz, without loading the connectome.

    Returns (uv, verified): verified is True only when both arrays match the pinned hashes AND carry
    the dtypes the live loader requires (artifacts: uv <f4, retina <i4). The payload hash alone does
    not fix the coordinates: the same bytes under another NPY header (e.g. >f4) are other numbers.
    """
    import numpy as np
    if pins is None:
        from src.services.stonkfly.artifacts import ARRAY_HASHES as pins
    with zipfile.ZipFile(graph) as archive:
        with archive.open("uv.npy") as handle:
            uv = np.lib.format.read_array(handle)
        with archive.open("retina.npy") as handle:
            retina = np.lib.format.read_array(handle)
    if retina.ndim != 1 or uv.ndim != 2 or uv.shape != (len(retina), 2):
        raise ValueError("uv/retina shape mismatch")
    verified = (uv.dtype == np.dtype(PINNED_DTYPES["uv"])
                and retina.dtype == np.dtype(PINNED_DTYPES["retina"])
                and hashlib.sha256(uv.tobytes()).hexdigest() == pins.get("uv")
                and hashlib.sha256(retina.tobytes()).hexdigest() == pins.get("retina"))
    return uv, verified


def retinal_samples(rgb: bytes, uv):
    """Byte-for-byte the upstream sensory.retinal_samples() (pinned 2026-10-12), on raw frame bytes."""
    import numpy as np
    frame = np.frombuffer(rgb, dtype=np.uint8).reshape(HEIGHT, WIDTH, 3)
    h, w = frame.shape[:2]
    x = np.clip((uv[:, 0] * (w - 1)).astype(int), 0, w - 1)
    y = np.clip((uv[:, 1] * (h - 1)).astype(int), 0, h - 1)
    rgbf = frame[y, x].astype(np.float32) / 255
    linear = np.where(rgbf <= 0.04045, rgbf / 12.92, ((rgbf + 0.055) / 1.055) ** 2.4)
    return (linear @ np.asarray([0.2126, 0.7152, 0.0722], dtype=np.float32)).astype(np.float32)


def drive(luminance):
    """Steady-state receptor drive of brain._neural_step(): 30 * L / (0.02 + L)."""
    return 30 * luminance / (0.02 + luminance)


def measure(frames: dict, uv) -> dict:
    import numpy as np
    left = uv[:, 0] < 0.5   # display half; the upstream projection puts the left eye at x <= 0.6
    flat = frames["flat"]
    flat_drive = drive(retinal_samples(flat.rgb, uv))
    flat_pixels = np.frombuffer(flat.rgb, dtype=np.uint8)
    out = {"receptors": int(len(uv)), "receptors_left_half": int(left.sum()),
           "receptors_right_half": int((~left).sum()), "frames": {}}
    background = float(drive(retinal_samples(flat.rgb, uv)).min())
    for name, frame in frames.items():
        d = drive(retinal_samples(frame.rgb, uv))
        lit = d > background + 1e-3
        pixels = np.frombuffer(frame.rgb, dtype=np.uint8).reshape(-1, 3)
        changed_px = np.any(pixels != flat_pixels.reshape(-1, 3), axis=1)
        delta = np.abs(d - flat_drive)
        out["frames"][name] = {
            "input_sha256": frame.input_sha256,
            "line_pixels": int(np.any(pixels != pixels[0], axis=1).sum()),
            "pixels_changed_vs_flat_pct": round(100 * float(changed_px.mean()), 4),
            "receptors_on_line": int(lit.sum()),
            "receptors_on_line_left": int((lit & left).sum()),
            "receptors_on_line_right": int((lit & ~left).sum()),
            "mean_drive_left": round(float(d[left].mean()), 4),
            "mean_drive_right": round(float(d[~left].mean()), 4),
            "receptors_changed_vs_flat": int((delta > 1e-3).sum()),
            "drive_l1_change_vs_flat_pct": round(100 * float(delta.sum() / flat_drive.sum()), 4),
        }
    out["background_drive"] = round(background, 4)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Stonkfly phase A: chart-to-retina input sensitivity")
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--allow-unverified", action="store_true",
                        help="measure arrays that differ from the pin; the result is labelled UNVERIFIED_DATA")
    args = parser.parse_args(argv)
    uv, verified = load_receptors(args.graph)
    if not verified and not args.allow_unverified:
        print("REFUSED: uv/retina differ from the pinned ARRAY_HASHES", file=sys.stderr)
        return 2
    frames = {kind: control_frame(kind) for kind in KINDS}
    frames["rising_mirror"] = control_frame("rising", "stonkfly_mirror_v1")
    frames["rising_gray"] = control_frame("rising", "stonkfly_gray_v1")
    for seed in (11, 23, 37):
        frames[f"random_walk_{seed}"] = control_frame("random_walk", seed=seed)
    result = measure(frames, uv)
    result["uv_sha256"] = hashlib.sha256(uv.tobytes()).hexdigest()
    result["data_status"] = "VERIFIED_PIN" if verified else "UNVERIFIED_DATA"
    result["scope"] = "static steady-state R1-R6 drive only; no R8, no network output"
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
