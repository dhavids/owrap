import json
import time
from unittest.mock import MagicMock

import pytest

pytestmark = pytest.mark.runner


@pytest.mark.slow
def test_watchdog_notifies_stall_on_no_growth(tmp_path):
    from owrap.utils.dispatch.watchdog import Watchdog

    log_file = tmp_path / "test.log"
    log_file.write_text("initial")

    notify_calls = []
    kill_mock = MagicMock()

    wd = Watchdog(log_file, "test", None, None, kill_mock,
                  kill_after_s=10, stall_s=0.05, poll_s=0.02,
                  notify_callback=lambda s: notify_calls.append(s))
    wd.start()
    time.sleep(0.25)
    wd.stop()

    assert "stalled" in notify_calls


@pytest.mark.slow
def test_watchdog_resets_on_file_growth(tmp_path):
    from owrap.utils.dispatch.watchdog import Watchdog

    log_file = tmp_path / "test.log"
    log_file.write_text("initial")

    notify_calls = []

    wd = Watchdog(log_file, "test", None, None, MagicMock(),
                  kill_after_s=10, stall_s=0.05, poll_s=0.02,
                  notify_callback=lambda s: notify_calls.append(s))
    wd.start()
    time.sleep(0.15)
    log_file.write_text("updated content after stall")
    time.sleep(0.15)
    wd.stop()

    assert "stalled" in notify_calls
    assert "healthy" in notify_calls


@pytest.mark.slow
def test_watchdog_kills_after_kill_delay(tmp_path):
    from owrap.utils.dispatch.watchdog import Watchdog

    log_file = tmp_path / "test.log"
    log_file.write_text("x")

    kill_mock = MagicMock()

    wd = Watchdog(log_file, "test", None, None, kill_mock,
                  kill_after_s=0.05, stall_s=0.02, poll_s=0.01)
    wd.start()
    time.sleep(0.4)
    wd.stop()

    kill_mock.assert_called_once()


def test_watchdog_stop_cancels_kill(tmp_path):
    from owrap.utils.dispatch.watchdog import Watchdog

    log_file = tmp_path / "test.log"
    log_file.write_text("x")

    kill_mock = MagicMock()

    wd = Watchdog(log_file, "test", None, None, kill_mock,
                  kill_after_s=5.0, stall_s=0.02, poll_s=0.01)
    wd.start()
    time.sleep(0.1)
    wd.stop()

    kill_mock.assert_not_called()


def test_write_sentinel_health(tmp_path):
    from owrap.utils.dispatch.watchdog import write_sentinel_health

    sentinel = tmp_path / "sentinel.json"
    sentinel.write_text(json.dumps({"task_id": "1", "health": "healthy"}))

    write_sentinel_health(sentinel, "stalled")

    data = json.loads(sentinel.read_text())
    assert data["health"] == "stalled"


@pytest.mark.slow
def test_watchdog_fires_unresponsive_callback_on_no_output(tmp_path):
    from owrap.utils.dispatch.watchdog import Watchdog

    log_file = tmp_path / "test.log"
    # Never grows: simulates attaching to a dead or unresponsive server
    log_file.write_text("")

    unresp_mock = MagicMock()

    wd = Watchdog(log_file, "test", None, None, MagicMock(),
                  kill_after_s=10, stall_s=5, poll_s=0.01,
                  no_output_s=0.05, unresponsive_callback=unresp_mock)
    wd.start()
    time.sleep(0.3)
    wd.stop()

    unresp_mock.assert_called_once()


@pytest.mark.slow
def test_watchdog_unresponsive_fires_only_once(tmp_path):
    from owrap.utils.dispatch.watchdog import Watchdog

    log_file = tmp_path / "test.log"
    log_file.write_text("")

    unresp_mock = MagicMock()

    wd = Watchdog(log_file, "test", None, None, MagicMock(),
                  kill_after_s=10, stall_s=5, poll_s=0.01,
                  no_output_s=0.02, unresponsive_callback=unresp_mock)
    wd.start()
    time.sleep(0.3)
    wd.stop()

    unresp_mock.assert_called_once()
