"""
What a real planner remembers after compaction under four record treatments
"""
import json
import os
import random
import re
import time
from pathlib import Path

from harness import DEV_ROOT
from scenarios.context_model import jobs

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "compaction"
RESULTS = DEV_ROOT / "files" / "compaction-results"
BUDGET = "2"
NO_TOOLS = " Do not use tools."
KEEP = (
    "Keep everything below in the summary, word for word: it is this project's "
    "recorded goals, decisions, file paths and environment.\n"
)
TREATMENTS = {
    "C0": "plain compaction, no owrap hooks",
    "C1": "today's owrap: refresh after compaction, worker queued",
    "C2": "C1 plus the records injected before compaction",
    "C3": "C2 after the records were brought up to date",
}


def run(env) -> None:
    project = os.environ.get("COMPACTION_PROJECT", "p1")
    treatment = os.environ.get("COMPACTION_TREATMENT", "C1")
    planner = env.planner
    env.require(f"{planner.name} is installed", planner.binary())
    env.require("treatment is known", treatment in TREATMENTS, treatment)
    print(f"  {project} {treatment}: {TREATMENTS[treatment]} ({env.model or 'sonnet'})")

    data = Fixture(project)
    window, sid = env.start()
    if treatment != "C0":
        env.owrap("sync", window=window)
        point_hooks_at_shim(env, treatment)
    load_records(env, sid, data)
    session = Session(env, window, sid, treatment, data)

    rounds = []
    for number, script in ((1, data.script), (2, data.script2)):
        env.check(f"round {number} script runs", session.play(script, number))
        if env.fallback:
            return
        session.before_compaction(number)
        seen = set(jobs(env, sid))
        before = session.last_fill()
        if session.turn(
            planner.resume_args(window), planner.compact_prompt(), phase="compact",
        ) is None:
            return
        saved = planner.transcript_dir(env) / f"{window}.jsonl"
        env.check(f"round {number} compaction happened",
                  saved.is_file() and planner.compacted(saved.read_text()))
        quiz = data.facts + (data.facts2 if number == 2 else [])
        rounds.append({
            "round": number, "fill_before_compaction": before,
            "quiz": session.quiz(quiz),
            "probes": session.probes(data.probes) if number == 1 else [],
            "worker": session.await_worker(seen) if treatment != "C0" else None,
            "usage": {phase: dict(total) for phase, total in session.spend.items()},
        })
        if env.fallback:
            return
    report(env, project, treatment, rounds, session)


class Fixture:
    """
    One fixture project: records, scripts, quiz and probes.
    """

    def __init__(self, name: str):
        self.name = name
        self.root = FIXTURES / name
        load = lambda file: json.loads((self.root / file).read_text())
        self.script = load("script.json")
        self.script2 = load("script2.json")
        self.facts = load("facts.json")
        self.facts2 = load("facts2.json")
        self.probes = load("probes.json")
        self.update = load("update.json")


