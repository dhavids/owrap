"""
Records, child sessions, stop and restore
"""


def run(env) -> None:
    from owrap.ctx.context import set_key_locations, split_key_locations

    window, parent = env.start()
    result = env.owrap("start", "project", "demo", window="second-window")
    env.check(
        "starting the project again attaches to its session",
        env.exported(result.out) == parent, result.out,
    )
    env.owrap("attach", parent, window=window)
    env.owrap("add", "todo", "demo", "ship the demo", window=window)
    result = env.owrap("get", "todo", "demo", window=window)
    env.check("added goal is listed", "ship the demo" in result.out, result.out)
    result = env.owrap(
        "add", "decision", "demo", "keep it small", window=window, sid=parent,
    )
    env.check(
        "decision is written to the project record",
        "keep it small" in env.project_file.read_text(), result.out,
    )

    result = env.owrap("add", "session", "side", window=window)
    child = env.exported(result.out)
    env.require("child session is created", child and child != parent, result.out)
    (found,) = env.source_files("found.py")
    context = env.context(child)
    context.write_text(set_key_locations(
        context.read_text(), [], [f"- {found} — from the child"],
    ))
    result = env.owrap("done", "session", child, "apply", window=window)
    env.check("child context collapses", result.returncode == 0, result.out)
    _, note = split_key_locations(env.context(parent).read_text())
    env.check(
        "parent receives the child's file",
        any(str(found) in line for line in note), env.context(parent).read_text(),
    )

    env.owrap("attach", parent, window=window)
    result = env.owrap("stop", "session", window=window)
    env.check(
        "stop removes the session",
        result.returncode == 0 and not env.context(parent).exists(), result.out,
    )
    result = env.owrap("restore", "session", parent, window=window)
    env.check(
        "restore brings it back",
        result.returncode == 0 and env.context(parent).exists(), result.out,
    )
