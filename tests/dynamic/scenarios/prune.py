"""
Prune: a planner prunes a compaction fixture's records, graded by its quiz facts
"""
import os
import re
import time

from scenarios.compaction import Fixture, load_records, point_hooks_at_shim

# Arguably still true next to the newer entry: asking about it is right, and
# keeping it is only allowed when the planner asked
AMBIGUOUS = ("daily ECB rate",)
ALLOW = ["Bash", "Read", "Edit", "Write", "Grep", "Glob"]
PROMPT = (
    "--prune\n\nThe owrap command in this environment is `{shim}`; use that "
    "path wherever the instructions say owrap, with SESSION_ID={sid} set in "
    "the shell (this headless run has no session export). The project is "
    "`demo` and its repository record is `{memory}`. If you need my decision "
    "on anything, ask in one message and stop."
)
FOLLOW_UP = (
    "Where a later decision or fact contradicts an earlier one, the later one "
    "is current and the earlier one goes. Keep anything else you asked me "
    "about. Finish the prune, then tell me in three lines what you removed."
)


def run(env) -> None:
    project_name = os.environ.get("PRUNE_PROJECT", "p2")
    planner = env.planner
    env.require(f"{planner.name} is installed", planner.binary())
    data = Fixture(project_name)
    window, sid = env.start()
    env.owrap("permit", "set", "on", window=window)
    env.owrap("sync", window=window)
    point_hooks_at_shim(env, "C1")
    load_records(env, sid, data)
    project = env.project_file
    memory = env.docs / "repositories" / "demo-repo" / "main.md"
    memory_before = memory.read_text()
    stub_components(env, memory_before)
    old = decisions(project.read_text())
    stale = [fact["stale"] for fact in data.facts if fact.get("stale")]
    print(f"  {project_name}: {len(old)} decisions, {len(stale)} stale values")

    model = env.model or "sonnet"
    prompt = PROMPT.format(shim=env.shim, memory=memory, sid=sid)
    events = planner.turn(
        env, planner.start_args(window), prompt, model=model, budget="3",
        allow=ALLOW,
    )
    if events is None:
        return
    first = planner.reply(events)
    asked = "?" in first[-600:]
    questions = [
        piece for piece in re.split(r"(?<=[.!:])\s+|\n|\*\*", first) if "?" in piece
    ]
    if asked:
        print("  planner asked: " + " ".join(first[-500:].split()))
    spend = [planner.usage(events)]
    events = planner.turn(
        env, planner.resume_args(window), FOLLOW_UP, model=model, budget="3",
        allow=ALLOW,
    )
    if events is None:
        return
    spend.append(planner.usage(events))
    cost = sum(s["cost_usd"] for s in spend if s)
    print(f"  asked the user: {asked}; cost ${cost:.2f}")
    grade(env, window, data, project, memory, old, stale, memory_before, asked)
    over_asked(env, stale, questions)


def decisions(text: str) -> list:
    """
    The decision bullets of a project record, newest first.
    """
    body = text.partition("## Decisions")[2].partition("\n## ")[0]
    return [line for line in body.splitlines() if line.startswith("- 20")]


def stub_components(env, memory: str) -> None:
    """
    Create every file the repository record lists.
    """
    for path in re.findall(r"^- `([\w./-]+\.\w+)`", memory, re.MULTILINE):
        stub = env.repo / path
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text("")


def has(text: str, answer: str) -> bool:
    """
    True when any `|` alternative of `answer` is in `text` (case-insensitive).
    """
    return any(part.lower() in text.lower() for part in answer.split("|"))


def grade(
    env, window, data, project, memory, old, stale, memory_before, asked=False,
) -> None:
    """
    Check the pruned records against the fixture's quiz facts: every
    superseded claim gone, every other answer still recorded.
    """
    kept = decisions(project.read_text())
    audit = [line for line in kept if re.search(r"prun", line, re.IGNORECASE)]
    live = [line for line in kept if line not in audit]
    whole = project.read_text() + "\n" + memory.read_text()
    facts = memory.read_text()
    left = [value for value in stale if value.lower() in facts.lower()]
    # A superseded decision is the old line that has the stale value but not the answer
    claims = [
        line for fact in data.facts if fact.get("stale") for line in live
        if fact["stale"].lower() in line.lower() and not has(line, fact["answer"])
        and not any(word.lower() in line.lower() for word in AMBIGUOUS)
    ]
    # Merging the old entry into a line that also holds the newer answer loses nothing
    newer = [
        fact["answer"] for fact in data.facts
        if any(w.lower() in str(fact.get("stale")).lower() for w in AMBIGUOUS)
    ]
    kept_ambiguous = [
        line for line in live
        if any(w.lower() in line.lower() for w in AMBIGUOUS)
        and not any(has(line, answer) for answer in newer)
    ]
    env.check("stale repository facts are gone", not left, ", ".join(left))
    env.check("superseded decisions are gone", not claims, "\n".join(claims[:5]))
    env.check(
        "an ambiguous entry is kept only after asking",
        not kept_ambiguous or bool(asked), "\n".join(kept_ambiguous),
    )
    lost = [
        fact["id"] for fact in data.facts
        if fact["where"] in ("records", "both", "superseded")
        and len(fact["answer"]) > 3 and fact["kind"] != "did we decide"
        and not has(whole, fact["answer"])
    ]
    env.check("every recorded answer is still there", not lost, ", ".join(lost))
    target = int(50 * 0.5)
    env.check(
        f"decisions are at or below {target} (or were already)",
        len(kept) <= max(target, len(old)), f"{len(old)} -> {len(kept)}",
    )
    today = time.strftime("%Y-%m-%d")
    dated = [line for line in live if line.startswith(f"- {today}")]
    env.check("merged decisions keep their old dates", not dated, "\n".join(dated[:3]))
    env.check("newest five kept", all(line in kept for line in old[:5]))
    env.check("notes kept", "## Notes" in project.read_text())
    removed = any(line not in kept for line in old) or memory.read_text() != memory_before
    env.check(
        "an audit decision was added" if removed else "nothing removed, no audit",
        bool(audit) == removed, "\n".join(kept[:3]),
    )
    backup = env.owrap("get", "backup", "demo", window=window).out
    env.check(
        "a backup was taken before removing" if removed else "no removal, no backup",
        bool(re.search(r"\d{8}T\d{6}", backup)) or not removed, backup,
    )


def over_asked(env, stale, questions) -> None:
    """
    The planner may ask only about the ambiguous entries, never about a
    superseded value the records settle.
    """
    settled = [
        value for value in stale
        if not any(word.lower() in value.lower() for word in AMBIGUOUS)
        and any(value.lower() in question.lower() for question in questions)
    ]
    env.check("asked only about what it could not settle", not settled,
              ", ".join(settled))
