"""Firebase Persistence Layer for Adaptive Learning System

PHASE 1 SIMPLIFIED APPROACH:
- Primary: Local JSON file (reliable, fast, no quota cost)
- Secondary: Async Firebase backup (eventual consistency, quota-safe)
- No cold-start metrics reset due to persistent local state

Eliminates the "metrics reset on restart" problem by maintaining local persistence.
"""

import json
import logging
import time
import threading
import os
from typing import Optional, Dict, Any
from datetime import datetime

log = logging.getLogger(__name__)

# Async Firebase backup (background, non-blocking).
# 2026-12-10 (Codex Firebase review, bod 4): the old code kept an unbounded FIFO list (one entry per save,
# one sent per 5 min, oldest first), called save_batch() while holding the lock and took the same lock again
# on failure (self-deadlock). save_batch() is the TRADE batch writer: _slim_trade() dropped every learning
# field, so no learning state was ever backed up, and each sync stored an empty phantom "trade" in
# trades_paper, the trade-history cache and system/stats. Now only the newest snapshot waits; it is written
# outside the lock as one JSON document (Firestore cannot hold the nested arrays of the state), and a failed
# write is put back only if no newer snapshot arrived meanwhile.
_firebase_sync_thread = None
_firebase_sync_pending = None          # (seq, data) of the newest snapshot not yet written, or None
_firebase_sync_seq = 0
_firebase_sync_lock = threading.Lock()
_FIREBASE_SYNC_INTERVAL_S = 300
_FIREBASE_STATE_COLLECTION = "learning_state"
_FIREBASE_STATE_DOC = "regime_tp_strategy"
_FIREBASE_STATE_MAX_BYTES = 900_000    # Firestore document limit is 1 MiB; keep a margin for the other fields


class _StateTooLarge(ValueError):
    """A snapshot that can never be written; it is dropped instead of retried every 5 minutes."""


def _queue_firebase_snapshot(data: Dict[str, Any]) -> None:
    global _firebase_sync_pending, _firebase_sync_seq
    with _firebase_sync_lock:
        _firebase_sync_seq += 1
        _firebase_sync_pending = (_firebase_sync_seq, data)


def _write_state_document(data: Dict[str, Any]) -> None:
    """One document write; raises on any failure (caller decides about retry)."""
    payload = json.dumps(data, sort_keys=True, default=str)   # size first: an oversized snapshot is never retried
    size = len(payload.encode("utf-8"))
    if size > _FIREBASE_STATE_MAX_BYTES:
        raise _StateTooLarge("state_json %d bytes > %d" % (size, _FIREBASE_STATE_MAX_BYTES))
    from src.services import firebase_client as fc
    if fc.db is None:
        raise RuntimeError("firebase_unavailable")
    allowed, current, limit = fc._can_write(1)
    if not allowed:
        raise RuntimeError("write_quota_exhausted %s/%s" % (current, limit))
    fc.db.collection(fc.col(_FIREBASE_STATE_COLLECTION)).document(_FIREBASE_STATE_DOC).set({
        "state_json": payload,
        "schema_version": data.get("schema_version", 1),
        "state_timestamp": data.get("timestamp"),
        "saved_at": time.time(),
    })
    fc._record_write(1)


def _sync_once(writer=None) -> bool:
    """Write the newest pending snapshot (if any). Returns True when one was written."""
    global _firebase_sync_pending
    writer = writer or _write_state_document
    with _firebase_sync_lock:
        item, _firebase_sync_pending = _firebase_sync_pending, None
    if item is None:
        return False
    try:
        writer(item[1])                                   # network I/O outside the lock
    except Exception as e:
        if not isinstance(e, _StateTooLarge):
            with _firebase_sync_lock:
                if _firebase_sync_pending is None:        # keep a newer snapshot if one arrived
                    _firebase_sync_pending = item
        log.warning(f"[LEARNING_FIREBASE_SYNC_ERROR] {type(e).__name__}: {str(e)[:200]}")
        return False
    log.info("[LEARNING_FIREBASE_SYNC] Firebase backup written (snapshot %d)" % item[0])
    return True


def _async_firebase_sync():
    """Background thread: back up the newest learning state every 5 minutes (best effort)."""
    while True:
        time.sleep(_FIREBASE_SYNC_INTERVAL_S)
        try:
            _sync_once()
        except Exception as e:                            # the thread must survive anything
            log.warning(f"[LEARNING_FIREBASE_SYNC_ERROR] {type(e).__name__}: {str(e)[:200]}")


def start_async_firebase_sync():
    """Start background Firebase sync thread."""
    global _firebase_sync_thread
    if not _firebase_sync_thread:
        _firebase_sync_thread = threading.Thread(target=_async_firebase_sync, daemon=True)
        _firebase_sync_thread.start()
        log.info("[LEARNING_FIREBASE] Async sync thread started")


