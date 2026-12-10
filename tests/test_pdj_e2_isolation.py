"""E2 replay isolation after run 5 (Codex decision 2026-12-10): /opt is a bind of the run's own empty
<run dir>/opt_sandbox; every other mount except the run dir must be read-only. Synthetic mountinfo only;
no real mount, service or runtime DB is touched."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts", "research"))
import pdj_e2_replay as rp  # noqa: E402

D = "/tmp/pdj_e2_ab/work/run_off_x1"


def _line(mid, dev, root, mp, opts, fstype="ext4"):
    return "%d 1 %s %s %s %s master:1 - %s /dev/sda1 rw" % (mid, dev, root, mp, opts, fstype)


def _good():
    return [
        _line(30, "8:1", "/", "/", "ro,relatime"),
        _line(31, "0:22", "/", "/proc", "ro,nosuid,nodev,noexec", "proc"),
        _line(32, "0:40", "/", "/run/systemd", "ro,relatime", "tmpfs"),
        _line(33, "8:1", D, D, "rw,relatime"),
        _line(34, "8:1", D + "/opt_sandbox", "/opt", "rw,relatime"),
    ]


def test_correct_bind_is_accepted():
    rp.check_mountinfo(_good(), D)


@pytest.mark.parametrize("bad, reason", [
    (_line(35, "8:2", "/", "/home", "rw,relatime"), "isolation_rw_mounts"),
    (_line(35, "0:22", "/", "/proc", "rw,nosuid", "proc"), "isolation_rw_mounts"),
], ids=["foreign_rw", "rw_proc"])
def test_foreign_rw_mount_aborts(bad, reason):
    with pytest.raises(rp.Abort, match=reason):
        rp.check_mountinfo(_good() + [bad], D)


def _with_opt(line):
    return _good()[:4] + [line]


@pytest.mark.parametrize("opt, reason", [
    (_line(34, "8:2", D + "/opt_sandbox", "/opt", "rw,relatime"), "isolation_opt_device"),
    (_line(34, "8:1", "/opt", "/opt", "rw,relatime"), "isolation_opt_root"),
    (_line(34, "8:1", D, "/opt", "rw,relatime"), "isolation_opt_root"),
    (_line(34, "8:1", D + "/opt_sandbox/x", "/opt", "rw,relatime"), "isolation_opt_root"),
    (_line(34, "0:41", "/", "/opt", "rw,relatime", "tmpfs"), "isolation_opt_device"),
    (_line(34, "8:1", D + "/opt_sandbox", "/opt", "ro,relatime"), "isolation_sandbox_not_rw"),
], ids=["other_device", "host_opt_root", "run_dir_root", "sub_root", "tmpfs", "opt_ro"])
def test_wrong_opt_aborts(opt, reason):
    with pytest.raises(rp.Abort, match=reason):
        rp.check_mountinfo(_with_opt(opt), D)


def test_missing_opt_aborts():
    with pytest.raises(rp.Abort, match="isolation_mount_ambiguous"):
        rp.check_mountinfo(_good()[:4], D)


def test_duplicate_opt_or_run_dir_aborts():
    with pytest.raises(rp.Abort, match="isolation_mount_ambiguous"):
        rp.check_mountinfo(_good() + [_good()[4]], D)
    with pytest.raises(rp.Abort, match="isolation_mount_ambiguous"):
        rp.check_mountinfo(_good() + [_good()[3]], D)


def test_run_dir_ro_aborts():
    lines = _good()
    lines[3] = _line(33, "8:1", D, D, "ro,relatime")
    with pytest.raises(rp.Abort, match="isolation_sandbox_not_rw"):
        rp.check_mountinfo(lines, D)


@pytest.mark.parametrize("bad", [
    "garbage",
    "35 1 8:2 / /home ro",                                     # truncated after the options field
    "35 1 8:2 / /home ro,relatime master:1 ext4 /dev/sda2 rw",  # no "-" separator
    "35 1 8:2 / /home ro,relatime - ext4 /dev/sda2",            # missing super options
    "35 1 8:2 / /home ro,relatime - ext4 /dev/sda2 rw extra",   # extra field after the separator
], ids=["one_word", "truncated_ro", "no_separator", "short_tail", "long_tail"])
def test_unparsable_line_aborts(bad):
    with pytest.raises(rp.Abort, match="isolation_mountinfo_unparsable"):
        rp.check_mountinfo(_good() + [bad], D)


@pytest.mark.parametrize("opts", ["relatime", "ro,rw,relatime"], ids=["no_mode", "both_modes"])
def test_unclear_mount_mode_aborts(opts):
    with pytest.raises(rp.Abort, match="isolation_mount_mode_unclear"):
        rp.check_mountinfo(_good() + [_line(35, "8:2", "/", "/home", opts)], D)


def test_opt_files_never_raises_and_records_errors(tmp_path, monkeypatch):
    (tmp_path / "a").write_bytes(b"xy")
    (tmp_path / "gone").write_bytes(b"z")
    real = os.lstat

    def flaky(p, *a, **k):
        if str(p).endswith("gone"):
            raise FileNotFoundError(p)
        return real(p, *a, **k)
    monkeypatch.setattr(rp.os, "lstat", flaky)
    res = rp.opt_files(str(tmp_path))
    assert ["a", 2] in res["files"]
    assert res["errors"] == ["gone:FileNotFoundError"]


def test_opt_files_walk_failure_is_recorded(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(rp.os, "walk", boom)
    assert rp.opt_files("/nonexistent") == {"count": 0, "files": [], "errors": ["inventory:RuntimeError"]}


def test_opt_files_lists_relative_paths(tmp_path):
    (tmp_path / "cryptomaster" / "runtime").mkdir(parents=True)
    (tmp_path / "cryptomaster" / "runtime" / "learning.db").write_bytes(b"x" * 7)
    res = rp.opt_files(str(tmp_path))
    assert res == {"count": 1, "files": [[os.path.join("cryptomaster", "runtime", "learning.db"), 7]], "errors": []}


def test_isolate_script_binds_sandbox_and_keeps_it_out_of_ro_loop():
    import pdj_e2 as e2
    s = e2.ISOLATE
    assert 'mkdir "$D/opt_sandbox"' in s
    assert 'mount --bind "$D/opt_sandbox" /opt' in s
    assert "tmpfs /opt" not in s
    assert '[ "$m" = "/opt" ]' in s
    assert s.index('mount --bind "$D" "$D"') < s.index('mount --bind "$D/opt_sandbox" /opt') < s.index("for m in")
