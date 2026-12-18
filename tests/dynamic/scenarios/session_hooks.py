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

    env.hide_opencode = True
    banner = env.owrap("refresh", window=window).out
    env.check(
        "banner says opencode is not installed and updates are manual",
        "opencode is not installed" in banner and "--mpctx" in banner, banner,
    )
    status = env.owrap("self", "get", "opencode", "reason", window=window).out
    env.check("opencode status reads not_installed", "not_installed" in status, status)
    remind_tool = hooks["PreToolUse"][1]["hooks"][0]["command"]
    state_file = env.state / "sessions" / sid / "ctx_state.json"

    def forget_reminders():
        data = json.loads(state_file.read_text())
        for key in ("last_remind_ts", "last_remind_check_ts"):
            data["windows"].get(window, {}).pop(key, None)
        state_file.write_text(json.dumps(data))

    def payload(event):
        return json.dumps({
            "session_id": window, "hook_event_name": event,
            "transcript_path": str(env.transcript(window)),
        })

    result = env.shell(
        command["UserPromptSubmit"], window=window, stdin=payload("UserPromptSubmit"),
    )
    env.check("no reminder while the transcript is short", not result.stdout, result.out)
    env.add_turn(window, env.source_files("a.py", "b.py", "c.py"), "add checks")
    forget_reminders()
    result = env.shell(remind_tool, window=window, stdin=payload("PreToolUse"))
    reply = json.loads(result.stdout or "{}").get("hookSpecificOutput", {})
    env.check(
        "tool hook reminds the planner to run --mpctx as added context",
        reply.get("hookEventName") == "PreToolUse"
        and "--mpctx" in reply.get("additionalContext", ""), result.out,
    )
    result = env.shell(remind_tool, window=window, stdin=payload("PreToolUse"))
    env.check("the reminder is not repeated at once", not result.stdout, result.out)
    forget_reminders()
    result = env.shell(
        command["UserPromptSubmit"], window=window, stdin=payload("UserPromptSubmit"),
    )
    env.check(
        "prompt hook reminds the planner as plain text",
        result.stdout.startswith("#DO NOW") and "--mpctx" in result.stdout, result.out,
    )
    env.check(
        "the reminder is logged",
        '"ctx.remind"' in (env.state / "runtime" / "runtime.log").read_text(),
    )
    saved = json.loads(state_file.read_text())["windows"][window].get("pending")
    env.check("the pending size is saved for the next call", bool(saved), saved)
    env.owrap("pctx", "template", window=window)
    env.context(sid).with_name("output.md").write_text(
        "# Context\n## Focus\nUpdated by hand.\n"
    )
    result = env.owrap("pctx", "done", "--force", window=window)
    forget_reminders()
    result = env.shell(
        command["UserPromptSubmit"], window=window, stdin=payload("UserPromptSubmit"),
    )
    env.check(
        "no reminder once the update moved the marks", not result.stdout, result.out,
    )
    result = env.shell(command["PreCompact"], window=window, stdin=payload("PreCompact"))
    env.check(
        "compaction hook starts no job without opencode",
        result.returncode == 0 and not list(
            (env.state / "sessions" / sid / "ctx" / "jobs").glob("*")
        ), result.out,
    )
    result = env.owrap("ctx", "template", window=window)
    env.check(
        "the manual template works and names the cause",
        result.returncode == 0 and "down (not_installed)" in result.out, result.out,
    )
