"""
A real Claude Code session runs the generated hooks
"""
import shutil
import uuid

from harness import DEV_ROOT


def run(env) -> None:
    if env.planner.name != "claude":
        print(
            "  skipped: this scenario checks Claude Code's hook output, "
            f"not {env.planner.name}"
        )
        return
    claude = env.planner.binary()
    env.require("claude is installed", claude)
    window = str(uuid.uuid4())
    _, sid = env.start(window)
    env.owrap("sync", window=window)

    # Point the hooks at this environment's launcher
    settings = env.planner.hooks_file(env)
    launcher = str(DEV_ROOT / "files" / "bin" / "owrap")
    text = settings.read_text()
    env.require("hooks use the dev launcher", launcher in text, text)
    settings.write_text(text.replace(launcher, str(env.shim)))

    transcripts = env.planner.transcript_dir(env)
    denied = env.workspace / "denied.txt"
    first = ask(
        env, claude, ["--session-id", window],
        "This is an automated hook test. Use the Bash tool to run exactly "
        "`git status`, then exactly `touch denied.txt`. Run each once, do not "
        "retry or work around a refusal, then reply DONE.",
    )
    if first is None:
        return
    env.check("allowed command runs", ran(first, "git status"), first)
    env.check("denied command is attempted", called(first, "touch denied.txt"), first)
    env.check(
        "the permission hook denies it",
        any(
            '"permissionDecision": "deny"' in str(event.get("output", ""))
            for event in first
        ), first,
    )
    env.check("denied command does not run", not denied.exists(), first)

    if ask(env, claude, ["--resume", window], "/compact") is None:
        return
    transcript = transcripts / f"{window}.jsonl"
    env.require("session transcript exists", transcript.is_file(), transcripts)
    saved = transcript.read_text()
    env.check("compaction happened", "compact_boundary" in saved, saved)
    env.check(
        "Claude accepted the compaction hook output",
        any(
            "SessionStart" in line and "#DO NOW" in line
            and f"session: {sid}" in line for line in saved.splitlines()
        ), saved,
    )
    env.check(
        "no hook error was recorded",
        "hook_non_blocking_error" not in saved
        and "hook_blocking_error" not in saved, saved,
    )

    last = ask(
        env, claude, ["--resume", window],
        "Do not use tools. From the hook output added after compaction, give "
        "the owrap session id. Also say whether your project instructions "
        "mention the word aoa1v22. Answer exactly as ID=<id> LIVE=<yes|no>.",
    )
    if last is None:
        return
    answer = reply(last)
    env.check("Claude can read the hook output", f"ID={sid}" in answer, answer)
    env.check("live instructions are not loaded", "LIVE=no" in answer, answer)
    if not env.failures:
        shutil.rmtree(transcripts, ignore_errors=True)
    else:
        print(f"  transcript kept: {transcripts}")


def ask(env, claude: str, session: list, prompt: str):
    """
    Run one headless turn and return its events, or None when the planner
    could not be used.
    """
    return env.planner.turn(env, session, prompt)


def ran(events: list, command: str) -> bool:
    """
    True when `command` was called and its result is not an error.
    """
    calls = called(events, command)
    return any(
        block.get("tool_use_id") in calls and not block.get("is_error")
        for block in blocks(events, "tool_result")
    )


def called(events: list, command: str) -> set:
    """
    Return the tool call ids that ran `command`.
    """
    return {
        block["id"] for block in blocks(events, "tool_use")
        if block.get("input", {}).get("command", "").strip() == command
    }


def blocks(events: list, kind: str) -> list:
    found = []
    for event in events:
        content = event.get("message", {}).get("content", [])
        if isinstance(content, list):
            found += [
                block for block in content
                if isinstance(block, dict) and block.get("type") == kind
            ]
    return found


def reply(events: list) -> str:
    return " ".join(
        str(event.get("result", "")) for event in events
        if event.get("type") == "result"
    )
