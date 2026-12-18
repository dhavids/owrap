# How to Run owrap Tests

Tests belong to the `dev/owrap` checkout and refuse to import owrap from any
other checkout.

| Tier | Command | Typical time |
|---|---|---|
| Fast static | `python3 -m pytest -q -m "not slow"` | 2s |
| Full static | `python3 -m pytest -q` | 14s |
| Dynamic | `python3 tests/dynamic/run.py [ids]` | see the plan |

Run them from `/home/humble/marl/dev/owrap`.

Static tests live in `tests/static/`. They use a private `OWRAP_HOME` under
`files/test-runs`, per-test temporary directories and server ports starting at
15096. Mark a test `slow` when it waits on real timers or processes. The
`runner` marker covers server-pool and watchdog tests; add `-m "not runner"` to
skip them when the runner code has not changed.

[The dynamic test plan](../dynamic/PLAN.md) lists the scenarios that run the
real program and says which to run after a change.
