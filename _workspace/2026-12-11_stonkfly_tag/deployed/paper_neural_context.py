"""Committed frozen Stonkfly measurements as optional PAPER decision context.

No market feed, inference, executor, writer, or additional thread. A complete
durable pair wakes the existing entry scheduler; ordinary strategies still own
direction, costs and exits. Missing/stale context leaves their native path intact.
"""
from __future__ import annotations

from dataclasses import replace
import logging
import json
import math
import os
import threading
import time
from typing import Mapping

from src.services.stonkfly.config import (
    CONNECTOME_VERSION, StonkflyConfig, canonical_hash, source_signature,
)

FLAG = "PAPER_STONKFLY_CONTEXT_ENABLED"
VERSION = "frozen_context_v1"
FROZEN = "stonkfly_frozen_paired_v1"
PLASTIC = "stonkfly_plastic_paired_v1"
FIELDS = (
    "neural_version", "neural_source", "neural_cohort", "neural_bucket",
    "neural_decision_id", "neural_pair_id", "neural_input_hash",
    "neural_source_hash", "neural_model_hash", "neural_dataset_hash",
    "neural_config_signature", "neural_checkpoint_hash", "neural_frame_profile",
    "neural_observation_ms", "neural_decision_ms", "neural_history_end_ms",
    "neural_reference_price", "neural_difference_hz", "neural_gate_spikes",
    "neural_left_hz", "neural_right_hz", "neural_compute_seconds",
)
_DIGESTS = (
    "neural_cohort", "neural_decision_id", "neural_pair_id", "neural_input_hash",
    "neural_source_hash", "neural_model_hash", "neural_dataset_hash",
    "neural_config_signature", "neural_checkpoint_hash",
)
_log = logging.getLogger(__name__)
_lock = threading.Lock()
_wake = threading.Event()
_config: StonkflyConfig | None = None
_source_hash: str | None = None
_pending = None
_latest: dict | None = None
_last_observation_ms = 0
_metrics = {"pairs_received": 0, "invalid_pairs": 0, "contexts_used": 0, "contexts_unavailable": 0}


def enabled(env: Mapping[str, str] | None = None) -> bool:
    env = os.environ if env is None else env
    return env.get(FLAG, "false").strip().lower() in {"1", "true", "yes", "on"}


def validate_config(env: Mapping[str, str] | None = None) -> None:
    env = os.environ if env is None else env
    if not enabled(env):
        return
    from src.services import paper_source_learning
    if not paper_source_learning.enabled(env):
        raise ValueError("neural_context_requires_paper_learning")
    paper_source_learning.validate_config(env)
    config = StonkflyConfig.from_env(env)
    if not config.enabled or not config.paired_enabled or config.variant != "frozen":
        raise ValueError("neural_context_requires_frozen_paired_provider")


def bucket(difference_hz: float, gate_spikes: int) -> str:
    """Fixed research bins, never a BUY/SELL rule or fitted decoder threshold."""
    if type(difference_hz) not in (int, float) or not math.isfinite(difference_hz):
        raise ValueError("invalid_neural_difference")
    if type(gate_spikes) is not int or not 0 <= gate_spikes <= 10**9:
        raise ValueError("invalid_neural_gate")
    direction = "negative" if difference_hz < 0 else "nonnegative"
    magnitude = sum(abs(difference_hz) >= cut for cut in (2, 10, 20))
    gate = sum(gate_spikes >= cut for cut in (1, 5, 20))
    return f"{direction}:{magnitude}:{gate}"


def provider_cohort(meta: Mapping) -> str:
    return canonical_hash((
        VERSION, FROZEN, "BTCUSDT", "paired_intrinsic_v1", CONNECTOME_VERSION,
        meta["neural_source_hash"], meta["neural_model_hash"], meta["neural_dataset_hash"],
        meta["neural_config_signature"], meta["neural_frame_profile"],
    ))


def validate_metadata(meta: Mapping) -> dict:
    if not isinstance(meta, Mapping) or set(meta) != set(FIELDS):
        raise ValueError("invalid_neural_metadata_fields")
    result = dict(meta)
    if result["neural_version"] != VERSION or result["neural_source"] != FROZEN:
        raise ValueError("invalid_neural_provider")
    for name in _DIGESTS:
        value = result[name]
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("invalid_neural_digest")
    for name in ("neural_observation_ms", "neural_decision_ms", "neural_history_end_ms"):
        if type(result[name]) is not int or result[name] <= 0:
            raise ValueError("invalid_neural_timestamp")
    if not result["neural_history_end_ms"] <= result["neural_observation_ms"] <= result["neural_decision_ms"]:
        raise ValueError("neural_future_data")
    for name in ("neural_reference_price", "neural_difference_hz", "neural_left_hz",
                 "neural_right_hz", "neural_compute_seconds"):
        value = result[name]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("invalid_neural_number")
    if (result["neural_reference_price"] <= 0
            or min(result["neural_left_hz"], result["neural_right_hz"], result["neural_compute_seconds"]) < 0
            or result["neural_frame_profile"] != "stonkfly_clean_v1"
            or not math.isclose(result["neural_right_hz"] - result["neural_left_hz"],
                                result["neural_difference_hz"], abs_tol=1e-8)
            or result["neural_bucket"] != bucket(result["neural_difference_hz"], result["neural_gate_spikes"])
            or result["neural_cohort"] != provider_cohort(result)):
        raise ValueError("inconsistent_neural_metadata")
    return result


