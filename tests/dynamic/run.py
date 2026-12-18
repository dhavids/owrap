#!/usr/bin/env python3
"""
Run dynamic scenarios against disposable environments. See PLAN.md.
"""
import argparse
import importlib
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import planner as planners
from harness import RUNS_DIR, CheckFailed, Env

SCENARIOS = (
    "sandbox", "setup_sync", "session_hooks", "context_model", "context_manual",
    "claude_hooks", "daemon", "records", "precompact_stdout", "compaction", "prune",
)
# Scenarios that run only when named
OPT_IN = ("claude_hooks", "precompact_stdout", "compaction", "prune")


def main() -> int:
    """
    Run the chosen scenarios. Exit 1 on a failed check, 3 when only the
    model was unavailable.
    """
    parser = argparse.ArgumentParser(description="Run owrap dynamic scenarios")
    parser.add_argument(
        "ids", nargs="*",
        help=f"{', '.join(SCENARIOS)} (default all except {', '.join(OPT_IN)})",
    )
    parser.add_argument("--repeat", type=int, default=1, help="runs per scenario")
    parser.add_argument("--keep", action="store_true", help="keep passing run folders")
    parser.add_argument("--no-api", action="store_true", help="force the model to fail")
    parser.add_argument(
        "--planner", "--agent", dest="planner", default="claude",
        choices=sorted(planners.PLANNERS), help="planner harness for real sessions",
    )
    parser.add_argument("--model", help="planner model for real sessions")
    args = parser.parse_args()
    ids = list(args.ids) or [
        i for i in SCENARIOS if i not in OPT_IN
    ]
    unknown = [i for i in ids if i not in SCENARIOS]
    if unknown:
        parser.error(f"unknown scenario: {', '.join(unknown)}")

    # Keep runner-side owrap imports away from the shared dev state
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    runner_home = tempfile.mkdtemp(prefix="runner-", dir=RUNS_DIR)
    os.environ["OWRAP_HOME"] = runner_home

    results = []
    for scenario in ids:
        module = importlib.import_module(f"scenarios.{scenario}")
        for attempt in range(1, args.repeat + 1):
            print(f"\n{scenario} {module.__doc__.strip()} (run {attempt})")
            env = Env(
                scenario, no_api=args.no_api, planner=args.planner,
                model=args.model,
            )
            started = time.time()
            try:
                env.setup()
                module.run(env)
            except CheckFailed:
                pass
            except Exception:
                env.check("scenario runs to completion", False, traceback.format_exc())
            finally:
                env.close(args.keep)
            status = (
                "FAIL" if env.failures else "FALLBACK" if env.fallback else "PASS"
            )
            results.append((scenario, status, env, time.time() - started))

    shutil.rmtree(runner_home, ignore_errors=True)

    print("\nSummary")
    for scenario, status, env, seconds in results:
        total = env.passed + len(env.failures)
        kept = f"  {env.root}" if env.root.exists() else ""
        print(
            f"  {scenario:18} {status:8} {env.passed}/{total} checks "
            f"{seconds:6.1f}s{kept}"
        )
    if any(status == "FAIL" for _, status, *_ in results):
        return 1
    return 3 if any(status == "FALLBACK" for _, status, *_ in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
