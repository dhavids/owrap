"""
The daemon pid file alone isn't a reliable mutual-exclusion guard --
`flock` isn't trustworthy on every filesystem, so two near-simultaneous
spawns can both "win" and leave an orphan running forever. The daemon
registry (daemons.json) is the actual source of truth `_kill_other_daemons`
uses to find and clean up every spawned daemon, not just the one the pid
file happens to name -- confirming it actually prunes dead entries and
kills live ones needs a real run, not a read of the code.
"""
import json
import os
import subprocess
import sys
import time

import pytest


from owrap.kind.run import daemon as daemon_module


def _spawn_sleeper():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    return proc


def test_register_and_list_round_trips(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon_module, "DAEMON_LOCK_FILE", tmp_path / "daemon.lock")
    monkeypatch.setattr(daemon_module, "DAEMON_PID_FILE", tmp_path / "daemon.pid")
    monkeypatch.setattr(daemon_module, "DAEMON_REGISTRY_FILE", tmp_path / "daemons.json")

    daemon_module._register_daemon(os.getpid())

    assert daemon_module._registered_daemon_pids() == [os.getpid()]


def test_registered_daemon_pids_prunes_dead_entries(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon_module, "DAEMON_LOCK_FILE", tmp_path / "daemon.lock")
    monkeypatch.setattr(daemon_module, "DAEMON_PID_FILE", tmp_path / "daemon.pid")
    registry_file = tmp_path / "daemons.json"
    monkeypatch.setattr(daemon_module, "DAEMON_REGISTRY_FILE", registry_file)

    proc = _spawn_sleeper()
    daemon_module._register_daemon(proc.pid)
    # Never a real pid
    daemon_module._register_daemon(999999999)

    alive = daemon_module._registered_daemon_pids()

    assert alive == [proc.pid]
    assert "999999999" not in daemon_module._read_registry()
    proc.terminate()
    proc.wait(timeout=5)


@pytest.mark.slow
def test_kill_other_daemons_kills_everyone_but_keep_pid(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon_module, "DAEMON_LOCK_FILE", tmp_path / "daemon.lock")
    monkeypatch.setattr(daemon_module, "DAEMON_PID_FILE", tmp_path / "daemon.pid")
    monkeypatch.setattr(daemon_module, "DAEMON_REGISTRY_FILE", tmp_path / "daemons.json")

    stray1, stray2 = _spawn_sleeper(), _spawn_sleeper()
    daemon_module._register_daemon(stray1.pid)
    daemon_module._register_daemon(stray2.pid)
    daemon_module._register_daemon(os.getpid())

    daemon_module._kill_other_daemons(keep_pid=os.getpid())

    # Reap first -- an unreaped child looks alive to os.kill(pid, 0).
    stray1.wait(timeout=5)
    stray2.wait(timeout=5)
    assert daemon_module._registered_daemon_pids() == [os.getpid()]


def test_unregister_daemon_removes_only_its_own_entry(monkeypatch, tmp_path):
    monkeypatch.setattr(daemon_module, "DAEMON_LOCK_FILE", tmp_path / "daemon.lock")
    monkeypatch.setattr(daemon_module, "DAEMON_PID_FILE", tmp_path / "daemon.pid")
    monkeypatch.setattr(daemon_module, "DAEMON_REGISTRY_FILE", tmp_path / "daemons.json")

    daemon_module._register_daemon(os.getpid())
    daemon_module._register_daemon(12345)

    daemon_module._unregister_daemon(os.getpid())

    registry = daemon_module._read_registry()
    assert str(os.getpid()) not in registry
    assert "12345" in registry


def test_death_details_use_the_last_tick_of_that_daemon(monkeypatch, tmp_path):
    state = tmp_path / "daemon.state"
    monkeypatch.setattr(daemon_module, "DAEMON_STATE_FILE", state)
    state.write_text(json.dumps({
        "pid": 42, "tick_ts": 1000.0, "ppid": 1, "running": ["ctx"],
    }))
    monkeypatch.setattr(daemon_module.time, "time", lambda: 1030.0)

    details = daemon_module._death_details(42, 400.0)
    other = daemon_module._death_details(7, 400.0)

    assert (details["lived_s"], details["gone_for_s"]) == (600, 30)
    assert details["running"] == ["ctx"]
    assert other["tick"] is False and "gone_for_s" not in other


def test_stop_lets_the_daemon_unregister_before_it_is_killed(monkeypatch, tmp_path):
    lock = tmp_path / "daemon.lock"
    pid_file = tmp_path / "daemon.pid"
    for name, value in (("DAEMON_LOCK_FILE", lock), ("DAEMON_PID_FILE", pid_file)):
        monkeypatch.setattr(daemon_module, name, value)
    code = (
        "import signal, sys, time\n"
        "from owrap.utils.io.filelock import file_lock\n"
        "def stop(*_):\n"
        f"    with file_lock({str(lock)!r}):\n"
        "        sys.exit(0)\n"
        "signal.signal(signal.SIGTERM, stop)\n"
        "print('up', flush=True)\n"
        "time.sleep(30)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
        cwd=str(daemon_module.OWRAP_ROOT),
    )
    proc.stdout.readline()
    pid_file.write_text(str(proc.pid))

    daemon_module.Daemon()._stop_process(timeout=3.0)

    assert proc.wait(timeout=5) == 0
