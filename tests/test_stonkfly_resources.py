"""Resource protection tests; no installed neural model or network is used."""
from __future__ import annotations

import json
import queue
from types import SimpleNamespace

import pytest

from src.services.stonkfly.config import StonkflyConfig
from src.services.stonkfly import runtime as module


GIB = 1024 ** 3
RESERVE = int(0.75 * GIB)


def test_proc_memory_reads_actual_kib_fields_without_unrelated_details(tmp_path):
    status = tmp_path / "status"
    status.write_text("Name:\tprivate-process-name\nVmRSS:\t123 kB\nVmHWM:\t456 kB\nVmSize:\t789 kB\n")
    assert module._proc_memory_fields(str(status), ("VmRSS", "VmHWM", "VmSize")) == {
        "VmRSS": 123 * 1024, "VmHWM": 456 * 1024, "VmSize": 789 * 1024}


@pytest.mark.parametrize("raw", ["-1 kB", "nan kB", "inf kB", "1 MB", "1.2 kB", "9007199254740992 kB", ""])
def test_proc_missing_or_invalid_values_are_unknown(tmp_path, raw):
    status = tmp_path / "status"
    status.write_text("VmRSS: " + raw + "\n")
    assert module._proc_memory_fields(str(status), ("VmRSS", "VmHWM")) == {"VmRSS": None, "VmHWM": None}


def test_proc_unreadable_fields_are_unknown(tmp_path):
    assert module._proc_memory_fields(str(tmp_path / "absent"), ("MemAvailable",)) == {"MemAvailable": None}


def test_worker_and_host_probes_use_distinct_proc_sources(monkeypatch):
    calls = []
    def read(path, fields):
        calls.append((path, fields))
        return {"VmRSS": 100, "VmHWM": 200, "VmSize": 300, "MemAvailable": 400}
    monkeypatch.setattr(module, "_proc_memory_fields", read)
    assert module.worker_memory_sample() == {"rss_bytes": 100, "hwm_bytes": 200, "virtual_bytes": 300}
    assert module.host_available_memory_bytes() == 400
    assert calls == [("/proc/self/status", ("VmRSS", "VmHWM", "VmSize")),
                     ("/proc/meminfo", ("MemAvailable",))]


def test_worker_ready_and_result_report_memory_after_checkpoint(monkeypatch):
    samples = iter([{"rss_bytes": 100, "hwm_bytes": 200, "virtual_bytes": 300},
                    {"rss_bytes": 110, "hwm_bytes": 250, "virtual_bytes": 350}])
    calls = []
    class Backend:
        provenance = {"checkpoint_hash": "before"}
        def __init__(self, *args):
            calls.append("init")
        def observe(self, rgb, reinforcement):
            assert rgb == b"frame" and reinforcement == "none"
            calls.append("observe")
            return {"left_hz": 1, "right_hz": 2, "difference_hz": 1, "gate_spikes": 0}
        def checkpoint(self):
            calls.append("checkpoint")
            return {"sha256": "after", "created_at": 1000}
    def sample():
        calls.append("sample")
        return next(samples)
    # Do not change process limits, priority or install a permanent audit hook in pytest.
    monkeypatch.setattr(module, "os", SimpleNamespace(name="nt", environ={"TRADING_MODE": "paper_train"}))
    monkeypatch.setattr("sys.addaudithook", lambda hook: None)
    monkeypatch.setattr(module, "UpstreamBackend", Backend)
    monkeypatch.setattr(module, "worker_memory_sample", sample)
    monotonic = iter([10.0, 12.5])
    monkeypatch.setattr(module.time, "monotonic", lambda: next(monotonic))
    requests, responses = queue.Queue(), queue.Queue()
    requests.put((SimpleNamespace(rgb=b"frame"), "none"))
    requests.put(None)
    module._worker(StonkflyConfig(), "source", requests, responses)
    ready, result = responses.get_nowait(), responses.get_nowait()
    assert ready == ("ready", {"checkpoint_hash": "before"},
                     {"rss_bytes": 100, "hwm_bytes": 200, "virtual_bytes": 300})
    assert result[0] == "result" and result[2] == {"checkpoint_hash": "before"}
    assert result[3] == 2.5 and result[4]["sha256"] == "after"
    assert result[5] == {"rss_bytes": 110, "hwm_bytes": 250, "virtual_bytes": 350}
    assert calls == ["init", "sample", "observe", "checkpoint", "sample", "checkpoint"]


