"""
Planner drivers: what a dynamic scenario needs from a real planner session.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

SESSION_VARS = ("SESSION_ID", "OWRAP_", "CLAUDE", "CODEX", "OPENCODE_RUN_ID")


class Planner:
    """
    One planner harness. A subclass says how to run a headless turn, where
    its transcript and hook settings live, and how to read the events.
    """

    name = ""
    default_model = ""
    budget_usd = "0.5"

    def binary(self):
        """
        Path of the planner's command line tool, or None when missing.
        """
        return None

    def turn(self, env, session: list, prompt: str, model: str = None,
             budget: str = None, allow: list = None):
        """
        Run one headless turn and return its events, or None when the planner
        could not be used. `session` selects the session to start or resume.
        """
        raise NotImplementedError(f"no dynamic driver for planner {self.name}")

    def start_args(self, window: str) -> list:
        raise NotImplementedError

    def resume_args(self, window: str, fork: bool = False) -> list:
        raise NotImplementedError

    def hooks_file(self, env) -> Path:
        raise NotImplementedError

    def transcript_dir(self, env) -> Path:
        raise NotImplementedError

    def compact_prompt(self) -> str:
        raise NotImplementedError

    def compacted(self, saved: str) -> bool:
        """
        True when the saved transcript text shows a finished compaction.
        """
        raise NotImplementedError

    def hook_errors(self, saved: str) -> bool:
        raise NotImplementedError

    def reply(self, events: list) -> str:
        raise NotImplementedError

    def tool_calls(self, events: list) -> list:
        """
        Return the (tool name, input) of every tool call in `events`.
        """
        raise NotImplementedError

    def usage(self, events: list):
        """
        Return what one turn cost as a dict of `cost_usd`, `input`, `cache_write`,
        `cache_read`, `output`, `duration_ms`, or None when the planner does
        not report it.
        """
        return None

    def fill(self, events: list):
        """
        Return how full the context window was after the turn as a dict of
        `tokens`, `window` and `pct`, or None when the planner does not report it.
        """
        return None

    def environ(self) -> dict:
        return {
            key: value for key, value in os.environ.items()
            if not key.startswith(SESSION_VARS)
        }


class Claude(Planner):
    """
    Claude Code run headless with `claude -p`.
    """

    name = "claude"
    default_model = "haiku"

    def binary(self):
        return shutil.which("claude")

    def start_args(self, window: str) -> list:
        return ["--session-id", window]

    def resume_args(self, window: str, fork: bool = False) -> list:
        return ["--resume", window] + (["--fork-session"] if fork else [])

    def hooks_file(self, env) -> Path:
        return env.workspace / ".claude" / "settings.local.json"

    def transcript_dir(self, env) -> Path:
        project = re.sub(r"[^A-Za-z0-9]", "-", str(env.workspace))
        return Path.home() / ".claude" / "projects" / project

    def compact_prompt(self) -> str:
        return "/compact"

    def compacted(self, saved: str) -> bool:
        return "compact_boundary" in saved

    def hook_errors(self, saved: str) -> bool:
        return "hook_non_blocking_error" in saved or "hook_blocking_error" in saved

    def turn(self, env, session: list, prompt: str, model: str = None,
             budget: str = None, allow: list = None):
        excluded = [
            str(folder / name) for folder in env.workspace.parents
            for name in ("CLAUDE.md", "CLAUDE.local.md")
        ]
        command = [
            self.binary(), "-p", "--model", model or env.model or self.default_model,
            *session, "--setting-sources", "project,local",
            "--settings", json.dumps({"claudeMdExcludes": excluded}),
            "--output-format", "stream-json", "--verbose", "--include-hook-events",
            "--max-budget-usd", budget or self.budget_usd,
        ]
        if allow:
            command += ["--allowedTools", *allow]
        command += ["--", prompt]
        try:
            result = subprocess.run(
                command, cwd=env.workspace, env=self.environ(), text=True,
                capture_output=True, timeout=300,
            )
        except subprocess.TimeoutExpired:
            result = None
        events = []
        for line in (result.stdout.splitlines() if result else []):
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if result is None or result.returncode != 0:
            env.fallback = True
            detail = (result.stdout + result.stderr)[-800:] if result else "timed out"
            print(f"  {self.name} unavailable for {prompt[:30]!r}: {detail}")
            return None
        return events

    def reply(self, events: list) -> str:
        return " ".join(
            str(event.get("result", "")) for event in events
            if event.get("type") == "result"
        )

    def usage(self, events: list):
        result = self._result(events)
        if result is None or "usage" not in result:
            return None
        used = result["usage"]
        return {
            "cost_usd": result.get("total_cost_usd", 0.0),
            "input": used.get("input_tokens", 0),
            "cache_write": used.get("cache_creation_input_tokens", 0),
            "cache_read": used.get("cache_read_input_tokens", 0),
            "output": used.get("output_tokens", 0),
            "duration_ms": result.get("duration_ms", 0),
        }

    def fill(self, events: list):
        result = self._result(events)
        last = None
        for event in events:
            message = event.get("message")
            if event.get("type") == "assistant" and isinstance(message, dict):
                last = message.get("usage") or last
        models = (result or {}).get("model_usage_since_last_result") or {}
        window = max((m.get("contextWindow", 0) for m in models.values()), default=0)
        if not last or not window:
            return None
        tokens = (
            last.get("input_tokens", 0) + last.get("cache_creation_input_tokens", 0)
            + last.get("cache_read_input_tokens", 0)
        )
        pct = round(100 * tokens / window, 1)
        return {"tokens": tokens, "window": window, "pct": pct}

    @staticmethod
    def _result(events: list):
        found = [event for event in events if event.get("type") == "result"]
        return found[-1] if found else None

    def tool_calls(self, events: list) -> list:
        calls = []
        for event in events:
            message = event.get("message", {})
            content = message.get("content", []) if isinstance(message, dict) else []
            if isinstance(content, list):
                calls += [
                    (block.get("name", ""), block.get("input", {}))
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "tool_use"
                ]
        return calls


class Codex(Planner):
    """
    Placeholder: no dynamic driver for Codex yet.
    """

    name = "codex"

    def binary(self):
        return None


PLANNERS = {planner.name: planner for planner in (Claude(), Codex())}


def get(name: str) -> Planner:
    return PLANNERS[name]
