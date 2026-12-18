"""
Transcript timestamp parsing, tail reading, per-file tool-call counts and
new-content excerpt extraction, for both Claude Code (JSONL transcript) and
Codex (JSONL rollout) sessions.
"""
import json
import re
import shlex
from datetime import datetime, timezone
from pathlib import Path

from ..utils.parser.text import extract_useful_lines

MAX_RESULT_CHARS = 100
# A user prompt is clipped to this; the assistant text around it carries the rest.
MAX_USER_CHARS = 600

# The input field holding each tool's path, and the field whose length
# counts as the amount changed
PATH_FIELDS = {
    "Read": ("file_path", ""), "Edit": ("file_path", "new_string"),
    "Write": ("file_path", "content"),
    "NotebookEdit": ("notebook_path", "new_source"),
}


def ts_ns(stamp) -> int | None:
    """
    Parse a transcript entry's `timestamp` field (ISO-8601, `Z` suffix)
    into integer nanoseconds since epoch. None if missing or unparseable.
    """
    if not isinstance(stamp, str):
        return None
    try:
        value = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp() * 1_000_000_000)


def latest_event_ns(lines):
    """
    Return the newest transcript timestamp in nanoseconds, or None.
    """
    latest = None
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = ts_ns(entry.get("timestamp"))
        if ts is not None:
            latest = max(latest or ts, ts)
    return latest


def lines_up_to_ceiling(lines: list, ceiling_ns: int) -> list:
    """
    Drop transcript lines timestamped after `ceiling_ns`; lines with no
    parseable timestamp are kept.
    """
    kept = []
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            kept.append(line)
            continue
        ts = ts_ns(entry.get("timestamp"))
        if ts is not None and ts > ceiling_ns:
            continue
        kept.append(line)
    return kept


def fmt_ts_ns(ns: int) -> str:
    """
    Render a nanosecond timestamp as UTC ISO-8601, for log messages.
    """
    if not ns:
        return "(start)"
    return datetime.fromtimestamp(
        ns / 1_000_000_000, tz=timezone.utc,
    ).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def last_attach_ts_ns(lines: list, owrap_sid: str) -> int:
    """
    Return the nanosecond timestamp of the latest
    `__OWRAP_EXPORT__ SESSION_ID=<owrap_sid>` marker in the transcript,
    or 0 if there is none.
    """
    marker = f"__OWRAP_EXPORT__ SESSION_ID={owrap_sid}"
    latest = 0
    for line in lines:
        if marker not in line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = ts_ns(entry.get("timestamp"))
        if ts is not None:
            latest = max(latest, ts)
    return latest


def is_context_update_request(text: str) -> bool:
    """
    True when a prompt asks for a context or record update.
    """
    command = (
        r"(?:--mpctx|--mctx|--pctx|--uallm|--muall|--uall|--ctx|--updr"
        r"|owrap\s+(?:(?:start|done|get|add|wait)\s+)?(?:ctx|pctx|updr|request))\b"
    )
    return bool(
        re.search(rf"^\s*`?{command}", text, re.IGNORECASE)
        or re.search(
            rf"\b(?:run|do|try|execute|rerun|another)\b[^\n]{{0,80}}{command}",
            text, re.IGNORECASE,
        )
    )


def is_context_update_command(command: str) -> bool:
    """
    True when a shell command runs an owrap context or record update.
    """
    return bool(re.search(
        r"(?:^|[/\s])owrap\s+(?:(?:start|done|get|add|wait)\s+)?"
        r"(?:ctx|pctx|updr|request|ctx-worker)\b",
        command,
    ))


def has_recognized_transcript_entries(
    lines: list, cursor_ns: int, source: str,
) -> bool:
    """
    True when any entry after `cursor_ns` is of a type the source's
    extractor reads.
    """
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        entry_ts = ts_ns(entry.get("timestamp"))
        if entry_ts is None or entry_ts <= cursor_ns:
            continue
        payload = entry.get("payload", {})
        if source == "codex":
            if (entry.get("type") == "response_item"
                    and payload.get("type") == "message"):
                return True
            if (entry.get("type") == "event_msg"
                    and payload.get("type") in (
                        "user_message", "item_completed", "patch_apply_end",
                    )):
                return True
        elif entry.get("type") in ("assistant", "user"):
            return True
    return False


