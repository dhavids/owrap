"""
Manual context and record updates: print the target files and rules,
then record the result of the edit.
"""
import os
import sys
import time

from . import state
from .dispatch import read_opencode_status_detail
from .excerpt import (
    extract_codex_excerpt_lines, extract_excerpt_lines, last_attach_ts_ns,
    latest_event_ns, read_after, read_end,
)
from .origin import branch_origin, missing_tags, next_tags
from .records import apply_record_output, bullet_key, validate_output
from .templates import (
    CTX_CONTEXT_BLOCK, CTX_PROJECT_BLOCK, CTX_REPOSITORY_BLOCK,
)
from ..utils import config_keys
from ..utils.constants import REPOSITORY_HEADINGS
from ..utils.io.filelock import file_lock
from ..utils.log import rtlog
from ..utils.memory.records import resolve_memory_target
from ..utils.paths import (
    claude_transcript_path, codex_transcript_path, context_path,
    ctx_state_lock_path, get_workspace_path,
)
from ..utils.session.resolver import (
    _parse, owrap_sid_for_ccsid, owrap_sid_for_codex_session_id, session_file,
)


def _window():
    """
    The calling window's (ccsid, source, owrap session id); exits when
    it is not attached.
    """
    ccsid = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    source = "claude"
    if not ccsid:
        ccsid = os.environ.get("CODEX_SESSION_ID", "").strip()
        source = "codex"
    if not ccsid:
        print("No Claude or Codex session ID — run this from an attached window")
        sys.exit(1)
    owrap_sid = (
        owrap_sid_for_codex_session_id(ccsid) if source == "codex"
        else owrap_sid_for_ccsid(ccsid)
    )
    if not owrap_sid:
        print("No owrap session attached to this window — run `owrap attach` first")
        sys.exit(1)
    return ccsid, source, owrap_sid


def transcript_file(owrap_sid: str):
    """
    The fixed transcript.txt, next to the session's context.md.
    """
    return context_path(owrap_sid).with_name("transcript.txt")


def output_file(owrap_sid: str):
    """
    The fixed output.md the planner writes, next to context.md.
    """
    return context_path(owrap_sid).with_name("output.md")


def write_transcript(
    ccsid: str, source: str, owrap_sid: str, mode: str,
) -> dict:
    """
    Write what happened since `mode`'s mark to transcript.txt (the newest
    part when over the limit) and return its size, the dropped chars and
    the ceiling the update will move the marks to.
    """
    transcript = (
        codex_transcript_path(ccsid) if source == "codex"
        else claude_transcript_path(ccsid, get_workspace_path())
    )
    target = transcript_file(owrap_sid)
    if transcript is None or not transcript.exists():
        target.write_text("(no transcript found)")
        return {"chars": 0, "dropped": 0, "ceiling": None}
    counters = state.read_window_state(owrap_sid, ccsid)
    lines = read_after(
        transcript,
        min(state.mark_ns(counters, "ctx"), state.mark_ns(counters, "pctx")),
    )
    mark = max(
        state.mark_ns(counters, mode), last_attach_ts_ns(lines, owrap_sid),
    )
    texts = (
        extract_codex_excerpt_lines(lines, mark) if source == "codex"
        else extract_excerpt_lines(lines, mark)
    )
    state.record_files(owrap_sid, lines)
    texts += [
        f"[Touched] {e['path']}" + (f" — {e['note']}" if e.get("note") else "")
        for e in state.load_touched_entries(owrap_sid, ccsid)
    ]
    text = "\n\n".join(texts) or "(nothing new since the last update)"
    limit = config_keys.ctx_limit()
    dropped = max(0, len(text) - limit)
    if dropped:
        text = text[-limit:]
    target.write_text(text)
    rtlog.log(
        "ctx.transcript", mode=mode, window=ccsid, chars=len(text),
        dropped=dropped, since=mark,
    )
    if dropped:
        rtlog.log(
            "ctx.truncated", mode=mode, window=ccsid, dropped=dropped, limit=limit,
        )
    return {
        "chars": len(text), "dropped": dropped,
        "ceiling": latest_event_ns(lines),
    }


def get_transcript(mode: str = "ctx") -> None:
    """
    Write transcript.txt for this window and print its path and size.
    """
    ccsid, source, owrap_sid = _window()
    info = write_transcript(ccsid, source, owrap_sid, mode)
    print(f"{transcript_file(owrap_sid)} ({info['chars']} chars)")
    if info["dropped"]:
        print(f"the oldest {info['dropped']} chars were dropped (limit)")


