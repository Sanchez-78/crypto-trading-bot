"""E2 memory stop rule (Codex decision 2026-12-10 after run 4): only oom/oom_kill growth or
anon+kernel+shmem+file_dirty+file_writeback > 448 MiB stops; `max` growth is recorded. Fake cgroup files in
tmp_path only; no real cgroup, service or runtime DB is touched."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "research"))
import pdj_e2 as e2  # noqa: E402

MIB = 1024 * 1024


def _write(cg, events=(0, 0, 0), parts=None, extra_stat=""):
    mx, oom, kill = events
    (cg / "memory.events").write_text("low 0\nhigh 0\nmax %d\noom %d\noom_kill %d\noom_group_kill 0\n" % (mx, oom, kill))
    parts = parts if parts is not None else {"anon": 10 * MIB, "kernel": 0, "shmem": 0, "file_dirty": 0,
                                             "file_writeback": 0}
    body = "".join("%s %s\n" % (k, v) for k, v in parts.items())
    (cg / "memory.stat").write_text("file 999999999999\n" + body + extra_stat)


def _orch(cg):
    o = e2.Orchestrator.__new__(e2.Orchestrator)
    o.cg = e2.TestCgroup.__new__(e2.TestCgroup)
    o.cg.path = str(cg)
    o.mem0, o.mem_last, o.mem_max_s, o.current_step = {"max": 0, "oom": 0, "oom_kill": 0}, {}, None, "capture"
    return o


def _parts(total):
    return {"anon": total, "kernel": 0, "shmem": 0, "file_dirty": 0, "file_writeback": 0}


def test_max_growth_alone_is_recorded_not_a_stop(tmp_path):
    _write(tmp_path, events=(5, 0, 0))
    o = _orch(tmp_path)
    o.check_memory()
    assert o.memory_report()["events_delta"] == {"max": 5, "oom": 0, "oom_kill": 0}


@pytest.mark.parametrize("events,key", [((0, 1, 0), "oom"), ((0, 0, 1), "oom_kill")])
def test_each_oom_counter_growth_stops(tmp_path, events, key):
    _write(tmp_path, events=events)
    with pytest.raises(e2.Fail, match="memory_limit_event:%s$" % key):
        _orch(tmp_path).check_memory()


def test_exactly_448_mib_passes_one_byte_more_stops(tmp_path):
    split = {"anon": 200 * MIB, "kernel": 100 * MIB, "shmem": 100 * MIB, "file_dirty": 40 * MIB,
             "file_writeback": 8 * MIB}
    assert sum(split.values()) == e2.MEM_UNRECLAIMABLE_MAX
    _write(tmp_path, parts=split)
    o = _orch(tmp_path)
    o.check_memory()
    assert o.mem_max_s == {"S": 448 * MIB, "parts": split, "step": "capture"}
    split["file_writeback"] += 1
    _write(tmp_path, parts=split)
    with pytest.raises(e2.Fail, match="memory_unreclaimable_over_448MiB:%d" % (448 * MIB + 1)):
        o.check_memory()
    assert o.memory_report()["highest_unreclaimable"]["S"] == 448 * MIB + 1   # kept for the report


def test_page_cache_is_not_counted(tmp_path):
    _write(tmp_path, events=(1, 0, 0), parts=_parts(100 * MIB), extra_stat="file 536870912\nactive_file 400000000\n")
    _orch(tmp_path).check_memory()


@pytest.mark.parametrize("parts,extra", [
    ({"anon": 1, "kernel": 1, "shmem": 1, "file_dirty": 1}, ""),            # file_writeback missing
    ({**_parts(1), "kernel": "-1"}, ""),
    ({**_parts(1), "shmem": "1.5"}, ""),
    ({**_parts(1), "file_dirty": "x"}, ""),
])
def test_bad_memory_stat_fails_during_run_and_is_not_run_before(tmp_path, parts, extra):
    _write(tmp_path, parts=parts, extra_stat=extra)
    with pytest.raises(e2.Fail, match="memory_stat_unreadable"):
        _orch(tmp_path).check_memory()
    with pytest.raises(e2.NotRun, match="memory_stat_unreadable"):
        _orch(tmp_path).check_memory(e2.NotRun)


def test_missing_files_fail(tmp_path):
    _write(tmp_path)
    os.remove(tmp_path / "memory.stat")
    with pytest.raises(e2.Fail, match="memory_stat_unreadable"):
        _orch(tmp_path).check_memory()
    _write(tmp_path)
    os.remove(tmp_path / "memory.events")
    with pytest.raises(e2.Fail, match="memory_events_unreadable"):
        _orch(tmp_path).check_memory()


@pytest.mark.parametrize("events", [(-1, 0, 0), (0, -1, 0), (0, 0, -1)])
def test_negative_event_counter_is_bad_data(tmp_path, events):
    _write(tmp_path, events=events)
    with pytest.raises(e2.Fail, match="memory_events_unreadable"):
        _orch(tmp_path).check_memory()
    with pytest.raises(e2.NotRun, match="memory_events_unreadable"):
        _orch(tmp_path).check_memory(e2.NotRun)


def test_oom_growth_is_kept_when_memory_stat_fails_too(tmp_path):
    _write(tmp_path, events=(0, 1, 0), parts={"anon": 1})
    o = _orch(tmp_path)
    for unreadable in (e2.Fail, e2.NotRun):          # the OOM stop is a Fail even in the pre-load check
        with pytest.raises(e2.Fail, match="^memory_limit_event:oom;memory_stat_unreadable"):
            o.check_memory(unreadable)
    assert o.memory_report()["events_delta"]["oom"] == 1


def test_valid_sample_over_a_stop_rule_in_pre_load_check_is_e2_fail(tmp_path):
    _write(tmp_path, events=(0, 0, 1))
    with pytest.raises(e2.Fail, match="memory_limit_event:oom_kill$") as ei:
        _orch(tmp_path).check_memory(e2.NotRun)
    assert not isinstance(ei.value, e2.NotRun)
    _write(tmp_path, parts=_parts(448 * MIB + 1))
    with pytest.raises(e2.Fail, match="memory_unreclaimable_over_448MiB"):
        _orch(tmp_path).check_memory(e2.NotRun)


def test_highest_s_tracks_step(tmp_path):
    o = _orch(tmp_path)
    _write(tmp_path, parts=_parts(300 * MIB))
    o.check_memory()
    o.current_step = "replay"
    _write(tmp_path, parts=_parts(200 * MIB))
    o.check_memory()
    assert o.mem_max_s["step"] == "capture" and o.mem_max_s["S"] == 300 * MIB
