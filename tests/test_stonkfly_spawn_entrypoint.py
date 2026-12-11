"""Spawn must not execute the canonical trading launcher a second time."""
from __future__ import annotations

import builtins
import os
from pathlib import Path
import runpy
import subprocess
import sys
from types import ModuleType

import pytest


LAUNCHER = Path(__file__).resolve().parents[1] / "start.py"


@pytest.mark.parametrize("module_name", ["__mp_main__", "start"])
def test_import_does_not_load_env_core_or_run_bootstrap(module_name, monkeypatch, capsys):
    real_import = builtins.__import__
    real_exists = Path.exists
    def guarded_import(name, *args, **kwargs):
        if name == "dotenv" or name == "bot2" or name.startswith(("bot2.", "src.")):
            pytest.fail("launcher imported configuration or trading core in worker: " + name)
        return real_import(name, *args, **kwargs)
    def exists(path):
        if path.name == ".env":
            pytest.fail("spawned launcher accessed .env")
        return real_exists(path)
    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(Path, "exists", exists)
    monkeypatch.setattr(os, "listdir", lambda *args: pytest.fail("spawned launcher listed runtime state"))
    old_path = sys.path[:]
    old_env = dict(os.environ)
    namespace = runpy.run_path(str(LAUNCHER), run_name=module_name)
    assert callable(namespace["run"])
    assert sys.path == old_path and dict(os.environ) == old_env
    assert capsys.readouterr() == ("", "")


def _startup_stubs(monkeypatch, events, *, reject_config=False):
    dotenv = ModuleType("dotenv")
    dotenv.load_dotenv = lambda path: events.append("dotenv")
    guard = ModuleType("src.services.trading_env_guard")
    class InvalidTradingEnvError(ValueError):
        pass
    guard.InvalidTradingEnvError = InvalidTradingEnvError
    def validate():
        events.append("guard")
        if reject_config:
            raise InvalidTradingEnvError("invalid fixture config")
    guard.validate_trading_env = validate
    core = ModuleType("bot2.main")
    core.main = lambda: events.append("main")
    monkeypatch.setitem(sys.modules, "dotenv", dotenv)
    monkeypatch.setitem(sys.modules, "src.services.trading_env_guard", guard)
    monkeypatch.setitem(sys.modules, "bot2.main", core)
    real_exists = Path.exists
    monkeypatch.setattr(Path, "exists", lambda path: True if path.name == ".env" else real_exists(path))
    monkeypatch.setattr(os, "listdir", lambda *args: [])
    monkeypatch.setattr(sys, "path", sys.path[:])
    return core


def test_direct_start_preserves_env_guard_then_single_core_start(monkeypatch, capsys):
    events = []
    _startup_stubs(monkeypatch, events)
    runpy.run_path(str(LAUNCHER), run_name="__main__")
    assert events == ["dotenv", "guard", "main"]
    assert capsys.readouterr().out.count("[START] STARTING MAIN...") == 1


def test_invalid_startup_config_exits_before_core(monkeypatch, capsys):
    events = []
    _startup_stubs(monkeypatch, events, reject_config=True)
    with pytest.raises(SystemExit) as result:
        runpy.run_path(str(LAUNCHER), run_name="__main__")
    assert result.value.code == 3
    assert events == ["dotenv", "guard"]
    assert "[FATAL]" in capsys.readouterr().out


def test_existing_core_exception_reporting_is_preserved(monkeypatch, capsys):
    events = []
    core = _startup_stubs(monkeypatch, events)
    def fail():
        raise RuntimeError("fixture startup failure")
    core.main = fail
    runpy.run_path(str(LAUNCHER), run_name="__main__")
    output = capsys.readouterr()
    assert events == ["dotenv", "guard"]
    assert "[ERROR] CRASH DETECTED:" in output.out
    assert "RuntimeError: fixture startup failure" in output.err


def test_real_spawn_reimports_start_without_restarting_bot():
    # Exercise CPython's actual spawn bootstrap against the same start.py used
    # by systemd. The target is a harmless built-in: no strategy/model fixture.
    code = "\n".join([
        "import multiprocessing, sys",
        "sys.modules['__main__'].__file__ = sys.argv[1]",
        "process = multiprocessing.get_context('spawn').Process(target=print, args=('SPAWN_ONLY_OK',))",
        "process.start()",
        "process.join(10)",
        "alive = process.is_alive()",
        "if alive: process.terminate(); process.join(2)",
        "sys.exit(99 if alive else process.exitcode)",
    ])
    completed = subprocess.run([sys.executable, "-B", "-c", code, str(LAUNCHER)],
                               capture_output=True, text=True, timeout=20, check=False)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "SPAWN_ONLY_OK"
    assert completed.stderr == ""
