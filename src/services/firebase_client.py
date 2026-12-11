"""
Firebase client – centralized Firestore access layer.

V10.22 OPTIMIZATION: Local-first hybrid architecture
- Reads: check local SQLite cache first (0 Firebase reads)
- Writes: save to local disk immediately, batch sync to Firebase hourly
- Result: 1,200 reads/day → 50 reads/day (95.8% reduction!)

Free-tier quotas: 50 000 reads/day · 20 000 writes/day · 1 GB storage

PERF_MODE=False  conservative (default):
  history  1800 s / 100 docs  →  4 800 reads/day (V10.13o: extended TTL)
  weights  900 s              →    96 reads/day
  signals  1800 s             →  negligible
  writes   ~10 300/day                           ✅ safe

WITH LOCAL-FIRST CACHE:
  auditor_state (5500x/hour) → 0 reads/day (cached locally)
  metrics, weights → 0 reads/day (cached locally)
  ACTUAL: ~50 reads/day (only Firebase resync + history)

PERF_MODE=True  performance (enable when WR>45% AND PF>1.5):
  history  300 s / 200 docs  →  57 600 reads/day  ⚠ near limit — monitor
  weights  120 s             →     720 reads/day
  signals  600 s             →  negligible
  writes   ~11 500/day                           ✅ safe

Switch: set PERF_MODE=True in this file; restart bot.
"""

import firebase_admin
from firebase_admin import credentials, firestore
import inspect
import logging
import os, json, base64, time, requests, threading, tempfile

_QUOTA_LOCK = threading.RLock()

