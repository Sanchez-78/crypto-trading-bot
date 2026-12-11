"""Resource adaptation cannot alter neural semantics or relax execution guards."""
import pytest

from src.services.stonkfly.config import StonkflyConfig


def test_constrained_profile_is_explicit_and_remains_disabled():
    standard = StonkflyConfig.from_env({})
    constrained = StonkflyConfig.from_env({"STONKFLY_RESOURCE_PROFILE": "hetzner_4gb_v1"})
    assert standard.minimum_total_memory_gib == 16
    assert not constrained.enabled
    assert constrained.mode == "shadow"
    assert constrained.direction_mode == "observation_only"
    assert constrained.symbols == ("BTCUSDT",)
    assert constrained.interval_seconds == 300
    assert constrained.worker_memory_limit_gib == 2
    assert constrained.minimum_available_memory_gib == 2.5
    assert constrained.host_memory_reserve_gib == 0.75
    for field in ("neural_ms", "neural_bin_ms", "decoder_threshold_hz", "pulse_ms", "pulse_current",
                  "max_signal_age_seconds", "max_price_move_bps"):
        assert getattr(constrained, field) == getattr(standard, field)
    assert constrained.signature != standard.signature


@pytest.mark.parametrize("field,value", [
    ("WORKER_MEMORY_LIMIT_GIB", "3"), ("INTERVAL_SECONDS", "60"),
    ("MINIMUM_AVAILABLE_MEMORY_GIB", "1"), ("MINIMUM_TOTAL_MEMORY_GIB", "2"),
    ("HOST_MEMORY_RESERVE_GIB", "0.1"), ("HOST_MEMORY_RESERVE_GIB", "NaN"),
])
def test_constrained_profile_cannot_silently_weaken_resource_budget(field, value):
    with pytest.raises(ValueError):
        StonkflyConfig.from_env({"STONKFLY_RESOURCE_PROFILE": "hetzner_4gb_v1", "STONKFLY_"+field: value})


def test_resource_profile_never_enables_execution_or_real_runtime():
    with pytest.raises(ValueError, match="paper_runtime_required"):
        StonkflyConfig.from_env({"STONKFLY_RESOURCE_PROFILE": "hetzner_4gb_v1",
                                "STONKFLY_ENABLED": "true", "TRADING_MODE": "live_real"})
    with pytest.raises(ValueError, match="shadow_observation_only_required"):
        StonkflyConfig.from_env({"STONKFLY_RESOURCE_PROFILE": "hetzner_4gb_v1", "STONKFLY_MODE": "execute"})


def test_unknown_resource_profile_is_rejected():
    with pytest.raises(ValueError, match="unsupported_resource_profile"):
        StonkflyConfig.from_env({"STONKFLY_RESOURCE_PROFILE": "unbounded"})
