"""Adapt measurements to the one existing strategy protocol, without position sizing."""
from __future__ import annotations

from typing import Mapping

from src.services.strategy_contracts import StrategySignal
from src.services.strategy_registry import StrategyRegistration
from .backend import decode, neural_measurements
from .config import StonkflyConfig, canonical_hash
from .frame import MarketFrame

EXIT_PROFILE = "dynamic_trend_exit_v1"
REGIMES = frozenset({"BULL_TREND", "BEAR_TREND", "SIDEWAYS", "VOLATILE"})


def registration(config: StonkflyConfig) -> StrategyRegistration:
    return StrategyRegistration(
        config.strategy_id, "1", True, True, frozenset(config.symbols), REGIMES,
        frozenset({"BUY", "SELL", "HOLD"}), EXIT_PROFILE, 0, "stonkfly_neural_v1", shadow_only=True)


def build_signal(config: StonkflyConfig, frame: MarketFrame, raw: Mapping, *,
                 regime: str, decision_ms: int, current_price: float | None,
                 current_market_ms: int | None, compute_seconds: float,
                 provenance: Mapping) -> StrategySignal:
    import math
    if regime not in REGIMES or decision_ms < frame.observation_timestamp:
        raise ValueError("invalid_decision_context")
    if not math.isfinite(compute_seconds) or compute_seconds < 0:
        raise ValueError("invalid_compute_time")
    neural = neural_measurements(raw)
    label = decode(neural, config.decoder_threshold_hz)
    age = (decision_ms - frame.observation_timestamp) / 1000
    market_valid = (current_price is not None and math.isfinite(current_price) and current_price > 0
                    and current_market_ms is not None and 0 <= decision_ms - current_market_ms
                    <= config.max_signal_age_seconds * 1000)
    movement = (abs(current_price / frame.reference_price - 1) * 10000) if market_valid else None
    history_age = (frame.observation_timestamp - frame.history_end) / 1000
    stale = (not market_valid or age > config.max_signal_age_seconds
             or not 0 <= history_age <= config.max_history_age_seconds
             or movement > config.max_price_move_bps)
    required = ("source_hash", "model_hash", "dataset_hash", "connectome_version",
                "checkpoint_hash", "config_signature")
    prov = {key: str(provenance[key]) for key in required}
    if prov["config_signature"] != config.signature:
        raise ValueError("provenance_config_mismatch")
    if config.paired_enabled:
        sequence = provenance.get("pair_sequence")
        if (provenance.get("experiment_protocol") != "paired_intrinsic_v1"
                or provenance.get("strategy_id") != config.strategy_id
                or isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0):
            raise ValueError("paired_provenance_mismatch")
        prov.update(experiment_protocol="paired_intrinsic_v1", pair_sequence=sequence)
    decision_id = canonical_hash({"strategy": config.strategy_id, "version": "1", **prov,
                                  "input_hash": frame.input_sha256, "observation_ms": frame.observation_timestamp})
    features = {
        **neural, **prov, "prediction_label": label, "direction_mode": config.direction_mode,
        "frame_profile": frame.frame_profile, "input_sha256": frame.input_sha256,
        "history_start": frame.history_start, "history_end": frame.history_end,
        "observation_timestamp": frame.observation_timestamp, "decision_timestamp": decision_ms,
        "decision_provenance_id": decision_id, "learning_mode": config.variant,
        "reward_type": config.reward_mode, "compute_seconds": compute_seconds,
        "signal_age_seconds": age, "stale": stale, "shadow_only": True,
        "history_age_seconds": history_age,
        "readiness_eligible": False, "strict_ev": False, "execution_allowed": False,
    }
    if movement is not None:
        features["price_move_during_inference_bps"] = movement
        features["decision_reference_price"] = current_price
    return StrategySignal(
        signal_id=decision_id, strategy_id=config.strategy_id, strategy_version="1",
        symbol="BTCUSDT", side=label, regime=regime, learning_source=config.strategy_id,
        generated_event_time_ms=frame.observation_timestamp, generated_processing_time_ms=decision_ms,
        market_data_event_time_ms=frame.observation_timestamp, feature_snapshot_time_ms=frame.history_end,
        expected_horizon_seconds=600, reference_price=frame.reference_price,
        gross_expected_move_bps=0.0, expected_cost_bps=0.0, uncertainty_buffer_bps=0.0,
        net_expected_edge_bps=0.0, confidence=0.0, invalidation_price=0.0, initial_stop_price=0.0,
        target_reference_price=None, exit_profile=EXIT_PROFILE, feature_schema_version="stonkfly_neural_v1",
        feature_snapshot=features, reason_codes=("RESEARCH_OBSERVATION", "STALE" if stale else "FRESH"),
        evidence_only=True, shadow_only=True)