def initialize() -> None:
    """Called by the existing entry scheduler before subscribing to committed rows."""
    global _config, _source_hash
    if not enabled():
        return
    validate_config()
    with _lock:
        if _config is not None:
            return
        _config = StonkflyConfig.from_env()
        _source_hash = source_signature()  # Once per process; checkpoint identity unchanged.
    from src.core.event_bus import subscribe_once
    subscribe_once("research_prediction_committed", on_prediction)


def _validated_signal(signal):
    if _config is None or signal.strategy_id not in {FROZEN, PLASTIC}:
        raise ValueError("unexpected_neural_source")
    raw = signal.feature_snapshot
    if not isinstance(raw, Mapping) or len(raw) > 64:
        raise ValueError("invalid_neural_snapshot")
    features = dict(raw)
    if (any(type(v) not in (str, int, float, bool) for v in features.values())
            or len(json.dumps(features, allow_nan=False).encode()) > 8192):
        raise ValueError("unbounded_neural_snapshot")
    config = replace(_config, variant="frozen" if signal.strategy_id == FROZEN else "plastic")
    if (signal.symbol != "BTCUSDT" or signal.learning_source != signal.strategy_id
            or signal.shadow_only is not True or signal.evidence_only is not True
            or features.get("shadow_only") is not True or features.get("stale") is not False
            or any(features.get(k) is not False for k in ("execution_allowed", "strict_ev", "readiness_eligible"))
            or features.get("learning_mode") != config.variant
            or features.get("reward_type") != "disabled"
            or features.get("experiment_protocol") != "paired_intrinsic_v1"
            or features.get("config_signature") != config.signature
            or features.get("source_hash") != _source_hash
            or features.get("connectome_version") != CONNECTOME_VERSION
            or features.get("decision_provenance_id") != signal.signal_id
            or features.get("observation_timestamp") != signal.generated_event_time_ms
            or features.get("decision_timestamp") != signal.generated_processing_time_ms
            or not 0 < signal.generated_event_time_ms <= signal.generated_processing_time_ms <= int(time.time() * 1000)
            or type(features.get("pair_sequence")) is not int or features["pair_sequence"] < 0):
        raise ValueError("invalid_committed_neural_context")
    return signal, features


def _accept_prediction(signal) -> None:
    """Only a bounded copy/event notification, after the recorder's commit.

    Do not propagate a callback failure into the already committed evidence.
    Native trading remains independent when no usable context exists.
    """
    global _pending, _latest, _last_observation_ms
    if not enabled():
        return
    try:
        with _lock:
            if getattr(signal, "strategy_id", None) not in {FROZEN, PLASTIC}:
                return
            if getattr(signal, "generated_event_time_ms", 0) <= _last_observation_ms:
                return  # Duplicate/out-of-order notifications cannot replay an old pair.
            signal, f = _validated_signal(signal)
            if signal.strategy_id == FROZEN:
                _pending = (signal, f)
                _latest = None
                return
            if _pending is None:
                raise ValueError("neural_pair_incomplete")
            frozen, a = _pending
            keys = ("source_hash", "model_hash", "dataset_hash", "checkpoint_hash",
                    "input_sha256", "pair_sequence", "observation_timestamp", "history_end")
            if (any(a.get(k) != f.get(k) for k in keys) or frozen.regime != signal.regime
                    or frozen.reference_price != signal.reference_price):
                raise ValueError("neural_pair_mismatch")
            meta = {
                "neural_version": VERSION, "neural_source": FROZEN,
                "neural_decision_id": frozen.signal_id, "neural_pair_id": signal.signal_id,
                "neural_input_hash": a["input_sha256"], "neural_source_hash": a["source_hash"],
                "neural_model_hash": a["model_hash"], "neural_dataset_hash": a["dataset_hash"],
                "neural_config_signature": a["config_signature"],
                "neural_checkpoint_hash": a["checkpoint_hash"],
                "neural_frame_profile": a["frame_profile"],
                "neural_observation_ms": frozen.generated_event_time_ms,
                "neural_decision_ms": max(frozen.generated_processing_time_ms, signal.generated_processing_time_ms),
                "neural_history_end_ms": a["history_end"],
                "neural_reference_price": frozen.reference_price,
                "neural_difference_hz": a["difference_hz"], "neural_gate_spikes": a["gate_spikes"],
                "neural_left_hz": a["left_hz"], "neural_right_hz": a["right_hz"],
                "neural_compute_seconds": a["compute_seconds"],
            }
            # Upstream count scalars can be integral floats; never truncate a fraction.
            count = meta["neural_gate_spikes"]
            if type(count) not in (int, float) or not math.isfinite(count) or int(count) != count:
                raise ValueError("invalid_neural_gate_count")
            meta["neural_gate_spikes"] = int(count)
            meta["neural_cohort"] = provider_cohort(meta)
            meta["neural_bucket"] = bucket(meta["neural_difference_hz"], meta["neural_gate_spikes"])
            _latest = validate_metadata(meta)
            _last_observation_ms = meta["neural_observation_ms"]
            _pending = None
            _metrics["pairs_received"] += 1
            _wake.set()
    except Exception as exc:
        with _lock:
            _pending = _latest = None
            _metrics["invalid_pairs"] += 1
        _log.warning("[STONKFLY_CONTEXT] rejected type=%s", type(exc).__name__)