def user_prompt_line(prompt: str) -> str:
    """
    One `[User]` excerpt line for a prompt, clipped to `MAX_USER_CHARS`;
    "" for harness-injected text (commands, reminders, compaction notes).
    """
    prompt = prompt.strip()
    if not prompt or prompt.startswith("<"):
        return ""
    if prompt.startswith("This session is being continued"):
        return ""
    flat = " ".join(prompt.split())
    if len(flat) > MAX_USER_CHARS:
        flat = flat[:MAX_USER_CHARS] + " …"
    return f"[User] {flat}"


def extract_excerpt_lines(lines: list, cursor_ns: int) -> list:
    """
    Return the user's clipped prompts, assistant prose, Bash commands,
    file paths and the useful part of their results from transcript
    lines after `cursor_ns`.
    """
    texts = []
    pending = {}
    skip_update_turn = False
    for line in lines:
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        entry_type = entry.get("type")
        content = entry.get("message", {}).get("content", [])
        if not isinstance(content, list):
            continue
        if entry_type == "user":
            prompt = " ".join(
                block.get("text", "") for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
            if prompt.strip():
                skip_update_turn = is_context_update_request(prompt)
        entry_ts = ts_ns(entry.get("timestamp"))
        if entry_ts is None or entry_ts <= cursor_ns:
            continue
        if entry_type == "user" and prompt.strip() and not skip_update_turn:
            user_line = user_prompt_line(prompt)
            if user_line:
                texts.append(user_line)
        if entry_type == "assistant":
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text":
                    t = block.get("text", "")
                    if t.strip() and not skip_update_turn:
                        texts.append(t)
                elif btype == "tool_use":
                    name = block.get("name", "")
                    tool_input = block.get("input", {})
                    if name == "Bash":
                        cmd = tool_input.get("command", "")
                        if (cmd.strip() and not skip_update_turn
                                and not is_context_update_command(cmd)):
                            texts.append(f"$ {cmd}")
                            pending[block.get("id")] = name
                    elif name in ("Edit", "Write", "Read"):
                        path = tool_input.get("file_path", "")
                        if path and (not skip_update_turn or name != "Read"):
                            texts.append(f"[{name}] {path}")
                            pending[block.get("id")] = name
                    elif name == "NotebookEdit":
                        path = tool_input.get("notebook_path", "")
                        if path and not skip_update_turn:
                            texts.append(f"[{name}] {path}")
                            pending[block.get("id")] = name
        elif entry_type == "user":
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") != "tool_result":
                    continue
                tool_use_id = block.get("tool_use_id")
                if tool_use_id not in pending:
                    continue
                del pending[tool_use_id]
                result = block.get("content", "")
                if isinstance(result, list):
                    result = " ".join(
                        b.get("text", "") for b in result
                        if isinstance(b, dict) and b.get("type") == "text"
                    )
                if not isinstance(result, str):
                    continue
                result = result.strip()
                if result:
                    useful = extract_useful_lines(result, MAX_RESULT_CHARS)
                    texts.append(f"-> {useful}")
    return texts


def extract_codex_excerpt_lines(lines: list, cursor_ns: int) -> list:
    """
    Extract assistant messages and file changes from Codex rollouts
    timestamped after `cursor_ns`.
    """
    texts = []
    skip_update_turn = False
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = entry.get("payload", {})
        if entry.get("type") == "event_msg" and payload.get("type") == "user_message":
            message = payload.get("message", "")
            if isinstance(message, str):
                skip_update_turn = is_context_update_request(message)
        elif (
            entry.get("type") == "response_item"
            and payload.get("type") == "message"
        ):
            if payload.get("role") == "user":
                message = " ".join(
                    block.get("text", "") for block in payload.get("content", [])
                    if isinstance(block, dict)
                    and block.get("type") == "input_text"
                )
                if message.strip():
                    skip_update_turn = is_context_update_request(message)
        entry_ts = ts_ns(entry.get("timestamp"))
        if entry_ts is None or entry_ts <= cursor_ns:
            continue
        if entry.get("type") == "response_item":
            if payload.get("type") != "message" or payload.get("role") != "assistant":
                continue
            if skip_update_turn:
                continue
            for block in payload.get("content", []):
                if isinstance(block, dict) and block.get("type") == "output_text":
                    value = block.get("text", "")
                    if value.strip():
                        texts.append(value)
            continue
        if entry.get("type") != "event_msg":
            continue
        if payload.get("type") == "patch_apply_end" and payload.get("success"):
            for path in payload.get("changes", {}):
                texts.append(f"[FileChange] {path}")
            continue
        if payload.get("type") != "item_completed":
            continue
        item = payload.get("item", {})
        item_type = item.get("type")
        if item_type == "AgentMessage":
            if skip_update_turn:
                continue
            for block in item.get("content", []):
                if isinstance(block, dict) and block.get("type") == "text":
                    value = block.get("text", "")
                    if value.strip():
                        texts.append(value)
        elif item_type == "CommandExecution":
            command = item.get("command", [])
            include_command = (
                not skip_update_turn
                and not (isinstance(command, list) and command
                         and is_context_update_command(shlex.join(command)))
            )
            if include_command and isinstance(command, list) and command:
                texts.append(f"$ {shlex.join(command)}")
            if include_command:
                result = item.get("aggregated_output", "")
                if isinstance(result, str) and result.strip():
                    texts.append(
                        f"-> {extract_useful_lines(result, MAX_RESULT_CHARS)}"
                    )
        elif item_type == "FileChange":
            for path in item.get("changes", {}):
                texts.append(f"[FileChange] {path}")
    return texts


def _stamp_at(handle, offset: int):
    """
    The timestamp of the first line that starts after `offset` and has one,
    or None if the next 50 lines have none.
    """
    handle.seek(offset)
    handle.readline()
    for _ in range(50):
        line = handle.readline()
        if not line:
            return None
        try:
            stamp = ts_ns(json.loads(line).get("timestamp"))
        except (json.JSONDecodeError, AttributeError):
            continue
        if stamp is not None:
            return stamp
    return None


def read_after(path, after_ns: int) -> list:
    """
    The transcript lines from 256 KB before the first entry newer than
    `after_ns` to the end, at most the last 32 MB.
    """
    margin = 256 * 1024
    cap = 32 * 1024 * 1024
    size = Path(path).stat().st_size
    with open(path, "rb") as handle:
        low, high = 0, size
        # Find the offset where entries turn newer than the mark
        while high - low > margin:
            mid = (low + high) // 2
            stamp = _stamp_at(handle, mid)
            # An unknown stamp narrows toward the start, so more is read
            if stamp is None or stamp > after_ns:
                high = mid
            else:
                low = mid
        start = max(low - margin, size - cap, 0)
        handle.seek(start)
        # Drop the partial line the offset landed in
        if start:
            handle.readline()
        data = handle.read()
    return data.decode("utf-8", "replace").splitlines()


def read_end(path, size: int = 1024 * 1024) -> list:
    """
    The last `size` bytes of a transcript as whole lines.
    """
    with open(path, "rb") as handle:
        handle.seek(0, 2)
        start = max(0, handle.tell() - size)
        handle.seek(start)
        # Drop the partial line the offset landed in
        if start:
            handle.readline()
        return handle.read().decode("utf-8", "replace").splitlines()


def tally_files(lines: list, after_ns: int) -> tuple:
    """
    Count the file tool calls in transcript `lines` newer than `after_ns`;
    returns (per-file counts, newest timestamp seen).
    """
    found = {}
    newest = after_ns
    for line in lines:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "assistant":
            continue
        stamp = ts_ns(entry.get("timestamp"))
        content = entry.get("message", {}).get("content", [])
        if stamp is None or stamp <= after_ns or not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            fields = PATH_FIELDS.get(block.get("name"))
            tool_input = block.get("input", {})
            path = tool_input.get(fields[0], "") if fields else ""
            if not path:
                continue
            row = found.setdefault(
                path, {"reads": 0, "edits": 0, "chars": 0, "last_ns": 0},
            )
            if block["name"] == "Read":
                row["reads"] += 1
            else:
                row["edits"] += 1
                row["chars"] += len(str(tool_input.get(fields[1], "")))
            row["last_ns"] = max(row["last_ns"], stamp)
            newest = max(newest, stamp)
    return found, newest
