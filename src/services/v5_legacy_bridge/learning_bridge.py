"""
V5 Legacy Bridge — Learning Bridge

Builds normalized learning updates from closed PAPER trades.

Legacy learning continues unchanged. This bridge adds V5-style metrics
and readiness eligibility checks after close.
"""

import logging
import math
from datetime import datetime
from typing import Optional
from collections.abc import Mapping

from src.services.strategy_safety import shadow_execution_forbidden
from src.services.paper_neural_context import FIELDS as _NEURAL_POLICY_FIELDS

from . import config
from .event_models import LegacyPaperCloseEvent

logger = logging.getLogger(__name__)

_ATTRIBUTION_TEXT_FIELDS = (
    "decision_id", "decision_namespace", "strategy_id", "strategy_version",
    "learning_source", "paper_source", "source", "regime", "exit_profile",
    "tp_sl_profile", "bucket", "training_bucket", "explore_bucket", "p0_gate_reason",
    "segment_key",
)
_ATTRIBUTION_BOOL_FIELDS = (
    "readiness_eligible", "real_readiness_eligible", "strict_ev", "evidence_only",
    "paper_learning_only", "shadow_only", "learning_shadow_only", "learning_shadow_skip",
    "execution_allowed", "learning_skipped", "quarantined",
)
_ATTRIBUTION_NUMBER_FIELDS = ("entry_ts", "entry_price")
_PAPER_POLICY_FIELDS = (
    "policy_version", "policy_action", "policy_n", "policy_context_n",
    "policy_mean_net_bps", "policy_probability", "policy_draw", "policy_last_close_ms",
    "policy_context", "policy_cohort", "policy_training_hash",
) + _NEURAL_POLICY_FIELDS


def _paper_policy_projection(canonical: Mapping) -> tuple[dict, bool]:
    """Sanitize raw tags and already-projected close metadata without losing attribution."""
    tags = canonical.get("tags")
    values = tags if isinstance(tags, (list, tuple)) else (tags,)
    declared_tag = any(
        isinstance(value, str) and value.startswith("paper_source_learning_")
        or isinstance(value, Mapping) and "policy_version" in value
        for value in values
    )
    projected = {key: canonical[key] for key in _PAPER_POLICY_FIELDS if key in canonical}
    declared = declared_tag or bool(projected)
    if not declared:
        return {}, False
    try:
        from src.services.paper_source_learning import metadata_from_tags, validated_metadata
        tagged = metadata_from_tags(tags)
        if declared_tag and tagged is None:
            raise ValueError("invalid_paper_policy_tag")
        flattened = validated_metadata(projected) if projected else None
        if tagged is not None and flattened is not None and tagged != flattened:
            raise ValueError("conflicting_paper_policy_attribution")
        metadata = tagged if tagged is not None else flattened
        return {key: metadata[key] for key in _PAPER_POLICY_FIELDS if key in metadata}, True
    except Exception:
        # Losing optional telemetry must never lose the close itself. The caller
        # still treats any malformed/unknown policy declaration as PAPER-only.
        return {}, True


def build_close_metadata(closed_trade: Mapping, position: Optional[Mapping] = None) -> dict:
    """Copy bounded scalar attribution; never forward feature arrays or credentials.

    Canonical close fields override position fields. Malformed declared provenance
    cannot grant readiness, even if the remaining flags look permissive.
    """
    if not isinstance(closed_trade, Mapping) or (position is not None and not isinstance(position, Mapping)):
        return {"readiness_eligible": False, "real_readiness_eligible": False}
    canonical = {**(position or {}), **closed_trade}
    from src.services.paper_learning_budget import SOURCES as probe_sources
    is_probe = canonical.get("learning_source") in probe_sources
    text_fields = _ATTRIBUTION_TEXT_FIELDS + (("cost_edge_bypass_reason",) if is_probe else ())
    bool_fields = _ATTRIBUTION_BOOL_FIELDS + (("cost_edge_ok", "cost_edge_bypassed") if is_probe else ())
    signed_fields = ("ev_at_entry",) if is_probe else ()
    result = {}
    invalid = False
    for key in text_fields + bool_fields + _ATTRIBUTION_NUMBER_FIELDS + signed_fields:
        if key not in canonical:
            continue
        value = canonical[key]
        if key in text_fields:
            valid = isinstance(value, str) and bool(value.strip()) and len(value) <= 512
        elif key in bool_fields:
            valid = type(value) is bool
        else:
            try:
                valid = (type(value) in (int, float) and math.isfinite(value)
                         and (key in signed_fields or value > 0))
            except (ValueError, OverflowError):
                valid = False
        if valid:
            result[key] = value
        else:
            invalid = True
    if "exit_profile" not in result and "tp_sl_profile" in result:
        result["exit_profile"] = result["tp_sl_profile"]
    policy, policy_declared = _paper_policy_projection(canonical)
    if not policy_declared and position is not None:
        _, policy_declared = _paper_policy_projection(position)
    result.update(policy)
    if invalid or policy_declared:
        result.update(readiness_eligible=False, real_readiness_eligible=False)
    return result