def test_metrics_have_only_bounded_resource_scalars_or_none(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    runtime = module.StonkflyRuntime(StonkflyConfig())
    runtime._record_worker_memory({"rss_bytes": 100, "hwm_bytes": float("nan"),
                                   "virtual_bytes": 2 ** 1000, "raw_array": [42]})
    clock[0] += 2
    metrics = runtime.metrics()
    assert metrics["stonkfly_worker_rss_bytes"] == 100
    assert metrics["stonkfly_worker_hwm_bytes"] is None
    assert metrics["stonkfly_worker_virtual_bytes"] is None
    assert metrics["stonkfly_worker_memory_sample_age"] == 2
    assert "raw_array" not in json.dumps(metrics, allow_nan=False)
    assert len(json.dumps(metrics)) < 4096
    runtime._record_worker_memory(None)  # old response fixtures have no resource reading
    assert runtime.metrics()["stonkfly_worker_rss_bytes"] is None
    assert runtime.metrics()["stonkfly_worker_memory_sample_age"] is None


def test_disabled_runtime_does_not_probe_host_or_create_worker():
    runtime = module.StonkflyRuntime(StonkflyConfig(),
                                    host_memory_probe=lambda: pytest.fail("disabled memory probe"))
    runtime.start()
    runtime._check_host_memory()
    assert runtime._process is None
    assert runtime.metrics()["stonkfly_host_available_bytes"] is None


def test_host_reserve_checks_are_rate_limited_and_allow_exact_reserve(monkeypatch):
    clock, calls = [0.0], []
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    runtime = module.StonkflyRuntime(StonkflyConfig(enabled=True),
                                    host_memory_probe=lambda: calls.append(clock[0]) or RESERVE)
    runtime._check_host_memory()
    for i in range(1, 10):
        clock[0] = i / 10
        runtime._check_host_memory()
    assert calls == [0.0] and not runtime._stop.is_set()
    assert runtime.metrics()["stonkfly_host_memory_sample_age"] == pytest.approx(0.9)
    clock[0] = 1.0
    runtime._check_host_memory()
    assert calls == [0.0, 1.0]
    assert runtime.metrics()["stonkfly_host_available_bytes"] == RESERVE
    assert runtime.metrics()["stonkfly_host_memory_reserve_bytes"] == RESERVE


@pytest.mark.parametrize("available,reason", [
    (RESERVE - 1, "resource_host_memory_reserve"), (0, "resource_host_memory_reserve"),
    (None, "resource_probe_unavailable"), (float("nan"), "resource_probe_unavailable"),
    (float("inf"), "resource_probe_unavailable"), (-1, "resource_probe_unavailable"),
    (True, "resource_probe_unavailable"), ("42", "resource_probe_unavailable"),
])
def test_missing_or_low_memory_rejects_even_an_already_queued_result(available, reason):
    runtime = module.StonkflyRuntime(StonkflyConfig(enabled=True), host_memory_probe=lambda: available)
    runtime._metrics["stonkfly_enabled"] = True
    runtime._responses = queue.Queue()
    runtime._responses.put(("result", {}, {}, 1, None))
    with pytest.raises(RuntimeError, match=reason):
        runtime._receive(1)
    assert runtime._responses.qsize() == 1
    assert runtime._stop.is_set()
    assert runtime.metrics()["stonkfly_enabled"] is False
    assert runtime.metrics()["stonkfly_status"] == reason
    assert runtime.metrics()["stonkfly_signals_total"] == 0
    assert runtime.metrics()["stonkfly_resource_guard_trips_total"] == 1
    json.dumps(runtime.metrics(), allow_nan=False)


def test_probe_exception_opens_circuit_before_spawning_worker(monkeypatch):
    def probe():
        raise OSError("sensitive dependency path")
    monkeypatch.setattr(module.multiprocessing, "get_context", lambda *a: pytest.fail("must not spawn"))
    runtime = module.StonkflyRuntime(StonkflyConfig(enabled=True), host_memory_probe=probe)
    runtime._run()
    assert runtime._process is None and runtime._stop.is_set()
    assert runtime.metrics()["stonkfly_status"] == "resource_probe_unavailable"
    assert "sensitive" not in json.dumps(runtime.metrics())


class Channel(queue.Queue):
    def __init__(self, *, on_get=None):
        super().__init__(maxsize=1)
        self.on_get = on_get
        self.closed = False
        self.join_cancelled = False
    def get(self, *args, **kwargs):
        if self.on_get:
            self.on_get()
        return super().get(*args, **kwargs)
    def cancel_join_thread(self):
        self.join_cancelled = True
    def close(self):
        self.closed = True


class Process:
    pid = None
    def __init__(self):
        self.alive = False
        self.terminations = 0
    def start(self):
        self.alive = True
    def is_alive(self):
        return self.alive
    def terminate(self):
        self.terminations += 1
        self.alive = False
    def kill(self):
        pytest.fail("terminated fixture worker must not be killed again")
    def join(self, *, timeout):
        assert timeout <= 1


@pytest.mark.parametrize("phase", ["inference", "idle"])
@pytest.mark.parametrize("legacy_ready", [False, True])
def test_memory_drop_stops_owned_worker_and_closes_queues(monkeypatch, phase, legacy_ready):
    clock, available = [0.0], [2 * GIB]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(module.time, "time", lambda: 1000.0)
    runtime = module.StonkflyRuntime(StonkflyConfig(enabled=True), host_memory_probe=lambda: available[0])
    runtime._metrics["stonkfly_enabled"] = True
    process = Process()
    requests, responses = Channel(), Channel()
    ready = ("ready", {"checkpoint_hash": "same"})
    if not legacy_ready:
        ready += ({"rss_bytes": 100, "hwm_bytes": 200, "virtual_bytes": 300},)
    responses.put(ready)
    channels = iter([requests, responses])
    context = SimpleNamespace(Queue=lambda **kw: next(channels), Process=lambda **kw: process)
    monkeypatch.setattr(module.multiprocessing, "get_context", lambda method: context)
    monkeypatch.setattr(module, "source_signature", lambda: "source")
    monkeypatch.setattr(runtime, "accept", lambda signal: pytest.fail("must not accept after reserve drop"))
    def drop_memory():
        clock[0] += 1.1
        available[0] = RESERVE - 1
    if phase == "idle":
        def idle_get(**kwargs):
            drop_memory()
            raise queue.Empty
        runtime._pending = SimpleNamespace(get=idle_get, qsize=lambda: 0)
    else:
        runtime._pending.put((({"open_time": 820000, "close": 98},
                               {"open_time": 880000, "close": 99},
                               {"open_time": 940000, "close": 100}), "SIDEWAYS", 1000000, 100))
        original_get = responses.get
        gets = []
        def get_response(**kwargs):
            if gets:
                drop_memory()
                return ("result", {}, {}, 1.1, None, {"rss_bytes": 999})
            gets.append(1)
            return original_get(**kwargs)
        responses.get = get_response
    runtime._run()
    assert runtime._process is None and process.terminations == 1
    assert runtime._stop.is_set() and not runtime.metrics()["stonkfly_enabled"]
    assert runtime.metrics()["stonkfly_status"] == "resource_host_memory_reserve"
    assert runtime.metrics()["stonkfly_host_available_bytes"] == RESERVE - 1
    assert runtime.metrics()["stonkfly_worker_rss_bytes"] == (None if legacy_ready else 100)
    assert runtime.metrics()["stonkfly_signals_total"] == 0
    assert requests.closed and responses.closed and requests.join_cancelled and responses.join_cancelled
    assert requests.qsize() == (1 if phase == "inference" else 0)
    runtime.stop()
    assert process.terminations == 1


@pytest.mark.parametrize("legacy_result", [False, True])
@pytest.mark.parametrize("elapsed", [0.2, 11.0])
def test_result_memory_protocol_keeps_compute_and_stale_semantics(monkeypatch, legacy_result, elapsed):
    clock = [0.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(module.time, "time", lambda: 1000.0 + clock[0])
    config = StonkflyConfig(enabled=True)
    runtime = module.StonkflyRuntime(config, host_memory_probe=lambda: 2 * GIB)
    runtime._metrics["stonkfly_enabled"] = True
    provenance = {key: "a" * 64 for key in ("source_hash", "model_hash", "dataset_hash", "checkpoint_hash")}
    provenance.update(config_signature=config.signature, connectome_version="MaleCNS v1.0")
    replies = iter([
        ("ready", provenance, {"rss_bytes": 100, "hwm_bytes": 200, "virtual_bytes": 300}),
        ("result", {"left_hz": 0, "right_hz": 5, "difference_hz": 5, "gate_spikes": 1},
         provenance, elapsed, {"created_at": 1000.0, "sha256": "b" * 64})
        + (() if legacy_result else ({"rss_bytes": 110, "hwm_bytes": 250, "virtual_bytes": 350},)),
    ])
    process = Process()
    requests, responses = Channel(), Channel()
    def receive(**kwargs):
        reply = next(replies)
        if reply[0] == "result":
            clock[0] = elapsed
        return reply
    responses.get = receive
    channels = iter([requests, responses])
    context = SimpleNamespace(Queue=lambda **kw: next(channels), Process=lambda **kw: process)
    monkeypatch.setattr(module.multiprocessing, "get_context", lambda method: context)
    monkeypatch.setattr(module, "source_signature", lambda: "source")
    monkeypatch.setattr("src.services.live_quote_cache_v1.get_last_quote",
                        lambda *a, **kw: SimpleNamespace(price=100, received_at_s=1000.0 + clock[0]))
    accepted = []
    def capture(signal):
        accepted.append(signal)
        runtime._stop.set()
        return True
    monkeypatch.setattr(runtime, "accept", capture)
    runtime._pending.put((({"open_time": 820000, "close": 98},
                           {"open_time": 880000, "close": 99},
                           {"open_time": 940000, "close": 100}), "SIDEWAYS", 1000000, 100))
    runtime._run()
    assert len(accepted) == 1
    signal = accepted[0]
    assert signal.feature_snapshot["compute_seconds"] == elapsed
    assert signal.feature_snapshot["stale"] is (elapsed > config.max_signal_age_seconds)
    assert signal.shadow_only and signal.evidence_only
    assert runtime.metrics()["stonkfly_worker_rss_bytes"] == (None if legacy_result else 110)
    assert runtime.metrics()["stonkfly_worker_hwm_bytes"] == (None if legacy_result else 250)
    assert runtime.metrics()["stonkfly_worker_virtual_bytes"] == (None if legacy_result else 350)
    assert runtime.metrics()["stonkfly_checkpoint_age"] == pytest.approx(elapsed)
    assert runtime._process is None and process.terminations == 1