def template(subproject: str = None, mode: str = "ctx") -> None:
    """
    Write transcript.txt and print the update instructions for `mode`
    (`ctx`: the Context block; `pctx`: Context, Project and Repository
    blocks): read the transcript, write output.md, run `done`.
    """
    ccsid, source, owrap_sid = _window()
    sf_path = session_file(owrap_sid)
    session_data = _parse(sf_path) if sf_path.exists() else {}
    if subproject is not None and session_data.get("target_kind") == "project":
        session_data = dict(session_data)
        session_data["subproject_id"] = "" if subproject == "main" else subproject

    target = (
        resolve_memory_target(session_data)
        if session_data.get("target_kind") else None
    )
    with_records = mode == "pctx" and target is not None

    detail = read_opencode_status_detail()
    status_line = f"opencode status: {detail['status']}"
    if detail["reason"]:
        status_line += f" ({detail['reason']})"
    print(status_line)

    info = write_transcript(ccsid, source, owrap_sid, mode)
    print(
        f"1. Read {transcript_file(owrap_sid)} ({info['chars']} chars) — "
        "the transcript since the last update.",
    )
    if info["dropped"]:
        print(f"   The oldest {info['dropped']} chars were dropped (limit).")
    print(
        f"2. Write {output_file(owrap_sid)} with only the blocks below — "
        "omit a block or heading with nothing new. Updates only add: never "
        "mark anything stale or restate a fact; only `--prune` removes "
        "project and repository entries. `done` merges your output.\n"
        f"3. Run `owrap {'pctx' if mode == 'pctx' else 'ctx'} done`.\n"
    )

    print(f"# Context — merged into {context_path(owrap_sid)}")
    print(CTX_CONTEXT_BLOCK)

    snapshot = {}
    if with_records:
        if target.project_path:
            record_kind = "Subproject" if target.subproject_id else "Project"
            record_id = target.subproject_id or target.project_id
            print(CTX_PROJECT_BLOCK.format(
                record_kind=record_kind, record_id=record_id,
            ))
        for repo_id, repo_path in zip(
            target.repository_ids, target.repository_paths,
        ):
            print(CTX_REPOSITORY_BLOCK.format(repo_id=repo_id))
            _print_origin(owrap_sid, repo_id, repo_path)
            snapshot[repo_id] = _snapshot(owrap_sid, repo_id, repo_path)
    elif mode == "pctx":
        print("No project/repository target configured for this session.")

    with file_lock(ctx_state_lock_path(owrap_sid)):
        ctx_state_data = state.read_ctx_state(owrap_sid)
        ctx_state_data["ctx"]["manual_started_ts"] = time.time()
        ctx_state_data["ctx"]["manual_repositories"] = snapshot
        ctx_state_data["ctx"]["manual_mode"] = mode
        ctx_state_data["ctx"]["manual_ceiling_ns"] = info["ceiling"]
        ctx_state_data["ctx"]["manual_subproject"] = subproject
        state.write_ctx_state(owrap_sid, ctx_state_data)
    output_file(owrap_sid).unlink(missing_ok=True)


def _snapshot(owrap_sid: str, repo_id: str, repo_path) -> dict:
    """
    Return a repository record's current fact keys and branch origin.
    """
    text = repo_path.read_text() if repo_path.exists() else ""
    origin = branch_origin(owrap_sid, repo_id)
    return {
        "keys": sorted({
            bullet_key(line) for line in text.splitlines()
            if line.startswith("- ")
        }),
        "origin": list(origin) if origin else None,
    }


def _print_origin(owrap_sid: str, repo_id: str, repo_path) -> None:
    """
    Print the origin tag to end the first new line of each repository
    section with, when the session works on a branch of `repo_id` or the
    section's last entry came from one.
    """
    origin = branch_origin(owrap_sid, repo_id)
    text = repo_path.read_text() if repo_path.exists() else ""
    tags = next_tags(text, origin, REPOSITORY_HEADINGS)
    if not origin and not any(tags.values()):
        return
    if origin:
        print(f"This session works on branch `{origin[0]}` at `{origin[1]}`.")
    else:
        print("This session works on the base checkout.")
    print(
        "End the first NEW line under each heading with the tag below and "
        "leave the later lines of the same run untagged:"
    )
    for heading, tag in tags.items():
        print(f"  {heading[3:]}: {tag or 'no tag'}")
    print()


def done(error: str = None, force: bool = False) -> None:
    """
    Record a manual update as `ok`, or `failed` when `error` is given.
    A written output.md is merged first (invalid output exits 2);
    without one, a hand edit of a target file must have happened and,
    unless `force`, carry branch tags on new repository facts. The marks
    the update's mode covers move to the ceiling captured at `template`.
    """
    ccsid, source, owrap_sid = _window()
    ctx_state_data = state.read_ctx_state(owrap_sid)["ctx"]
    mode = ctx_state_data.get("manual_mode", "ctx")

    if not error:
        if output_file(owrap_sid).exists():
            _merge_output(owrap_sid, mode, ctx_state_data)
        else:
            _check_manual_update_happened(owrap_sid)
            if not force:
                _check_origin_tags(owrap_sid)

    window_state = state.read_window_state(owrap_sid, ccsid)
    ceiling = ctx_state_data.get("manual_ceiling_ns")
    if ceiling is None:
        transcript = (
            codex_transcript_path(ccsid) if source == "codex"
            else claude_transcript_path(ccsid, get_workspace_path())
        )
        if transcript is not None and transcript.exists():
            ceiling = latest_event_ns(read_end(transcript))
    if ceiling is not None:
        state.advance_marks(window_state, mode, ceiling, by="planner")
        state.write_window_state(owrap_sid, window_state, ccsid)

    status = "failed" if error else "ok"
    rtlog.log(
        "ctx.update", mode=mode, trigger="manual", ok=not error,
        window=ccsid, reason=error,
    )
    state.set_ctx_dispatch_result(owrap_sid, status, kind="manual", reason=error)
    state.clear_touched_entries(owrap_sid, ccsid)
    with file_lock(ctx_state_lock_path(owrap_sid)):
        data = state.read_ctx_state(owrap_sid)
        for key in ("manual_started_ts", "manual_mode", "manual_ceiling_ns"):
            data["ctx"].pop(key, None)
        state.write_ctx_state(owrap_sid, data)
    if error:
        print(f"Marked session {owrap_sid}'s manual update as failed: {error}")
    else:
        print(f"Marked session {owrap_sid}'s {mode} update as done manually.")


