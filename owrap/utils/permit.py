"""
The permission hook: decides one tool call against a workspace's
staged rules.
"""
import fnmatch
import json
import os
import sys
from pathlib import Path

from .paths import (
    CONFIGS_DIR, DAEMON_PID_FILE, _read_config, get_workspace_config,
)
from .session.resolver import owrap_sid_for_ccsid, owrap_sid_for_codex_session_id


def daemon_alive() -> bool:
    """
    Whether the pid file names a running process.
    """
    try:
        os.kill(int(DAEMON_PID_FILE.read_text().strip()), 0)
        return True
    except (ValueError, OSError):
        return False


def run_hook(workspace: str = None) -> None:
    """
    Read one tool-call payload as JSON from stdin and write the
    allow/deny decision to stdout.
    """
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {})
    session_id = data.get("session_id", "")
    codex_session = bool(session_id and owrap_sid_for_codex_session_id(session_id))
    claude_session = bool(session_id and owrap_sid_for_ccsid(session_id))
    is_codex = codex_session or (workspace is not None and not claude_session)
    event = data.get("hook_event_name", "PreToolUse") if is_codex else "PreToolUse"

    ws_name = workspace or _read_config().get("default_workspace", "")
    if workspace:
        ws_path = get_workspace_config(workspace).get("workspace")
        cwd = data.get("cwd")
        if not ws_path or not cwd or not Path(cwd).resolve().is_relative_to(
            Path(ws_path).expanduser().resolve()
        ):
            deny("Codex hook workspace does not match its staged rules.", event)
            return
    suffix = "_codex_permit.json" if is_codex else "_permit.json"
    permit_path = CONFIGS_DIR / f"{ws_name}{suffix}"
    if is_codex and not permit_path.exists():
        permit_path = CONFIGS_DIR / f"{ws_name}_permit.json"

    if not permit_path.exists():
        if workspace:
            deny(f"No staged permit rules for '{ws_name}'; run `owrap sync`.", event)
        sys.exit(0)

    permit = json.loads(permit_path.read_text())
    if isinstance(permit, dict) and permit.get("bypass_all"):
        allow(event, is_codex)
        return
    rules = permit.get("rules", permit) if isinstance(permit, dict) else permit
    orun_cmd = (
        permit.get("orun_cmd", "~/bin/orun") if isinstance(permit, dict)
        else "~/bin/orun"
    )
    if any(rule_matches(rule, tool, inp) for rule in rules):
        allow(event, is_codex)
        return
    deny(denial_reason(tool, inp, orun_cmd), event)


def rule_matches(rule: str, tool: str, inp: dict) -> bool:
    if "(" not in rule:
        return rule == tool
    rtool, rest = rule.split("(", 1)
    if rtool != tool:
        return False
    pattern = rest.rstrip(")")
    if tool == "Bash":
        subject = inp.get("command", "")
    elif tool in ("Write", "Edit", "Read"):
        subject = inp.get("file_path", "")
    else:
        return True
    if fnmatch.fnmatch(subject, pattern):
        return True
    try:
        stem = pattern.split("*")[0]
        expanded = str(Path(stem).expanduser()) + ("*" if "*" in pattern else "")
        return fnmatch.fnmatch(subject, expanded)
    except Exception:
        return False


def denial_reason(tool: str, inp: dict, orun_cmd: str) -> str:
    if tool == "Bash":
        subject = inp.get("command", "")
        label = f"Bash({subject})" if subject else "Bash"
    elif tool in ("Write", "Edit", "Read"):
        subject = inp.get("file_path", "")
        label = f"{tool}({subject})" if subject else tool
    else:
        label = tool
    return (
        f"Blocked: {label}. Use {orun_cmd} --msg \"<instruction>\" for short "
        f"tasks, or write a task file and run {orun_cmd} for longer ones."
    )


def allow(event: str, is_codex: bool = False) -> None:
    if event == "PermissionRequest":
        output = {"hookEventName": event, "decision": {"behavior": "allow"}}
    elif is_codex:
        return
    else:
        output = {"hookEventName": event, "permissionDecision": "allow"}
    print(json.dumps({"hookSpecificOutput": output}))


def deny(reason: str, event: str = "PreToolUse") -> None:
    if event == "PermissionRequest":
        output = {
            "hookEventName": event,
            "decision": {"behavior": "deny", "message": reason},
        }
    else:
        output = {
            "hookEventName": event,
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    print(json.dumps({"hookSpecificOutput": output}))
