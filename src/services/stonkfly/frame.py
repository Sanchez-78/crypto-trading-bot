"""Deterministic closed-candle renderer. No labels, outcomes or future fields."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from typing import Mapping, Sequence


@dataclass(frozen=True)
class MarketFrame:
    rgb: bytes
    input_sha256: str
    frame_profile: str
    history_start: int
    history_end: int
    observation_timestamp: int
    reference_price: float
    points: int


def render_frame(candles: Sequence[Mapping], observation_ms: int, *,
                 frame_profile: str = "stonkfly_clean_v1", offline: bool = False) -> MarketFrame:
    profiles = {"stonkfly_clean_v1"}
    if offline:
        profiles |= {"stonkfly_gray_v1", "stonkfly_mirror_v1"}
    if frame_profile not in profiles or observation_ms <= 0:
        raise ValueError("unsupported_frame_profile_or_time")
    points: dict[int, float] = {}
    for candle in candles:
        # Shared cache is explicitly 1m. An in-progress close is not historical.
        opened = int(candle["open_time"])
        closed = int(candle.get("close_time", opened + 60_000 - 1))
        if closed > observation_ms:
            continue
        price = float(candle["close"])
        if opened < 0 or closed < opened or not math.isfinite(price) or price <= 0:
            raise ValueError("invalid_historical_price")
        if closed in points and points[closed] != price:
            raise ValueError("ambiguous_historical_candle")
        points[closed] = price
    selected = sorted(points.items())[-100:]
    if len(selected) < 2:
        raise ValueError("insufficient_closed_history")
    prices = [p for _, p in selected]
    lo, hi = min(prices), max(prices)
    background = (18, 18, 18) if frame_profile == "stonkfly_gray_v1" else (16, 18, 24)
    rgb = bytearray(bytes(background) * (320 * 180))
    color = bytes((208, 208, 208) if frame_profile == "stonkfly_gray_v1" else (70, 205, 145))
    coords = []
    for i, price in enumerate(prices):
        x = 8 + round(i * 303 / (len(prices) - 1))
        y = 90 if hi == lo else 171 - round((price - lo) * 163 / (hi - lo))
        if frame_profile == "stonkfly_mirror_v1":
            y = 179 - y
        coords.append((x, y))
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for j in range(steps + 1):
            x = round(x0 + (x1 - x0) * j / steps)
            y = round(y0 + (y1 - y0) * j / steps)
            offset = (y * 320 + x) * 3
            rgb[offset:offset + 3] = color
    data = bytes(rgb)
    return MarketFrame(data, hashlib.sha256(data).hexdigest(), frame_profile,
                       selected[0][0], selected[-1][0], observation_ms, prices[-1], len(prices))