def _merge_output(owrap_sid: str, mode: str, ctx_state_data: dict) -> None:
    """
    Merge the planner's output.md into context.md (and, for `pctx`, the
    project and repository records), then set it aside as
    output.applied.md. Exits 2 when it is not usable.
    """
    path = output_file(owrap_sid)
    text = path.read_text()
    session_data = _parse(session_file(owrap_sid))
    subproject = ctx_state_data.get("manual_subproject")
    if subproject is not None and session_data.get("target_kind") == "project":
        session_data = dict(session_data)
        session_data["subproject_id"] = "" if subproject == "main" else subproject
    target = (
        resolve_memory_target(session_data)
        if mode == "pctx" and session_data.get("target_kind") else None
    )
    if not validate_output(text, True, False):
        rtlog.log("ctx.merge", mode=mode, ok=False, reason="no Context/Focus")
        print(
            f"ERROR: {path} has no `# Context` block with a `## Focus` "
            "heading. Fix it, or pass --error \"<reason>\" to record a failure."
        )
        sys.exit(2)
    project_path = project_section = None
    repository_paths = {}
    if target is not None:
        project_path = target.project_path
        if project_path:
            record_kind = "Subproject" if target.subproject_id else "Project"
            project_section = (
                f"{record_kind}: {target.subproject_id or target.project_id}"
            )
        repository_paths = dict(zip(target.repository_ids, target.repository_paths))
    project_snapshot = (
        project_path.read_bytes() if project_path and project_path.exists()
        else None
    )
    apply_record_output(
        text, context_path(owrap_sid), project_path, repository_paths,
        owrap_sid, project_snapshot, None, None, project_section,
    )
    path.replace(path.with_name("output.applied.md"))
    rtlog.log("ctx.merge", mode=mode, chars=len(text))


def _check_origin_tags(owrap_sid: str) -> None:
    """
    Refuse with an error (exit 2) if a repository fact added since
    `owrap ctx get template` ran has no origin tag where both the
    template-time and the current origin require one.
    """
    snapshot = state.read_ctx_state(owrap_sid)["ctx"].get(
        "manual_repositories", {},
    )
    session_data = _parse(session_file(owrap_sid))
    target = (
        resolve_memory_target(session_data)
        if session_data.get("target_kind") else None
    )
    if not snapshot or target is None:
        return
    problems = []
    for repo_id, path in zip(target.repository_ids, target.repository_paths):
        before = snapshot.get(repo_id)
        if before is None or not path.exists():
            continue
        origins = [
            tuple(before["origin"]) if before["origin"] else None,
            branch_origin(owrap_sid, repo_id),
        ]
        problems += [
            (repo_id, heading, line, tag) for heading, line, tag in missing_tags(
                path.read_text(), set(before["keys"]), origins,
                REPOSITORY_HEADINGS, bullet_key,
            )
        ]
    if not problems:
        return
    print("ERROR: new repository facts are missing their branch tag:")
    for repo_id, heading, line, tag in problems:
        print(f"  {repo_id} {heading[3:]}: {line}  ->  end it with {tag}")
    print("Add the tags, or pass --force to skip this check.")
    sys.exit(2)


def _check_manual_update_happened(owrap_sid: str) -> None:
    """
    Exit with status 2 if no target file has changed since the manual
    template was printed.
    """
    ctx_state_data = state.read_ctx_state(owrap_sid)
    started_ts = ctx_state_data["ctx"].get("manual_started_ts")
    if started_ts is None:
        return

    target_paths = [context_path(owrap_sid)]
    sf_path = session_file(owrap_sid)
    session_data = _parse(sf_path) if sf_path.exists() else {}
    target = (
        resolve_memory_target(session_data)
        if session_data.get("target_kind") else None
    )
    if target is not None:
        if target.project_path:
            target_paths.append(target.project_path)
        target_paths.extend(target.repository_paths)

    changed = any(
        p.exists() and p.stat().st_mtime > started_ts for p in target_paths
    )
    if not changed:
        print(
            "ERROR: none of the target files `owrap ctx get template` listed have "
            "changed since it ran — nothing looks actually updated. Edit "
            "the files, or pass --error \"<reason>\" if the manual "
            "update itself failed."
        )
        sys.exit(2)
