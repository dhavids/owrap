"""
Manual context updates: transcript.txt, output.md merge and the two marks
"""

OUTPUT = """# Context
## Focus
Updated the manual path by hand.
## Key Locations
### Read Now
- {path} — review next
"""


def run(env) -> None:
    env.hide_opencode = True
    window, sid = env.start()
    (edited,) = env.source_files("manual.py")
    env.add_turn(window, [edited], "Update the manual path.")
    context = env.context(sid)
    transcript = context.with_name("transcript.txt")
    output = context.with_name("output.md")

    result = env.owrap("ctx", "template", window=window)
    env.check("template names the context file", str(context) in result.out, result.out)
    env.check("template names transcript.txt", str(transcript) in result.out, result.out)
    env.check("transcript.txt lists the edit", str(edited) in transcript.read_text())

    result = env.owrap("ctx", "done", window=window)
    env.check("done refuses without output", result.returncode == 2, result.out)

    output.write_text("no blocks here")
    result = env.owrap("ctx", "done", window=window)
    env.check("done refuses unusable output", result.returncode == 2, result.out)

    output.write_text(OUTPUT.format(path=edited))
    result = env.owrap("ctx", "done", window=window)
    env.check("done merges output.md", result.returncode == 0, result.out)
    env.check("output.md is set aside", not output.exists())
    env.check("focus reached context.md", "by hand" in context.read_text())
    banner = env.owrap("refresh", window=window).out
    env.check(
        "refresh lists the file under READ NOW",
        str(edited) in banner.partition("\nNOTE\n")[0], banner,
    )

    env.owrap("ctx", "template", window=window)
    env.check(
        "a second ctx template has nothing new",
        "(nothing new since the last update)" in transcript.read_text(),
    )
    env.owrap("pctx", "template", window=window)
    env.check(
        "ctx done left the pctx mark alone", str(edited) in transcript.read_text(),
    )
    output.write_text(OUTPUT.format(path=edited))
    env.owrap("pctx", "done", window=window)
    env.owrap("ctx", "template", window=window)
    env.owrap("pctx", "template", window=window)
    env.check(
        "pctx done moved both marks",
        "(nothing new since the last update)" in transcript.read_text(),
    )
    env.owrap("ctx", "done", "--error", "test failure", window=window)
    log = (env.state / "runtime" / "runtime.log").read_text()
    for event in ("ctx.transcript", "ctx.mark", "ctx.merge", "ctx.update"):
        env.check(f"{event} is logged", f'"{event}"' in log, log[-600:])
    env.check("a rejected output is logged", '"ok": false' in log and "ctx.merge" in log)
    banner = env.owrap("refresh", window=window).out
    env.check("a failed update is shown", "dispatch: failed" in banner, banner)

    env.add_turn(window, [edited], "Record the manual path.")
    env.owrap("pctx", "template", window=window)
    output.write_text(
        OUTPUT.format(path=edited)
        + "# Project: demo\n## Decisions\n- Update records by hand — no opencode\n"
        + "# Repository: demo-repo\n## Components\n"
        + f"- {edited.name} — the manual path\n",
    )
    result = env.owrap("pctx", "done", "--force", window=window)
    project = (env.docs / "projects" / "demo" / "main.md").read_text()
    repository = (env.docs / "repositories" / "demo-repo" / "main.md").read_text()
    env.check(
        "pctx done merges the records without opencode",
        result.returncode == 0, result.out,
    )
    env.check("the project decision landed", "Update records by hand" in project, project)
    env.check(
        "the repository component landed", "the manual path" in repository,
        repository,
    )
