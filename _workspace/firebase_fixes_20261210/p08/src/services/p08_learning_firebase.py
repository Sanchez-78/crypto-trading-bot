"""Off-server copy and live telemetry of the P0.8+ learning loop (Codex design 2026-12-10, P2 + P3).

The P0.8+ loop learns only from local SQLite (paper_source_learning.read_outcomes). This module never
feeds anything back into it; it only
  P2  copies every committed P0.8+ close row revision (exactly the fields read_outcomes uses) to
      Firestore `learning_p08_outcomes/{trade_id}~r{row_id}` (create-only), so the learning input survives
      a disk loss and can be replayed off the server (per trade_id the highest row_id wins);
  P3  publishes `learning_p08/current` every 15 minutes: what live learning actually read and decided
      (new unique trade_ids seen by read_outcomes, latest decision per context, budget overrides).

Rules: nothing here runs on the tick or under a bot lock except note_evaluation(), which is in-memory,
bounded and never raises. All Firestore I/O happens in one daemon thread, every write checks the project
write quota, and the module is off unless PAPER_P08_LEARNING_FIREBASE_ENABLED is truthy.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from pathlib import Path

log = logging.getLogger(__name__)

FLAG = "PAPER_P08_LEARNING_FIREBASE_ENABLED"
SCHEMA_VERSION = 1
PAPER_SOURCE = "p0_8_plus_evidence_collection"
OUTCOMES_COLLECTION = "learning_p08_outcomes"
SNAPSHOT_COLLECTION = "learning_p08"
SNAPSHOT_DOC = "current"
INTERVAL_S = 900
EXPORT_PER_CYCLE = 50            # backfill pace per 15-minute cycle, then ~300/day of new closes
EXPORT_PER_DAY = 2500            # hard daily cap of create attempts (shares the 20 k project quota)
MAX_CONTEXTS = 60
MAX_SEEN_IDS = 20000
READ_TIMEOUT_S = 0.2
READ_BUDGET_S = 0.5
STATE_FILE = "p08_outcome_export_state.json"
FIELDS = ("trade_id", "symbol", "side", "regime", "tp_sl_profile", "entry_ts", "exit_ts", "pnl_pct",
          "tags_json", "learning_source")
TRUTHY = frozenset({"1", "true", "yes", "on"})


def enabled(env=None) -> bool:
    return str((env if env is not None else os.environ).get(FLAG, "")).strip().lower() in TRUTHY


# ── P3: in-memory record of what live learning read and decided ───────────────────────────────────────
_lock = threading.Lock()
_seen_ids: "OrderedDict[str, None]" = OrderedDict()
_baselined: set = set()          # (learning_source, cohort): the first read of each window is its baseline
_contexts: "OrderedDict[str, dict]" = OrderedDict()
_COUNTS = ("evaluations", "new_ids", "budget_holds", "baselines")
_unpublished = None              # closed interval waiting for a successful publish
_seq = 0
_thread = None


def _new_interval() -> dict:
    return {"started_at": time.time(), "evaluations": 0, "new_ids": 0, "budget_holds": 0, "baselines": 0,
            "last_new_trade_id": None, "last_new_exit_ms": 0}


_live = _new_interval()


def note_evaluation(context, outcomes, decision, budget_reason=None) -> None:
    """Called by paper_source_learning.evaluate() after the decision is final. Never raises."""
    try:
        if not enabled():
            return
        ids = [o.trade_id for o in outcomes]
        window = (context.learning_source, decision.cohort)
        summary = {
            "context_key": decision.context_key, "cohort": decision.cohort,
            "learning_source": context.learning_source, "symbol": context.symbol, "regime": context.regime,
            "side": context.side, "exit_profile": context.exit_profile, "action": decision.action,
            "policy_n": decision.n, "policy_context_n": decision.context_n,
            "policy_mean_net_bps": round(float(decision.mean_net_bps), 4),
            "probability": round(float(decision.probability), 4), "budget_reason": budget_reason,
            "last_close_ms": decision.last_close_ms, "training_hash": decision.training_hash,
            "at_ms": int(time.time() * 1000)}
        with _lock:
            _live["evaluations"] += 1
            if budget_reason:
                _live["budget_holds"] += 1
            new = [i for i in ids if i not in _seen_ids]
            for i in new:
                _seen_ids[i] = None
            while len(_seen_ids) > MAX_SEEN_IDS:
                _seen_ids.popitem(last=False)
            if window not in _baselined:
                _baselined.add(window)                       # its history was read before, not newly learned
                _live["baselines"] += 1
            elif new:
                exit_ms = {o.trade_id: o.exit_ms for o in outcomes}
                _live["new_ids"] += len(new)
                best = max(new, key=lambda i: (exit_ms.get(i, 0), i))
                if (exit_ms.get(best, 0), best) > (_live["last_new_exit_ms"], _live["last_new_trade_id"] or ""):
                    _live["last_new_trade_id"], _live["last_new_exit_ms"] = best, exit_ms.get(best, 0)
            _contexts[decision.context_key] = summary
            _contexts.move_to_end(decision.context_key)
            while len(_contexts) > MAX_CONTEXTS:
                _contexts.popitem(last=False)
        _ensure_thread()
    except Exception as exc:                                # telemetry must never touch admission
        log.debug("[P08_LEARNING_NOTE_FAILED] %s", type(exc).__name__)


def close_interval() -> dict:
    """Close the live interval. If the previous one was never published it is merged, not lost."""
    global _live, _unpublished, _seq
    with _lock:
        closed, _live = _live, _new_interval()
        if _unpublished is None:
            _seq += 1
            _unpublished = dict(closed, seq=_seq, merged_intervals=1)
        else:
            for k in _COUNTS:
                _unpublished[k] += closed[k]
            if (closed["last_new_exit_ms"], closed["last_new_trade_id"] or "") > (
                    _unpublished["last_new_exit_ms"], _unpublished["last_new_trade_id"] or ""):
                _unpublished["last_new_trade_id"] = closed["last_new_trade_id"]
                _unpublished["last_new_exit_ms"] = closed["last_new_exit_ms"]
            _unpublished["merged_intervals"] += 1
        return dict(_unpublished, schema_version=SCHEMA_VERSION, closed_at=time.time(),
                    contexts=list(_contexts.values())[::-1])


def ack_interval(seq: int) -> None:
    global _unpublished
    with _lock:
        if _unpublished is not None and _unpublished["seq"] == seq:
            _unpublished = None


# ── P2: export of committed close rows ────────────────────────────────────────────────────────────────
def row_digest(doc: dict) -> str:
    return hashlib.sha256(json.dumps([doc.get(k) for k in FIELDS], separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def _ro(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=READ_TIMEOUT_S)
    conn.execute("PRAGMA query_only=ON")
    deadline = time.monotonic() + READ_BUDGET_S
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
    return conn


def pending_rows(db_path: Path, watermark: int, limit: int) -> list:
    """Rows with id > watermark, starting from 0: the whole P0.8+ history is copied once (a replaced row can
    move any older close into a later read_outcomes window, so no window-based start point is safe).
    INSERT OR REPLACE gives a replaced row a new id, so late and replaced closes are found as well."""
    conn = _ro(db_path)
    try:
        rows = conn.execute(
            "SELECT id," + ",".join(FIELDS) + " FROM closed_trades WHERE paper_source=? AND id>? "
            "ORDER BY id LIMIT ?", (PAPER_SOURCE, watermark, limit)).fetchall()
    finally:
        conn.close()
    return [(r[0], dict(zip(FIELDS, r[1:]))) for r in rows]


class QuotaStop(Exception):
    pass


class ExportConflict(Exception):
    """The same row revision is already stored with different content: stop, never advance past it."""


def _fc():
    from src.services import firebase_client as fc
    if fc.db is None:
        raise QuotaStop("firebase_unavailable")
    allowed, current, limit = fc._can_write(1)
    if not allowed:
        raise QuotaStop("write_quota_exhausted %s/%s" % (current, limit))
    return fc


def doc_id(trade_id: str, row_id: int) -> str:
    """One create-only document per row revision: `<trade_id>~r<row_id>`. Restore rule: per trade_id the
    document with the highest row_id wins. Ids Firestore cannot hold are replaced by a stable hash."""
    base = trade_id
    if not (isinstance(trade_id, str) and trade_id and "/" not in trade_id and not trade_id.startswith("__")
            and len(trade_id.encode()) <= 400):
        base = "sha256_" + hashlib.sha256(str(trade_id).encode()).hexdigest()
    return "%s~r%d" % (base, row_id)


def write_outcome(doc: dict, row_id: int, reserve=None) -> str:
    """Exactly one create per row. Returns 'created' or 'same' (already stored: the stored fields are
    re-hashed, not the stored digest); different content under the same row revision raises ExportConflict."""
    fc = _fc()
    payload = dict(doc, schema_version=SCHEMA_VERSION, paper_source=PAPER_SOURCE, digest=row_digest(doc),
                   row_id=row_id, exported_at=time.time())
    ref = fc.db.collection(fc.col(OUTCOMES_COLLECTION)).document(doc_id(doc["trade_id"], row_id))
    if reserve is not None:
        reserve()                                          # counted only once the create is really sent
    try:
        ref.create(payload)
        fc._record_write(1)
        return "created"
    except Exception as exc:
        fc._record_write(1)                                # a refused create is still a billed write
        if "AlreadyExists" not in type(exc).__name__ and "Conflict" not in type(exc).__name__:
            raise
    existing = ref.get()
    fc._record_read(1, label="p08_outcome_conflict_check")
    old = (existing.to_dict() or {}) if existing is not None and existing.exists else {}
    if old and row_digest(old) == payload["digest"] and old.get("row_id") == row_id:
        return "same"
    raise ExportConflict(doc["trade_id"])


def _valid_day(day) -> bool:
    try:
        return isinstance(day, str) and time.strftime("%Y-%m-%d", time.strptime(day, "%Y-%m-%d")) == day
    except ValueError:
        return False


class Exporter:
    def __init__(self, db_path: Path, state_path: Path, writer=write_outcome, today=None):
        self.db_path, self.state_path, self.writer = Path(db_path), Path(state_path), writer
        self.today = today or (lambda: time.strftime("%Y-%m-%d", time.gmtime()))
        self._reset = False
        self.state = self._load()
        if self._reset:
            self._save()                                   # a reset is durable: restarts cannot repeat it

    def _roll_day(self) -> None:
        if self.state["day"] != self.today():
            self.state.update(day=self.today(), attempts_today=0)

    def _reserve(self) -> None:
        """Right before a create: re-check the UTC day and the remaining budget, then count and save."""
        self._roll_day()
        if self.state["attempts_today"] >= EXPORT_PER_DAY:
            raise QuotaStop("daily_cap")
        self.state["attempts_today"] += 1
        self._save()

    def _load(self) -> dict:
        """Missing file = fresh start. An I/O error raises (init is retried next cycle; the file is never
        overwritten from a guessed state). Corrupt content restarts from row 0, but only on the next UTC
        day: today's attempts are unknown, so today's budget counts as spent."""
        try:
            raw = self.state_path.read_bytes()
        except FileNotFoundError:
            return {"watermark": 0, "day": None, "attempts_today": 0}
        try:
            state = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError):               # includes UnicodeDecodeError
            state = None
        if (isinstance(state, dict) and type(state.get("watermark")) is int and state["watermark"] >= 0
                and type(state.get("attempts_today")) is int and 0 <= state["attempts_today"]
                and _valid_day(state.get("day"))):           # a saved state always carries its day
            return {"watermark": state["watermark"], "day": state.get("day"), "attempts_today": state["attempts_today"]}
        log.warning("[P08_OUTCOME_EXPORT_STATE_RESET] unreadable state: export restarts from row 0 next UTC day")
        self._reset = True
        return {"watermark": 0, "day": self.today(), "attempts_today": EXPORT_PER_DAY}

    def _save(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.state_path)

    def run_once(self) -> dict:
        self._roll_day()
        budget = min(EXPORT_PER_CYCLE, EXPORT_PER_DAY - self.state["attempts_today"])
        result = {"created": 0, "same": 0, "stopped": None}
        if budget <= 0:
            result["stopped"] = "daily_cap"
            return result
        for row_id, doc in pending_rows(self.db_path, self.state["watermark"], budget):
            try:
                outcome = self.writer(doc, row_id, self._reserve)
            except QuotaStop as exc:
                result["stopped"] = str(exc)
                break
            except ExportConflict as exc:
                result["stopped"] = "conflict:%s" % exc
                log.warning("[P08_OUTCOME_EXPORT_CONFLICT] trade_id=%s row_id=%d (export stopped)", exc, row_id)
                break
            result[outcome] += 1
            self.state["watermark"] = row_id                 # advance only after the row is safely out
            self._save()
        return result


# ── worker ─────────────────────────────────────────────────────────────────────────────────────────────
def publish_snapshot(snapshot: dict) -> None:
    fc = _fc()
    fc.db.collection(fc.col(SNAPSHOT_COLLECTION)).document(SNAPSHOT_DOC).set(snapshot)
    fc._record_write(1)


def _db_path() -> Path:
    from src.services import local_persistent_cache as cache
    return Path(cache.LOCAL_DB_PATH)


def cycle(exporter, init_error=None) -> None:
    if exporter is None:
        export = {"error": "init:%s" % init_error}
    else:
        try:
            export = exporter.run_once()
        except Exception as exc:
            export = {"error": type(exc).__name__}
        export.update(watermark=exporter.state.get("watermark"), attempts_today=exporter.state.get("attempts_today"))
    snapshot = close_interval()
    snapshot["export"] = export
    try:
        publish_snapshot(snapshot)
        ack_interval(snapshot["seq"])
        published = True
    except Exception as exc:
        published = type(exc).__name__                     # kept and merged into the next interval
    # The journal line is the durable per-interval record (seq, counts); the document holds the latest.
    log.info("[P08_LEARNING_FIREBASE] seq=%d merged=%d new_ids=%d evaluations=%d baselines=%d budget_holds=%d "
             "last_new=%s export=%s published=%s", snapshot["seq"], snapshot["merged_intervals"],
             snapshot["new_ids"], snapshot["evaluations"], snapshot["baselines"], snapshot["budget_holds"],
             snapshot["last_new_trade_id"], export, published)


def _worker() -> None:
    exporter = None
    while True:
        time.sleep(INTERVAL_S)
        try:
            init_error = None
            if exporter is None:
                try:
                    db_path = _db_path()
                    exporter = Exporter(db_path, db_path.parent / STATE_FILE)
                except Exception as exc:
                    init_error = type(exc).__name__
            cycle(exporter, init_error)
        except Exception as exc:                            # the thread must survive anything
            log.warning("[P08_LEARNING_FIREBASE_ERROR] %s: %.200s", type(exc).__name__, exc)


def _ensure_thread() -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _thread = threading.Thread(target=_worker, name="p08-learning-firebase", daemon=True)
        _thread.start()
    log.info("[P08_LEARNING_FIREBASE] worker started (interval=%ds)", INTERVAL_S)
