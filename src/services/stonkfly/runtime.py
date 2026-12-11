"""One bounded neural worker owned by the existing CryptoMaster process.

The market callback copies at most 100 candles and returns. Rendering, inference,
checkpoint I/O and research persistence occur away from WS/risk/exit consumers.
"""
from __future__ import annotations

import atexit
from dataclasses import replace
import logging
import math
import multiprocessing
import os
import queue
import re
import threading
import time
from typing import Callable

from .backend import UpstreamBackend, preflight
from .config import StonkflyConfig, assert_paper_environment, source_signature
from .frame import render_frame
from .signals import build_signal, registration

log = logging.getLogger(__name__)

_HOST_MEMORY_CHECK_SECONDS = 1.0
_WORKER_MEMORY_FIELDS = {"rss_bytes": "VmRSS", "hwm_bytes": "VmHWM", "virtual_bytes": "VmSize"}


def _memory_bytes(value) -> int | None:
    """Keep resource telemetry bounded, JSON-safe and explicitly unknown on failure."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not 0 <= value <= 2 ** 63 - 1 or not math.isfinite(value):
        return None
    return int(value)


def _proc_memory_fields(path: str, fields: tuple[str, ...]) -> dict[str, int | None]:
    result = dict.fromkeys(fields)
    try:
        with open(path, encoding="ascii") as stream:
            # Linux proc files are small; do not ingest unrelated process details.
            contents = stream.read(65536)
        for line in contents.splitlines():
            parts = line.split()
            if (len(parts) == 3 and parts[0].endswith(":")
                    and parts[0][:-1] in result and parts[2] == "kB" and parts[1].isdecimal()):
                result[parts[0][:-1]] = _memory_bytes(int(parts[1]) * 1024)
    except (OSError, UnicodeError, ValueError):
        return dict.fromkeys(fields)
    return result


def worker_memory_sample() -> dict[str, int | None]:
    """Actual worker RSS, lifetime peak RSS and virtual address space, in bytes."""
    values = _proc_memory_fields("/proc/self/status", tuple(_WORKER_MEMORY_FIELDS.values()))
    return {key: values[field] for key, field in _WORKER_MEMORY_FIELDS.items()}


def host_available_memory_bytes() -> int | None:
    return _proc_memory_fields("/proc/meminfo", ("MemAvailable",))["MemAvailable"]


class _ResourceGuardError(RuntimeError):
    pass


def _worker(config: StonkflyConfig, source_hash: str, requests, responses) -> None:
    """Only this process owns/mutates neural state. No network is required."""
    try:
        if os.name == "posix":
            os.setsid()  # compiler descendants stay in this owned process group
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        os.environ["OMP_NUM_THREADS"] = "1"
        if hasattr(os, "nice"):
            os.nice(10)
        if os.name == "posix":
            import resource
            memory_limit = int(config.worker_memory_limit_gib * 1024 ** 3)
            resource.setrlimit(resource.RLIMIT_AS, (memory_limit, memory_limit))
        assert_paper_environment(os.environ)
        import sys
        def deny_network(event, args):
            if event in ("socket.connect", "socket.getaddrinfo"):
                raise RuntimeError("stonkfly_network_forbidden")
        sys.addaudithook(deny_network)
        if config.paired_enabled:
            from .paired_backend import PairedBackend
            backend = PairedBackend(config, source_hash)
        else:
            backend = UpstreamBackend(config, source_hash)
        responses.put(("ready", dict(backend.provenance), worker_memory_sample()))
        while True:
            item = requests.get()
            if item is None:
                backend.checkpoint()
                return
            frame, reinforcement = item
            if config.paired_enabled:
                started = time.monotonic()
                rows = backend.observe(frame.rgb, reinforcement)
                checkpoint = backend.checkpoint()
                responses.put(("paired_result", rows, time.monotonic() - started,
                               checkpoint, worker_memory_sample()))
                continue
            before = dict(backend.provenance)
            started = time.monotonic()
            raw = backend.observe(frame.rgb, reinforcement)
            # Scalars only cross the process boundary. No neural arrays.
            from .backend import neural_measurements
            metrics = neural_measurements(raw)
            elapsed = time.monotonic() - started
            checkpoint = backend.checkpoint()
            responses.put(("result", metrics, before, elapsed, checkpoint, worker_memory_sample()))
    except Exception as exc:
        # Never forward arbitrary dependency messages which could contain paths/secrets.
        responses.put(("error", type(exc).__name__))


class StonkflyRuntime:
    def __init__(self, config: StonkflyConfig, *, sink: Callable | None = None,
                 host_memory_probe: Callable[[], int | None] | None = None):
        self.config = config
        if config.paired_enabled and config.variant != "frozen":
            raise ValueError("paired_base_must_be_frozen")
        self._variant_configs = (tuple(replace(config, variant=v) for v in ("frozen", "plastic"))
                                 if config.paired_enabled else (config,))
        self._sink = sink
        self._pending: queue.Queue = queue.Queue(maxsize=1)
        self._ticks: queue.Queue = queue.Queue(maxsize=256)
        self._evidence_thread = None
        self._recorder = None
        self._lock = threading.RLock()
        self._evidence_lock = threading.Lock()
        self._termination_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._process = None
        self._requests = None
        self._responses = None
        self._last_offer = 0.0
        self._last_observation_ms = None
        self._checkpoint_time = None
        self._tick_loss = threading.Event()
        self._evidence_failed = threading.Event()
        self._started_at = time.time()
        self._last_provenance = None
        self._host_memory_probe = host_memory_probe or host_available_memory_bytes
        self._last_host_memory_check = None
        self._last_worker_memory_sample = None
        self._metrics = {
            "stonkfly_enabled": False, "stonkfly_mode": "shadow",
            "stonkfly_variant": "paired" if config.paired_enabled else config.variant,
            "stonkfly_status": "disabled_config", "stonkfly_last_observation_age": None,
            "stonkfly_last_compute_seconds": None, "stonkfly_last_side": None,
            "stonkfly_difference_hz": None, "stonkfly_gate_spikes": None,
            "stonkfly_worker_errors_total": 0, "stonkfly_queue_depth": 0,
            "stonkfly_queue_dropped_total": 0, "stonkfly_checkpoint_age": None,
            "stonkfly_checkpoint_valid": False, "stonkfly_signals_total": 0,
            "stonkfly_hold_total": 0, "stonkfly_buy_total": 0, "stonkfly_sell_total": 0,
            "stonkfly_execution_allowed": False, "stonkfly_readiness_eligible": False,
            "stonkfly_strict_ev": False, "stonkfly_shadow_only": True,
            "stonkfly_path_ticks_dropped_total": 0,
            "stonkfly_resource_profile": config.resource_profile,
            "stonkfly_worker_rss_bytes": None, "stonkfly_worker_hwm_bytes": None,
            "stonkfly_worker_virtual_bytes": None, "stonkfly_worker_memory_sample_age": None,
            "stonkfly_host_available_bytes": None, "stonkfly_host_memory_sample_age": None,
            "stonkfly_host_memory_reserve_bytes": int(config.host_memory_reserve_gib * 1024 ** 3),
            "stonkfly_resource_guard_trips_total": 0,
            "stonkfly_evidence_errors_total": 0, "stonkfly_evidence_write_retries_total": 0,
            "stonkfly_last_error_type": None, "stonkfly_last_error_phase": None,
            "stonkfly_last_error_sqlite_code": None, "stonkfly_last_error_sqlite_name": None,
            "stonkfly_last_error_epoch": None,
        }
        if config.paired_enabled:
            self._metrics.update(stonkfly_pairs_total=0, stonkfly_last_pair_compute_seconds=None,
                                 stonkfly_reward_mode="disabled", stonkfly_learning_protocol="paired_intrinsic_v1")
            for variant in ("frozen", "plastic"):
                for field, value in {"signals_total": 0, "last_side": None, "KC_spikes": None,
                                     "changed_edges": None, "mean_efficacy": None,
                                     "difference_hz": None, "gate_spikes": None}.items():
                    self._metrics[f"stonkfly_{variant}_{field}"] = value

    def _make_recorder(self):
        from src.services.shadow_excursion_recorder import ShadowExcursionRecorder
        return ShadowExcursionRecorder(
            source=self.config.strategy_id, horizon_s=600, sqlite_wal=True,
            write_retry_budget_seconds=1.0, data_loss_check=self._tick_loss.is_set,
            research_sources=tuple(c.strategy_id for c in self._variant_configs))

    def start(self) -> None:
        if not self.config.enabled:
            log.info("[STONKFLY_DISABLED] reason=config_disabled")
            return
        assert_paper_environment(os.environ)
        if self.config.reward_mode != "disabled":
            self.disable("reward_pipeline_offline_only")
            return
        blockers = preflight(self.config)
        if blockers:
            self.disable("preflight:" + ",".join(blockers))
            return
        from src.services.strategy_registry import get_default_registry
        for config in self._variant_configs:
            get_default_registry().register(registration(config))
        from src.core.event_bus import subscribe_once
        self._recorder = self._make_recorder()
        self._sink = self._recorder.record_prediction
        self._evidence_thread = threading.Thread(target=self._record_ticks, name="stonkfly-evidence", daemon=True)
        self._evidence_thread.start()
        subscribe_once("price_tick", self.on_market_tick)
        with self._lock:
            self._metrics.update(stonkfly_enabled=True, stonkfly_status="initializing")
        self._thread = threading.Thread(target=self._run, name="stonkfly-shadow", daemon=True)
        self._thread.start()
        atexit.register(self.stop)

    def offer(self, *, symbol: str, candles, regime: str, observation_ms: int, quote) -> bool:
        if symbol not in self.config.symbols or self._stop.is_set():
            return False
        with self._lock:
            if not self._metrics["stonkfly_enabled"]:
                return False
            now = time.monotonic()
            if now - self._last_offer < self.config.interval_seconds:
                return False
            if quote is None or observation_ms - int(quote.received_at_s * 1000) > 5000:
                return False
            self._last_offer = now
            # Shared data is copied, never retained as a second market history/cache.
            item = (tuple({k: c[k] for k in ("open_time", "close", "close_time") if k in c}
                          for c in candles[-101:]), regime, observation_ms, quote.price)
            try:
                self._pending.put_nowait(item)
            except queue.Full:
                try:
                    self._pending.get_nowait()  # discard old, not accumulate stale work
                except queue.Empty:
                    pass
                self._metrics["stonkfly_queue_dropped_total"] += 1
                try:
                    self._pending.put_nowait(item)
                except queue.Full:
                    self._metrics["stonkfly_queue_dropped_total"] += 1
                    return False
                log.info("[STONKFLY_DROP] reason=queue_replaced")
            return True

    def _check_host_memory(self) -> None:
        # This runs only on the coordinator, never in quote/risk callbacks. The
        # worker stays resident between observations, so also check during idle.
        if not self.config.enabled or self._stop.is_set():
            return
        now = time.monotonic()
        if (self._last_host_memory_check is not None
                and now - self._last_host_memory_check < _HOST_MEMORY_CHECK_SECONDS):
            return
        try:
            available = _memory_bytes(self._host_memory_probe())
        except Exception:
            available = None  # no dependency paths/messages enter logs or metrics
        with self._lock:
            self._last_host_memory_check = now
            self._metrics["stonkfly_host_available_bytes"] = available
        reason = ("resource_probe_unavailable" if available is None else
                  "resource_host_memory_reserve" if available < self.config.host_memory_reserve_gib * 1024 ** 3
                  else None)
        if reason is not None:
            with self._lock:
                self._metrics["stonkfly_resource_guard_trips_total"] += 1
            self.disable(reason)
            raise _ResourceGuardError(reason)

    def _record_worker_memory(self, sample) -> None:
        # Older protocol fixtures have no sample; unknown is never a zero reading.
        sample = sample if isinstance(sample, dict) else {}
        values = {key: _memory_bytes(sample.get(key)) for key in _WORKER_MEMORY_FIELDS}
        with self._lock:
            self._metrics.update({"stonkfly_worker_" + key: value for key, value in values.items()})
            self._last_worker_memory_sample = time.monotonic() if any(v is not None for v in values.values()) else None

    def _receive(self, timeout: float):
        deadline = time.monotonic() + timeout
        while not self._stop.is_set() and time.monotonic() < deadline:
            self._check_host_memory()
            try:
                response = self._responses.get(timeout=min(0.1, max(0.001, deadline - time.monotonic())))
                self._check_host_memory()
                return response
            except queue.Empty:
                process = self._process
                if process is None or not process.is_alive():
                    raise RuntimeError("worker_crashed")
        raise TimeoutError("worker_timeout_or_shutdown")

    def _run(self) -> None:
        try:
            self._check_host_memory()
            context = multiprocessing.get_context("spawn")
            self._requests = context.Queue(maxsize=1)
            self._responses = context.Queue(maxsize=1)
            self._process = context.Process(target=_worker, args=(self.config, source_signature(),
                                             self._requests, self._responses), name="stonkfly-inference")
            # A child of cryptomaster.service, never a separate service or executor.
            self._process.daemon = True
            self._process.start()
            ready = self._receive(120)
            if ready[0] != "ready":
                raise RuntimeError("model_startup_failed")
            self._last_provenance = ready[1]
            self._record_worker_memory(ready[2] if len(ready) > 2 else None)
            with self._lock:
                self._metrics["stonkfly_status"] = "ready"
                self._metrics["stonkfly_checkpoint_valid"] = True
            log.info("[STONKFLY_INIT] strategy=%s mode=shadow", self.config.strategy_id)
            failures = 0
            while not self._stop.is_set():
                self._check_host_memory()
                try:
                    candles, regime, observed_ms, reference_price = self._pending.get(timeout=0.2)
                except queue.Empty:
                    continue
                if time.time() * 1000 - observed_ms > self.config.max_signal_age_seconds * 1000:
                    with self._lock:
                        self._metrics["stonkfly_queue_dropped_total"] += 1
                    log.info("[STONKFLY_DROP] reason=stale_observation")
                    continue
                try:
                    frame = replace(render_frame(candles, observed_ms, frame_profile=self.config.frame_profile),
                                    reference_price=float(reference_price))
                except (ValueError, TypeError, KeyError, OverflowError):
                    failures += 1
                    if failures >= self.config.failure_limit:
                        raise RuntimeError("invalid_input_circuit_open")
                    continue
                failures = 0
                # No un-attributable portfolio reward is injected into a live observation.
                # Explicit offline research uses research.reward_for_decision instead.
                self._requests.put_nowait((frame, "none"))
                response = self._receive(self.config.inference_timeout_seconds)
                if self._stop.is_set():
                    break
                if self.config.paired_enabled:
                    self._accept_pair_result(frame, regime, response)
                    continue
                if response[0] != "result":
                    raise RuntimeError("inference_failed")
                _, neural, provenance, elapsed, checkpoint = response[:5]
                self._record_worker_memory(response[5] if len(response) > 5 else None)
                from src.services.live_quote_cache_v1 import get_last_quote
                current = get_last_quote("BTCUSDT", max_age_s=self.config.max_signal_age_seconds)
                signal = build_signal(self.config, frame, neural, regime=regime,
                                      decision_ms=int(time.time() * 1000), current_price=current.price if current else None,
                                      current_market_ms=int(current.received_at_s * 1000) if current else None,
                                      compute_seconds=elapsed, provenance=provenance)
                self.accept(signal)
                if checkpoint:
                    self._checkpoint_time = checkpoint["created_at"]
                    log.info("[STONKFLY_CHECKPOINT] strategy=%s sha256=%s", self.config.strategy_id, checkpoint["sha256"])
        except Exception as exc:
            if not self._stop.is_set():
                with self._lock:
                    self._metrics["stonkfly_worker_errors_total"] += 1
                # Neural errors may leave mutated state. No automatic retry/reuse.
                self.disable("worker_error:" + type(exc).__name__)
                log.error("[STONKFLY_ERROR] type=%s circuit=open", type(exc).__name__)
        finally:
            self._terminate_worker()
            for channel in (self._requests, self._responses):
                if channel is not None:
                    channel.cancel_join_thread()
                    channel.close()

    def _accept_pair_result(self, frame, regime: str, response) -> None:
        """Validate the complete pair before any result enters the shared router."""
        if (not self.config.paired_enabled
                or not isinstance(response, tuple) or len(response) != 5 or response[0] != "paired_result"
                or not isinstance(response[1], tuple) or len(response[1]) != 2):
            raise ValueError("invalid_paired_response")
        _, rows, elapsed, checkpoint, memory = response
        previous = self._last_provenance
        if (not isinstance(previous, dict) or type(previous.get("pair_sequence")) is not int
                or previous["pair_sequence"] < 0):
            raise ValueError("missing_paired_checkpoint_context")
        if (isinstance(elapsed, bool) or not isinstance(elapsed, (int, float))
                or not math.isfinite(elapsed) or elapsed < 0
                or not isinstance(checkpoint, dict)
                or re.fullmatch(r"[0-9a-f]{64}", str(checkpoint.get("sha256", ""))) is None
                or checkpoint.get("sha256") == previous.get("checkpoint_hash")
                or type(checkpoint.get("pair_sequence")) is not int
                or checkpoint["pair_sequence"] != previous["pair_sequence"] + 1
                or isinstance(checkpoint.get("created_at"), bool)
                or not isinstance(checkpoint.get("created_at"), (int, float))
                or not math.isfinite(checkpoint["created_at"]) or checkpoint["created_at"] <= 0):
            raise ValueError("invalid_paired_checkpoint_or_timing")
        from src.services.live_quote_cache_v1 import get_last_quote
        current = get_last_quote("BTCUSDT", max_age_s=self.config.max_signal_age_seconds)
        decision_ms = int(time.time() * 1000)
        signals = []
        pair_identity = None
        for config, row in zip(self._variant_configs, rows):
            if not isinstance(row, tuple) or len(row) != 4 or row[0] != config.variant:
                raise ValueError("invalid_paired_variant")
            _, neural, provenance, seconds = row
            expected = {**previous, "strategy_id": config.strategy_id, "config_signature": config.signature}
            if provenance != expected:
                raise ValueError("paired_checkpoint_chain_mismatch")
            signal = build_signal(
                config, frame, neural, regime=regime, decision_ms=decision_ms,
                current_price=current.price if current else None,
                current_market_ms=int(current.received_at_s * 1000) if current else None,
                compute_seconds=seconds, provenance=provenance)
            identity = tuple(signal.feature_snapshot[k] for k in (
                "source_hash", "model_hash", "dataset_hash", "checkpoint_hash", "pair_sequence"))
            if pair_identity is not None and pair_identity != identity:
                raise ValueError("paired_context_mismatch")
            pair_identity = identity
            signals.append(signal)
        self._record_worker_memory(memory)
        # The same market tick must never see only one member of this pair.
        # The evidence consumer shares this lock; the WS callback only enqueues.
        with self._evidence_lock:
            accepted = [self._accept(signal) if not self._stop.is_set() else False for signal in signals]
        with self._lock:
            if all(accepted):
                self._metrics["stonkfly_pairs_total"] += 1
            self._metrics["stonkfly_last_pair_compute_seconds"] = elapsed
            self._checkpoint_time = checkpoint["created_at"]
            self._last_provenance = {**previous, "checkpoint_hash": checkpoint["sha256"],
                                     "pair_sequence": checkpoint["pair_sequence"]}

    def accept(self, signal) -> bool:
        with self._evidence_lock:
            if self._stop.is_set():
                return False
            return self._accept(signal)

    def _accept(self, signal) -> bool:
        if self.config.paired_enabled and signal.strategy_id not in {
                config.strategy_id for config in self._variant_configs}:
            raise ValueError("unexpected_paired_source")
        from src.services.signal_router import evaluate_signal_for_paper_entry
        evaluation = evaluate_signal_for_paper_entry(
            signal, best_bid=signal.reference_price, best_ask=signal.reference_price,
            requested_notional=0.0, visible_top_notional=0.0, realized_volatility_bps=0.0,
            realized_volatility_bps_per_second=0.0, decision_latency_ms=0.0)
        if evaluation.admitted or evaluation.p0_strict_ev or evaluation.p0_readiness_eligible:
            raise RuntimeError("shadow_admission_invariant")
        if self._sink is None:
            self._recorder = self._make_recorder()
            self._sink = self._recorder.record_prediction
        try:
            inserted = self._sink(signal, evaluation)
        except Exception as exc:
            self._record_evidence_error(exc, "prediction_write")
            raise
        if inserted:
            if self._recorder is not None and not self._stop.is_set() and not signal.feature_snapshot["stale"]:
                # OBSERVE is a price trajectory, never a BUY or futures SHORT entry.
                # Prediction labels remain in shadow_strategy_predictions; offline
                # research must explicitly select spot or directional semantics.
                self._recorder.record_signal(
                    signal.signal_id, signal.symbol, "OBSERVE", signal.regime,
                    signal.generated_processing_time_ms, signal.feature_snapshot["decision_reference_price"],
                    features={"prediction_label": signal.side, "path_semantics": "price_trajectory",
                              "readiness_eligible": False, "strategy_id": signal.strategy_id},
                    feature_schema_version=3,
                    **({"source": signal.learning_source} if self.config.paired_enabled else {}))
            with self._lock:
                self._last_observation_ms = signal.generated_event_time_ms
                self._metrics.update(stonkfly_last_compute_seconds=signal.feature_snapshot["compute_seconds"],
                                     stonkfly_last_side=signal.side,
                                     stonkfly_difference_hz=signal.feature_snapshot["difference_hz"],
                                     stonkfly_gate_spikes=signal.feature_snapshot["gate_spikes"])
                self._metrics["stonkfly_signals_total"] += 1
                self._metrics["stonkfly_" + signal.side.lower() + "_total"] += 1
                if self.config.paired_enabled:
                    config = next(c for c in self._variant_configs if c.strategy_id == signal.strategy_id)
                    prefix = "stonkfly_" + config.variant + "_"
                    self._metrics[prefix + "signals_total"] += 1
                    self._metrics[prefix + "last_side"] = signal.side
                    for key in ("KC_spikes", "changed_edges", "mean_efficacy", "difference_hz", "gate_spikes"):
                        self._metrics[prefix + key] = signal.feature_snapshot.get(key)
            log.info("[STONKFLY_SIGNAL] strategy=%s decision=%s label=%s stale=%s", signal.strategy_id,
                     signal.signal_id, signal.side, signal.feature_snapshot["stale"])
        return inserted

    def on_market_tick(self, data) -> None:
        """Event-bus callback: bounded queue only; no database or model call."""
        if self._stop.is_set() or not isinstance(data, dict) or data.get("symbol") != "BTCUSDT":
            return
        import math
        price = data.get("price")
        if not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0:
            return
        item = ("BTCUSDT", price, int(time.time() * 1000), data.get("bid"), data.get("ask"))
        try:
            self._ticks.put_nowait(item)
        except queue.Full:
            self._tick_loss.set()
            with self._lock:
                self._metrics["stonkfly_path_ticks_dropped_total"] += 1

    def _record_ticks(self) -> None:
        failed = False
        try:
            while not self._stop.is_set() and not self._evidence_failed.is_set():
                try:
                    item = self._ticks.get(timeout=0.2)
                except queue.Empty:
                    continue
                if self._stop.is_set() or self._evidence_failed.is_set():
                    break
                with self._evidence_lock:
                    if self._stop.is_set() or self._evidence_failed.is_set():
                        break
                    if self._tick_loss.is_set():
                        self._tick_loss.clear()
                        self._recorder.mark_data_loss()
                    self._recorder.on_tick(*item)
        except Exception as exc:
            failed = True
            self._record_evidence_error(exc, "path_tick")
            self.disable("evidence_error:" + type(exc).__name__)
        finally:
            # Run flush away from the main shutdown/risk thread. Its join is bounded;
            # an interrupted SQLite transaction stays atomic and never becomes an
            # invented completed outcome. Partial paths retain their quality flag.
            with self._evidence_lock:
                try:
                    # FULL/IOERR/corruption are not retried via a shutdown flush.
                    # Existing durable predictions remain; incomplete paths stay
                    # incomplete rather than inventing a successful finalization.
                    if self._evidence_failed.is_set():
                        # Queued ticks are discarded; surviving paths cannot be "ok".
                        self._recorder.mark_data_loss()
                    if not failed and not self._evidence_failed.is_set():
                        if not self._ticks.empty() or self._tick_loss.is_set():
                            self._recorder.mark_data_loss()
                        self._recorder.flush_all(int(time.time() * 1000))
                except Exception as exc:
                    self._record_evidence_error(exc, "evidence_flush")
                finally:
                    self._recorder.close()

    def _record_evidence_error(self, exc: Exception, phase: str) -> None:
        """Bounded diagnostic identifiers only; no SQLite message, SQL or path."""
        code = getattr(exc, "sqlite_errorcode", None)
        if isinstance(code, bool) or not isinstance(code, int) or not 0 <= code < 2 ** 32:
            code = None
        name = getattr(exc, "sqlite_errorname", None)
        if not isinstance(name, str) or re.fullmatch(r"SQLITE_[A-Z0-9_]{1,64}", name) is None:
            name = None
        error_type = type(exc).__name__[:64]
        phase = phase if phase in ("prediction_write", "path_tick", "evidence_flush") else "unknown"
        self._evidence_failed.set()
        with self._lock:
            self._metrics.update(stonkfly_last_error_type=error_type, stonkfly_last_error_phase=phase,
                                 stonkfly_last_error_sqlite_code=code, stonkfly_last_error_sqlite_name=name,
                                 stonkfly_last_error_epoch=time.time())
            self._metrics["stonkfly_evidence_errors_total"] += 1
        log.error("[STONKFLY_ERROR] phase=%s type=%s sqlite_code=%s sqlite_name=%s",
                  phase, error_type, code, name)

    def disable(self, reason: str) -> None:
        with self._lock:
            self._metrics.update(stonkfly_enabled=False, stonkfly_status=reason[:500])
        self._stop.set()
        log.warning("[STONKFLY_DISABLED] reason=%s", reason[:500])

    def metrics(self) -> dict:
        with self._lock:
            result = dict(self._metrics)
            if self._recorder is not None:
                result["stonkfly_evidence_write_retries_total"] = self._recorder.write_retries_total
            result["stonkfly_queue_depth"] = self._pending.qsize()
            result["stonkfly_last_observation_age"] = (max(0, time.time() - self._last_observation_ms / 1000)
                                                       if self._last_observation_ms else None)
            result["stonkfly_checkpoint_age"] = (max(0, time.time() - self._checkpoint_time)
                                                  if self._checkpoint_time else None)
            result["stonkfly_worker_memory_sample_age"] = (
                max(0, time.monotonic() - self._last_worker_memory_sample)
                if self._last_worker_memory_sample is not None else None)
            result["stonkfly_host_memory_sample_age"] = (
                max(0, time.monotonic() - self._last_host_memory_check)
                if self._last_host_memory_check is not None else None)
            return result

    def _terminate_worker(self) -> None:
        # Retire ownership exactly once: a later atexit/stop must never signal
        # an old PID which the operating system may have reassigned.
        with self._termination_lock:
            process = self._process
            self._process = None
            if process is None:
                return
        import signal
        if os.name == "posix" and process.pid:
            # setsid makes PGID exactly the owned child PID. Never kill our own group.
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.join(timeout=1)
                # A compiler may survive its parent. Always sweep this owned group.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            except ProcessLookupError:
                pass  # child may have exited before setsid
        if process.is_alive():
            process.terminate()
            process.join(timeout=1)
        if process.is_alive():
            process.kill()
            process.join(timeout=1)

    def stop(self) -> None:
        with self._lock:
            self._metrics["stonkfly_enabled"] = False
        self._stop.set()
        # Every plastic observation has already committed its checkpoint. A pending
        # inference can be discarded; the previous committed checkpoint stays valid.
        self._terminate_worker()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)
        if self._evidence_thread and self._evidence_thread is not threading.current_thread():
            self._evidence_thread.join(timeout=1)


_runtime: StonkflyRuntime | None = None


def initialize() -> StonkflyRuntime:
    global _runtime
    if _runtime is not None:
        return _runtime
    try:
        _runtime = StonkflyRuntime(StonkflyConfig.from_env())
        from src.services.strategy_registry import get_default_registry
        registry = get_default_registry()
        for variant in ("frozen", "plastic"):
            variant_config = replace(_runtime.config, variant=variant, reward_mode="disabled")
            registry.register(replace(registration(variant_config), enabled=False))
        _runtime.start()
        if _runtime.metrics()["stonkfly_enabled"] and threading.current_thread() is threading.main_thread():
            import signal
            for signum in (signal.SIGTERM, signal.SIGINT):
                previous = signal.getsignal(signum)
                def stop_and_chain(received, frame, previous=previous):
                    shutdown()
                    if callable(previous):
                        return previous(received, frame)
                    if previous != signal.SIG_IGN:
                        raise SystemExit(128 + received)
                signal.signal(signum, stop_and_chain)
    except Exception as exc:
        if _runtime is not None:
            _runtime.stop()
        _runtime = StonkflyRuntime(StonkflyConfig())
        _runtime.disable("startup_error:" + type(exc).__name__)
    return _runtime


def offer_market(**kwargs) -> bool:
    return _runtime.offer(**kwargs) if _runtime is not None else False


def get_metrics() -> dict:
    return _runtime.metrics() if _runtime else StonkflyRuntime(StonkflyConfig()).metrics()


def shutdown() -> None:
    if _runtime is not None:
        _runtime.stop()
