"""
Which prompts the excerpt treats as update requests, reading a transcript's
tail, and the per-file counts taken from it.
"""
import json

import pytest

from owrap.ctx import state
from owrap.ctx.excerpt import (
    extract_excerpt_lines, is_context_update_command, is_context_update_request,
    read_after, read_end, tally_files, ts_ns,
)


@pytest.mark.parametrize("text", [
    "--ctx", "--pctx", "--mctx", "--mpctx", "--uall", "--muall", "--updr",
    "please run --pctx now", "`owrap pctx start`", "run owrap start request pctx",
])
def test_update_prompts_are_recognised(text):
    assert is_context_update_request(text)


@pytest.mark.parametrize("command", [
    "~/bin/owrap ctx start", "~/bin/owrap pctx template", "owrap start ctx",
    "owrap done pctx --error x", "owrap start request pctx --wait",
])
def test_update_commands_are_recognised(command):
    assert is_context_update_command(command)


@pytest.mark.parametrize("command", [
    "owrap get decision owrap", "owrap add todo owrap fix it", "git status",
])
def test_other_commands_are_left_in(command):
    assert not is_context_update_command(command)


def _call(ts, name, **tool_input):
    return json.dumps({
        "type": "assistant", "timestamp": f"2026-12-18T10:00:{ts:02d}Z",
        "message": {"content": [
            {"type": "tool_use", "name": name, "input": tool_input},
        ]},
    })


def test_tally_counts_calls_and_changed_chars_after_the_mark():
    lines = [
        _call(1, "Read", file_path="/r/a.py"),
        _call(2, "Edit", file_path="/r/a.py", new_string="x" * 1000),
        _call(3, "Write", file_path="/r/b.py", content="y" * 10),
        _call(4, "Bash", command="ls"),
    ]
    found, newest = tally_files(lines, 0)
    assert found["/r/a.py"]["reads"] == 1 and found["/r/a.py"]["chars"] == 1000
    assert found["/r/b.py"]["edits"] == 1
    again, _ = tally_files(lines, newest)
    assert again == {}


def test_ranked_orders_by_score_and_skips_records_and_missing(tmp_path):
    names = {}
    for name in ("a.py", "b.py", "c.py"):
        names[name] = tmp_path / name
        names[name].write_text("")
    row = {"reads": 0, "edits": 0, "chars": 0, "last_ns": 1}
    counts = {"files": {
        str(names["a.py"]): {**row, "reads": 1},
        str(names["b.py"]): {**row, "edits": 2},
        str(names["c.py"]): {**row, "reads": 50},
        f"{tmp_path}/projects/p.md": {**row, "reads": 99},
        f"{tmp_path}/gone.py": {**row, "reads": 98},
    }}
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "p.md").write_text("")
    path = tmp_path / "ctx_state.json"
    path.write_text(json.dumps(counts))
    from unittest import mock
    with mock.patch.object(state, "session_ctx_state_path", lambda sid: path):
        top = state.ranked_files("s", 2, tmp_path, {"c.py"})
    assert [name for name, _ in top] == [str(names["b.py"]), str(names["a.py"])]


def test_record_fades_older_counts_and_ignores_a_retried_update(tmp_path):
    from unittest import mock
    path = tmp_path / "ctx_state.json"
    path.write_text(json.dumps({"windows": {}}))
    with mock.patch.object(state, "session_ctx_state_path", lambda sid: path), \
            mock.patch.object(state, "ctx_state_lock_path",
                              lambda sid: tmp_path / "lock"):
        state.record_files("s", [_call(1, "Edit", file_path="/r/a.py", new_string="")])
        state.record_files("s", [_call(1, "Edit", file_path="/r/a.py", new_string="")])
        state.record_files("s", [_call(2, "Read", file_path="/r/b.py")])
    saved = json.loads(path.read_text())["files"]
    assert saved["/r/a.py"]["edits"] == 0.8 and saved["/r/b.py"]["reads"] == 1


def test_read_after_returns_the_same_excerpt_as_reading_everything(tmp_path):
    lines = [
        json.dumps({
            "type": "assistant",
            "timestamp": f"2026-12-18T10:{i // 60:02d}:{i % 60:02d}Z",
            "message": {"content": [
                {"type": "text", "text": f"note {i} " + "x" * 400},
            ]},
        })
        for i in range(3000)
    ]
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(lines) + "\n")
    mark = ts_ns(json.loads(lines[2500])["timestamp"])
    full = extract_excerpt_lines(lines, mark)
    assert extract_excerpt_lines(read_after(path, mark), mark) == full
    assert len(read_after(path, mark)) < len(lines)
    assert read_end(path, 5000)[-1] == lines[-1]


def test_unreadable_path_counts_as_present(monkeypatch):
    from pathlib import Path

    from owrap.ctx.records import key_location_still_exists

    def denied(self):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "exists", denied)

    assert key_location_still_exists("- /root/x/run.sh note", [Path("/")])
