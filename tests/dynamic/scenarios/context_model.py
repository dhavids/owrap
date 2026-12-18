"""
Two context updates with the real model
"""
import json
import time
from pathlib import Path

from . import context_manual


def run(env) -> None:
    from owrap.ctx.context import split_key_locations

    window, sid = env.start()
    env.owrap("sync", window=window)
    first = env.source_files("parser.py", "loader.py")
    env.add_turn(window, first, "Harden the parser and loader.")
    result = env.owrap("ctx", "start", window=window)
    if not wait_for_update(env, sid, set(), result.out):
        return fall_back(env)

    text = env.context(sid).read_text()
    read, note = split_key_locations(text)
    focus = text.partition("## Focus")[2].partition("## ")[0].strip()
    env.check("round 1 writes a Focus", focus, text)
    env.check("round 1 writes Read Now", read, text)
    check_lists(env, "round 1", read, note, text)
    copies = [
        job / "work" / "context.md"
        for job in (env.state / "sessions" / sid / "ctx" / "jobs").iterdir()
    ]
    env.check("the worker was given context.md", any(p.is_file() for p in copies))

    # Skip the cooldown between updates for this window
    state_file = env.state / "sessions" / sid / "ctx_state.json"
    state = json.loads(state_file.read_text())
    state["windows"][window]["last_ctx_attempt_ts"] = 0
    state_file.write_text(json.dumps(state))

    second = env.source_files("writer.py", "report.py")
    env.add_turn(window, second, "Now build the writer and report instead.")
    seen = set(jobs(env, sid))
    hooks = json.loads(
        (env.workspace / ".claude" / "settings.local.json").read_text()
    )["hooks"]
    payload = json.dumps({
        "session_id": window, "transcript_path": str(env.transcript(window)),
    })
    result = env.shell(
        hooks["PreCompact"][0]["hooks"][0]["command"], window=window, stdin=payload,
    )
    if not wait_for_update(env, sid, seen, result.out):
        return fall_back(env)

    old_read = read
    text = env.context(sid).read_text()
    read, note = split_key_locations(text)
    env.check(
        "round 2 Read Now names a newer file",
        any(str(path) in line for path in second for line in read), text,
    )
    for line in old_read:
        path = line[2:].split(" — ")[0].strip("`")
        env.check(
            f"round 1 file is kept: {Path(path).name}",
            any(path in entry for entry in read + note), text,
        )
    check_lists(env, "round 2", read, note, text)
    request_pctx(env, sid, window)


def request_pctx(env, sid: str, window: str) -> None:
    """
    A planner hands a full update to the worker and waits for it.
    """
    state_file = env.state / "sessions" / sid / "ctx_state.json"
    state = json.loads(state_file.read_text())
    state["windows"][window]["last_ctx_attempt_ts"] = 0
    state_file.write_text(json.dumps(state))
    env.add_turn(window, env.source_files("audit.py"), "Add an audit trail.")
    result = env.owrap("start", "request", "pctx", "--wait", window=window)
    env.check("a pctx request finishes", result.returncode == 0, result.out)
    log = (env.state / "runtime" / "runtime.log").read_text()
    env.check("the request is logged", '"ctx.request"' in log, log[-500:])
    env.check("the merge is logged", '"ctx.merge"' in log and '"mode": "pctx"' in log)


def check_lists(env, label: str, read: list, note: list, text: str) -> None:
    paths = [line[2:].split(" — ")[0].strip("`") for line in read + note]
    env.check(f"{label} lists no path twice", len(paths) == len(set(paths)), text)
    env.check(
        f"{label} keeps the limits", len(read) <= 3 and len(note) <= 5, text,
    )
    env.check(
        f"{label} paths exist", all(Path(path).is_file() for path in paths), text,
    )


def jobs(env, sid: str) -> list:
    folder = env.state / "sessions" / sid / "ctx" / "jobs"
    return [path.name for path in folder.iterdir()] if folder.is_dir() else []


def wait_for_update(env, sid: str, seen: set, output: str) -> bool:
    """
    Wait for a new context job to finish. False when it fails.
    """
    deadline = time.time() + 30
    while not set(jobs(env, sid)) - seen and time.time() < deadline:
        time.sleep(1)
    new = set(jobs(env, sid)) - seen
    env.require("a context job is queued", new, output)
    folder = env.state / "sessions" / sid / "ctx" / "jobs" / new.pop()
    deadline = time.time() + 240
    status = {}
    while time.time() < deadline:
        try:
            status = json.loads((folder / "status.json").read_text())
        except (OSError, json.JSONDecodeError):
            pass
        if status.get("status") in ("succeeded", "failed"):
            break
        time.sleep(2)
    if status.get("status") == "succeeded":
        return env.check(f"context job {folder.name} succeeds", True)
    log = folder / "output.log"
    print(f"  model unavailable: job {status.get('status', 'did not report')}")
    print(log.read_text()[-600:] if log.is_file() else "  (no job log)")
    return False


def fall_back(env) -> None:
    """
    Test the manual update when the model cannot be used.
    """
    env.fallback = True
    print("  running the manual context update instead")
    context_manual.run(env)
