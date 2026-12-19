import io
import json
import re
import shutil
import sys
import textwrap
from datetime import datetime
from pathlib import Path

from ..utils import config_keys


def _name_notices(target) -> list:
    """
    Warnings for this target's own project/subproject names, if they
    are reserved or used twice; never fails the banner.
    """
    if target.kind != "project":
        return []
    try:
        from ..kind.record.identity import current_workspace
        from ..utils.memory.names import name_notices

        ids = tuple(i for i in (target.project_id, target.subproject_id) if i)
        return name_notices(current_workspace(), ids)
    except Exception:
        return []


def print_orientation(
    session_id, url=None, plan_path=None,
    input_path=None, context_path=None,
    memory_path=None, project_path=None,
    runner_enabled=True, target=None,
):
    """
    Print the session orientation banner: server URL, plan/context
    paths, and memory/project links.
    """
    # Buffer the banner so commands can be rewritten
    in_path = bool(shutil.which("oread"))
    buf = io.StringIO()
    orig_out = sys.stdout
    sys.stdout = buf
    sep = "─" * 65
    focus = ""
    read_now = []
    key_notes = []
    plan_steps = []
    env_line = ""
    decisions = []
    age_line = ""
    ctx_status = None
    # Last context update status
    if session_id and context_path:
        state_path = Path(context_path).parent / "ctx_state.json"
        if state_path.exists():
            try:
                ctx_status = (
                    json.loads(state_path.read_text())
                    .get("ctx", {}).get("status")
                )
            except (json.JSONDecodeError, OSError):
                pass
    # Sections read from context.md
    if context_path:
        context_file = Path(context_path)
        if context_file.exists():
            text = context_file.read_text()
            match = re.search(
                r"^## Focus[ \t]*$(.*?)(?=^## |\Z)",
                text, re.DOTALL | re.MULTILINE,
            )
            if match:
                focus = match.group(1).strip()
            from ..ctx.context import split_key_locations
            read, notes = split_key_locations(text)
            read_now = [line[2:].strip() for line in read[:_cap("inject_readnow")]]
            key_notes = [line[2:].strip() for line in notes[-_cap("inject_notes"):]]
            match = re.search(
                r"^## Active Plan[ \t]*$(.*?)(?=^## |\Z)",
                text, re.DOTALL | re.MULTILINE,
            )
            if match:
                plan_steps = re.findall(
                    r"^(?:\d+\. \[ \]|- \[ \])\s+(.+)$",
                    match.group(1), re.MULTILINE,
                )[:3]
            match = re.search(
                r"^## Environment[ \t]*$(.*?)(?=^## |\Z)",
                text, re.DOTALL | re.MULTILINE,
            )
            if match:
                for line in match.group(1).splitlines():
                    line = line.strip()
                    if line and not line.startswith("session:"):
                        env_line = line
                        break
            decisions = _recent_decisions(text)
            age_line = _age_line(text)
    # Session identity and warnings
    print("=== OWRAP SESSION ===")
    server_str = f"   server: {url}" if url else ""
    print(f"  session: {session_id}{server_str}")
    if target:
        if target.kind == "project":
            scope = target.subproject_id or "main"
            print(f"  project: {target.project_id}   subproject: {scope}")
        else:
            print(f"  repository: {target.repository_ids[0]}")
        for notice in _name_notices(target):
            print(f"  ⚠ {notice}")
        if target.high_risk:
            print(
                "  ⚠ this target is marked high-risk — context auto-dispatch "
                "is disabled; run `owrap ctx get template`, update the files "
                "by hand, then `owrap ctx done`",
            )
    from ..ctx.dispatch import read_opencode_status_detail
    detail = read_opencode_status_detail()
    if detail["reason"] == "not_installed":
        print(
            "  ⚠ opencode is not installed — context does not update by "
            "itself; run `--mctx` (context.md) or `--mpctx` (also the "
            "records) when reminded",
        )
    if ctx_status in ("pending", "failed"):
        if detail["status"] == "down":
            reason = f" ({detail['reason']})" if detail["reason"] else ""
            print(
                f"  ⚠ last context-manager dispatch: {ctx_status} — "
                f"opencode is down{reason}; run `owrap ctx get template`, "
                f"update the files by hand, then `owrap ctx done`",
            )
        else:
            print(
                f"  ⚠ last context-manager dispatch: {ctx_status} — "
                f"run `owrap ctx`/`owrap updr` again if this is stale",
            )
    stop = _prune_stop(target)
    if stop:
        print(f"  ⚠ {stop}")
    print()
    # Planner role
    if runner_enabled:
        print(
            "You are the planner. Design plans, dispatch work, "
            "review results. Never write code or run commands "
            "directly.",
        )
    else:
        print(
            "You are the planner. The owrap runner is currently "
            "disabled — work directly: read files, write code, "
            "and run commands yourself as needed.",
        )
    print()
    # Resolve instruction paths
    gi_path = None
    if session_id:
        try:
            from ..utils.paths import resolve_general_instruction_path
            gi_path = resolve_general_instruction_path(session_id)
        except Exception:
            pass
    targets_owrap = bool(
        target and target.kind == "project" and target.project_id == "owrap",
    )
    self_path = None
    if targets_owrap:
        from ..utils.paths import get_self_path
        self_path = get_self_path()
    fallback_note = ""
    if targets_owrap:
        from ..utils.paths import FALLBACK_PLAN, FALLBACK_TASK
        plan_path = FALLBACK_PLAN
        input_path = FALLBACK_TASK
        if runner_enabled:
            fallback_note = "  (project=owrap: dispatch via `owrap f <path>`)"
    # Files to read before continuing
    now = []
    if gi_path:
        now.append(str(gi_path))
    if self_path:
        now.append(f"{self_path} — self-referential session (project: owrap)")
    if context_path:
        now.append(f"{context_path} — current session context")
    now.extend(read_now)
    if now:
        print("READ NOW")
        print("  Read these files before continuing.")
        for entry in now:
            print(f"  {entry}")
        print()
    # Files to open as needed
    note = []
    if runner_enabled:
        note.append(f"plan    {plan_path}{fallback_note}")
        note.append(f"input   {input_path}{fallback_note}")
    if target:
        if target.project_path:
            note.append(f"goals   {target.project_path}#Goals")
            note.append(f"project {target.project_path}")
        for repo_id, repo_path in zip(
            target.repository_ids, target.repository_paths,
        ):
            note.append(f"repo    {repo_id}: {repo_path}")
    if memory_path and not target:
        note.append(f"memory  {memory_path}")
    if project_path and not target:
        note.append(f"project {project_path}")
    note.extend(f"file    {entry}" for entry in key_notes)
    if note:
        print("NOTE")
        print("  Open these when the task needs them.")
        for entry in note:
            print(f"  {entry}")
    frequent = _frequent_files(session_id, target, now + note)
    if frequent:
        print()
        print("FREQUENT FILES")
        print("  Most worked on this session, not listed above.")
        for entry in frequent:
            print(f"  {entry}")
    # Focus, plan and environment
    if focus or context_path or plan_steps or env_line:
        print()
        print("FOCUS")
        if age_line:
            print(f"  ({age_line})")
        if focus:
            for chunk in textwrap.wrap(focus, width=100):
                print(f"  {chunk}")
        if plan_steps and runner_enabled:
            print()
            print("PLAN")
            for i, step in enumerate(plan_steps, 1):
                truncated = step[:80]
                print(f"  {i}. [ ] {truncated}")
        if decisions:
            print()
            print("DECISIONS")
            for entry in decisions:
                print(f"  - {entry}")
        if env_line:
            print()
            print("ENV")
            print(f"  {env_line}")
    print()
    print(sep)
    # Prefix commands missing from PATH
    sys.stdout = orig_out
    out = buf.getvalue()
    if not in_path:
        for cmd in ("oread", "orun", "oexec", "owrap", "owait"):
            out = re.sub(rf'\b{cmd}\b', f'~/bin/{cmd}', out)
    sys.stdout.write(out)


