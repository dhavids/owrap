"""
Session lifecycle, banner and generated hooks
"""
import json
import uuid


def run(env) -> None:
    from owrap.ctx.context import set_key_locations

    window, sid = env.start()
    env.owrap("sync", window=window)
    banner = env.owrap("refresh", window=window).out
    for text in (f"session: {sid}", "project: demo", "READ NOW", "NOTE"):
        env.check(f"banner shows {text!r}", text in banner, banner)
    env.check("empty sections print no headings", "## " not in banner, banner)

    now, later = env.source_files("now.py", "later.py")
    context = env.context(sid)
    context.write_text(set_key_locations(
        context.read_text(), [f"- {now} — open first"], [f"- {later} — optional"],
    ))
    banner = env.owrap("refresh", window=window).out
    read, _, note = banner.partition("\nNOTE\n")
    env.check("Read Now file is under READ NOW", str(now) in read, banner)
    env.check("Note file is under NOTE", f"file    {later}" in note, banner)

    env.owrap("detach", window=window)
    result = env.owrap("refresh", window=window)
    env.check("refresh stays detached after detach", result.returncode != 0, result.out)
    env.owrap("attach", sid, window=window)
    pointer = env.state / "sessions" / "_index" / "claude" / window
    env.require("attach binds the window", pointer.is_file())
    pointer.unlink()
    result = env.owrap("refresh", window=window)
    env.check(
        "refresh reattaches a resumed window",
        result.returncode == 0 and f"session: {sid}" in result.out, result.out,
    )

    hooks = json.loads(
        (env.workspace / ".claude" / "settings.local.json").read_text()
    )["hooks"]
    command = {event: groups[0]["hooks"][0]["command"]
               for event, groups in hooks.items()}
    result = env.shell(command["SessionStart"], window=window)
    env.check(
        "compaction hook prints the banner under #DO NOW",
        result.stdout.startswith("#DO NOW") and f"session: {sid}" in result.stdout,
        result.out,
    )
    result = env.shell(command["SessionStart"], window=str(uuid.uuid4()))
    env.check(
        "compaction hook reports a failed refresh",
        "Refresh failed" in result.stdout, result.out,
    )
    for tool_command, verdict in (("git status", "allow"), ("shutdown now", "deny")):
        payload = json.dumps({
            "session_id": window, "tool_name": "Bash",
            "tool_input": {"command": tool_command},
        })
        result = env.shell(command["PreToolUse"], window=window, stdin=payload)
        env.check(
            f"permission hook answers {verdict} for {tool_command!r}",
            f'"{verdict}"' in result.stdout, result.out,
        )
    codex = json.loads((env.workspace / ".codex" / "hooks.json").read_text())
    permit = codex["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    for tool_command, denied in (("git status", False), ("shutdown now", True)):
        payload = json.dumps({
            "session_id": str(uuid.uuid4()), "tool_name": "Bash",
            "cwd": str(env.workspace), "hook_event_name": "PreToolUse",
            "tool_input": {"command": tool_command},
        })
        result = env.shell(permit, stdin=payload)
        env.check(
            f"Codex hook {'denies' if denied else 'allows'} {tool_command!r}",
            result.returncode == 0 and ('"deny"' in result.stdout) == denied,
            result.out,
        )
    result = env.shell(command["PreCompact"], window=window, stdin="{}")
    env.check("precompaction hook prints {}", result.stdout.strip() == "{}", result.out)
