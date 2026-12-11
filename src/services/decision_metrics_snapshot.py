"""Bounded local projection of the existing publisher's decision telemetry.

The separate dashboard process cannot read the bot's in-memory router. This
snapshot is observational only: it never authorizes an entry or a reward.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading
import time

DEFAULT_PATH = Path("local_learning_storage/decision_engine_snapshot.json")
MAX_BYTES = 32768
MAX_SOURCES = 16
STALE_AFTER_SECONDS = 900
MIN_WRITE_INTERVAL_SECONDS = 60

_IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]{1,80}\Z")
_COUNTERS = frozenset({"evaluated", "admitted", "rejected", "strict_ev", "shadow_rejected",
                       "evidence_budget_rejected", "budget_n", "last_evaluated_at_ms", "budget_evaluated_at_ms",
                       "policy_n", "policy_context_n", "policy_last_close_ms", "policy_evaluated_at_ms"})
_BOUNDS = frozenset({"budget_mean_net_bps", "budget_upper_bound_bps", "budget_lower_bound_bps"})
_POLICY_NUMBERS = frozenset({"policy_mean_net_bps", "policy_probability"})
_STONK_BOOL = frozenset({"enabled", "shadow_only", "execution_allowed", "readiness_eligible",
                        "strict_ev", "checkpoint_valid"})
_STONK_TEXT = frozenset({"mode", "variant", "status", "last_side", "reward_mode", "learning_protocol",
                        "frozen_last_side", "plastic_last_side"})
_STONK_COUNTS = frozenset({"signals_total", "pairs_total", "buy_total", "sell_total", "hold_total",
                          "worker_errors_total", "evidence_errors_total", "queue_depth", "queue_dropped_total",
                          "path_ticks_dropped_total", "frozen_signals_total", "plastic_signals_total",
                          "frozen_KC_spikes", "plastic_KC_spikes", "frozen_changed_edges", "plastic_changed_edges"})
_STONK_NUMBERS = frozenset({"last_observation_age", "last_compute_seconds", "last_pair_compute_seconds",
                           "checkpoint_age", "difference_hz", "gate_spikes",
                           "frozen_mean_efficacy", "plastic_mean_efficacy"})
_STONK_OPTIONAL_COUNTS = frozenset({"frozen_KC_spikes", "plastic_KC_spikes",
                                  "frozen_changed_edges", "plastic_changed_edges"})
_STONK_NONNEGATIVE = _STONK_NUMBERS - {"difference_hz"}


def _number(value, *, integer=False):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or abs(value) > 10**15
            or integer and (type(value) is not int or value < 0)):
        raise ValueError("invalid_decision_snapshot_number")
    return value


def _label(value):
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise ValueError("invalid_decision_snapshot_label")
    return value


def _boolean(value):
    if type(value) is not bool:
        raise ValueError("invalid_decision_snapshot_flag")
    return value


def _status(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 500 or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("invalid_decision_snapshot_status")
    return value


def _neural_count(value):
    value = _number(value)
    if value < 0 or int(value) != value:
        raise ValueError("invalid_decision_snapshot_neural_count")
    return int(value)


def _secure_file_permissions(descriptor):
    """Grant the existing dashboard group access only to this new projection."""
    if os.name == "posix":
        os.fchmod(descriptor, 0o640)
        group = os.getenv("PAPER_DECISION_SNAPSHOT_GROUP", "").strip()
        if group:
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,63}", group) is None:
                raise ValueError("invalid_decision_snapshot_group")
            import grp
            os.fchown(descriptor, -1, grp.getgrnam(group).gr_gid)


def sanitize_metrics(decision_engine, stonkfly):
    """Explicit scalar allowlist; raw arrays, arbitrary metadata and secrets are excluded."""
    if (not isinstance(decision_engine, dict) or decision_engine.get("engine") != "central_p0"
            or decision_engine.get("counter_scope") != "since_start"):
        raise ValueError("invalid_decision_snapshot_engine")
    engine = {"engine": "central_p0", "counter_scope": "since_start"}
    for key in ("unified_scheduler_enabled", "evidence_stop_rule_enabled"):
        engine[key] = _boolean(decision_engine.get(key))
    if "adaptive_exploration_enabled" in decision_engine:
        engine["adaptive_exploration_enabled"] = _boolean(decision_engine["adaptive_exploration_enabled"])
    if "neural_context" in decision_engine:
        context = decision_engine["neural_context"]
        if not isinstance(context, dict):
            raise ValueError("invalid_neural_context_metrics")
        engine["neural_context"] = {"enabled": _boolean(context.get("enabled"))}
        for key in ("pairs_received", "invalid_pairs", "contexts_used", "contexts_unavailable"):
            engine["neural_context"][key] = _number(context.get(key), integer=True)
    sources = decision_engine.get("sources")
    if not isinstance(sources, dict) or len(sources) > MAX_SOURCES:
        raise ValueError("invalid_decision_snapshot_sources")
    engine["sources"] = {}
    for source, values in sources.items():
        _label(source)
        if not isinstance(values, dict):
            raise ValueError("invalid_decision_snapshot_source")
        row = {}
        for key in _COUNTERS:
            if key in values:
                row[key] = _number(values[key], integer=True)
        for key in _BOUNDS:
            if key in values:
                row[key] = None if values[key] is None else _number(values[key])
        for key in _POLICY_NUMBERS:
            if key in values:
                row[key] = _number(values[key])
        if "policy_probability" in row and not 0 <= row["policy_probability"] <= 1:
            raise ValueError("invalid_decision_snapshot_policy_probability")
        for key in ("last_code", "budget_code", "policy_version", "policy_action", "neural_source", "neural_bucket"):
            if key in values:
                row[key] = _label(values[key])
        engine["sources"][source] = row
    if not isinstance(stonkfly, dict):
        raise ValueError("invalid_decision_snapshot_stonkfly")
    neural = {}
    for names, validator in ((_STONK_BOOL, _boolean), (_STONK_TEXT, _label),
                             (_STONK_COUNTS, lambda value: _number(value, integer=True)),
                             (_STONK_NUMBERS, _number)):
        for name in names:
            key = "stonkfly_" + name
            if key in stonkfly:
                value = stonkfly[key]
                nullable = names in (_STONK_TEXT, _STONK_NUMBERS) or name in _STONK_OPTIONAL_COUNTS
                if value is None and nullable:
                    neural[key] = None
                else:
                    if name == "status":
                        neural[key] = _status(value)
                    elif name in _STONK_OPTIONAL_COUNTS:
                        neural[key] = _neural_count(value)
                    else:
                        neural[key] = validator(value)
                    if name in _STONK_NONNEGATIVE and value < 0:
                        raise ValueError("invalid_decision_snapshot_nonnegative")
    return engine, neural


class SnapshotWriter:
    """One publisher owns this writer; throttle attempts, including failures."""

    def __init__(self, path=DEFAULT_PATH, *, clock=time.time, monotonic=time.monotonic):
        self.path = Path(path)
        self._clock = clock
        self._monotonic = monotonic
        self._last_attempt = None
        self._lock = threading.Lock()

    def write(self, decision_engine, stonkfly) -> bool:
        with self._lock:
            tick = self._monotonic()
            if self._last_attempt is not None and 0 <= tick - self._last_attempt < MIN_WRITE_INTERVAL_SECONDS:
                return False
            self._last_attempt = tick
            captured = _number(self._clock())
            if captured <= 0:
                raise ValueError("invalid_decision_snapshot_time")
            engine, neural = sanitize_metrics(decision_engine, stonkfly)
            payload = {"schema_version": 1, "generated_at_epoch": captured, "writer_pid": os.getpid(),
                       "decision_engine": engine, "stonkfly": neural}
            raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
            if len(raw) > MAX_BYTES:
                raise ValueError("decision_snapshot_too_large")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix=".decision-snapshot-", delete=False) as stream:
                    temporary = Path(stream.name)
                    _secure_file_permissions(stream.fileno())
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.path)
                temporary = None
                if os.name == "posix":
                    descriptor = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        os.fsync(descriptor)
                    finally:
                        os.close(descriptor)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
            return True


def read_snapshot(path, *, now=None) -> dict:
    """Never imports runtime modules, performs network I/O, or returns stale data as live."""
    result = {"known": False, "stale": True, "snapshot_age_s": None,
              "generated_at_epoch": None, "writer_pid": None, "decision_engine": {}, "stonkfly": {}}
    try:
        with open(path, "rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return result
        data = json.loads(raw)
        if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
            return result
        generated = _number(data.get("generated_at_epoch"))
        pid = _number(data.get("writer_pid"), integer=True)
        age = _number(time.time() if now is None else now) - generated
        if generated <= 0 or pid <= 0 or age < -5:
            return result
        engine, neural = sanitize_metrics(data.get("decision_engine"), data.get("stonkfly"))
        result.update(snapshot_age_s=round(max(0, age), 1), generated_at_epoch=generated, writer_pid=pid)
        if age > STALE_AFTER_SECONDS:
            return result
        for row in engine["sources"].values():
            for key in ("last_evaluated_at_ms", "budget_evaluated_at_ms", "policy_evaluated_at_ms", "policy_last_close_ms"):
                if key in row and row[key] > (generated + 5) * 1000:
                    return result
        result.update(known=True, stale=False, decision_engine=engine, stonkfly=neural)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        pass
    return result