def _cap(key) -> int:
    """
    A banner list cap from the config; 0 prints none.
    """
    return int(config_keys.value(key))


def _frequent_files(session_id, target, printed) -> list:
    """
    The session's most worked-on files, ranked by the update tallies, as
    `path (N edits, N reads)`; records and paths already printed are left out.
    """
    count = _cap("inject_frequent")
    if not session_id or count <= 0:
        return []
    from ..ctx import state
    from ..kind.record.identity import current_workspace
    from ..utils.memory.records import docs_root
    try:
        root = docs_root(current_workspace()).resolve()
    except ValueError:
        root = None
    skip = {entry.split(" — ")[0].split()[-1].strip("`") for entry in printed}
    if target:
        skip.update(str(path) for path in target.repository_paths)
        skip.add(str(target.project_path))
    return [
        f"{name} ({row['edits']:.0f} edits, {row['reads']:.0f} reads)"
        for name, row in state.ranked_files(session_id, count, root, skip)
    ]


def _recent_decisions(text) -> list:
    """
    The newest context.md decisions, each clipped, as many as
    `inject_decisions` allows.
    """
    count = int(config_keys.value("inject_decisions"))
    match = re.search(
        r"^## Decisions[ \t]*$(.*?)(?=^## |\Z)", text,
        re.DOTALL | re.MULTILINE,
    )
    if not match or count <= 0:
        return []
    lines = [
        line[2:].strip() for line in match.group(1).splitlines()
        if line.startswith("- ")
    ]
    clipped = []
    for line in lines[-count:]:
        if len(line) > 200:
            line = line[:199].rstrip() + "…"
        clipped.append(line)
    return clipped


def _age_line(text) -> str:
    """
    When context.md was last updated and how long ago.
    """
    match = re.search(r"^last_updated:\s*(.+)$", text, re.MULTILINE)
    if not match:
        return ""
    try:
        stamp = datetime.strptime(match.group(1).strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return ""
    minutes = max(0, int((datetime.now() - stamp).total_seconds() // 60))
    if minutes < 60:
        ago = f"{minutes} min ago"
    elif minutes < 2880:
        ago = f"{minutes // 60} h ago"
    else:
        ago = f"{minutes // 1440} days ago"
    return f"context.md updated {stamp:%Y-%m-%d %H:%M}, {ago}"


def _prune_stop(target) -> str:
    """
    The hard prune-stop text when the target project's Decisions
    reach the limit, else "".
    """
    if not target or not target.project_path:
        return ""
    from ..kind.entry.decision import Decision, prune_stop_text
    try:
        return prune_stop_text(len(Decision.read(Path(target.project_path))))
    except Exception:
        return ""