def on_prediction(signal) -> None:
    global _research_receipt
    _accept_prediction(signal)
    try:
        if getattr(signal, "strategy_id", None) != PLASTIC:
            return
        signal_id = getattr(signal, "signal_id", None)
        with _lock:
            if (signal_id is not None and _latest is not None
                    and _latest["neural_pair_id"] == signal_id
                    and (_research_receipt is None or _research_receipt[0] is not _latest)):
                # Use the first full millisecond strictly after local acceptance.
                _research_receipt = (_latest, int(time.time() * 1000) + 1)
    except Exception as exc:  # research tag must never break the committed-prediction callback
        _log.warning("[STONKFLY_RESEARCH_TAG] receipt failed type=%s", type(exc).__name__)


def wait(timeout: float) -> bool:
    signalled = _wake.wait(timeout)
    if signalled:
        _wake.clear()  # Coalescing; there is only one current pair, never a backlog.
    return signalled


def health_valid() -> bool:
    from src.services.stonkfly.runtime import get_metrics
    m = get_metrics()
    return (m.get("stonkfly_enabled") is True and m.get("stonkfly_status") == "ready"
            and m.get("stonkfly_checkpoint_valid") is True
            and m.get("stonkfly_execution_allowed") is False
            and m.get("stonkfly_readiness_eligible") is False
            and m.get("stonkfly_worker_errors_total") == 0
            and m.get("stonkfly_evidence_errors_total") == 0)


def revalidate(meta: Mapping, *, quote, now_ms: int) -> None:
    config = _config
    meta = validate_metadata(meta)
    if config is None or not enabled() or not health_valid():
        raise ValueError("neural_provider_unavailable")
    if (type(now_ms) is not int or not meta["neural_decision_ms"] <= now_ms
            or not 0 <= now_ms - meta["neural_observation_ms"] <= config.max_signal_age_seconds * 1000
            or not 0 <= meta["neural_observation_ms"] - meta["neural_history_end_ms"] <= config.max_history_age_seconds * 1000
            or quote is None
            or type(quote.price) not in (int, float) or type(quote.received_at_s) not in (int, float)
            or not math.isfinite(quote.price) or quote.price <= 0
            or not math.isfinite(quote.received_at_s)
            or not 0 <= now_ms - quote.received_at_s * 1000 <= 5000
            or abs(quote.price / meta["neural_reference_price"] - 1) * 10000 > config.max_price_move_bps):
        raise ValueError("neural_context_stale_or_market_moved")


def for_signal(signal) -> dict:
    if not enabled() or signal.symbol != "BTCUSDT":
        return {}
    with _lock:
        meta = dict(_latest) if _latest is not None else None
    if meta is not None:
        from src.services.live_quote_cache_v1 import get_last_quote
        try:
            # Candidate availability and wall-clock freshness are separate checks.
            if meta["neural_decision_ms"] > signal.generated_processing_time_ms:
                raise ValueError("neural_future_inference")
            revalidate(meta, quote=get_last_quote("BTCUSDT", max_age_s=5),
                       now_ms=int(time.time() * 1000))
        except Exception:
            meta = None
    with _lock:
        _metrics["contexts_used" if meta else "contexts_unavailable"] += 1
    return meta or {}


def metrics() -> dict:
    with _lock:
        return {"enabled": enabled(), **_metrics}


_research_receipt = None


def research_tag(signal) -> str | None:
    if (signal.symbol != "BTCUSDT" or not enabled()
            or os.environ.get("PAPER_STONKFLY_RESEARCH_TAG") != "1"):
        return None
    with _lock:
        if _research_receipt is None or _research_receipt[0] is not _latest:
            return None
        meta, available = _research_receipt
    decision = signal.generated_processing_time_ms
    observed = meta["neural_observation_ms"]
    if (type(decision) is not int
            or not meta["neural_decision_ms"] <= available <= decision <= int(time.time() * 1000)
            or not 0 <= decision - observed <= 1_800_000
            or not health_valid()):
        return None
    return (f"stonkfly_research_v1:{meta['neural_decision_id']}:{meta['neural_pair_id']}:"
            f"{observed}:{available}:{decision}")
