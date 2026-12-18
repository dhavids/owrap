"""
Setup and sync write the workspace files and hooks
"""
import json

from harness import DEV_ROOT


def run(env) -> None:
    window, _ = env.start()
    for attempt in (1, 2):
        result = env.owrap("sync", window=window)
        env.require(f"sync {attempt} succeeds", result.returncode == 0, result.out)

    staged = env.state / "runtime" / "staged" / "dyn"
    env.check("self.md is staged", (staged / "self.md").is_file())
    env.check("no cache folders are staged", not list(staged.rglob("__pycache__")))
    claude = (env.workspace / "CLAUDE.md").read_text()
    env.check("CLAUDE.md has the planner manual", "Planner Working Manual" in claude)
    env.check("CLAUDE.md has no unfilled placeholder", "{{" not in claude)

    settings = json.loads(
        (env.workspace / ".claude" / "settings.local.json").read_text()
    )
    # The permission and the reminder hook share PreToolUse; one prompt hook.
    for event, count in (
        ("PreToolUse", 2), ("UserPromptSubmit", 1), ("PreCompact", 1),
        ("SessionStart", 1),
    ):
        groups = settings["hooks"].get(event, [])
        env.check(
            f"{count} {event} hook group(s) after two syncs",
            len(groups) == count, groups,
        )
    commands = [
        hook["command"] for groups in settings["hooks"].values()
        for group in groups for hook in group["hooks"]
    ]
    launcher = str(DEV_ROOT / "files" / "bin" / "owrap")
    env.check(
        "every hook calls the dev launcher",
        all(launcher in command for command in commands), commands,
    )
    env.check("Codex hooks are written", (env.workspace / ".codex/hooks.json").is_file())
    env.check(
        "global Claude settings are untouched",
        not (env.home / ".claude" / "settings.json").exists(),
    )
