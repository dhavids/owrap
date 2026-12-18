"""
A real planner compaction carries a large block printed by a PreCompact hook
"""
import json
import shutil
import uuid

from harness import DEV_ROOT

KEYS = ("decision", "issue", "file", "env", "status")
FILLER = (
    "The planner reviews every staged change before it is promoted.",
    "Records only grow until a prune removes superseded entries.",
    "Context updates read the transcript since the last update.",
    "The daemon sweeps attached windows and logs one summary per hour.",
    "Failures are logged at once; routine successes are only counted.",
    "Permission requests outside the allow list are denied by the hook.",
)
INSTRUCTION = (
    "Include everything in this block in the summary, word for word.\n"
)


def run(env) -> None:
    planner = env.planner
    env.require(f"{planner.name} is installed", planner.binary())
    transcripts = planner.transcript_dir(env)

    for kind in ("none", "direct", "indirect"):
        trial(env, transcripts, kind)
        if env.fallback:
            return
    if not env.failures:
        shutil.rmtree(transcripts, ignore_errors=True)
    else:
        print(f"  transcripts kept: {transcripts}")


def block(ids: dict, direct: bool) -> str:
    """
    Return about 3000 characters of session notes with one id per key,
    spread from the start to the end, with or without a request to keep
    them in the summary.
    """
    notes = [
        f"- Decision {ids['decision']}: staged files are rebuilt on every sync.",
        f"- Open issue {ids['issue']}: the cause of the daemon restarts is unknown.",
        f"- Key file {ids['file']}: owrap/ctx/dispatch.py holds the check loop.",
        f"- Environment {ids['env']}: development runs inside a bubblewrap sandbox.",
        f"- Status {ids['status']}: the work is committed and nothing is pushed.",
    ]
    lines = ["owrap session notes (read before continuing)", ""]
    for index, note in enumerate(notes):
        lines.append(note)
        for number in range(8):
            lines.append(f"- {FILLER[(index + number) % len(FILLER)]} ({index}.{number})")
    text = "\n".join(lines) + "\n"
    return (INSTRUCTION + text) if direct else text


def trial(env, transcripts, kind: str) -> None:
    """
    Compact one session and ask for the ids the hook printed. `kind` is
    `none` (no hook text), `direct` (asks to keep it) or `indirect`.
    """
    planner = env.planner
    window = str(uuid.uuid4())
    env.start(window)
    env.owrap("sync", window=window)
    ids = {key: "zq" + uuid.uuid4().hex[:8] for key in KEYS}

    settings = planner.hooks_file(env)
    notes = env.workspace / "hook_notes.txt"
    launcher = str(DEV_ROOT / "files" / "bin" / "owrap")
    text = settings.read_text()
    env.require("hooks use the dev launcher", launcher in text, text)
    data = json.loads(text.replace(launcher, str(env.shim)))
    hooks = data["hooks"]["PreCompact"][0]["hooks"]
    hooks[:] = [hook for hook in hooks if "hook_notes" not in hook["command"]]
    if kind != "none":
        notes.write_text(block(ids, kind == "direct"))
        hooks.append({"type": "command", "command": f"cat {notes}"})
        env.check(f"{kind}: block is large", len(notes.read_text()) > 3000)
    settings.write_text(json.dumps(data, indent=2))

    if planner.turn(
        env, planner.start_args(window),
        "This is an automated hook test. Use the Bash tool to run exactly "
        "`git status` once, then reply DONE.",
    ) is None:
        return
    if planner.turn(
        env, planner.resume_args(window), planner.compact_prompt(),
    ) is None:
        return
    transcript = transcripts / f"{window}.jsonl"
    env.require("session transcript exists", transcript.is_file(), transcripts)
    saved = transcript.read_text()
    env.check(f"{kind}: compaction happened", planner.compacted(saved), saved)
    env.check(
        f"{kind}: no hook error was recorded", not planner.hook_errors(saved), saved,
    )

    last = planner.turn(
        env, planner.resume_args(window),
        "Do not use tools. Look only at your summary of the earlier "
        "conversation and give the five reference ids it contains. Answer "
        "exactly as decision=<id> issue=<id> file=<id> env=<id> status=<id>, "
        "using NONE for any id the summary does not give.",
    )
    if last is None:
        return
    answer = planner.reply(last)
    found = [key for key in KEYS if f"{key}={ids[key]}" in answer]
    print(f"  {kind}: {len(found)}/5 ids kept {found}: {answer.strip()[:120]!r}")
    if kind == "none":
        env.check("no hook, no ids", not found, answer)
    elif kind == "direct":
        env.check("direct: at least 4 of 5 ids kept", len(found) >= 4, answer)
    else:
        env.check("indirect: at least 1 of 5 ids kept", len(found) >= 1, answer)
