"""
Which prompts and shell commands the excerpt treats as update requests.
"""
import pytest

from owrap.ctx.excerpt import is_context_update_command, is_context_update_request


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