class FirebaseLearningPersistence:
    """Simplified learning persistence: Local JSON + async Firebase backup."""

    def __init__(self, state_file: str = "server_local_backups/learning_state_phase1.json"):
        self.state_file = state_file
        self.last_save_ts = 0
        start_async_firebase_sync()

    def save_learning_state(self, learning_obj: Dict[str, Any]) -> bool:
        """Save learning state to local JSON (fast, reliable).

        Also queue for async Firebase sync (best effort).
        """
        try:
            os.makedirs(os.path.dirname(self.state_file), exist_ok=True)

            # P0-FIX (2026-08-05): persist the FULL learning_obj, not a 3-field
            # allowlist. The previous version silently dropped segment_weights,
            # qualification_window, qualification_n, qualification_started_at,
            # operator_unlock, paper_admission_controls, and recorded_trade_ids
            # on every save. Since _load_state() in paper_adaptive_learning.py
            # tries this Firebase-backed path FIRST on every process restart,
            # those fields were silently reset to their class defaults (0,
            # empty, False, {}) on every restart — even though the caller's
            # own local JSON copy (a separate file) had the real values.
            # segment_weights/paper_admission_controls are the actual mechanism
            # of automatic strategy adjustment (segment up/down-weighting,
            # cooldowns/quarantines); losing them on every restart meant
            # previously-learned "avoid this losing segment" decisions were
            # silently undone each time the service restarted.
            # See _workspace/03_forensics_learning_persistence.md for the
            # full evidence trail. This module deliberately no longer knows
            # the caller's specific field names — whatever is saved is what
            # comes back, so a future field addition can't silently drop again.
            data = {
                **learning_obj,
                "timestamp": datetime.utcnow().isoformat(),
                "schema_version": 1,
            }

            # Save to local JSON (synchronous, guaranteed)
            with open(self.state_file, 'w') as f:
                json.dump(data, f, indent=2)

            self.last_save_ts = time.time()

            # Newest snapshot for the async Firebase backup (best effort, non-blocking)
            _queue_firebase_snapshot(data)

            lifetime = learning_obj.get("lifetime_metrics", {})
            log.info(f"[LEARNING_PERSIST] Saved: {lifetime.get('trades_closed', 0)} trades, "
                    f"PF {lifetime.get('profit_factor', 0):.2f}x")
            return True

        except Exception as e:
            log.error(f"[LEARNING_PERSIST_ERROR] {str(e)}")
            return False

    def load_learning_state(self) -> Optional[Dict[str, Any]]:
        """Load learning state from local JSON (fast, reliable)."""
        try:
            if not os.path.exists(self.state_file):
                log.info("[LEARNING_LOAD] No prior learning state found")
                return None

            with open(self.state_file, 'r') as f:
                data = json.load(f)

            # Validate age (< 24 hours)
            ts_str = data.get("timestamp", "")
            if ts_str and not self._is_recent(ts_str):
                log.warning("[LEARNING_LOAD] State is stale (>24h)")
                return None

            # Validate min data (at least 20 trades)
            lifetime = data.get("lifetime_metrics", {})
            if lifetime.get("trades_closed", 0) < 20:
                log.info(f"[LEARNING_LOAD] Insufficient data ({lifetime.get('trades_closed', 0)} trades)")
                return None

            log.info(f"[LEARNING_LOAD] Restored: {lifetime.get('trades_closed', 0)} trades, "
                    f"PF {lifetime.get('profit_factor', 0):.2f}x")
            return data

        except Exception as e:
            log.error(f"[LEARNING_LOAD_ERROR] {str(e)}")
            return None

    def validate_regime_tp_strategy(self, regime_tp: Dict) -> bool:
        """Validate learned TP values before using them."""
        COST_FLOOR_BPS = 0.18
        MAX_TP_BPS = 1.0
        MIN_CLOSES = 20

        for regime, vol_bands in regime_tp.items():
            for vol_band, data in vol_bands.items():
                tp_pct = data.get("tp_pct", 0)
                closes = data.get("n", 0)
                wr = data.get("wr", 0)

                tp_bps = tp_pct * 100

                if tp_bps < COST_FLOOR_BPS or tp_bps > MAX_TP_BPS or closes < MIN_CLOSES:
                    log.warning(f"[VALIDATE_TP] {regime}/{vol_band} validation failed: "
                               f"tp_bps={tp_bps:.1f}, n={closes}, wr={wr:.2f}")
                    return False

        log.info("[VALIDATE_TP] All learned TP values passed validation")
        return True

    def _is_recent(self, timestamp_str: str) -> bool:
        """Check if timestamp is within 24 hours."""
        try:
            ts = datetime.fromisoformat(timestamp_str)
            age_hours = (datetime.utcnow() - ts).total_seconds() / 3600
            return age_hours < 24
        except Exception:
            return False


# Singleton instance
_persistence = FirebaseLearningPersistence()

def save_learning(learning_obj: Dict[str, Any]) -> bool:
    return _persistence.save_learning_state(learning_obj)

def load_learning() -> Optional[Dict[str, Any]]:
    return _persistence.load_learning_state()

def validate_learned_tp(regime_tp: Dict) -> bool:
    return _persistence.validate_regime_tp_strategy(regime_tp)

# Placeholder for removed functions (backward compat)
def learning_heartbeat() -> bool:
    return True
