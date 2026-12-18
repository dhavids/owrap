"""
Disposable owrap environment for one dynamic scenario run.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import planner as planners

DEV_ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = DEV_ROOT / "files" / "dynamic-runs"
SESSION_VARS = planners.SESSION_VARS


class CheckFailed(Exception):
    """
    A scenario cannot continue.
    """


# The transcript limit test sessions use; the real default is 100000
TEST_CTX_LIMIT = 20000


class Env:
    """
    A fresh home, owrap state and workspace under `files/dynamic-runs`.
    """

    def __init__(self, name: str, no_api: bool = False, planner: str = "claude",
                 model: str = None):
        self.root = RUNS_DIR / f"{name}-{time.strftime('%H%M%S')}-{os.getpid()}"
        self.home = self.root / "home"
        self.state = self.root / "state"
        self.workspace = self.root / "dyn"
        self.docs = self.workspace / "docs" / "research"
        self.repo = self.workspace / "repo"
        self.shim = self.root / "bin" / "owrap"
        self.no_api = no_api
        self.planner = planners.get(planner)
        self.model = model
        self.hide_opencode = False
        self.failures = []
        self.passed = 0
        self.fallback = False

    @property
    def project_file(self) -> Path:
        return self.docs / "projects" / "demo" / "main.md"

    def check(self, label: str, condition, detail: str = "") -> bool:
        """
        Record and print one expectation.
        """
        if condition:
            self.passed += 1
            print(f"  ok    {label}")
        else:
            self.failures.append(label)
            print(f"  FAIL  {label}")
            if detail:
                print("        " + str(detail)[-800:].replace("\n", "\n        "))
        return bool(condition)

    def require(self, label: str, condition, detail: str = "") -> None:
        """
        `check`, stopping the scenario on failure.
        """
        if not self.check(label, condition, detail):
            raise CheckFailed(label)

    def environ(self, window: str = None) -> dict:
        env = {
            key: value for key, value in os.environ.items()
            if not key.startswith(SESSION_VARS)
        }
        env.update(HOME=str(self.home), OWRAP_HOME=str(self.state))
        if self.hide_opencode:
            env["PATH"] = ":".join(
                folder for folder in env.get("PATH", "").split(":")
                if not os.access(os.path.join(folder, "opencode"), os.X_OK)
            )
        if window:
            env["CLAUDE_CODE_SESSION_ID"] = window
        return env

    def owrap(self, *args, window: str = None, stdin: str = None, sid: str = None):
        """
        Run one owrap command against this environment.
        """
        env = self.environ(window)
        if sid:
            env["SESSION_ID"] = sid
        result = subprocess.run(
            [sys.executable, "-m", "owrap.cli", *args], cwd=DEV_ROOT, env=env,
            input=stdin, text=True, capture_output=True, timeout=90,
        )
        result.out = result.stdout + result.stderr
        return result

    def shell(self, command: str, window: str = None, stdin: str = None):
        """
        Run a generated hook command, pointed at this environment's launcher.
        """
        launcher = str(DEV_ROOT / "files" / "bin" / "owrap")
        result = subprocess.run(
            command.replace(launcher, str(self.shim)), shell=True,
            env=self.environ(window), input=stdin, text=True,
            capture_output=True, timeout=90,
        )
        result.out = result.stdout + result.stderr
        return result

    def setup(self) -> None:
        """
        Write sample records, run `owrap setup`, and set test config.
        """
        self.home.mkdir(parents=True)
        self.repo.mkdir(parents=True)
        self._record("projects", "demo", "repositories: [demo-repo]\nsubprojects: {}\n")
        self._record("repositories", "demo-repo", f"checkout: {self.repo}\n")
        self.shim.parent.mkdir(parents=True)
        self.shim.write_text(
            f"#!/bin/sh\nexport HOME={shlex.quote(str(self.home))} "
            f"OWRAP_HOME={shlex.quote(str(self.state))}\n"
            f"cd {shlex.quote(str(DEV_ROOT))} && "
            f'exec {shlex.quote(sys.executable)} -m owrap.cli "$@"\n'
        )
        self.shim.chmod(0o755)
        result = self.owrap(
            "setup", str(self.workspace),
            "--planner", self.planner.name, "--executor", "opencode",
        )
        self.require("setup succeeds", result.returncode == 0, result.out)

        dev = json.loads(
            (DEV_ROOT / "files" / "state" / "configs" / "marl-dev.json").read_text()
        )
        models = {
            key: "invalid/no-such-model" if self.no_api else dev.get(key)
            for key in ("context_manager_model", "context_fallback_model")
        }
        self.configure(
            owrap_runner_enabled=False, owrap_context_manager_enabled=True,
            daemon_lifetime_s=30, daemon_interval_s=1, **models,
            # Small limits, so short test sessions reach ctx (4000) and pctx (12000)
            ctx_limit_chars=TEST_CTX_LIMIT,
        )

    def configure(self, **values) -> None:
        path = self.state / "configs" / "dyn.json"
        config = json.loads(path.read_text())
        config.update(values)
        path.write_text(json.dumps(config, indent=2))

    def start(self, window: str = None) -> tuple:
        """
        Start a session on the sample project and return (window, session id).
        """
        window = window or str(uuid.uuid4())
        result = self.owrap("start", "project", "demo", window=window)
        sid = self.exported(result.out)
        self.require("session starts", result.returncode == 0 and sid, result.out)
        return window, sid

    def context(self, sid: str) -> Path:
        return self.state / "sessions" / sid / "context.md"

    def transcript(self, window: str) -> Path:
        project = str(self.workspace).replace("/", "-")
        return self.home / ".claude" / "projects" / project / f"{window}.jsonl"

    def source_files(self, *names) -> list:
        paths = [self.repo / name for name in names]
        for path in paths:
            path.write_text(f"def {path.stem}():\n    return 1\n")
        return paths

    def add_turn(self, window: str, edited: list, task: str) -> None:
        """
        Append a Claude transcript turn that edits `edited` and states `task`.
        """
        path = self.transcript(window)
        path.parent.mkdir(parents=True, exist_ok=True)
        entries = [self._entry("user", [{"type": "text", "text": task}])]
        for number, file in enumerate(edited):
            call = f"call-{uuid.uuid4().hex}"
            detail = (
                f"I changed {file}: the function {file.stem}() now validates its "
                f"input, logs each rejected value and returns a result object. "
                f"Reviewing {file} is needed to finish the task: {task} "
            )
            entries.append(self._entry("assistant", [
                {"type": "text", "text": detail * 14},
                {"type": "tool_use", "id": call, "name": "Edit",
                 "input": {"file_path": str(file)}},
            ]))
            entries.append(self._entry("user", [
                {"type": "tool_result", "tool_use_id": call, "content": "updated"},
            ]))
        with path.open("a") as handle:
            handle.writelines(json.dumps(entry) + "\n" for entry in entries)

    def close(self, keep: bool) -> None:
        if (self.state / "configs").is_dir():
            self.owrap("stop", "daemon")
        if not keep and not self.failures:
            shutil.rmtree(self.root, ignore_errors=True)

    def _record(self, kind: str, name: str, extra: str) -> None:
        folder = self.docs / kind / name
        folder.mkdir(parents=True)
        single = "project" if kind == "projects" else "repository"
        (folder / f"{name}.yaml").write_text(
            f"schema_version: 1\nkind: {single}\nid: {name}\ntitle: {name}\n"
            f"main: main.md\n{extra}"
        )
        (folder / "main.md").write_text(
            f"# {name}\n\n## Goals\n\n## Status\n\n## Decisions\n\n## Notes\n"
        )

    @staticmethod
    def _entry(kind: str, content: list) -> dict:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        return {"type": kind, "timestamp": stamp, "message": {"content": content}}

    @staticmethod
    def exported(output: str) -> str:
        marker = "__OWRAP_EXPORT__ SESSION_ID="
        found = [
            line.split("=", 1)[1].strip() for line in output.splitlines()
            if line.startswith(marker)
        ]
        return found[-1] if found else ""
