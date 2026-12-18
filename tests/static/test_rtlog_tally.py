import pytest

from owrap.utils.log import rtlog


@pytest.fixture
def logged(tmp_path, monkeypatch):
    monkeypatch.delenv("OWRAP_TEST_MODE")
    monkeypatch.setattr(rtlog, "TALLY_FILE", tmp_path / "tally.json")
    monkeypatch.setattr(rtlog, "TALLY_LOCK_FILE", tmp_path / "tally.lock")
    lines = []
    monkeypatch.setattr(rtlog, "log", lambda ev, **kw: lines.append((ev, kw)))
    yield lines
    monkeypatch.setenv("OWRAP_TEST_MODE", "1")


def test_tally_counts_quietly_then_summarises_on_flush(logged):
    for _ in range(3):
        rtlog.tally("sweep", 3600, windows=4, detached=0)
    assert logged == []
    rtlog.flush_tallies()
    assert len(logged) == 1
    ev, kw = logged[0]
    assert ev == "sweep"
    assert kw["success"] == 3
    assert kw["windows"] == 12
    assert "failure" not in kw


def test_tally_logs_failure_at_once_and_in_summary(logged):
    rtlog.tally("sweep", 3600, windows=1)
    rtlog.tally("sweep", 3600, ok=False, error="boom")
    assert [ev for ev, _ in logged] == ["sweep.failed"]
    rtlog.flush_tallies()
    ev, kw = logged[1]
    assert kw["success"] == 1
    assert kw["failure"] == 1
    assert kw["last_failure"] == {"error": "boom"}


def test_tally_summarises_when_window_has_passed(logged):
    rtlog.tally("sweep", 0, windows=1)
    rtlog.tally("sweep", 0, windows=1)
    assert [ev for ev, _ in logged] == ["sweep"]
