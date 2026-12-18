import io
import json
import os

import pytest

from owrap import cli
from owrap.utils import permit


@pytest.fixture
def staged(tmp_path, monkeypatch):
    monkeypatch.setattr(permit, "CONFIGS_DIR", tmp_path)
    monkeypatch.setattr(permit, "_read_config", lambda: {"default_workspace": "ws"})
    monkeypatch.setattr(permit, "owrap_sid_for_ccsid", lambda sid: None)
    monkeypatch.setattr(permit, "owrap_sid_for_codex_session_id", lambda sid: None)

    def stage(rules):
        (tmp_path / "ws_permit.json").write_text(json.dumps(rules))

    return stage


def _decide(monkeypatch, capsys, payload):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    permit.run_hook()
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else None


def test_rules_allow_matching_calls_and_deny_the_rest(staged, monkeypatch, capsys):
    staged({"rules": ["Read", "Bash(git *)"]})
    for command, decision in (("git status", "allow"), ("rm -rf x", "deny")):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        assert _decide(monkeypatch, capsys, payload) == decision
    assert _decide(monkeypatch, capsys, {"tool_name": "Read"}) == "allow"


def test_bypass_all_allows_everything(staged, monkeypatch, capsys):
    staged({"bypass_all": True, "rules": []})
    assert _decide(monkeypatch, capsys, {"tool_name": "Write"}) == "allow"


@pytest.mark.parametrize("argv, expected", [
    (["p"], (True, None)),
    (["permit", "do"], (True, None)),
    (["p", "codexws"], (True, "codexws")),
    (["p", "do", "codexws"], (True, "codexws")),
    (["p", "set", "on"], (False, None)),
    (["p", "get"], (False, None)),
    (["p", "do", "a", "b"], (False, None)),
    (["stat"], (False, None)),
])
def test_only_the_bare_hook_takes_the_fast_path(argv, expected):
    assert cli._permit_hook_workspace(argv) == expected


def test_cli_answers_the_hook_before_loading_kinds(tmp_path, monkeypatch):
    pid_file = tmp_path / "daemon.pid"
    pid_file.write_text(str(os.getpid()))
    monkeypatch.setattr(permit, "DAEMON_PID_FILE", pid_file)
    calls = []
    monkeypatch.setattr(permit, "run_hook", lambda workspace: calls.append(workspace))
    cli.main(["p"])
    assert calls == [None]