class V5LearningBridge:
    """
    Converts legacy paper close events to V5-style learning snapshots.

    Does not replace legacy learning. Adds normalized close outcomes for Android dashboard.
    """

    def __init__(self, readiness_eligible_callback=None):
        """
        Initialize learning bridge.

        Args:
            readiness_eligible_callback: Optional callable to determine readiness eligibility
        """
        self.readiness_eligible_callback = readiness_eligible_callback

    def build_learning_update(self, close_event: LegacyPaperCloseEvent) -> dict:
        """
        Build normalized V5-style learning update from close event.

        Does not require Firebase write - just data preparation.

        Args:
            close_event: LegacyPaperCloseEvent

        Returns:
            Learning update dict with required fields
        """
        try:
            # Determine readiness eligibility
            readiness_eligible = self.check_readiness_eligible(close_event)
            if self.readiness_eligible_callback:
                try:
                    readiness_eligible = readiness_eligible and bool(self.readiness_eligible_callback(close_event))
                except Exception as e:
                    readiness_eligible = False
                    logger.debug(f"[V5_BRIDGE] readiness_eligible callback failed: {e}")

            metadata = build_close_metadata(close_event.metadata)
            # Preserve the legacy publisher label separately from strategy origin.
            update = {
                **metadata,
                "trade_id": close_event.trade_id,
                "symbol": close_event.symbol,
                "side": close_event.side,
                "regime": metadata.get("regime", "unknown"),
                "learning_source": metadata.get("learning_source", "unknown"),
                "origin_source": metadata.get("source", metadata.get("paper_source", "unknown")),
                "exit_reason": close_event.exit_reason,
                "gross_pnl": close_event.gross_pnl,
                "fees": close_event.fees,
                "spread": close_event.spread,
                "net_pnl": close_event.net_pnl,
                "net_pnl_pct": close_event.net_pnl_pct,
                "duration_seconds": close_event.duration_seconds,
                "entry_price": metadata.get("entry_price"),
                "exit_price": close_event.exit_price,
                "learning_eligible": close_event.learning_eligible,
                "readiness_eligible": readiness_eligible,
                "real_readiness_eligible": readiness_eligible,
                "source": "legacy_v5_bridge",
                "real_orders_allowed": close_event.real_orders_allowed,
                "timestamp": datetime.utcnow().isoformat(),
            }

            logger.info(
                f"[V5_BRIDGE_LEARNING_UPDATE] trade_id={close_event.trade_id} "
                f"net_pnl={close_event.net_pnl:.2f} learning_eligible={close_event.learning_eligible} "
                f"readiness_eligible={readiness_eligible}"
            )

            return update

        except Exception as e:
            logger.error(f"[V5_BRIDGE] build_learning_update failed: {e}")
            return {}

    def apply_learning_from_close(
        self, close_event: LegacyPaperCloseEvent
    ) -> dict:
        """
        Apply learning after close and return update record.

        This is called after a PAPER close completes.
        Legacy learning continues unchanged via existing flow.

        Args:
            close_event: LegacyPaperCloseEvent

        Returns:
            Learning update dict
        """
        try:
            # Verify REAL is disabled
            if close_event.real_orders_allowed:
                logger.error(
                    f"[V5_BRIDGE_REAL_DISABLED] UNEXPECTED: real_orders_allowed=true "
                    f"in V5 bridge. Aborting learning."
                )
                return {"error": "REAL_ORDERS_NOT_ALLOWED"}

            # Build normalized update
            update = self.build_learning_update(close_event)

            # Log learning eligibility
            if close_event.learning_eligible:
                logger.info(
                    f"[V5_BRIDGE_LEARNING_UPDATE] trade_id={close_event.trade_id} "
                    f"eligible=true exit_reason={close_event.exit_reason}"
                )
            else:
                logger.debug(
                    f"[V5_BRIDGE_LEARNING_UPDATE] trade_id={close_event.trade_id} "
                    f"eligible=false exit_reason={close_event.exit_reason}"
                )

            return update

        except Exception as e:
            logger.error(f"[V5_BRIDGE] apply_learning_from_close failed: {e}")
            return {"error": str(e)}

    def check_readiness_eligible(self, close_event: LegacyPaperCloseEvent) -> bool:
        """
        Determine if close event is eligible for readiness.

        Readiness eligibility requires:
        - learning_eligible = true
        - eligibility declared before the outcome is known
        - finite realized P/L; wins, losses, flats and valid timeouts all count

        Args:
            close_event: LegacyPaperCloseEvent

        Returns:
            True if eligible for readiness tracking
        """
        try:
            # Must be learning eligible
            if (close_event.learning_eligible is not True or close_event.readiness_eligible is not True
                    or close_event.real_orders_allowed is not False):
                return False

            metadata = build_close_metadata(close_event.metadata)
            if (metadata.get("readiness_eligible") is not True
                    or metadata.get("real_readiness_eligible") is not True
                    or shadow_execution_forbidden(metadata)
                    or metadata.get("learning_shadow_skip") or metadata.get("learning_skipped")
                    or metadata.get("quarantined") or metadata.get("paper_learning_only")
                    or metadata.get("evidence_only")
                    or ("strict_ev" in metadata and metadata["strict_ev"] is not True)
                    or metadata.get("p0_gate_reason") == "P0_ADMIT_EVIDENCE_COLLECTION"
                    or metadata.get("learning_source") in {"paper_evidence_collection", "paper_starvation_learning"}
                    or any(metadata.get(key) in {"P0_8_PLUS_EVIDENCE_COLLECTION", "D_NEG_EV_CONTROL"}
                           for key in ("bucket", "training_bucket", "explore_bucket"))):
                return False
            entry_ts = metadata.get("entry_ts")
            exit_ts = close_event.exit_ts
            if (type(entry_ts) not in (int, float) or type(exit_ts) not in (int, float)
                    or not math.isfinite(exit_ts) or not 0 < entry_ts <= exit_ts):
                return False

            if not all(math.isfinite(float(value)) for value in (close_event.net_pnl, close_event.net_pnl_pct)):
                return False

            # Exclude certain exit reasons
            excluded_reasons = [
                "timeout_no_price",
                "error",
                "disconnected",
            ]
            if str(close_event.exit_reason).lower() in excluded_reasons:
                return False

            return True

        except Exception as e:
            logger.debug(f"[V5_BRIDGE] check_readiness_eligible failed: {e}")
            return False
