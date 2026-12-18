# Dynamic test plan

Dynamic scenarios run the real owrap program from the dev checkout. Each run
gets its own home, state, workspace and sample project under
`files/dynamic-runs/`, so your sessions, records and Claude settings are not
used. owrap runs inside the dev sandbox. claude_hooks differs: it uses your Claude
account, described under [claude_hooks](#claude_hooks-real-claude-session).


## Running

```bash
cd /home/humble/marl/dev/owrap
python3 tests/dynamic/run.py              # every scenario except claude_hooks
python3 tests/dynamic/run.py setup_sync session_hooks        # chosen scenarios
python3 tests/dynamic/run.py context_model --repeat 3
python3 tests/dynamic/run.py context_model --no-api  # test the manual fallback
python3 tests/dynamic/run.py claude_hooks           # real Claude session, opt-in
```

A passing run's folder is deleted unless `--keep` is given. A failing run's
folder is kept and printed in the summary.

| Exit code | Meaning |
|---|---|
| 0 | every check passed |
| 1 | a check failed |
| 3 | a model was unavailable: context_model passed on the manual fallback, or claude_hooks could not use Claude |


## Procedure after a change

1. Run the fast static tier: `python3 -m pytest -q -m "not slow"`.
2. Run the scenarios listed for the files you changed.
3. Before promotion, run the full static tier and every scenario. Add claude_hooks when
   its conditions below apply.


## Scenarios

| ID | Covers | Run when this changes | Typical time |
|---|---|---|---|
| sandbox | Writes outside `files` are blocked | `utils/sandbox.py`, `cli.py`, `update.py` | 2s |
| setup_sync | Setup, sync, staged files, hooks, global settings | `utils/staging.py`, `utils/harness.py`, `templates/`, `kind/op/` | 2s |
| session_hooks | Start, refresh, banner, detach, reattach, compaction and permission hooks | `session/`, `utils/session/`, `templates/claude/` | 4s |
| context_model | Two context updates with the real model, one through the precompaction hook | `ctx/`, context prompts | 1-4 min |
| context_manual | Manual context update | `ctx/manual.py`, `ctx/records.py` | 3s |
| claude_hooks | Real Claude session runs the hooks (opt-in) | see [claude_hooks](#claude_hooks-real-claude-session) | 40s |
| daemon | Daemon start, expiry, stop, no automatic context update | `kind/run/daemon.py` | 12s |
| records | Goals, decisions, child sessions, stop and restore | `kind/entry/`, `session/workflow.py`, `utils/session/trash.py` | 3s |
| precompact_stdout | Text a PreCompact hook prints reaches the compaction summary (opt-in, real Claude, Haiku) | the PreCompact hook command or its output | 50s |
| prune | A planner prunes the ledgerline records: stale decisions and facts go, current ones stay, a backup and audit line exist (opt-in, real Claude, Sonnet) | the recovery.md prune steps, bulk remove | 3m |

If context_model's model call fails, it runs context_manual's steps and reports `FALLBACK`. context_model
depends on model output, so a single failed content check can be chance; use
`--repeat` to see how often it passes. context_model resets the 5-minute update cooldown
in its own test state.

daemon shortens the dev daemon's lifetime with the `daemon_lifetime_s` config key.
The default is 300 seconds.


## claude_hooks: real Claude session

session_hooks runs the generated hook commands itself. claude_hooks checks that Claude Code runs
them and accepts their output, which session_hooks cannot show: a hook command can print
correct text that Claude rejects.

### When to run

Run it only in these cases:

- `templates/claude/settings.json` or `templates/claude/allow.json` changed.
- The output or arguments of `owrap refresh`, `owrap p` or
  `owrap ctx get hook` changed.
- Hook merging changed (`utils/harness.py`, the hook values in
  `utils/staging.py`).
- Claude Code was upgraded.
- Before promoting any of the above.

### Steps

1. Start an owrap session in a test workspace and sync its hooks.
2. A headless Claude session runs `git status`, which the permission hook
   allows, and `touch denied.txt`, which it denies.
3. The same session runs `/compact`.
4. The saved transcript is checked for the `SessionStart` hook output and for
   hook errors.
5. Claude is asked for the session id from that output.

### Cost and isolation

- Uses your Claude account: Haiku, several short turns, capped at 0.5 USD per
  turn. Needs a working Claude login and network.
- Claude itself is not sandboxed. owrap, called by the hooks, is sandboxed and
  uses the test home and state.
- User-level Claude settings are not loaded, and `CLAUDE.md` files above the
  test workspace are excluded. The last check confirms the live one is absent.
- Claude saves the transcript under `~/.claude/projects/`. A passing run
  deletes that folder. A failing run keeps it and prints its path.

### Reading a failure

- The model chooses which commands to run. If "denied command is attempted"
  fails, run claude_hooks again before treating it as a fault.
- A failed compaction check usually means the hook command or its output format
  changed, or a Claude Code upgrade changed how hooks are read.


## Not covered

- Codex running its hooks in a real session. session_hooks runs those commands directly.
- Automatic compaction, which a full context triggers. claude_hooks uses `/compact`.
- Branch sessions with Git worktrees, record updates written by the model, the
  runner commands and the server pool.


## Adding a scenario

Add `scenarios/<id>_<name>.py` with a one-line docstring and `run(env)`, use
`env.check` or `env.require` for each expectation, register it in `run.py` and
add a row above.
