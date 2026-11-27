# Context and record updates

## Context file

Each session has `{{OWRAP_HOME}}/sessions/<sid>/context.md` with these
sections:

- `## Focus`: current task or direction.
- `## Read Now`: up to three files to open before continuing.
- `## Active Plan`: a short view of the session plan.
- `## Key Locations`: paths useful to ongoing work.
- `## Decisions`: choices made in this session.
- `## Environment`: active tools, flags, and constraints.
- `## How To`: commands and techniques that worked.
- `## Frequent Files` and `## Recent`: automatically maintained activity.

Session context helps continuation. Durable project decisions and repository
architecture belong in their canonical record files.


## Update Context

`{{BIN_DIR}}/owrap ctx start` queues a context update for the current window. The
context worker reads the new transcript excerpt, reports new facts, and owrap
merges them into `context.md`. The daemon also checks attached windows on its
configured interval. A precompaction hook may trigger the same update when
that integration is available for the agent host.

Use `owrap ctx add <path> [<path> ...] [--note <text>]` when an important
file change should be included in the next context pass. `owrap refresh` and
`owrap attach` show the last context update status.

If `ctx_status` isn't `ok`, check `owrap self get opencode`. `owrap self get
opencode reason` gives `<code>: <detail>` — `no_output: ...` (nothing
responded), `subscription_required: <model> — <error>` (plan restriction on
that model), or `model_error: <model> — <output>` (an unclassified failure).
If status reports `down`, run `owrap ctx template [subproject]`, update the
listed files yourself following its instructions, then run `owrap ctx done`
(`owrap updr done` is equivalent — both finalize the same session; pass
`--error "<reason>"` instead if the manual attempt itself failed).

When the session works on a branch of a repository, `ctx template` prints the
branch tag to end the first new line of each `memory.md` section with, such as
`[feature-x@1a2b3c4]`. Later lines of the same run carry no tag while the
branch and commit stay the same; `[@<commit>]` marks a new commit, and
`[base]` a return to the base checkout. `owrap ctx done` fails when a new line
lacks a tag it needs; `--force` skips that check.

`owrap add project <sub>` and `owrap set project <sub>` fail while the window
holds 5000 or more characters of unrecorded transcript. Run `owrap ctx start`
or `owrap updr start --ctx` (or the manual form) first, or add `force` to
discard that transcript.


## Update records

`owrap updr start` updates durable records associated with the current session.
For a project target, goals, status, and decisions belong in its project or
subproject Markdown file. Shared architecture belongs in each associated
repository's `memory.md`. An update must preserve user-owned `## Notes`, must
not infer an association from a name alone, and must follow the
[top-level reference](../self.md#formatting)'s section-spacing rule.

`owrap updr start --ctx` requests a record and context update from one transcript
excerpt. Existing research and area routing remains during migration; use the
new project, subproject, and repository identity fields for new sessions.