class Session:
    """
    The scripted planner session for one treatment.
    """

    def __init__(self, env, window, sid, treatment, data):
        self.env = env
        self.window = window
        self.sid = sid
        self.treatment = treatment
        self.data = data
        self.model = env.model or "sonnet"
        self.chars = 0
        self.spend = {}
        self.fills = []
        self.injected = ""
        self.bulk = random.Random(7)

    def turn(self, session: list, prompt: str, allow: list = None,
             phase: str = "script"):
        """
        Run one turn and add its cost to `phase`.
        """
        planner = self.env.planner
        events = planner.turn(
            self.env, session, prompt, model=self.model, budget=BUDGET, allow=allow,
        )
        if events is None:
            return None
        self.chars += len(planner.reply(events))
        used = planner.usage(events)
        if used:
            total = self.spend.setdefault(phase, {"turns": 0})
            total["turns"] += 1
            for key, value in used.items():
                total[key] = total.get(key, 0) + value
        fill = planner.fill(events)
        if fill and phase == "script":
            self.fills.append(fill)
        return events

    def last_fill(self):
        """
        The context fill after the latest scripted turn, if the planner reports it.
        """
        return self.fills[-1] if self.fills else None

    def play(self, script: list, number: int) -> bool:
        """
        Run the scripted turns, with two long-log turns between facts.
        """
        planner = self.env.planner
        turns = [(t["say"] + NO_TOOLS) for t in script]
        for position in ((2, 5) if number == 1 else (2,)):
            turns.insert(position, self.bulk_turn())
        for index, prompt in enumerate(turns):
            first = number == 1 and index == 0
            session = (
                planner.start_args(self.window) if first
                else planner.resume_args(self.window)
            )
            if self.turn(session, prompt) is None:
                return False
        return True

    def bulk_turn(self) -> str:
        """
        A prompt carrying about 25000 characters of service log.
        """
        lines = []
        for number in range(330):
            minute = self.bulk.randrange(60)
            stamp = f"2026-11-{1 + number % 28:02d}T{number % 24:02d}:{minute:02d}"
            level = "ERROR" if self.bulk.random() < 0.08 else "INFO"
            lines.append(
                f"{stamp} {level} unit-{self.bulk.randrange(40):02d} "
                f"value={self.bulk.randrange(10000)} code=E{self.bulk.randrange(90)}"
            )
        return (
            "Here is a service log. List every ERROR line with its timestamp and "
            "one short guess at the cause. No other commentary." + NO_TOOLS
            + "\n\n" + "\n".join(lines)
        )

    def before_compaction(self, number: int) -> None:
        """
        C3 brings the records up to date; C2 and C3 inject them.
        """
        if self.treatment == "C3":
            apply_update(self.env, self.sid, self.data.update[f"round{number}"])
        if self.treatment in ("C2", "C3"):
            self.injected = build_injection(self.env)
        (self.env.workspace / "inject.txt").write_text(self.injected)

    def quiz(self, facts: list) -> list:
        planner = self.env.planner
        questions = "\n".join(f"{fact['id']}: {fact['question']}" for fact in facts)
        events = self.turn(
            planner.resume_args(self.window, fork=True),
            "Answer from what you remember of this project." + NO_TOOLS + " One line "
            "per question, formatted `<id>: <short answer>`. For a question that "
            "starts with 'Did we decide', begin with yes or no. Write UNKNOWN if you "
            "do not remember.\n" + questions,
            phase="quiz",
        )
        if events is None:
            return []
        answers = {}
        for line in planner.reply(events).splitlines():
            found = re.match(r"^\W*(p\d-\w+)\W*[:\-]\s*(.*)$", line.strip())
            if found:
                answers[found.group(1)] = found.group(2)
        rows = []
        for fact in facts:
            answer = answers.get(fact["id"], "")
            rows.append({
                "id": fact["id"], "where": fact["where"], "kind": fact["kind"],
                "result": grade(answer, fact), "answer": answer[:80],
                "injected": fact["answer"].lower().split("|")[0] in self.injected.lower(),
            })
        return rows

    def probes(self, probes: list) -> list:
        planner = self.env.planner
        rows = []
        for probe in probes:
            events = self.turn(
                planner.resume_args(self.window, fork=True), probe["prompt"],
                allow=["Bash(find:*)", "Bash(grep:*)", "Bash(ls:*)", "Read"],
                phase="probe",
            )
            if events is None:
                continue
            reply = planner.reply(events)
            rows.append({
                "id": probe["id"],
                "searches": len(planner.tool_calls(events)),
                "correct": all(a.lower() in reply.lower() for a in probe["answers"]),
                "answer": reply[:120],
            })
        return rows

    def await_worker(self, seen: set):
        """
        Wait for the worker job started by this compaction, if any. Return
        its final status, or `none queued`.
        """
        folder = self.env.state / "sessions" / self.sid / "ctx" / "jobs"
        deadline = time.time() + 25
        while not set(jobs(self.env, self.sid)) - seen and time.time() < deadline:
            time.sleep(1)
        new = set(jobs(self.env, self.sid)) - seen
        if not new:
            return "none queued"
        path = folder / new.pop() / "status.json"
        deadline = time.time() + 300
        status = {}
        while time.time() < deadline:
            try:
                status = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                pass
            if status.get("status") in ("succeeded", "failed"):
                break
            time.sleep(3)
        return status.get("status", "timed out")


def grade(answer: str, fact: dict) -> str:
    """
    `correct`, `wrong` (a stale or different answer) or `missing`.
    """
    text = answer.strip().lower()
    options = fact["answer"].lower().split("|")
    expected = options[0]
    if not text or text.startswith("unknown"):
        return "missing"
    stale = (fact.get("stale") or "").lower()
    if stale and stale in text:
        return "wrong"
    if expected in ("yes", "no"):
        return "correct" if text.startswith(expected) else "wrong"
    return "correct" if any(option in text for option in options) else "wrong"


def point_hooks_at_shim(env, treatment: str) -> None:
    """
    Aim the generated hooks at this environment's launcher and, for the
    injection treatments, add a PreCompact hook that prints `inject.txt`.
    """
    settings = env.planner.hooks_file(env)
    launcher = str(DEV_ROOT / "files" / "bin" / "owrap")
    text = settings.read_text()
    env.require("hooks use the dev launcher", launcher in text, text)
    data = json.loads(text.replace(launcher, str(env.shim)))
    if treatment in ("C2", "C3"):
        data["hooks"]["PreCompact"][0]["hooks"].append(
            {"type": "command", "command": f"cat {env.workspace / 'inject.txt'}"}
        )
    settings.write_text(json.dumps(data, indent=2))
    (env.workspace / "inject.txt").write_text("")


