"""Strict, secret-free settings. No setting enables execution."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Mapping

UPSTREAM_COMMIT = "78ef3e05ab0fa086032098558d893667068944a0"
MODEL_VERSION = "stonkfly-dual-compartment-v1"
CONNECTOME_VERSION = "MaleCNS v1.0"

# Resource profiles change scheduling/budgets, never neural equations or decoder.
# The 4 GiB profile still requires an actual measured preflight/benchmark before use.
RESOURCE_PROFILES = {
    "standard_v1": {},
    "hetzner_4gb_v1": {
        "interval_seconds": 300.0,
        "minimum_total_memory_gib": 3.5,
        "minimum_available_memory_gib": 2.5,
        "worker_memory_limit_gib": 2.0,
        "host_memory_reserve_gib": 0.75,
    },
}


def canonical_hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def _bool(value: str) -> bool:
    if value.strip().lower() not in ("true", "false", "1", "0"):
        raise ValueError("invalid_boolean")
    return value.strip().lower() in ("true", "1")


def assert_paper_environment(env: Mapping[str, str]) -> None:
    if env.get("TRADING_MODE", "").strip().lower() not in ("paper_train", "paper_live"):
        raise ValueError("paper_runtime_required")
    for name in ("ENABLE_REAL_ORDERS", "REAL_ORDERS_ALLOWED", "LIVE_TRADING_CONFIRMED"):
        if _bool(env.get(name, "false")):
            raise ValueError("real_orders_must_be_off")
    if not _bool(env.get("PAPER_ONLY_MODE", "true")):
        raise ValueError("paper_only_required")


@dataclass(frozen=True)
class StonkflyConfig:
    enabled: bool = False
    mode: str = "shadow"
    variant: str = "frozen"
    symbols: tuple[str, ...] = ("BTCUSDT",)
    direction_mode: str = "observation_only"
    frame_profile: str = "stonkfly_clean_v1"
    reward_mode: str = "disabled"
    paired_enabled: bool = False
    resource_profile: str = "standard_v1"
    data_dir: str = "/var/lib/cryptomaster/stonkfly/data"
    checkpoint_dir: str = "/var/lib/cryptomaster/stonkfly/checkpoints"
    interval_seconds: float = 60.0
    max_signal_age_seconds: float = 10.0
    max_history_age_seconds: float = 90.0
    max_price_move_bps: float = 10.0
    inference_timeout_seconds: float = 30.0
    failure_limit: int = 3
    # Deployment budget, based on upstream recommendation, not a measured minimum.
    minimum_total_memory_gib: float = 16.0
    minimum_available_memory_gib: float = 6.0
    worker_memory_limit_gib: float = 4.0
    host_memory_reserve_gib: float = 0.75
    neural_ms: int = 500
    neural_bin_ms: int = 10
    decoder_threshold_hz: float = 2.0
    pulse_ms: int = 200
    pulse_current: float = 20.0

    def __post_init__(self) -> None:
        if not isinstance(self.paired_enabled, bool):
            raise ValueError("invalid_paired_flag")
        if self.paired_enabled and self.reward_mode != "disabled":
            raise ValueError("paired_reward_not_attributable")
        if self.mode != "shadow" or self.direction_mode != "observation_only":
            raise ValueError("shadow_observation_only_required")
        if self.variant not in ("frozen", "plastic") or self.symbols != ("BTCUSDT",):
            raise ValueError("unsupported_variant_or_symbol")
        if self.frame_profile != "stonkfly_clean_v1":
            raise ValueError("production_frame_profile_not_supported")
        if self.reward_mode not in ("disabled", "portfolio_delta_reference", "attributable_trade_outcome"):
            raise ValueError("unsupported_reward_mode")
        if self.resource_profile not in RESOURCE_PROFILES:
            raise ValueError("unsupported_resource_profile")
        if self.variant == "frozen" and self.reward_mode != "disabled":
            raise ValueError("frozen_reward_must_be_disabled")
        for value in (self.interval_seconds, self.max_signal_age_seconds, self.max_history_age_seconds, self.max_price_move_bps,
                      self.inference_timeout_seconds, self.minimum_total_memory_gib,
                      self.minimum_available_memory_gib, self.decoder_threshold_hz,
                      self.worker_memory_limit_gib,
                      self.host_memory_reserve_gib,
                      self.neural_ms, self.neural_bin_ms, self.pulse_ms, self.pulse_current):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("invalid_stonkfly_numeric_config")
        if (not 1 <= self.failure_limit <= 20 or self.neural_bin_ms > 10
                or self.pulse_ms > self.neural_ms):
            raise ValueError("invalid_stonkfly_runtime_config")
        if self.neural_ms > 10000 or self.inference_timeout_seconds > 120:
            raise ValueError("unbounded_compute_config")
        if self.worker_memory_limit_gib >= self.minimum_available_memory_gib:
            raise ValueError("core_memory_headroom_required")
        if self.host_memory_reserve_gib >= self.minimum_available_memory_gib:
            raise ValueError("invalid_host_memory_reserve")
        if self.resource_profile == "hetzner_4gb_v1" and (
                self.worker_memory_limit_gib > 2.0 or self.interval_seconds < 300.0
                or self.minimum_total_memory_gib < 3.5 or self.minimum_available_memory_gib < 2.5
                or self.host_memory_reserve_gib < 0.75):
            raise ValueError("constrained_resource_profile_bounds")

    @property
    def strategy_id(self) -> str:
        suffix = "paired_v1" if self.paired_enabled else "v1"
        return f"stonkfly_{self.variant}_{suffix}"

    @property
    def signature(self) -> str:
        values = asdict(self)
        if not self.paired_enabled:
            # Preserve the identity of existing single-model checkpoints.
            values.pop("paired_enabled")
        return canonical_hash({**values, "upstream_commit": UPSTREAM_COMMIT})

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "StonkflyConfig":
        env = os.environ if env is None else env
        profile = env.get("STONKFLY_RESOURCE_PROFILE", "standard_v1").strip()
        if profile not in RESOURCE_PROFILES:
            raise ValueError("unsupported_resource_profile")
        args = dict(RESOURCE_PROFILES[profile])
        defaults = asdict(cls())
        for name, default in defaults.items():
            raw = env.get("STONKFLY_" + name.upper())
            if raw is None:
                continue
            if isinstance(default, bool):
                args[name] = _bool(raw)
            elif isinstance(default, tuple):
                args[name] = tuple(s.strip().upper() for s in raw.split(","))
            elif isinstance(default, int):
                args[name] = int(raw)
            elif isinstance(default, float):
                args[name] = float(raw)
            else:
                args[name] = raw.strip()
        config = cls(**args)
        if config.enabled:
            assert_paper_environment(env)
        return config


def source_signature() -> str:
    """Called once at startup, never walks the root or hashes secrets."""
    root = Path(__file__).parent
    return canonical_hash({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in sorted(root.glob("*.py"))})