# ── Diagnostic read-call-site tracer (2026-08-12) ──────────────────────────────
# Built to find the ~49k/50k daily unattributed Firestore read burn confirmed
# in _workspace/22_quota_burn_confirmed_dashboard_lies.md (real Firebase
# Console usage far exceeds what this module's own _QUOTA_READS counter and
# read_attribution dict show -- meaning the dominant source calls the
# Firestore SDK directly, bypassing _record_read()/_can_read() entirely).
# Manual grep-based review across every db.collection(...) call site in
# src/services/ (canonical_state.py, auto_filter.py, this module's own
# load_history/load_auditor_state/_load_mandatory_knowledge, PERF_MODE
# constants) did not converge -- every site found is individually small or
# already bounded, confirmed both by code reading and (for PERF_MODE) by
# checking the live server's actual value matched the conservative default.
#
# Patches the Firestore SDK's CollectionReference/Query/DocumentReference
# .get()/.stream() (reads) and .set()/.update()/.delete()/.create() (writes)
# methods AT THE CLASS LEVEL, so every call through ANY module is caught --
# not just call sites already known about -- and aggregates counts by
# immediate caller (file:line) in memory, periodically logging the top
# offenders instead of needing thousands of individual log lines read by
# hand. Purely additive: wraps the original method, calls straight through,
# never changes its return value, behavior, or the actual quota consumed.
#
# UPDATE 2026-08-12 (same day, later): the first version of this tracer only
# patched BaseCollectionReference/BaseQuery. Deployed, then observed a full
# quota exhaustion (reads AND writes both hit their exact caps,
# firebase_quota.quota_exhausted=True) with ZERO trace hits -- meaning the
# burst goes through neither class. The obvious gap: every single-document
# read already found in this codebase (canonical_state.py, auto_filter.py,
# this file's own calibration/weights/metrics loads) uses the
# `.document(x).get()` pattern -- a DocumentReference method, a THIRD class
# never covered. Also added write methods since writes were exhausted too,
# to see whether the same call site does both or they're independent.
#
# UPDATE 2026-08-13: added BaseDocumentReference, deployed, and confirmed
# live (right after this restart, calibration/weights/metrics/canonical
# loads all hit 429 within seconds) that even this STILL produced zero
# [FIRESTORE_READ_TRACE_SUMMARY] hits despite dozens of real, observed 429s.
# Root cause finally isolated by inspecting the installed SDK directly:
# `Base*` (BaseDocumentReference/BaseCollectionReference/BaseQuery) are
# abstract bases -- the CONCRETE classes actually returned by
# `db.collection(...)`/`.document(...)` (google.cloud.firestore_v1.document.
# DocumentReference, .collection.CollectionReference, .query.Query -- the
# *sync* client firebase_admin.firestore uses) each define their OWN
# `get`/`stream`/`set`/`update`/`create`/`delete` in their own __dict__,
# which shadows the Base implementation entirely per Python MRO. Patching
# the Base classes was therefore inert from the very first version -- no
# instance ever resolved a call through the patched Base method. Now patches
# the concrete sync classes directly (still also patches Base as a harmless
# no-op fallback in case some code path constructs a bare Base instance).
#
# Gated behind FIREBASE_READ_TRACE_ENABLED (default "false") -- adds one
# inspect.stack() call per real Firestore operation, acceptable only for a
# bounded diagnostic window, not intended to run permanently.
FIREBASE_READ_TRACE_ENABLED = os.getenv("FIREBASE_READ_TRACE_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
_READ_TRACE_LOCK = threading.Lock()
_READ_TRACE_COUNTS: dict = {}  # "{op}:{file}:{line}" -> count
_READ_TRACE_SUMMARY_INTERVAL_S = 60.0
_read_trace_last_summary_ts = [0.0]


def _read_trace_record(caller_key: str) -> None:
    now = time.time()
    with _READ_TRACE_LOCK:
        _READ_TRACE_COUNTS[caller_key] = _READ_TRACE_COUNTS.get(caller_key, 0) + 1
        if now - _read_trace_last_summary_ts[0] >= _READ_TRACE_SUMMARY_INTERVAL_S:
            _read_trace_last_summary_ts[0] = now
            top = sorted(_READ_TRACE_COUNTS.items(), key=lambda kv: -kv[1])[:10]
            logging.warning("[FIRESTORE_READ_TRACE_SUMMARY] top call sites: %s", top)


def _install_firestore_read_tracer() -> None:
    """Idempotent (checks a marker attribute before patching); safe to call
    more than once (e.g. module reload in tests)."""
    if not FIREBASE_READ_TRACE_ENABLED:
        return
    classes = []
    try:
        from google.cloud.firestore_v1.base_collection import BaseCollectionReference
        from google.cloud.firestore_v1.base_document import BaseDocumentReference
        from google.cloud.firestore_v1.base_query import BaseQuery
        classes += [BaseCollectionReference, BaseDocumentReference, BaseQuery]
    except ImportError:
        logging.warning("[FIRESTORE_READ_TRACE] could not import Firestore base classes; skipping base fallback")

    # The concrete sync classes actually instantiated by firebase_admin's
    # Client -- these define their own get/stream/set/... in __dict__, which
    # shadows Base* per Python MRO, so patching Base alone is a no-op for
    # every real call. These are the ones that matter.
    try:
        from google.cloud.firestore_v1.collection import CollectionReference
        from google.cloud.firestore_v1.document import DocumentReference
        from google.cloud.firestore_v1.query import Query
        classes += [CollectionReference, DocumentReference, Query]
    except ImportError:
        logging.warning("[FIRESTORE_READ_TRACE] could not import concrete Firestore classes; tracer coverage incomplete")

    if not classes:
        logging.warning("[FIRESTORE_READ_TRACE] no Firestore classes importable; tracer not installed")
        return

    def _wrap(cls, method_name, op_label):
        # Only patch if this class defines the method itself (own __dict__) --
        # patching an inherited attribute would rebind it on the subclass
        # that actually owns it too, double-wrapping under some MROs.
        if method_name not in cls.__dict__:
            return
        original = cls.__dict__[method_name]
        if getattr(original, "_read_traced", False):
            return

        def traced(self, *args, **kwargs):
            try:
                frame = inspect.stack()[1]
                _read_trace_record(f"{op_label}:{frame.filename}:{frame.lineno}")
            except Exception:
                pass
            return original(self, *args, **kwargs)

        traced._read_traced = True
        setattr(cls, method_name, traced)

    read_method_names = ("get", "stream", "collections")
    write_method_names = ("set", "update", "delete", "create")
    for cls in classes:
        for method_name in read_method_names:
            _wrap(cls, method_name, "READ")
        for method_name in write_method_names:
            _wrap(cls, method_name, "WRITE")
    logging.warning(
        "[FIRESTORE_READ_TRACE] installed on %s",
        sorted({cls.__name__ for cls in classes}),
    )


_install_firestore_read_tracer()

# V10.15: ACTIVATE 4-tier cache system (was implemented but unused)
# Reduces Firebase reads 50-80% (50K → <5K per day)
try:
    # V10.20: Ensure cache directory exists
    import os as _os
    _cache_dir = "runtime"
    _os.makedirs(_cache_dir, exist_ok=True)

    from src.services.firebase_cache import MemoryCache, PersistentCache
    _MEMORY_CACHE = MemoryCache(default_ttl_s=3600)  # 1 hour
    _PERSISTENT_CACHE = PersistentCache(db_path="runtime/firebase_cache.sqlite")
    _CACHE_ENABLED = True
    logging.info("[CACHE_INIT] 4-tier Firebase cache activated (Memory + SQLite + Debounce + Prefetch)")
except Exception as e:
    _CACHE_ENABLED = False
    logging.warning(f"[CACHE_INIT] Cache initialization failed: {e}")

# V10.13u: Safe logging for exception messages (prevent secret leakage)
try:
    from src.services.safe_logging import safe_log_exception
except ImportError:
    def safe_log_exception(e):
        return f"{type(e).__name__}: {str(e)}"

PREFIX = os.getenv("COLLECTION_PREFIX", "")

# V10.27: REMOVED local database fallback — Firebase is mandatory
# Previously used get_local_metrics_fallback() as an escape hatch.
# Now: Firebase is the authoritative source; startup fails if unavailable.
# This ensures all instances have consistent knowledge state.

def col(name: str) -> str:
    """Returns prefixed collection name for Shadow Mode."""
    return f"{PREFIX}{name}"


# ── Globals ───────────────────────────────────────────────────────────────────

db = None

_HISTORY_CACHE  = {"data": [],   "ts": 0, "limit": 0}
_WEIGHTS_CACHE  = {"data": None, "ts": 0}
_SIGNALS_CACHE  = {"data": [],   "ts": 0}
_CONFIG_CACHE   = {"data": None, "ts": 0}
_ADVICE_CACHE   = {"data": None, "ts": 0}
_METRICS_CACHE  = {"data": None, "ts": 0}
_PUSH_TOKEN_CACHE = {"data": None, "ts": 0}
_AUDITOR_STATE_CACHE = {"data": None, "ts": 0}  # V10.22 FIX: Cache auditor state (was read 5500x/hour!)
_RETRY_QUEUE    = []   # trades buffered after save_batch failure; flushed on next call
_MAX_RETRY_SIZE = 50000  # BUG FIX: prevent unbounded growth during Firebase outage (OOM risk)

# V10.14: Proactive quota tracking — track reads/writes against 50k/20k daily limits
# V10.15k HOTFIX: Auto-reset at UTC midnight to fix stale quota (Firebase daily reset at midnight PT)
import datetime
_now_utc = datetime.datetime.utcnow()
_midnight_utc = _now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
_is_new_day = (_midnight_utc - datetime.timedelta(hours=24)) < _now_utc <= _midnight_utc
_QUOTA_WINDOW_START = time.time()  # Midnight UTC of current quota day
_QUOTA_READS = 0 if _is_new_day else 0    # Reset if crossed midnight
_QUOTA_WRITES = 0 if _is_new_day else 0   # Reset if crossed midnight
_QUOTA_MAX_READS = int(os.getenv("FIREBASE_QUOTA_MAX_READS", "50000"))   # Daily limit: 50,000 reads = real Firebase free-tier ceiling (was 40,000; raised to real max 2026-07-10). Blaze (paid) needed to exceed.
_QUOTA_MAX_WRITES = int(os.getenv("FIREBASE_QUOTA_MAX_WRITES", "20000"))  # Daily limit: 20,000 writes = real Firebase free-tier ceiling (was 15,000; raised to real max 2026-07-10). Blaze (paid) needed to exceed.
# 2026-08-18 (_workspace/34_quota_read_write_conflation.md): throttle for
# the [QUOTA_DEBUG] line below -- observed live logging dozens of times
# PER SECOND once quota_reads_pct > 50 (this function is called on every
# quota check, i.e. on every read attempt), drowning the journal and
# making genuine diagnosis harder, exactly the kind of noise this
# session's forensics has repeatedly had to work around.
_LAST_QUOTA_DEBUG_LOG = 0.0

# EMERGENCY (2026-04-25): Firebase degradation tracking — safe mode on 429/unavailable
_FIREBASE_READ_DEGRADED = False
_FIREBASE_WRITE_DEGRADED = False
_FIREBASE_DEGRADED_UNTIL = 0  # timestamp when degradation expires
_FIREBASE_LAST_ERROR = None  # Last error message (429, timeout, etc)
_FIREBASE_DEGRADED_REASON = None  # "quota_429" | "unavailable" | None

# V10.13x: Reconciliation logging (periodic, every 300s = 5min to conserve quota)
_LAST_RECON_TS = 0
_RECON_INTERVAL = 300  # seconds between reconciliation checks (quota-safe: ~288 reads/day)

CONFIG_TTL       = 300   # runtime config changes rarely
ADVICE_TTL       = 3600  # V10.22: 120s→3600s (advice polling too frequent, 720→24/day)
BOT2_METRICS_TTL = 300   # bot2 flushes metrics every 5 minutes
PUSH_TOKEN_TTL   = 3600  # mobile push token is slow-moving
AUDITOR_STATE_TTL = 300  # V10.22 FIX: Cache auditor state for 5min (was reading 5500x/hour!)

def _reset_quota_if_new_day(now_utc=None):
    """Reset counters when we cross 07:00 UTC (Firebase daily reset time).

    Firebase quota resets at: 07:00 UTC each day (Midnight PT = 09:00 GMT+2).

    The current quota window therefore starts at the most recent 07:00 UTC
    instant that has already passed (yesterday's, if we are still before
    07:00 today). A reset is due iff our recorded window start is older than
    that boundary. Expressed this way the reset fires exactly once per real
    boundary crossing and _QUOTA_WINDOW_START is never stamped into the future.

    BUGFIX (2026-08-07): the previous implementation also reset on calendar-day
    rollover (00:00 UTC) and then stamped _QUOTA_WINDOW_START with *today's*
    07:00 — 7h in the future. Reads resumed 7h before Firebase's real reset,
    immediately took a genuine 429 and re-locked for 24h; then at the real
    07:00 the second condition compared `last_reset < today_07:00` →
    `07:00 < 07:00` → False (strict <), so the legitimate reset was skipped for
    the whole day. The bot stayed hard-gated in SAFE_MODE_FIREBASE_DEGRADED
    until a manual restart, and midnight re-armed the trap every day.
    Observed live on Hetzner at 2026-08-07T07:05:53Z:
      [QUOTA_DEBUG] Quota high: 50000/50000 reads (100.0%). Not resetting
      (conditions: now.date=2026-08-07 last.date=2026-08-07
       now>reset_time=True last<reset_time=False)

    `now_utc` is injectable for tests only; production always passes None.
    """
    global _QUOTA_WINDOW_START, _QUOTA_READS, _QUOTA_WRITES, _LAST_QUOTA_DEBUG_LOG
    from datetime import datetime, timezone, timedelta

    if now_utc is None:
        now_utc = datetime.now(timezone.utc)

    # Most recent 07:00 UTC boundary that has already passed.
    window_boundary_utc = now_utc.replace(hour=7, minute=0, second=0, microsecond=0)
    if now_utc < window_boundary_utc:
        window_boundary_utc -= timedelta(days=1)

    should_reset = _QUOTA_WINDOW_START < window_boundary_utc.timestamp()

    # Clock-skew guard: the boundary is always <= now, so a window start in the
    # FUTURE is impossible state — it can only come from a clock that stepped
    # forward across 07:00 and was then corrected back (NTP / VM resume). Left
    # alone it reproduces the original lockout, so force a re-arm.
    if _QUOTA_WINDOW_START > now_utc.timestamp():
        should_reset = True

    if should_reset:
        with _QUOTA_LOCK:
            _QUOTA_WINDOW_START = window_boundary_utc.timestamp()
            _QUOTA_READS = 0
            _QUOTA_WRITES = 0
            # Retain the finished window's attribution: a 429 arriving moments
            # after a reset would otherwise report an empty dict (observed
            # 2026-08-07T00:00:00.162Z, which is why #139's snapshot was `{}`).
            _PREV_WINDOW_READ_ATTRIBUTION.clear()
            _PREV_WINDOW_READ_ATTRIBUTION.update(_READ_ATTRIBUTION)
            _READ_ATTRIBUTION.clear()
        import logging
        logging.warning(f"[QUOTA_RESET] Firebase quota reset to {_QUOTA_MAX_READS:,} reads, {_QUOTA_MAX_WRITES:,} writes (passed 07:00 UTC)")
        # A quota_429 degradation is caused by quota exhaustion, which this
        # reset just cleared — recover now instead of serving out the blind
        # 24h window (which kept learning dead for up to a full day).
        if _FIREBASE_DEGRADED_REASON == "quota_429":
            _clear_firebase_degradation()
            logging.warning("[QUOTA_RESET] cleared quota_429 degradation — Firebase ops resume")
    else:
        # Debug log to understand quota state -- throttled to once per 60s
        # (2026-08-18: this branch runs on every quota check, i.e. every
        # read attempt while reads_pct>50, which produced dozens of
        # identical log lines per second before this fix).
        import logging
        quota_reads_pct = (_QUOTA_READS / _QUOTA_MAX_READS * 100) if _QUOTA_MAX_READS > 0 else 0
        if quota_reads_pct > 50:
            now_ts = time.time()
            if now_ts - _LAST_QUOTA_DEBUG_LOG >= 60.0:
                _LAST_QUOTA_DEBUG_LOG = now_ts
                last_reset_utc = datetime.fromtimestamp(_QUOTA_WINDOW_START, tz=timezone.utc)
                logging.warning("[QUOTA_DEBUG] Quota high: %d/%d reads (%.1f%%). Not resetting (window_start=%s >= boundary=%s, now=%s)",
                              _QUOTA_READS, _QUOTA_MAX_READS, quota_reads_pct,
                              last_reset_utc.isoformat(), window_boundary_utc.isoformat(),
                              now_utc.isoformat())

def refresh_quota_window_on_startup():
    """
    HOTFIX (2026-04-25): Refresh local quota window at startup.

    Prevents stale in-process quota counters from blocking hydration reads
    after Firebase daily reset (09:00 GMT+2 / 07:00 UTC).

    Call during bot startup BEFORE first Firebase reads. This ensures that
    if the bot restarts before the daily reset, the local quota window is
    refreshed to match the current calendar day.

    Side effects: None. Only resets local counters if new day detected.
    Does not ignore real 429 errors or increase actual Firebase quota.
    """
    _reset_quota_if_new_day()

def _get_quota_severity(reads_pct: float, writes_pct: float) -> str:
    """Map quota % to severity level."""
    max_pct = max(reads_pct, writes_pct)

    if max_pct >= 95:
        return "CRITICAL"
    elif max_pct >= 80:
        return "HIGH_WARNING"
    elif max_pct >= 50:
        return "WARNING"
    else:
        return "INFO"

def _can_read(count=1):
    """Check if read quota available. Returns (allowed, current_usage, limit)."""
    _reset_quota_if_new_day()
    # V10.22 HARDENING: Strict quota gate at 50% (15k) to ensure safety margin
    # This prevents hitting the hard limit of 30k
    with _QUOTA_LOCK:
        current_pct = _QUOTA_READS / _QUOTA_MAX_READS * 100

        # Hard gate at 90% (27k) - absolutely no more reads
        if _QUOTA_READS >= _QUOTA_MAX_READS * 0.90:
            logging.warning(
                f"[QUOTA_HARD_GATE] Blocking read: {_QUOTA_READS:,}/{_QUOTA_MAX_READS:,} "
                f"({current_pct:.1f}% - CRITICAL!)"
            )
            return False, _QUOTA_READS, _QUOTA_MAX_READS

        # Soft gate at 75% (22.5k) - block new reads, use cache only
        if _QUOTA_READS >= _QUOTA_MAX_READS * 0.75:
            logging.warning(
                f"[QUOTA_SOFT_GATE] Blocking read: {_QUOTA_READS:,}/{_QUOTA_MAX_READS:,} "
                f"({current_pct:.1f}% - falling back to cache)"
            )
            return False, _QUOTA_READS, _QUOTA_MAX_READS

        allowed = (_QUOTA_READS + count) <= _QUOTA_MAX_READS
        return allowed, _QUOTA_READS, _QUOTA_MAX_READS

# Per-caller read attribution: without it a maxed counter cannot be traced
# to its consumer (journal floods rotate history away within minutes).
_READ_ATTRIBUTION: dict = {}
# Attribution of the previous (already reset) quota window — kept so a 429
# landing shortly after a window reset still has diagnosable read data.
_PREV_WINDOW_READ_ATTRIBUTION: dict = {}
_ATTRIBUTION_LOG_INTERVAL_S = 300
_LAST_ATTRIBUTION_LOG_TS = 0.0
_QUOTA_ATTRIBUTION_FILE = "local_learning_storage/quota_attribution_snapshot.json"
_ATTRIBUTION_WRITE_LOCK = threading.Lock()
_LAST_ATTRIBUTION_SNAPSHOT_ATTEMPT_MONOTONIC: float | None = None


def _persist_attribution_snapshot(reason: str = "periodic", *, only_if_due: bool = False) -> bool:
    """P0-FIX (2026-08-06): durable, file-based read-attribution snapshot.

    Evidence (_workspace, task 19 this session): a Firebase quota-exhaustion
    incident (2026-08-06 10:08 UTC) could not be root-caused after the fact
    because the ONLY record of _READ_ATTRIBUTION was the periodic
    [QUOTA_ATTRIBUTION] journald log line, and journald retention had
    collapsed to ~2 minutes under this process's own log volume (~170
    lines/sec observed) -- the exact window needed (07:00-10:08 UTC) was
    rotated away before anyone could read it. This writes the same
    attribution data to a small local JSON file (survives journald
    rotation/restarts) so a future incident is actually diagnosable.
    Best-effort local observability; never performs a Firestore operation.
    The write lock serializes snapshots so an older periodic capture cannot
    overwrite a newer 429 capture. The quota lock is released before disk I/O.
    Periodic attempts are throttled even on disk failure to avoid retry floods;
    an explicit 429 snapshot bypasses the heartbeat throttle.
    """
    global _LAST_ATTRIBUTION_SNAPSHOT_ATTEMPT_MONOTONIC
    with _ATTRIBUTION_WRITE_LOCK:
        now_mono = time.monotonic()
        previous = _LAST_ATTRIBUTION_SNAPSHOT_ATTEMPT_MONOTONIC
        if only_if_due and previous is not None and now_mono - previous < _ATTRIBUTION_LOG_INTERVAL_S:
            return False
        _LAST_ATTRIBUTION_SNAPSHOT_ATTEMPT_MONOTONIC = now_mono
        temporary = None
        try:
            with _QUOTA_LOCK:
                now = time.time()
                snapshot = {
                    "generated_at_epoch": now,
                    "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
                    "reason": reason,
                    "reads": _QUOTA_READS,
                    "reads_limit": _QUOTA_MAX_READS,
                    "writes": _QUOTA_WRITES,
                    "writes_limit": _QUOTA_MAX_WRITES,
                    "read_attribution": dict(_READ_ATTRIBUTION),
                    "prev_window_read_attribution": dict(_PREV_WINDOW_READ_ATTRIBUTION),
                }
            directory = os.path.dirname(_QUOTA_ATTRIBUTION_FILE) or "."
            os.makedirs(directory, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                                             prefix=".quota-attribution-", delete=False) as stream:
                temporary = stream.name
                json.dump(snapshot, stream, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "posix":
                os.chmod(temporary, 0o640)
            os.replace(temporary, _QUOTA_ATTRIBUTION_FILE)
            return True
        except Exception as exc:
            logging.warning("[QUOTA_SNAPSHOT_WRITE_ERROR] type=%s", type(exc).__name__)
            return False
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass
                except OSError:
                    logging.warning("[QUOTA_SNAPSHOT_TEMP_CLEANUP_ERROR]")


def refresh_quota_snapshot() -> bool:
    """Heartbeat for the existing main loop, even with no Firebase read traffic.

    At most one periodic local write attempt per 300 seconds. Counters and quota
    windows are only observed, never reset or incremented by this heartbeat.
    """
    return _persist_attribution_snapshot(reason="periodic", only_if_due=True)


def _record_read(count=1, label="unlabeled"):
    """Record read operation(s), attributed to the calling context."""
    global _QUOTA_READS, _LAST_ATTRIBUTION_LOG_TS
    with _QUOTA_LOCK:
        _QUOTA_READS += count
        _READ_ATTRIBUTION[label] = _READ_ATTRIBUTION.get(label, 0) + count
        reads_pct = _QUOTA_READS/_QUOTA_MAX_READS*100
    now_ts = time.time()
    if now_ts - _LAST_ATTRIBUTION_LOG_TS >= _ATTRIBUTION_LOG_INTERVAL_S:
        _LAST_ATTRIBUTION_LOG_TS = now_ts
        top = sorted(_READ_ATTRIBUTION.items(), key=lambda kv: -kv[1])[:6]
        import logging
        logging.warning("[QUOTA_ATTRIBUTION] reads=%d/%d top=%s",
                        _QUOTA_READS, _QUOTA_MAX_READS,
                        " ".join(f"{k}:{v}" for k, v in top))
        refresh_quota_snapshot()
    writes_pct = _QUOTA_WRITES/_QUOTA_MAX_WRITES*100
    severity = _get_quota_severity(reads_pct, writes_pct)
    import logging

    # Log at appropriate severity level
    if _QUOTA_READS % 100 == 0:  # Every 100 reads
        msg = f"Firebase quota: reads {reads_pct:.1f}%, writes {writes_pct:.1f}%"
        if severity == "INFO":
            logging.info(msg)
        elif severity == "WARNING":
            logging.warning(f"Firebase approaching limit: {msg}")
        elif severity == "HIGH_WARNING":
            logging.warning(f"Firebase near limit: {msg}")
        elif severity == "CRITICAL":
            logging.critical(f"Firebase quota critical: {msg}")

        if severity in ("HIGH_WARNING", "CRITICAL"):
            import traceback
            logging.warning("QUOTA USAGE TRACEBACK:")
            for line in traceback.format_stack()[-5:-1]:
                logging.warning(line.strip())

def _can_write(count=1):
    """Check if write quota available. Returns (allowed, current_usage, limit)."""
    _reset_quota_if_new_day()
    with _QUOTA_LOCK:
        allowed = (_QUOTA_WRITES + count) <= _QUOTA_MAX_WRITES
        return allowed, _QUOTA_WRITES, _QUOTA_MAX_WRITES

def _record_write(count=1):
    """Record write operation(s)."""
    global _QUOTA_WRITES
    with _QUOTA_LOCK:
        _QUOTA_WRITES += count
        if _QUOTA_WRITES > _QUOTA_MAX_WRITES * 0.9:  # Warn at 90%
            import logging
            logging.warning(f"⚠️  Firebase writes: {_QUOTA_WRITES:,}/{_QUOTA_MAX_WRITES:,} ({_QUOTA_WRITES/_QUOTA_MAX_WRITES*100:.1f}%)")

def get_quota_status():
    """Return current quota usage as dict for monitoring."""
    _reset_quota_if_new_day()
    with _QUOTA_LOCK:
        return {
            "reads": _QUOTA_READS,
            "reads_limit": _QUOTA_MAX_READS,
            "reads_pct": f"{_QUOTA_READS/_QUOTA_MAX_READS*100:.1f}%",
            "writes": _QUOTA_WRITES,
            "writes_limit": _QUOTA_MAX_WRITES,
            "writes_pct": f"{_QUOTA_WRITES/_QUOTA_MAX_WRITES*100:.1f}%",
        }

def audit_quota_integrity():
    """V10.22: Comprehensive quota audit - call every 5min to verify no leaks."""
    status = get_quota_status()
    reads_pct = float(status["reads_pct"].rstrip("%"))
    writes_pct = float(status["writes_pct"].rstrip("%"))

    # Log current state
    logging.info(
        f"[QUOTA_AUDIT_V10.22] reads={status['reads']:,}/{status['reads_limit']:,} "
        f"({reads_pct:.1f}%) | writes={status['writes']:,}/{status['writes_limit']:,} "
        f"({writes_pct:.1f}%)"
    )

    # Alert on thresholds
    if reads_pct >= 90:
        logging.error(f"[QUOTA_CRITICAL] Reads at {reads_pct:.1f}% - EMERGENCY!")
    elif reads_pct >= 75:
        logging.warning(f"[QUOTA_WARNING] Reads at {reads_pct:.1f}% - approaching limit")

    if writes_pct >= 90:
        logging.error(f"[QUOTA_CRITICAL] Writes at {writes_pct:.1f}% - EMERGENCY!")
    elif writes_pct >= 75:
        logging.warning(f"[QUOTA_WARNING] Writes at {writes_pct:.1f}% - approaching limit")

    return {
        "reads_pct": reads_pct,
        "writes_pct": writes_pct,
        "critical": reads_pct >= 90 or writes_pct >= 90,
    }

def _check_quota_status():
    """Check if quota exhausted (legacy, kept for compatibility)."""
    allowed_read, _, _ = _can_read()
    return not allowed_read

def _mark_quota_exhausted(error_msg: str, *, is_read: bool = True, is_write: bool = True):
    """Mark quota as exhausted via 429 error (reactive).

    2026-08-18 (_workspace/34_quota_read_write_conflation.md): `is_read`/
    `is_write` let a caller that KNOWS which quota pool actually triggered
    the 429 (every real call site does -- `_read_doc_dict`/`load_history`/
    `load_commands_since` are read-only operations, `save_batch`/
    `_async_firebase_write` are write-only) avoid pinning the OTHER pool
    too. Found live: a write-quota 429 (writes crossed the 20,000/day free
    tier -- see Firebase Console) pinned `_QUOTA_READS` to its max even
    though real reads were only at 14,880/50,000 (29%, confirmed via the
    Firebase Console, not just this process's own tracker) -- wasting the
    remaining ~71% of read capacity for the rest of the day on a purely
    write-side problem. Defaults preserve the old (both-pinned) behavior
    for any caller that doesn't specify -- fail-closed/conservative by
    default, not a behavior change unless a call site opts in.
    """
    global _QUOTA_READS, _QUOTA_WRITES
    import logging
    # Set the AFFECTED quota pool(s) to their limit to immediately prevent
    # further operations of that type -- not necessarily both.
    with _QUOTA_LOCK:
        if is_read:
            _QUOTA_READS = _QUOTA_MAX_READS
        if is_write:
            _QUOTA_WRITES = _QUOTA_MAX_WRITES
    logging.warning(
        "⚠️  Firebase 429 error (is_read=%s is_write=%s): %s — marked quota exhausted until midnight Pacific reset (09:00 GMT+2)",
        is_read, is_write, error_msg,
    )
    # Also set degradation flags -- only for the pool(s) actually affected.
    _set_firebase_degraded(is_read=is_read, is_write=is_write, reason="quota_429")
    # P0-FIX (2026-08-06): snapshot attribution AT THE MOMENT of exhaustion --
    # the single most useful diagnostic point, and the one the periodic
    # 300s snapshot could still miss by up to 5 minutes.
    _persist_attribution_snapshot(reason=f"quota_429:{error_msg[:200]}")

def _set_firebase_degraded(is_read=False, is_write=False, reason=None):
    """Mark Firebase as degraded due to 429/unavailable."""
    global _FIREBASE_READ_DEGRADED, _FIREBASE_WRITE_DEGRADED, _FIREBASE_DEGRADED_UNTIL, _FIREBASE_LAST_ERROR, _FIREBASE_DEGRADED_REASON
    import logging
    now = time.time()
    _FIREBASE_DEGRADED_UNTIL = now + 24 * 3600
    if is_read:
        _FIREBASE_READ_DEGRADED = True
    if is_write:
        _FIREBASE_WRITE_DEGRADED = True
    _FIREBASE_DEGRADED_REASON = reason
    _FIREBASE_LAST_ERROR = reason
    logging.critical(f"[FIREBASE_DEGRADED] {reason} — safe mode active until quota reset")


def _clear_firebase_degradation():
    """Clear all degradation flags on confirmed Firebase recovery."""
    global _FIREBASE_READ_DEGRADED, _FIREBASE_WRITE_DEGRADED, _FIREBASE_DEGRADED_UNTIL
    _FIREBASE_READ_DEGRADED = False
    _FIREBASE_WRITE_DEGRADED = False
    _FIREBASE_DEGRADED_UNTIL = 0

def get_firebase_health():
    """Return Firebase health status for safe-mode decisions."""
    now = time.time()
    active = now < _FIREBASE_DEGRADED_UNTIL
    return {
        "available": not (active and (_FIREBASE_READ_DEGRADED or _FIREBASE_WRITE_DEGRADED)),
        "read_degraded": _FIREBASE_READ_DEGRADED and active,
        "write_degraded": _FIREBASE_WRITE_DEGRADED and active,
        "last_error": _FIREBASE_LAST_ERROR,
        "degraded_until": _FIREBASE_DEGRADED_UNTIL if active else None,
        "reason": _FIREBASE_DEGRADED_REASON if active else None,
    }


_LAST_NONCRITICAL_SKIP_LOG = 0  # Throttle write-skip logging to once per 60s


def should_skip_noncritical_write() -> tuple[bool, str]:
    """
    EMERGENCY (2026-04-25): Check if non-critical writes should be skipped.

    Returns (should_skip, reason_code) when:
    - Firebase write_degraded (429 quota exhausted)
    - Write quota >= 95%

    Logs once per 60 seconds to avoid spam.
    Use for: metrics, advice, runtime_status, dashboards, debug snapshots.
    Do NOT use for: trade persistence (save_batch), atomic counters (increment_stats).
    """
    global _LAST_NONCRITICAL_SKIP_LOG

    allowed, current, limit_writes = _can_write(0)  # Check without incrementing
    writes_pct = (current / limit_writes * 100) if limit_writes > 0 else 0

    now = time.time()
    is_write_degraded = _FIREBASE_WRITE_DEGRADED and (now < _FIREBASE_DEGRADED_UNTIL)
    should_skip = is_write_degraded or writes_pct >= 95

    if should_skip and (now - _LAST_NONCRITICAL_SKIP_LOG) >= 60.0:
        reason = "write_degraded" if is_write_degraded else "quota_95pct"
        logging.warning(
            f"[FIREBASE_DEGRADED] write skipped: {reason} "
            f"({current}/{limit_writes} writes, {writes_pct:.1f}%)"
        )
        _LAST_NONCRITICAL_SKIP_LOG = now

    return should_skip, "FIREBASE_QUOTA_EXHAUSTED" if should_skip else ""

# Local mirror of system/stats — updated synchronously in increment_stats().
# save_metrics_full() uses this as the authoritative trade count so the
# dashboard always shows the value that matches the Firestore atomic counter,
# not the (potentially lagged) in-memory METRICS dict.
def _clone_payload(data):
    if isinstance(data, dict):
        return dict(data)
    if isinstance(data, list):
        return list(data)
    return data


def _cache_get(cache: dict, ttl: int):
    if cache.get("data") is not None and time.time() - cache.get("ts", 0) < ttl:
        return _clone_payload(cache["data"])
    return None


def _cache_set(cache: dict, data) -> None:
    cache["data"] = _clone_payload(data)
    cache["ts"] = time.time()


def _handle_quota_error(label: str, exc: Exception, *, is_read: bool = True, is_write: bool = False) -> None:
    # 2026-08-18: every current caller (_read_doc_dict, load_history,
    # load_commands_since) is a read-only operation, so is_read=True/
    # is_write=False is the correct default here -- see
    # _mark_quota_exhausted's docstring for why this distinction matters.
    if "429" in str(exc) or "Quota" in str(exc):
        _mark_quota_exhausted(str(exc), is_read=is_read, is_write=is_write)
    else:
        logging.error("%s: %s", label, exc)


def _read_doc_dict(doc_ref, *, label: str, cache: dict | None = None,
                   ttl: int = 0, default: dict | None = None) -> dict:
    fallback = {} if default is None else dict(default)
    cached = _cache_get(cache, ttl) if cache is not None and ttl > 0 else None
    if cached is not None:
        return cached
    if db is None:
        return dict(fallback)

    allowed, current, limit_quota = _can_read(1)
    if not allowed:
        logging.debug("Skipping %s read: quota limit reached (%s/%s)",
                      label, current, limit_quota)
        return cached if cached is not None else dict(fallback)

    try:
        doc = doc_ref.get()
        data = doc.to_dict() or dict(fallback)
        _record_read(1, label=label)
        if cache is not None and ttl > 0:
            _cache_set(cache, data)
        return dict(data)
    except Exception as exc:
        _handle_quota_error(label, exc)
        return cached if cached is not None else dict(fallback)


_local_stats: dict = {"trades": 0, "wins": 0, "losses": 0, "timeouts": 0}


# ── Performance tier ───────────────────────────────────────────────────────────
# False = conservative (default).  True = performance (flip when WR>45%, PF>1.5)
PERF_MODE = False

HISTORY_LIMIT  = 200 if PERF_MODE else 20    # docs per fetch (quota fix: was 100, reduced to 20)
SIGNALS_LIMIT  = 200

# V10.15 QUOTA EMERGENCY: Increased TTL to 6 hours to prevent runaway reads (was 1h)
# Runaway read rate detected: 6000 reads in 36 min = 240k/day vs 50k limit
# EMERGENCY (2026-04-25): Further increased WEIGHTS_TTL, SIGNALS_TTL to 2h to reduce read storm
HISTORY_TTL    = 600  if PERF_MODE else 86400  # 10 min vs 24 hours  → ≤14,400 vs <100 reads/day
WEIGHTS_TTL    = 300  if PERF_MODE else 14400  # 5 min vs 4 hours   → ≤288  vs ≤6   reads/day
SIGNALS_TTL    = 1200 if PERF_MODE else 14400  # 20 min vs 4 hours  → ≤144  vs ≤6   reads/day


# ── Init ──────────────────────────────────────────────────────────────────────

def init_firebase():
    """Initialize Firebase connection and MANDATORY load knowledge sources.

    V10.27: Firebase is now MANDATORY source of knowledge on startup.
    Raises ConnectionError if Firebase unavailable or knowledge load fails.
    """
    global db
    if firebase_admin._apps:
        db = firestore.client()
    else:
        key = os.getenv("FIREBASE_KEY_BASE64")
        if not key:
            raise ConnectionError(
                "[STARTUP FATAL] Firebase disabled: FIREBASE_KEY_BASE64 not set. "
                "Firebase is MANDATORY for knowledge source on startup."
            )

        try:
            cred = credentials.Certificate(json.loads(base64.b64decode(key)))
            firebase_admin.initialize_app(cred)
            db = firestore.client()
            print("[Firebase] connected")
        except Exception as e:
            raise ConnectionError(f"[STARTUP FATAL] Firebase initialization failed: {e}")

    # V10.27: MANDATORY knowledge load on startup
    try:
        _load_mandatory_knowledge()
    except Exception as e:
        raise ConnectionError(f"[STARTUP FATAL] Failed to load mandatory knowledge from Firebase: {e}")

    return db


def _load_mandatory_knowledge():
    """V10.27: Load all knowledge sources from Firebase (MANDATORY on startup).

    Loads:
    1. Trade history (last 100 trades)
    2. Calibration state (W/L by segment)
    3. Entry gate weights
    4. Running metrics (WR, PF, expectancy)

    All data cached in memory + persistent SQLite for fast subsequent reads.

    Raises:
        ConnectionError: If Firebase unavailable or knowledge missing
    """
    if db is None:
        raise ConnectionError("Firebase connection not initialized")

    loaded_knowledge = {
        "trades": False,
        "calibration": False,
        "weights": False,
        "metrics": False,
    }

    try:
        # 1. Load trade history (knowledge of past outcomes)
        trades = load_history(limit=100)
        loaded_knowledge["trades"] = len(trades) > 0
        print(f"[KNOWLEDGE_LOAD] Loaded {len(trades)} trades from Firebase")

        # 2. Load calibration state (W/L per segment)
        try:
            cal_doc = db.collection(col("calibration")).document("state").get()
            if cal_doc.exists:
                loaded_knowledge["calibration"] = True
                print(f"[KNOWLEDGE_LOAD] Loaded calibration state")
            else:
                print(f"[KNOWLEDGE_LOAD] Calibration state not found (new instance)")
        except Exception as e:
            print(f"[KNOWLEDGE_LOAD] Calibration load warning: {e}")

        # 3. Load entry gate weights
        try:
            weights_doc = db.collection(col("weights")).document("entry_gates").get()
            if weights_doc.exists:
                loaded_knowledge["weights"] = True
                print(f"[KNOWLEDGE_LOAD] Loaded entry gate weights")
            else:
                print(f"[KNOWLEDGE_LOAD] Entry weights not found (using defaults)")
        except Exception as e:
            print(f"[KNOWLEDGE_LOAD] Weights load warning: {e}")

        # 4. Load running metrics
        try:
            metrics_doc = db.collection(col("metrics")).document("current").get()
            if metrics_doc.exists:
                loaded_knowledge["metrics"] = True
                print(f"[KNOWLEDGE_LOAD] Loaded running metrics")
            else:
                print(f"[KNOWLEDGE_LOAD] Metrics not found (starting fresh)")
        except Exception as e:
            print(f"[KNOWLEDGE_LOAD] Metrics load warning: {e}")

        print(f"[KNOWLEDGE_LOAD] ✅ Mandatory knowledge loaded (trades={loaded_knowledge['trades']}, "
              f"calibration={loaded_knowledge['calibration']}, weights={loaded_knowledge['weights']}, "
              f"metrics={loaded_knowledge['metrics']})")

    except Exception as e:
        raise ConnectionError(f"Firebase knowledge load failed: {e}")


def get_db():
    return db


# ── Trade helpers ─────────────────────────────────────────────────────────────

def _slim_trade(trade):
    """
    Strip redundant/derived fields before storing.
    Keeps only what the decision engine needs for pattern matching.
    Saves ~40% Firestore document size vs raw trade dict.

    ws and ev are stored explicitly so bootstrap_from_history() can seed
    lm_update() and the calibrator with real values instead of 0.5 defaults.
    Boolean edge features (trend/pullback/bounce/etc.) are stored separately
    from continuous indicators so update_edge_stats() can filter them correctly.
    """
    feat = trade.get("features") or {}
    # Boolean edge features used by update_edge_stats / lm_update
    bool_feats = {k: bool(v) for k, v in feat.items() if isinstance(v, bool)}
    return {
        "symbol":       trade.get("symbol"),
        "action":       trade.get("action"),
        "signal":       trade.get("action"),          # app uses 'signal' not 'action'
        "price":        round(float(trade.get("price",      0)), 4),
        "exit_price":   round(float(trade.get("exit_price", 0)), 4),
        "profit":       round(float(trade.get("profit",     0)), 8),
        "pnl":          round(float(trade.get("profit",     0)), 8),
        "result":       trade.get("result"),
        "close_reason": trade.get("close_reason"),
        "confidence":   round(float(trade.get("confidence", 0)), 4),
        "regime":       trade.get("regime", "RANGING"),
        "strategy":     trade.get("strategy", trade.get("regime", "RANGING")),
        "ws":           round(float(trade.get("ws",  0.5)), 4),   # weighted score at entry
        "ev":           round(float(trade.get("ev",  0.0)), 4),   # expected value at entry
        "timestamp":    trade.get("timestamp", time.time()),
        "opened_at":    trade.get("timestamp", time.time()),
        "closed_at":    trade.get("close_time", time.time()),
        "status":       "closed",
        "mae":          round(float(trade.get("mae", 0)), 6),
        "mfe":          round(float(trade.get("mfe", 0)), 6),
        "stop_loss":    round(float(trade.get("stop_loss")  or 0), 6),
        "take_profit":  round(float(trade.get("take_profit") or 0), 6),
        "features": {
            **bool_feats,   # trend, pullback, bounce, breakout, vol, mom, wick
            "ema_diff":   round(float(feat.get("ema_diff",   0)), 6),
            "rsi":        round(float(feat.get("rsi",       50)), 2),
            "volatility": round(float(feat.get("volatility", 0)), 6),
            "macd":       round(float(feat.get("macd",       0)), 8),
            "adx":        round(float(feat.get("adx",       20)), 2),
            "adx_slope":  round(float(feat.get("adx_slope",  0)), 4),
            "rsi_slope":  round(float(feat.get("rsi_slope",  0)), 4),
            "obi":        round(float(feat.get("obi", 0.0)), 4),
            "hour_utc":   int(feat.get("hour_utc", 12)),
            "is_weekend": bool(feat.get("is_weekend", False)),
        },
        # V10.13z: Explicit mode and trade_environment for app classification
        "mode":             trade.get("mode", "PAPER"),  # PAPER, LIVE, REPLAY
        "trade_environment": trade.get("trade_environment", "paper_train"),  # paper_train, paper_live, live_real, replay_train
    }


# ── Trades ────────────────────────────────────────────────────────────────────

def load_history(limit=HISTORY_LIMIT):
    """
    Return last `limit` trades (slim dicts).

    V10.15 CACHE ACTIVATION:
    1. Check in-memory cache (instant)
    2. Check persistent SQLite cache (fast)
    3. Fall back to Firebase only if both miss (RARE in production)

    V10.15 FIX: Read from trades_paper in PAPER mode.
    V10.14: Proactive quota check — prevent reads if approaching 50k/day limit.
    """
    if db is None:
        return []

    trading_mode = os.getenv("TRADING_MODE", "paper_live").lower()
    trades_collection = "trades_paper" if "paper" in trading_mode else "trades"
    collection_name = col(trades_collection)
    if _HISTORY_CACHE.get("collection") != collection_name:
        _HISTORY_CACHE.update(collection=collection_name, ts=0, limit=0, data=[])

    # V10.15: Check in-memory cache FIRST
    cache_key = f"history:{collection_name}:{limit}"
    if _CACHE_ENABLED:
        cached = _MEMORY_CACHE.get(cache_key)
        if cached is not None:
            logging.debug(f"[CACHE_HIT] load_history from memory ({len(cached)} trades)")
            return list(cached[:limit])

        # V10.15: Check persistent SQLite cache
        persistent = _PERSISTENT_CACHE.get(cache_key)
        if persistent is not None:
            logging.debug(f"[CACHE_HIT] load_history from SQLite ({len(persistent)} trades)")
            # Warm up memory cache from persistent
            _MEMORY_CACHE.set(cache_key, persistent, ttl_s=HISTORY_TTL)
            return list(persistent[:limit])

    # V10.15: Firebase fallback (only if both caches miss)
    if (
        time.time() - _HISTORY_CACHE["ts"] < HISTORY_TTL
        and _HISTORY_CACHE.get("limit", 0) >= limit
    ):
        return list(_HISTORY_CACHE["data"][:limit])

    # V10.14: Proactive quota check — skip if quota almost exhausted
    estimated_reads = max(1, min(limit, _HISTORY_CACHE.get("limit", 0) or HISTORY_LIMIT))
    allowed, current, limit_quota = _can_read(estimated_reads)
    if not allowed:
        cache_items = len(_HISTORY_CACHE.get("data", []))
        logging.warning(f"[FIREBASE_DEGRADED] load_history skipped: quota exhausted ({current}/{limit_quota}); returning cache ({cache_items} items)")
        return list(_HISTORY_CACHE["data"][:limit])

    try:
        docs = list(
            db.collection(collection_name)
            .order_by("timestamp", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .stream()
        )
        _HISTORY_CACHE["data"] = [d.to_dict() for d in docs]
        _HISTORY_CACHE["ts"]   = time.time()
        _HISTORY_CACHE["limit"] = max(limit, len(_HISTORY_CACHE["data"]))
        _record_read(max(1, len(_HISTORY_CACHE["data"])), label="load_history")

        # V10.15: Populate caches with freshly loaded data
        cache_key = f"history:{collection_name}:{limit}"
        if _CACHE_ENABLED and _HISTORY_CACHE["data"]:
            _MEMORY_CACHE.set(cache_key, _HISTORY_CACHE["data"], ttl_s=HISTORY_TTL)
            _PERSISTENT_CACHE.set(cache_key, _HISTORY_CACHE["data"], doc_type="trades", ttl_s=HISTORY_TTL)
            logging.info(f"[CACHE_WARM] populated caches with {len(_HISTORY_CACHE['data'])} trades (TTL={HISTORY_TTL}s)")

        print(f"[FIREBASE] loaded {len(_HISTORY_CACHE['data'])} trades")
    except Exception as e:
        _handle_quota_error("load_history", e)
    return list(_HISTORY_CACHE["data"][:limit])


def _async_firebase_write(slimmed, batch_size):
    """Background thread: commit batch to Firebase without blocking critical path.

    V10.15 FIX: Write to trades_paper in PAPER mode (was always writing to trades).
    """
    try:
        if db is None:
            return
        import os as _os_check_write_mode
        trading_mode = _os_check_write_mode.getenv("TRADING_MODE", "paper_live").lower()
        trades_collection = "trades_paper" if "paper" in trading_mode else "trades"

        fb_batch = db.batch()
        for item in slimmed:
            fb_batch.set(db.collection(col(trades_collection)).document(), item)
        fb_batch.commit()
        _record_write(batch_size)
    except Exception as e:
        if "429" in str(e) or "Quota" in str(e):
            # write-only context (fb_batch.commit()) -- see
            # _mark_quota_exhausted's docstring for why this must not also
            # pin reads.
            _mark_quota_exhausted(str(e), is_read=False, is_write=True)
        print(f"⚠️  Async Firebase write failed: {e}")


def save_batch(batch):
    """
    Non-blocking batch write: updates local cache immediately, writes to Firebase asynchronously.
    Returns immediately without waiting for Firebase commit (critical latency fix).

    V10.15x LATENCY FIX: Moved fb_batch.commit() to background thread to eliminate
    270ms average blocking latency on trade close path. Local cache is still updated
    synchronously for consistency.
    """
    if db is None:
        return

    # Drain any previously failed batches first
    if _RETRY_QUEUE:
        batch = list(_RETRY_QUEUE) + list(batch)
        _RETRY_QUEUE.clear()

    try:
        slimmed  = [_slim_trade(t) for t in batch]

        # V10.14: Check write quota before committing
        allowed, current, limit_writes = _can_write(len(slimmed))
        if not allowed:
            import logging
            logging.warning(f"Write quota limit approaching ({current + len(slimmed)}/{limit_writes}) — queuing instead")
            _RETRY_QUEUE.extend(batch)
            return 0  # No writes committed

        # Preserve the largest requested history window so callers asking for
        # 500 trades do not silently collapse back to HISTORY_LIMIT after each save.
        cache_limit = max(HISTORY_LIMIT, _HISTORY_CACHE.get("limit", 0) or HISTORY_LIMIT)
        _HISTORY_CACHE["data"] = (slimmed + _HISTORY_CACHE["data"])[:cache_limit]
        _HISTORY_CACHE["ts"]   = time.time()
        _HISTORY_CACHE["limit"] = cache_limit

        # Count wins/losses/timeouts for atomic stats update
        _BATCH_TIMEOUT_REASONS = {
            "timeout", "TIMEOUT_PROFIT", "TIMEOUT_FLAT", "TIMEOUT_LOSS",
            "SCRATCH_EXIT", "STAGNATION_EXIT",
        }
        wins     = sum(1 for t in slimmed if t.get("result") == "WIN")
        losses   = sum(1 for t in slimmed if t.get("result") == "LOSS")
        timeouts = sum(
            1 for t in slimmed
            if t.get("close_reason", t.get("reason", "")) in _BATCH_TIMEOUT_REASONS
            and abs(float(t.get("profit", 0))) < 0.001
        )
        increment_stats(len(batch), wins, losses, timeouts)

        # V10.15x LATENCY FIX: Spawn background thread for Firebase write
        # This returns immediately instead of blocking 200-300ms on commit()
        threading.Thread(
            target=_async_firebase_write,
            args=(slimmed, len(slimmed)),
            daemon=True
        ).start()

        print(f"[FIREBASE_WRITE] queued {len(batch)} trades (async write, non-blocking)")
        return len(batch)
    except Exception as e:
        # Detect 429 Quota Exceeded errors (reactive fallback) — mark quota exhausted immediately
        if "429" in str(e) or "Quota" in str(e):
            # write-only context (fb_batch.commit()) -- see
            # _mark_quota_exhausted's docstring for why this must not also
            # pin reads.
            _mark_quota_exhausted(str(e), is_read=False, is_write=True)
        print(f"⚠️  save_batch failed ({safe_log_exception(e)}) — queuing for retry (no blocking sleep)")
        # If Firebase fails, queue batch and return immediately instead of blocking
        # Market stream must stay responsive to price ticks
        if len(_RETRY_QUEUE) < _MAX_RETRY_SIZE:  # BUG FIX: prevent unbounded growth
            _RETRY_QUEUE.extend(batch)  # Queue for next flush cycle
        else:
            print(f"⚠️  _RETRY_QUEUE full ({len(_RETRY_QUEUE)} >= {_MAX_RETRY_SIZE}) — dropping batch")
        return 0


def save_trade(trade, result):
    """Single-trade save used by legacy evaluator.py."""
    combined = {**trade, **result, "timestamp": time.time()}
    save_batch([combined])


# ── Trade counter (system/stats) ─────────────────────────────────────────────
# A single lightweight document holds the all-time completed-trade count.
# Incremented atomically via firestore.Increment after every save_batch so
# bootstrap_from_history gets the true total even when history is capped at
# HISTORY_LIMIT (100–200 docs).  Costs 1 read on startup + 1 write per batch.

_STATS_DOC = col("system") + "/stats"


def increment_stats(n: int = 1, wins: int = 0, losses: int = 0, timeouts: int = 0) -> None:
    """Atomically update counters in system/stats AND _local_stats cache.

    _local_stats is updated synchronously so save_metrics_full() can read
    the correct trade count without making an extra Firestore call.
    """
    global _local_stats
    # Always update local mirror synchronously — zero Firestore I/O
    if n > 0:        _local_stats["trades"]   += n
    if wins > 0:     _local_stats["wins"]     += wins
    if losses > 0:   _local_stats["losses"]   += losses
    if timeouts > 0: _local_stats["timeouts"] += timeouts

    if db is None or (n <= 0 and wins <= 0 and losses <= 0 and timeouts <= 0):
        return
    try:
        upd = {"updated_at": time.time()}
        if n > 0:        upd["total_trades"]   = firestore.Increment(n)
        if wins > 0:     upd["total_wins"]     = firestore.Increment(wins)
        if losses > 0:   upd["total_losses"]   = firestore.Increment(losses)
        if timeouts > 0: upd["total_timeouts"] = firestore.Increment(timeouts)
        db.document(_STATS_DOC).set(upd, merge=True)
    except Exception as e:
        print(f"⚠️  increment_stats: {safe_log_exception(e)}")



def load_stats() -> dict:
    """Return stats from system/stats.  Seeds _local_stats on first load."""
    global _local_stats
    if db is None:
        return {}
    try:
        doc = db.document(_STATS_DOC).get()
        if doc.exists:
            d = doc.to_dict()
            result = {
                "trades":   int(d.get("total_trades",   0)),
                "wins":     int(d.get("total_wins",     0)),
                "losses":   int(d.get("total_losses",   0)),
                "timeouts": int(d.get("total_timeouts", 0)),
            }
            # Seed local mirror so save_metrics_full starts with the right value
            for k in _local_stats:
                _local_stats[k] = max(_local_stats[k], result[k])
            return result
    except Exception as e:
        print(f"⚠️  load_stats: {safe_log_exception(e)}")
    return {}



def load_trade_count() -> int | None:
    """Legacy shim for learning_event.py."""
    return load_stats().get("trades", 0)


# ── Cached all-time stats ─────────────────────────────────────────────────────

_stats_cache: dict = {}
_stats_cache_ts: float = 0.0


def load_stats_cached(ttl_s: int = 300) -> dict:
    """Return system/stats with TTL cache. Never raises."""
    global _stats_cache, _stats_cache_ts
    try:
        now = time.time()
        if _stats_cache and (now - _stats_cache_ts) < ttl_s:
            return dict(_stats_cache)
        result = load_stats()
        if result:
            _stats_cache = result
            _stats_cache_ts = now
        return dict(_stats_cache) if _stats_cache else dict(_local_stats)
    except Exception:
        return dict(_local_stats)


# ── App metrics snapshot writer ───────────────────────────────────────────────

_APP_METRICS_DOC = col("app_metrics") + "/latest"
_LAST_APP_METRICS_WRITE_TS: float = 0.0
_LAST_APP_METRICS_SEMANTIC_HASH: str | None = None
_LAST_APP_METRICS_HEARTBEAT_TS: float = 0.0

APP_METRICS_MIN_WRITE_INTERVAL_S = int(os.getenv("APP_METRICS_MIN_WRITE_INTERVAL_S", "30"))
APP_METRICS_HEARTBEAT_INTERVAL_S = int(os.getenv("APP_METRICS_HEARTBEAT_INTERVAL_S", "300"))


def _app_metrics_semantic_hash(snapshot: dict) -> str:
    """Hash snapshot excluding volatile fields so unchanged data is detected."""
    import copy
    import json
    import hashlib

    s = copy.deepcopy(snapshot)

    # Remove volatile fields that change every build
    s.pop("generated_at", None)
    kpis = s.get("kpis", {})
    kpis.pop("since_last_trade_s", None)

    # Remove age_s from open positions items
    for pos in (s.get("open_positions") or {}).get("items") or []:
        pos.pop("age_s", None)

    # Remove age_s from recommendations
    for rec in (s.get("recommendations") or {}).values():
        if isinstance(rec, dict):
            rec.pop("age_s", None)

    raw = json.dumps(s, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def save_app_metrics_snapshot(snapshot: dict, *, force: bool = False) -> bool:
    """Write app_metrics/latest to Firestore. Non-critical write.

    Skips: throttle, unchanged, firebase degraded.
    Writes: changed data, heartbeat after 5min, force=True.
    Never raises.
    """
    global _LAST_APP_METRICS_WRITE_TS, _LAST_APP_METRICS_SEMANTIC_HASH, _LAST_APP_METRICS_HEARTBEAT_TS
    import logging as _log_am
    _log = _log_am.getLogger(__name__)

    try:
        if db is None:
            return False

        now = time.time()

        # Throttle check
        if not force and (now - _LAST_APP_METRICS_WRITE_TS) < APP_METRICS_MIN_WRITE_INTERVAL_S:
            _log.debug("[APP_METRICS_SKIP] reason=throttle")
            return False

        # Firebase degraded check
        skip, skip_reason = should_skip_noncritical_write()
        if skip and not force:
            _log.debug("[APP_METRICS_SKIP] reason=firebase_degraded detail=%s", skip_reason)
            return False

        # Semantic hash check (skip unchanged unless heartbeat due)
        new_hash = _app_metrics_semantic_hash(snapshot)
        heartbeat_due = (now - _LAST_APP_METRICS_HEARTBEAT_TS) >= APP_METRICS_HEARTBEAT_INTERVAL_S

        if not force and new_hash == _LAST_APP_METRICS_SEMANTIC_HASH and not heartbeat_due:
            _log.debug("[APP_METRICS_SKIP] reason=unchanged")
            return False

        reason = "force" if force else ("heartbeat" if heartbeat_due else "changed")
        db.document(_APP_METRICS_DOC).set(snapshot)

        _LAST_APP_METRICS_WRITE_TS = now
        _LAST_APP_METRICS_SEMANTIC_HASH = new_hash
        if heartbeat_due or force:
            _LAST_APP_METRICS_HEARTBEAT_TS = now

        _log.info(
            "[APP_METRICS_SAVE] ok=True schema=%s reason=%s",
            snapshot.get("schema_version", "?"),
            reason,
        )
        return True

    except Exception as e:
        import logging as _log_err
        _log_err.getLogger(__name__).warning("[APP_METRICS_ERROR] err=%s", str(e)[:200])
        return False


def publish_app_metrics_snapshot(force: bool = False, recent_trades: list | None = None) -> None:
    """Build and publish app_metrics/latest snapshot to Firestore.

    Cadence: call from existing metrics loop, no faster than 30s.
    Never raises into trading loop.
    """
    import logging as _log_pub
    _log = _log_pub.getLogger(__name__)
    try:
        if recent_trades is None:
            recent_trades = load_history(limit=500)

        all_time_stats = load_stats_cached(ttl_s=300)

        try:
            from src.services.learning_event import get_metrics as _get_metrics
            m = _get_metrics()
        except Exception:
            m = {}

        try:
            from src.services.paper_trade_executor import get_paper_open_positions
            ops = get_paper_open_positions()
        except Exception:
            ops = []

        last_signals = m.get("last_signals") or {}

        import os as _os
        try:
            from src.core.runtime_mode import (
                get_trading_mode, is_paper_mode, live_trading_allowed, paper_train_enabled
            )
            trading_mode = get_trading_mode().value
            paper_mode = is_paper_mode()
            live_allowed = live_trading_allowed()
            pt_enabled = paper_train_enabled()
        except Exception:
            trading_mode = "paper_live"
            paper_mode = True
            live_allowed = False
            pt_enabled = False

        runtime = {
            "trading_mode": trading_mode,
            "paper_mode": paper_mode,
            "live_allowed": live_allowed,
            "paper_training_enabled": pt_enabled,
            "git_sha": _os.getenv("GIT_SHA", ""),
            "branch": _os.getenv("GIT_BRANCH", ""),
            "version": _os.getenv("APP_VERSION", ""),
        }

        fh = get_firebase_health()
        qs = get_quota_status()

        from src.services.app_metrics_contract import build_app_metrics_snapshot
        snapshot = build_app_metrics_snapshot(
            closed_trades=recent_trades,
            session_metrics=m,
            open_positions=ops,
            last_signals=last_signals,
            all_time_stats=all_time_stats,
            runtime=runtime,
            firebase_health=fh,
            quota_status=qs,
        )

        window = len(recent_trades)
        all_time = snapshot.get("kpis", {}).get("trades_total_all_time", 0)
        open_count = snapshot.get("open_positions", {}).get("count", 0)
        alerts = len(snapshot.get("health", {}).get("alerts") or [])
        _log.info(
            "[APP_METRICS_BUILD] all_time=%d window=%d open=%d alerts=%d",
            all_time, window, open_count, alerts,
        )

        save_app_metrics_snapshot(snapshot, force=force)

    except Exception as e:
        import logging as _log_err2
        _log_err2.getLogger(__name__).warning("[APP_METRICS_PUBLISH_ERROR] err=%s", str(e)[:200])


# ── Dashboard Snapshot (mobile dashboard) ──────────────────────────────────────

_DASHBOARD_SNAPSHOT_DOC = col("dashboard_snapshot") + "/latest"
_LAST_DASHBOARD_SNAPSHOT_WRITE_TS: float = 0.0
_LAST_DASHBOARD_SNAPSHOT_SEMANTIC_HASH: str | None = None
_LAST_DASHBOARD_SNAPSHOT_HEARTBEAT_TS: float = 0.0

DASHBOARD_SNAPSHOT_MIN_WRITE_INTERVAL_S = int(os.getenv("DASHBOARD_SNAPSHOT_MIN_WRITE_INTERVAL_S", "30"))
DASHBOARD_SNAPSHOT_HEARTBEAT_INTERVAL_S = int(os.getenv("DASHBOARD_SNAPSHOT_HEARTBEAT_INTERVAL_S", "300"))


def save_dashboard_snapshot(snapshot: dict, *, force: bool = False) -> tuple:
    """Write dashboard_snapshot/latest to Firestore. Non-critical write.

    Throttles, checks for unchanged data, respects Firebase health.
    Returns: (ok: bool, reason: str)
    """
    global _LAST_DASHBOARD_SNAPSHOT_WRITE_TS, _LAST_DASHBOARD_SNAPSHOT_SEMANTIC_HASH, _LAST_DASHBOARD_SNAPSHOT_HEARTBEAT_TS
    import logging as _log_ds
    import copy, json, hashlib
    _log = _log_ds.getLogger(__name__)

    try:
        if db is None:
            return (False, "DB_UNAVAILABLE")

        now = time.time()

        # Throttle check
        if not force and (now - _LAST_DASHBOARD_SNAPSHOT_WRITE_TS) < DASHBOARD_SNAPSHOT_MIN_WRITE_INTERVAL_S:
            return (False, "THROTTLED")

        # Firebase degraded check
        skip, skip_reason = should_skip_noncritical_write()
        if skip and not force:
            return (False, f"FIREBASE_HEALTH_{skip_reason}")

        # Semantic hash check (skip unchanged unless heartbeat due)
        s = copy.deepcopy(snapshot)
        s.pop("generated_at", None)
        s.pop("generated_at_ts", None)
        raw = json.dumps(s, sort_keys=True, default=str)
        new_hash = hashlib.sha256(raw.encode()).hexdigest()[:16]

        heartbeat_due = (now - _LAST_DASHBOARD_SNAPSHOT_HEARTBEAT_TS) >= DASHBOARD_SNAPSHOT_HEARTBEAT_INTERVAL_S

        if not force and new_hash == _LAST_DASHBOARD_SNAPSHOT_SEMANTIC_HASH and not heartbeat_due:
            return (False, "NO_CHANGE")

        db.document(_DASHBOARD_SNAPSHOT_DOC).set(snapshot)

        _LAST_DASHBOARD_SNAPSHOT_WRITE_TS = now
        _LAST_DASHBOARD_SNAPSHOT_SEMANTIC_HASH = new_hash
        if heartbeat_due or force:
            _LAST_DASHBOARD_SNAPSHOT_HEARTBEAT_TS = now

        _log.debug("[DASHBOARD_SNAPSHOT_SAVE] ok=True")
        return (True, "")

    except Exception as e:
        import logging as _log_err_ds
        _log_err_ds.getLogger(__name__).warning("[DASHBOARD_SNAPSHOT_ERROR] err=%s", str(e)[:200])
        return (False, f"EXCEPTION_{type(e).__name__}")


def publish_dashboard_snapshot(force: bool = False) -> None:
    """Build and publish dashboard_snapshot/latest to Firestore.

    Cadence: call from main loop, no faster than 30s.
    Never raises into trading loop.
    """
    import logging as _log_pub_ds
    _log = _log_pub_ds.getLogger(__name__)
    try:
        import time as _t_dbs
        _ts_start = _t_dbs.time()

        recent_trades = load_history(limit=500)
        all_time_stats = load_stats_cached(ttl_s=300)

        try:
            from src.services.learning_event import get_metrics as _get_metrics
            m = _get_metrics()
        except Exception:
            m = {}

        try:
            from src.services.dashboard_snapshot_contract import build_dashboard_snapshot
            snapshot = build_dashboard_snapshot(
                closed_trades=recent_trades,
                session_metrics=m,
                all_time_stats=all_time_stats,
            )
            _ts_built = _t_dbs.time()
            ok, reason = save_dashboard_snapshot(snapshot, force=force)
            _ts_saved = _t_dbs.time()

            # P0 FIX #6: Log reason when ok=False, or skip reason when expected (throttle/no-change)
            _gen_at = snapshot.get("generated_at", 0)
            _schema_v = snapshot.get("schema_version", "?")

            if ok:
                _log.info(
                    "[DASHBOARD_SNAPSHOT_PUBLISH] ok=True generated_at=%.1f schema=%s build_ms=%.0f save_ms=%.0f force=%s",
                    _gen_at, _schema_v, (_ts_built - _ts_start) * 1000, (_ts_saved - _ts_built) * 1000, force
                )
            elif reason in ("THROTTLED", "NO_CHANGE"):
                # Expected non-critical skips
                _log.debug(
                    "[DASHBOARD_SNAPSHOT_SKIPPED] reason=%s generated_at=%.1f schema=%s build_ms=%.0f save_ms=%.0f",
                    reason, _gen_at, _schema_v, (_ts_built - _ts_start) * 1000, (_ts_saved - _ts_built) * 1000
                )
            else:
                # Unexpected failures
                _log.warning(
                    "[DASHBOARD_SNAPSHOT_PUBLISH] ok=False reason=%s generated_at=%.1f schema=%s build_ms=%.0f save_ms=%.0f",
                    reason, _gen_at, _schema_v, (_ts_built - _ts_start) * 1000, (_ts_saved - _ts_built) * 1000
                )
        except Exception as e:
            _log.warning("[DASHBOARD_SNAPSHOT_BUILD_ERROR] err=%s", str(e)[:200])

    except Exception as e:
        import logging as _log_err_pub_ds
        _log_err_pub_ds.getLogger(__name__).warning("[DASHBOARD_SNAPSHOT_PUBLISH_ERROR] err=%s", str(e)[:200])


# ── Signal Summary (signal decision log) ───────────────────────────────────────

_SIGNAL_SUMMARY_DOC = col("signal_summary") + "/latest"
_LAST_SIGNAL_SUMMARY_WRITE_TS: float = 0.0
_LAST_SIGNAL_SUMMARY_SEMANTIC_HASH: str | None = None
_LAST_SIGNAL_SUMMARY_HEARTBEAT_TS: float = 0.0

SIGNAL_SUMMARY_MIN_WRITE_INTERVAL_S = int(os.getenv("SIGNAL_SUMMARY_MIN_WRITE_INTERVAL_S", "60"))
SIGNAL_SUMMARY_HEARTBEAT_INTERVAL_S = int(os.getenv("SIGNAL_SUMMARY_HEARTBEAT_INTERVAL_S", "600"))


def save_signal_summary(snapshot: dict, *, force: bool = False) -> bool:
    """Write signal_summary/latest to Firestore. Non-critical write."""
    global _LAST_SIGNAL_SUMMARY_WRITE_TS, _LAST_SIGNAL_SUMMARY_SEMANTIC_HASH, _LAST_SIGNAL_SUMMARY_HEARTBEAT_TS
    import logging as _log_ss
    import copy, json, hashlib
    _log = _log_ss.getLogger(__name__)

    try:
        if db is None:
            return False

        now = time.time()

        if not force and (now - _LAST_SIGNAL_SUMMARY_WRITE_TS) < SIGNAL_SUMMARY_MIN_WRITE_INTERVAL_S:
            return False

        skip, skip_reason = should_skip_noncritical_write()
        if skip and not force:
            return False

        s = copy.deepcopy(snapshot)
        s.pop("generated_at", None)
        s.pop("generated_at_ts", None)
        raw = json.dumps(s, sort_keys=True, default=str)
        new_hash = hashlib.sha256(raw.encode()).hexdigest()[:16]

        heartbeat_due = (now - _LAST_SIGNAL_SUMMARY_HEARTBEAT_TS) >= SIGNAL_SUMMARY_HEARTBEAT_INTERVAL_S

        if not force and new_hash == _LAST_SIGNAL_SUMMARY_SEMANTIC_HASH and not heartbeat_due:
            return False

        db.document(_SIGNAL_SUMMARY_DOC).set(snapshot)

        _LAST_SIGNAL_SUMMARY_WRITE_TS = now
        _LAST_SIGNAL_SUMMARY_SEMANTIC_HASH = new_hash
        if heartbeat_due or force:
            _LAST_SIGNAL_SUMMARY_HEARTBEAT_TS = now

        _log.debug("[SIGNAL_SUMMARY_SAVE] ok=True")
        return True

    except Exception as e:
        import logging as _log_err_ss
        _log_err_ss.getLogger(__name__).warning("[SIGNAL_SUMMARY_ERROR] err=%s", str(e)[:200])
        return False


def publish_signal_summary(force: bool = False) -> None:
    """Build and publish signal_summary/latest to Firestore.

    Cadence: call from main loop, no faster than 60s.
    Never raises into trading loop.
    """
    import logging as _log_pub_ss
    _log = _log_pub_ss.getLogger(__name__)
    try:
        import time as _t_ss
        _ts_start = _t_ss.time()

        try:
            from src.services.learning_event import get_metrics as _get_metrics
            m = _get_metrics()
        except Exception:
            m = {}

        try:
            from src.services.signal_summary_contract import build_signal_summary_snapshot
            snapshot = build_signal_summary_snapshot(session_metrics=m)
            _ts_built = _t_ss.time()
            ok = save_signal_summary(snapshot, force=force)
            _ts_saved = _t_ss.time()

            # Diagnostic: log every publish with freshness info
            _gen_at = snapshot.get("generated_at", 0)
            _schema_v = snapshot.get("schema_version", "?")
            _sig_gen = snapshot.get("signal_counts", {}).get("generated", 0)
            _sig_exec = snapshot.get("signal_counts", {}).get("executed", 0)
            _log.info(
                "[SIGNAL_SUMMARY_PUBLISH] ok=%s generated_at=%.1f schema=%s signals_generated=%d executed=%d build_ms=%.0f save_ms=%.0f force=%s",
                ok, _gen_at, _schema_v, _sig_gen, _sig_exec, (_ts_built - _ts_start) * 1000, (_ts_saved - _ts_built) * 1000, force
            )
        except Exception as e:
            _log.warning("[SIGNAL_SUMMARY_BUILD_ERROR] err=%s", str(e)[:200])

    except Exception as e:
        import logging as _log_err_pub_ss
        _log_err_pub_ss.getLogger(__name__).warning("[SIGNAL_SUMMARY_PUBLISH_ERROR] err=%s", str(e)[:200])


# ── Model state (calibrator + learning histories + bayes/bandit) ───────────────

_MODEL_STATE_DOC = col("model_state") + "/latest"   # single document, overwritten each save

def save_model_state(state: dict) -> None:
    """
    Persist calibrator buckets, EV/score histories, and bayes/bandit stats
    to a single Firestore document.  ~1 write per 5 trades — negligible budget.
    """
    if db is None:
        return
    try:
        db.document(_MODEL_STATE_DOC).set({**state, "saved_at": time.time()})
    except Exception as e:
        print(f"⚠️  save_model_state: {e}")


def load_model_state() -> dict:
    """Return persisted model state dict, or {} if not available."""
    if db is None:
        return {}
    try:
        doc = db.document(_MODEL_STATE_DOC).get()
        return doc.to_dict() if doc.exists else {}
    except Exception as e:
        print(f"⚠️  load_model_state: {e}")
        return {}


def load_old_trades(limit=200):
    """
    Load oldest trades for cleanup (auto_cleaner.py).
    Returns dicts with injected 'id' field (Firestore doc ID).

    V10.15 FIX: Read from trades_paper in PAPER mode.
    """
    if db is None:
        return []
    try:
        import os as _os_load_old
        trading_mode = _os_load_old.getenv("TRADING_MODE", "paper_live").lower()
        trades_collection = "trades_paper" if "paper" in trading_mode else "trades"

        docs = (
            db.collection(col(trades_collection))
            .order_by("timestamp", direction=firestore.Query.ASCENDING)
            .limit(limit)
            .stream()
        )
        return [{**d.to_dict(), "id": d.id} for d in docs]
    except Exception as e:
        print(f"❌ load_old_trades: {e}")
        return []


def delete_trade(doc_id):
    """Delete a single trade document by Firestore ID.

    V10.15 FIX: Delete from trades_paper in PAPER mode.
    """
    if db is None:
        return
    try:
        import os as _os_del_mode
        trading_mode = _os_del_mode.getenv("TRADING_MODE", "paper_live").lower()
        trades_collection = "trades_paper" if "paper" in trading_mode else "trades"

        db.collection(col(trades_collection)).document(doc_id).delete()
    except Exception as e:
        print(f"❌ delete_trade: {e}")


def save_compressed(data):
    """Save a compressed trade summary (auto_cleaner.py)."""
    if db is None:
        return
    try:
        db.collection(col("trades_compressed")).add(data)
    except Exception as e:
        print(f"❌ save_compressed: {e}")


# ── Signals ───────────────────────────────────────────────────────────────────

def save_signal(signal):
    """Save a signal document, return its doc ID."""
    if db is None:
        return None
    try:
        _, ref = db.collection(col("signals")).add(signal)
        _record_write(1)
        # Invalidate signals cache so next load picks it up
        _SIGNALS_CACHE["ts"] = 0
        return ref.id
    except Exception as e:
        print(f"❌ save_signal: {e}")
        return None


def load_all_signals(limit=SIGNALS_LIMIT):
    """
    Load evaluated signals for ML retraining (retrainer.py, strategy_weights.py).
    Cached for SIGNALS_TTL seconds.
    """
    if db is None:
        return []
    if time.time() - _SIGNALS_CACHE["ts"] < SIGNALS_TTL:
        return list(_SIGNALS_CACHE["data"][:limit])
    try:
        docs = list(
            db.collection(col("signals"))
            .order_by("timestamp", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .stream()
        )
        _SIGNALS_CACHE["data"] = [d.to_dict() for d in docs]
        _SIGNALS_CACHE["ts"]   = time.time()
        _record_read(max(1, len(_SIGNALS_CACHE["data"])), label="load_all_signals")
        print(f"📥 Firebase: loaded {len(_SIGNALS_CACHE['data'])} signals")
    except Exception as e:
        print(f"❌ load_all_signals: {e}")
    return list(_SIGNALS_CACHE["data"][:limit])


# ── Weights ───────────────────────────────────────────────────────────────────

def load_weights():
    if db is None:
        return {}
    return _read_doc_dict(
        db.collection(col("weights")).document("model"),
        label="load_weights",
        cache=_WEIGHTS_CACHE,
        ttl=WEIGHTS_TTL,
    )

def save_weights(data):
    """Persist model weights and update local cache."""
    if db is None:
        return
    try:
        db.collection(col("weights")).document("model").set(data, merge=True)
        _record_write(1)
        _cache_set(_WEIGHTS_CACHE, data)
    except Exception as e:
        print(f"❌ save_weights: {e}")


# ── Portfolio ─────────────────────────────────────────────────────────────────

_last_portfolio_save = 0
PORTFOLIO_THROTTLE   = 30  # write at most once per 30 s

def save_portfolio(data):
    """Throttled portfolio state save (portfolio_event.py)."""
    global _last_portfolio_save
    if db is None:
        return
    now = time.time()
    if now - _last_portfolio_save < PORTFOLIO_THROTTLE:
        return  # skip – too frequent
    try:
        db.collection(col("portfolio")).document("state").set(
            {**data, "updated_at": now}, merge=True
        )
        _record_write(1)
        _last_portfolio_save = now
    except Exception as e:
        print(f"❌ save_portfolio: {e}")


# ── Metrics ───────────────────────────────────────────────────────────────────

def save_metrics(data):
    """Write legacy run statistics (main.py batch mode).

    FIX: redirected to metrics/run_status to prevent overwriting the
    main metrics/latest document that bot2 manages via save_metrics_full().
    If both processes were writing to metrics/latest (one with merge=False,
    one with merge=True), the app could see stale or partial data.

    EMERGENCY (2026-04-25): Skip on Firebase degradation (non-critical write).
    """
    if db is None:
        return
    # Skip non-critical write if Firebase degraded
    should_skip, _ = should_skip_noncritical_write()
    if should_skip:
        return
    try:
        db.collection(col("metrics")).document("run_status").set(
            {**data, "timestamp": time.time()}, merge=True
        )
        _record_write(1)
    except Exception as e:
        print(f"❌ save_metrics: {e}")



def save_last_trade(trade):
    """Write last closed trade summary to metrics/last_trade (TradesScreen).

    EMERGENCY (2026-04-25): Skip on Firebase degradation (non-critical write).
    """
    if db is None:
        return

    # Skip non-critical write if Firebase degraded
    should_skip, _ = should_skip_noncritical_write()
    if should_skip:
        return

    def _write():
        try:
            db.collection(col("metrics")).document("last_trade").set({
                "symbol":     trade.get("symbol"),
                "action":     trade.get("action"),
                "result":     trade.get("result"),
                "pnl":        round(float(trade.get("profit", 0)), 8),
                "price":      round(float(trade.get("price", 0)), 4),
                "exit_price": round(float(trade.get("exit_price", 0)), 4),
                "confidence": round(float(trade.get("confidence", 0)), 4),
                "mae":        round(float(trade.get("mae", 0)), 6),
                "mfe":        round(float(trade.get("mfe", 0)), 6),
                "regime":     trade.get("regime", "RANGING"),
                "reason":     trade.get("close_reason", ""),
                "timestamp":  trade.get("close_time", trade.get("timestamp", time.time())),
            }, merge=False)
            _record_write(1)

            pnl_pct = round(float(trade.get("profit", 0) * 100), 2)
            sym = trade.get("symbol", "")
            res = trade.get("result", "")
            sign = "+" if pnl_pct >= 0 else ""
            msg = f"Bot uzavřel {sym} s výsledkem {res} ({sign}{pnl_pct}%)"
            send_push_notification(f"Obchod uzavřen: {sym}", msg)
        except Exception as e:
            print(f"❌ save_last_trade: {e}")

    threading.Thread(target=_write, daemon=True).start()


def load_push_token():
    if db is None:
        return None
    data = _read_doc_dict(
        db.collection(col("config")).document("push_tokens"),
        label="load_push_token",
        cache=_PUSH_TOKEN_CACHE,
        ttl=PUSH_TOKEN_TTL,
    )
    token = data.get("token")
    return token or None


def send_push_notification(title, body):
    """Fetch Expo push token and send notification."""
    if db is None: return
    try:
        token = load_push_token()
        if not token: return
        
        payload = {
            "to": token,
            "sound": "default",
            "title": title,
            "body": body,
            "data": {"action": "trade_closed"}
        }
        resp = requests.post("https://exp.host/--/api/v2/push/send", json=payload, timeout=5)
        if resp.status_code == 200:
            print(f"📡 Push notifikace odeslána: {title}")
        else:
            print(f"⚠️  Push API chyba: {resp.text}")
    except Exception as e:
        print(f"⚠️  selhání push notifikace: {e}")


def _build_open_positions(positions):
    """Serialise open_positions dict for Firestore (no nested objects)."""
    if not positions:
        return {}
    out = {}
    for sym, pos in positions.items():
        entry  = pos.get("entry", 0)
        tp_pct = round(pos.get("tp_move", 0) * 100, 3)
        sl_pct = round(pos.get("sl_move", 0) * 100, 3)
        out[sym] = {
            "action":   pos.get("action"),
            "entry":    round(float(entry), 4),
            "tp_pct":   tp_pct,
            "sl_pct":   sl_pct,
            "ticks":    pos.get("ticks", 0),
            "size":     round(float(pos.get("size", 0)), 4),
        }
    return out


def _sanitize_doc(obj):
    """
    Recursively strip Firestore-illegal dict keys before .set().
    Firestore rejects: None keys, empty-string keys, and keys containing '.'.
    Drops the offending key (with a fallback rename for '.' cases).
    """
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            if not isinstance(k, str) or not k:
                continue   # drop None / non-string / empty keys
            safe_k = k.replace(".", "_")   # dots create phantom sub-paths
            clean[safe_k] = _sanitize_doc(v)
        return clean
    if isinstance(obj, list):
        return [_sanitize_doc(i) for i in obj]
    return obj


def save_metrics_full(metrics, open_positions=None, execution=None, monitor=None, fx_usd_czk=None):
    """
    Write full nested metrics to metrics/latest.
    Called every 30 s from bot2/main.py.
    App reads: performance, health, learning, equity, system, sym_stats,
               open_positions, execution (EV/failure/sharpe/control),
               fx_usd_czk (CZK/USD fallback for app when Frankfurter API is down).

    EMERGENCY (2026-04-25): Skip on Firebase degradation (non-critical write).
    """
    if db is None:
        return
    # Skip non-critical write if Firebase degraded
    should_skip, _ = should_skip_noncritical_write()
    if should_skip:
        return
    try:
        # FIX: authority = max(in-memory METRICS, synchronously-updated _local_stats).
        # _local_stats is incremented in increment_stats() which fires from save_batch()
        # immediately upon trade close -- no async-worker delay. This eliminates the
        # 0-30 s lag that caused the dashboard to show stale/flickering trade counts.
        t   = max(metrics.get("trades", 0), _local_stats.get("trades", 0))
        wr  = metrics.get("winrate", 0.0)
        pf  = metrics.get("profit_factor", 1.0)
        exp = metrics.get("expectancy", 0.0)
        dd  = metrics.get("drawdown", 0.0)
        ep  = metrics.get("equity_peak", 0.0)
        pr  = metrics.get("profit", 0.0)
        rdy = metrics.get("ready", False)
        lt  = metrics.get("learning_trend", "SBÍRÁ DATA...")
        ca  = metrics.get("confidence_avg", 0.0)
        rwr = metrics.get("recent_winrate", 0.0)
        rc  = metrics.get("recent_count", 0)
        blk = metrics.get("blocked", 0)
        gen = metrics.get("signals_generated", 0)
        flt = metrics.get("signals_filtered", 0)
        exe = metrics.get("signals_executed", 0)

        # health score: weighted combination of WR, PF, drawdown
        score = int(min(100, max(0,
            wr * 50 +
            min(pf / 3.0, 1.0) * 30 -
            min(dd * 5000, 20)
        )))
        if rdy:
            status = "HEALTHY"
        elif wr >= 0.45 and pf >= 1.0:
            status = "RISKY"
        elif t < 20:
            status = "LEARNING"
        else:
            status = "BAD"

        regimes = metrics.get("regimes", {})
        dominant_regime = max(regimes, key=regimes.get) if regimes else "RANGING"

        lp = metrics.get("last_prices", {})
        prices_clean = {sym: vals[0] for sym, vals in lp.items()}

        # Convert Czech trend text → English enum for app
        _trend_map = {
            "ZLEPŠUJE": "IMPROVING",
            "ZHORŠUJE": "WORSENING",
            "STABILNÍ": "STABLE",
        }
        trend_en = next((v for k, v in _trend_map.items() if k in lt), "STABLE")

        # Learning state: GOOD if profitable (PF >= 1.5), regardless of WR
        # WR alone is misleading with high RR — a 2:1 system is fine at 45% WR
        if t < 20:
            learn_state = "LEARNING"
        elif rdy or pf >= 1.5:
            learn_state = "GOOD"
        elif pf >= 1.0 and wr >= 0.40:
            learn_state = "LEARNING"
        else:
            learn_state = "BAD"

        ev_st  = metrics.get("ev_stats",    {})
        cl_st  = metrics.get("close_stats", {})
        rg_raw = metrics.get("regime_stats", {})
        # Serialise regime_stats: {regime: {trades, winrate}}
        rg_st  = {k: {"trades": v["trades"], "winrate": round(v["winrate"], 4)}
                  for k, v in rg_raw.items() if v.get("trades", 0) > 0}

        # NOTE: wins/losses/timeouts/wr come ONLY from get_metrics() (METRICS dict).
        # _update_metrics_locked() correctly excludes neutral timeouts from wins/losses.
        # save_batch() counts all result=="WIN" into _local_stats.wins including those
        # neutral timeouts — using max() here would inflate wins and DROP winrate.
        # Only the TOTAL trade count `t` safely uses _local_stats (both paths count
        # every trade the same way regardless of category).
        _wins        = metrics.get("wins",     0)
        _losses      = metrics.get("losses",   0)
        _timeouts    = metrics.get("timeouts", 0)
        _decisive    = _wins + _losses      # neutral timeouts excluded from WR
        # Mark WR as unreliable below 10 decisive trades to avoid misleading 100%
        _wr_reliable = _decisive >= 10

        _cur_dd = metrics.get("current_drawdown", 0.0)
        _cur_dd_pct = round(_cur_dd / ep, 4) if ep > 0 else 0.0

        _now = time.time()
        _last_trade_ts = metrics.get("last_trade_ts", 0.0)  # CONSISTENCY FIX: unified key name

        # V10.13x: Periodic reconciliation check (every 60s) to validate metrics integrity
        global _LAST_RECON_TS
        if _now - _LAST_RECON_TS >= _RECON_INTERVAL:
            try:
                from src.services.metrics_engine import MetricsEngine
                engine = MetricsEngine()
                recent_trades = load_history(limit=HISTORY_LIMIT)  # use cache-aligned limit to avoid quota storm
                canonical = engine.compute_canonical_trade_stats(recent_trades)

                # Log reconciliation status
                recon_msg = f"[V10.13x RECON] trades={canonical['trades_total']} " \
                            f"(wins={canonical['wins']} losses={canonical['losses']} flats={canonical['flats']}) " \
                            f"net_pnl={canonical['net_pnl']:+.8f} status={'OK' if canonical['reconciliation']['verified'] else 'MISMATCH'}"

                if not canonical['reconciliation']['verified']:
                    alerts = "; ".join(canonical['reconciliation']['alerts'])
                    print(f"⚠️  {recon_msg} — alerts: {alerts}")
                    import logging
                    logging.warning(recon_msg + f" — {alerts}")
                else:
                    print(recon_msg)

                _LAST_RECON_TS = _now
            except Exception as e:
                # Don't let reconciliation errors block metrics saving
                import logging
                logging.error(f"V10.13x reconciliation failed: {e}")

        data = {
            # ── Envelope metadata ─────────────────────────────────────────────
            "schema_version":  "v2",
            "generated_at_ts": _now,
            "freshness": {
                "portfolio_age_s":    0,           # always current — computed per flush
                "performance_age_s":  0,
                "strategy_age_s":     0,
                "last_trade_age_s":   round(_now - _last_trade_ts, 1) if _last_trade_ts else None,
            },

            # ── Portfolio: equity & drawdown ──────────────────────────────────
            "portfolio": {
                "equity_abs":           round(pr, 8),
                "equity_peak_abs":      round(ep, 8),
                "drawdown_max_abs":     round(dd, 8),
                "drawdown_current_abs": round(_cur_dd, 8),
                "drawdown_current_pct": _cur_dd_pct,
            },

            # ── Performance: winrate, PF, EV, trade quality ───────────────────
            "performance": {
                "winrate_ratio":        round(wr, 4),
                "winrate_reliable":     _wr_reliable,
                "profit_factor_ratio":  round(pf, 4),
                "expectancy_abs":       round(exp, 8),
                "avg_win_abs":          round(metrics.get("avg_win", 0.0), 8),
                "avg_loss_abs":         round(metrics.get("avg_loss", 0.0), 8),
                "best_trade_abs":       round(metrics.get("best_trade", 0.0), 8),
                "worst_trade_abs":      round(metrics.get("worst_trade", 0.0), 8),
                "win_streak_count":     metrics.get("win_streak", 0),
                "loss_streak_count":    metrics.get("loss_streak", 0),
                "recent_winrate_ratio": round(rwr, 4),
                "recent_count":         rc,
                "trend":                trend_en,
                "trend_cs":             lt,
            },

            # ── Strategy: trade counts, regime/symbol/exit breakdown ──────────
            "strategy": {
                "trades_count":       t,
                "wins_count":         _wins,
                "losses_count":       _losses,
                "timeouts_count":     _timeouts,
                "decisive_count":     _decisive,
                "timeout_rate_ratio": round(_timeouts / t, 4) if t else 0.0,
                "confidence_avg":     round(ca, 4),
                "ev_stats":           ev_st,
                "close_stats":        cl_st,
                "regime_stats":       rg_st,
                "sym_stats":          metrics.get("sym_stats", {}),
            },

            # ── Health: bot state & learning quality ──────────────────────────
            "health": {
                "score":          score,
                "status":         status,
                "ready":          rdy,
                "learning_state": learn_state,
                "learning":       metrics.get("learning", {}),  # learning block from get_metrics()
            },

            # ── System: runtime, signals, positions, fx ───────────────────────
            "system": {
                "trading_enabled":          True,
                "dominant_regime":          dominant_regime,
                "regimes":                  regimes,
                "signals_generated_count":  gen,
                "signals_filtered_count":   flt,
                "signals_executed_count":   exe,
                "signals_blocked_count":    blk,
                "last_trade_ts":            _last_trade_ts,
                "last_prices":              prices_clean,
                "last_signals":             metrics.get("last_signals", {}),
                "open_positions":           _build_open_positions(open_positions),
                "execution":                execution,
                "monitor":                  monitor,
                "fx_usd_czk":               round(float(fx_usd_czk), 4) if fx_usd_czk else None,
                "rejection_breakdown":      metrics.get("rejection_breakdown", {}),  # Signal filtering breakdown
            },
        }
        data = _sanitize_doc(data)
        db.collection(col("metrics")).document("latest").set(data, merge=False)
        _record_write(1)
        _cache_set(_METRICS_CACHE, data)
    except Exception as e:
        print(f"❌ save_metrics_full: {e}")


# ── Auditor state ─────────────────────────────────────────────────────────────

def save_auditor_state(data):
    """Persist auditor state (min_conf, pos_size_mult) across restarts."""
    if db is None:
        return
    try:
        db.collection(col("metrics")).document("auditor").set(
            {**data, "saved_at": time.time()}, merge=False
        )
        _record_write(1)
    except Exception as e:
        print(f"❌ save_auditor_state: {e}")


def load_auditor_state():
    # V10.22: Local-first hybrid architecture
    # Check local cache first (0 Firebase reads)
    try:
        from src.services.local_persistent_cache import get_auditor_state as get_local
        local_state = get_local()
        if local_state:
            logging.debug("[AUDITOR_STATE] Loaded from local cache (0 reads)")
            return local_state
    except Exception as e:
        logging.debug(f"[AUDITOR_STATE] Local cache miss: {e}")

    # Fallback: load from Firebase + cache locally
    if db is None:
        return {}

    state = _read_doc_dict(
        db.collection(col("metrics")).document("auditor"),
        label="load_auditor_state",
        cache=_AUDITOR_STATE_CACHE,
        ttl=AUDITOR_STATE_TTL,
    )

    # Cache to local disk for next 300s
    try:
        from src.services.local_persistent_cache import cache_auditor_state
        cache_auditor_state(state, source="firebase")
    except Exception as e:
        logging.debug(f"[AUDITOR_STATE] Local cache save error: {e}")

    return state
# ── Config ────────────────────────────────────────────────────────────────────

def load_config():
    if db is None:
        return {}
    return _read_doc_dict(
        db.collection(col("config")).document("runtime"),
        label="load_config",
        cache=_CONFIG_CACHE,
        ttl=CONFIG_TTL,
    )
# ── Bot2 → Bot1 advice channel ────────────────────────────────────────────────
# Bot2 writes a compact advice doc after every audit cycle.
# Bot1 reads it before opening trades — skips blocked pairs, sizes up winners.
# 1 write per 30s from bot2 audit = 2 880 writes/day (within budget).
# Bot1 reads with 60s TTL = ~1 440 reads/day.

_ADVICE_DOC   = col("advice") + "/latest"   # advice/latest
# _ADVICE_CACHE and ADVICE_TTL are defined with the other shared caches above.


def save_bot2_advice(advice: dict) -> None:
    """
    Write bot2 learning state for bot1 to consume.
    Called from bot2/auditor.py after every audit cycle.

    Schema:
      blocked_pairs:  list of "SYMREGIME" strings bot1 must skip
      top_pairs:      list of {sym, regime, ev, wr} — highest EV confirmed pairs
      regime_ev:      {regime: ev} — average EV per regime across all pairs
      loss_streak:    int — current system-wide loss streak
      health:         float — lm_health() score
      timestamp:      float
    """
    if db is None:
        return
    try:
        payload = {**advice, "timestamp": time.time()}
        db.document(_ADVICE_DOC).set(payload)
        _record_write(1)
        _cache_set(_ADVICE_CACHE, payload)
    except Exception as e:
        print(f"⚠️  save_bot2_advice: {e}")


def load_bot2_advice() -> dict:
    if db is None:
        return {}
    return _read_doc_dict(
        db.document(_ADVICE_DOC),
        label="load_bot2_advice",
        cache=_ADVICE_CACHE,
        ttl=ADVICE_TTL,
    )
def load_bot2_metrics() -> dict:
    if db is None:
        return {}
    return _read_doc_dict(
        db.collection(col("metrics")).document("latest"),
        label="load_bot2_metrics",
        cache=_METRICS_CACHE,
        ttl=BOT2_METRICS_TTL,
    )
# ── Daily budget report ───────────────────────────────────────────────────────

def load_commands_since(since_ms: int, limit: int = 10) -> list[dict]:
    """Load app commands newer than since_ms with quota accounting."""
    if db is None:
        return []

    allowed, current, limit_quota = _can_read(1)
    if not allowed:
        logging.debug("Skipping commands read: quota limit reached (%s/%s)",
                      current, limit_quota)
        return []

    try:
        snap = (
            db.collection(col("commands"))
            .where("timestamp_ms", ">", since_ms)
            .order_by("timestamp_ms")
            .limit(limit)
            .get()
        )
        commands = [{"id": d.id, **d.to_dict()} for d in snap]
        _record_read(max(1, len(commands)), label="load_commands_since")
        return commands
    except Exception as exc:
        _handle_quota_error("load_commands_since", exc)
        return []


def daily_budget_report():
    """Estimate daily Firebase reads and writes against free-tier quota."""
    mode = "PERFORMANCE" if PERF_MODE else "CONSERVATIVE"
    ht = HISTORY_TTL
    wt = WEIGHTS_TTL
    cmd_poll = int(float(os.getenv("CMD_POLL_SEC", "30")))

    # History: HISTORY_LIMIT docs per cache miss, cache-aligned by all callers
    r_hist     = HISTORY_LIMIT * (86400 // ht)
    r_wgt      = 86400 // wt
    r_cfg      = 86400 // CONFIG_TTL
    r_advice   = 86400 // ADVICE_TTL
    r_metrics  = 86400 // BOT2_METRICS_TTL
    r_commands = 86400 // max(cmd_poll, 1)
    r_tot      = r_hist + r_wgt + r_cfg + r_advice + r_metrics + r_commands
    budget_ok  = "✅" if r_tot <= 45000 else "⚠️  OVER 45k TARGET"

    print(f"[Firebase] daily budget [{mode}]")
    print(f"   Reads : history       <= {r_hist:>6}/day  ({HISTORY_LIMIT} docs, cache {ht}s)")
    print(f"           weights       <= {r_wgt:>6}/day  (cache {wt}s)")
    print(f"           runtime cfg   <= {r_cfg:>6}/day  (cache {CONFIG_TTL}s)")
    print(f"           bot2 advice   <= {r_advice:>6}/day  (cache {ADVICE_TTL}s)")
    print(f"           bot2 metrics  <= {r_metrics:>6}/day  (cache {BOT2_METRICS_TTL}s)")
    print(f"           commands poll <= {r_commands:>6}/day  (poll {cmd_poll}s)")
    print(f"           total reads   ~= {r_tot:>6}/day  (target ≤45 000 / limit 50 000)  {budget_ok}")
    print("   Writes: metrics/latest every 300s =    288/day")
    print("           save_batch    every 60s   =  1 440/day")
    print("           save_last_trade (est.)    =    200/day")
    print("   Total : ~1 928 writes/day  (limit 20 000)  ✅")


# ════════════════════════════════════════════════════════════════════════════════
# HOTFIX (2026-04-26): Firebase quota recovery probe
# ════════════════════════════════════════════════════════════════════════════════

_LAST_RECOVERY_PROBE = 0  # Timestamp of last recovery probe
_RECOVERY_PROBE_COOLDOWN = 300  # Seconds between probes (5 minutes)

def probe_quota_recovered() -> bool:
    """
    Cheap Firebase recovery probe to detect when quota is restored.

    Uses exactly 1 read of a tiny config document to test Firebase access.
    Returns True only if read succeeds without 429/permission/network errors.

    Global cooldown prevents per-cycle probing spam.
    """
    global _LAST_RECOVERY_PROBE, db
    import time
    import logging as _log_probe

    now = time.time()

    # Cooldown check: only probe every 5 minutes
    if now - _LAST_RECOVERY_PROBE < _RECOVERY_PROBE_COOLDOWN:
        return False  # Not yet time to probe

    _LAST_RECOVERY_PROBE = now

    # Safety: if db not initialized, can't probe
    if db is None:
        _log_probe.warning("[RECOVERY_PROBE] Firebase not initialized, skipping probe")
        return False

    try:
        # Minimal read: fetch runtime config (tiny doc)
        # This tests read access without scanning trades/signals
        config_doc = db.collection(col("config")).document("runtime").get()

        # Success: Firebase is responding — clear degradation flags so writes resume
        _clear_firebase_degradation()
        _log_probe.info("[RECOVERY_PROBE] Firebase quota recovered; degradation flags cleared")
        return True

    except Exception as e:
        error_str = str(e)

        # Check if it's still a quota error
        if "429" in error_str or "quota" in error_str.lower():
            _log_probe.warning(f"[RECOVERY_PROBE] Still quota limited: {type(e).__name__}")
            return False

        # Check if it's a permission/auth error (don't recover for these)
        if "permission" in error_str.lower() or "denied" in error_str.lower():
            _log_probe.warning(f"[RECOVERY_PROBE] Permission denied (non-recoverable): {type(e).__name__}")
            return False

        # Check if it's a network error
        if "connection" in error_str.lower() or "timeout" in error_str.lower():
            _log_probe.warning(f"[RECOVERY_PROBE] Network error (retryable): {type(e).__name__}")
            return False

        # Unknown error: don't auto-recover
        _log_probe.warning(f"[RECOVERY_PROBE] Unknown error: {type(e).__name__}: {error_str[:100]}")
        return False