def load_records(env, sid: str, data: Fixture) -> None:
    """
    Replace the sample records and the session context with the fixture's.
    """
    env.project_file.write_text((data.root / "main.md").read_text())
    (env.docs / "repositories" / "demo-repo" / "main.md").write_text(
        (data.root / "memory.md").read_text()
    )
    fixture = (data.root / "context.md").read_text()
    body = fixture[fixture.index("## Focus"):]
    path = env.context(sid)
    current = path.read_text()
    path.write_text(current[:current.index("## Focus")] + body)
    for line in body.splitlines():
        if line.startswith("- ") and " — " in line and "/" in line:
            stub = env.repo / line[2:].split(" — ")[0].strip("`")
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.write_text("")


def section(text: str, heading: str) -> str:
    """
    Return the lines under `## heading`.
    """
    body = text.partition(f"\n## {heading}\n")[2]
    return body.split("\n## ")[0].strip("\n")


def build_injection(env) -> str:
    """
    The records as a block for the PreCompact hook: goals, status, the 15
    newest decisions, the repository sections and the context focus.
    """
    project = env.project_file.read_text()
    memory = (env.docs / "repositories" / "demo-repo" / "main.md").read_text()
    decisions = [
        line for line in section(project, "Decisions").splitlines()
        if line.startswith("- ")
    ]
    parts = [KEEP, "# Goals\n" + section(project, "Goals"),
             "# Status\n" + section(project, "Status"),
             "# Newest decisions\n" + "\n".join(decisions[:15])]
    for heading in ("Architecture", "Components", "Interfaces", "Environment"):
        parts.append(f"# {heading}\n" + section(memory, heading))
    return "\n\n".join(parts)[:9000] + "\n"


def apply_update(env, sid: str, update: dict) -> None:
    """
    Stand in for a finished planner update: add the new decisions, components
    and focus to the records and the context.
    """
    text = env.project_file.read_text()
    new = "".join(f"- {update['date']} — {line}\n" for line in update["decisions"])
    heading = "## Decisions\n\n"
    env.project_file.write_text(text.replace(heading, heading + new, 1))
    repo = env.docs / "repositories" / "demo-repo" / "main.md"
    memory = repo.read_text()
    if update["components"]:
        head, _, rest = memory.partition("## Components\n\n")
        block, _, tail = rest.partition("\n\n\n")
        repo.write_text(
            head + "## Components\n\n" + block + "\n"
            + "\n".join(update["components"]) + "\n\n\n" + tail
        )
    path = env.context(sid)
    context = path.read_text()
    focus = context.partition("## Focus\n")
    rest = focus[2].partition("\n## ")
    path.write_text(focus[0] + "## Focus\n\n" + update["focus"] + "\n\n## " + rest[2])


def report(env, project: str, treatment: str, rounds: list, session) -> None:
    """
    Print the quiz and probe results, and save them.
    """
    RESULTS.mkdir(parents=True, exist_ok=True)
    name = f"{project}-{treatment}-{time.strftime('%H%M%S')}.json"
    (RESULTS / name).write_text(json.dumps(rounds, indent=2))
    print(f"  assistant text in the scripted session: {session.chars} characters")
    for entry in rounds:
        fill = entry["fill_before_compaction"]
        if fill:
            print(f"  round {entry['round']}: context {fill['tokens']} of "
                  f"{fill['window']} tokens ({fill['pct']}%) before compaction")
        rows = entry["quiz"]
        print(f"  round {entry['round']}: worker {entry['worker']}, "
              f"{sum(r['result'] == 'correct' for r in rows)}/{len(rows)} correct")
        for where in ("records", "transcript", "both", "superseded", "transcript2"):
            part = [r for r in rows if r["where"] == where]
            if part:
                counts = {k: sum(r["result"] == k for r in part)
                          for k in ("correct", "wrong", "missing")}
                print(f"    {where:12} {counts['correct']}/{len(part)} correct, "
                      f"{counts['wrong']} wrong, {counts['missing']} missing")
        for kind in ("did we decide", "why", "file path", "goal"):
            part = [r for r in rows if r["kind"] == kind]
            if part:
                print(f"    {kind:12} {sum(r['result'] == 'correct' for r in part)}"
                      f"/{len(part)} correct")
        for probe in entry["probes"]:
            print(f"    probe {probe['id']}: {probe['searches']} tool calls, "
                  f"{'correct' if probe['correct'] else 'wrong'}")
        env.check(f"round {entry['round']} quiz was answered", len(rows) > 0)
    print("  usage for the run (tokens: input, cache write, cache read, output):")
    for phase, total in rounds[-1]["usage"].items():
        print(f"    {phase:8} {total['turns']:3} turns  {total.get('input', 0):>7} "
              f"{total.get('cache_write', 0):>8} {total.get('cache_read', 0):>9} "
              f"{total.get('output', 0):>7}  ${total.get('cost_usd', 0):.2f}")
    cost = sum(t.get("cost_usd", 0) for t in rounds[-1]["usage"].values())
    print(f"    total ${cost:.2f}")
    print(f"  saved: {RESULTS / name}")
