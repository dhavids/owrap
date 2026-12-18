# Context and record updates

## Context file

Each session has `{{OWRAP_HOME}}/sessions/<sid>/context.md` with these
sections:

- `## Focus`: current task or direction.
- `## Active Plan`: a short view of the session plan.
- `## Key Locations`: paths useful to ongoing work, split into `### Read Now`
  (up to three files to open before continuing) and `### Note` (up to five
  others). `owrap refresh` lists them under READ NOW and NOTE.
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
(use `owrap pctx done` after `owrap pctx template`; pass
`--error "<reason>"` instead if the manual attempt itself failed).

When the session works on a branch of a repository, `ctx template` prints the
branch tag to end the first new line of each `memory.md` section with, such as
`[feature-x@1a2b3c4]`. Later lines of the same run carry no tag while the
branch and commit stay the same; `[@<commit>]` marks a new commit, and
`[base]` a return to the base checkout. `owrap ctx done` fails when a new line
lacks a tag it needs; `--force` skips that check.

`owrap add project <sub>` and `owrap set project <sub>` fail while the window
holds 20000 or more characters of unrecorded transcript. Run `owrap ctx start`
or `owrap pctx start` (or the manual form) first, or add `force` to
discard that transcript.


## Choosing an update

Two operations, each with its own mark on the transcript:

- `owrap ctx start` (`--ctx`) updates `context.md` from the transcript since
  the last `ctx`. The daemon runs it once 20,000 characters are pending, and
  again at each further 20,000.
- `owrap pctx start` (`--pctx`) updates `context.md`, the project record and
  the repository records from the transcript since the last `pctx`, and moves
  both marks. The daemon runs it from 60,000 pending characters, and the
  precompaction hook runs it at compaction.
- `owrap start request <ctx|pctx> [--wait]` hands either one to the worker
  when you are busy. It needs opencode configured and up.
- By hand: `owrap ctx template` (or `owrap pctx template`) writes
  `transcript.txt` next to `context.md`; read it, write `output.md` beside it
  with the listed blocks, then run `owrap ctx done` (or `pctx done`).
  The old `updr` and `uall` names still work and mean `pctx`.

Keep the excerpt small by updating often. A worker reads at most the newest
100000 characters; the oldest are dropped and the log says `excerpt
truncated`. A failed dispatch leaves its excerpt queued, so the next one is
larger — after a failure, finish the update by hand rather than let it
pile up.

Updates only add. The worker sees one excerpt and none of the current
records, so it cannot tell what is stale. Project `## Decisions` and
repository facts are never trimmed by an update; `## Status` is replaced
only by a newer state. Only [pruning](recovery.md#decision-pruning) removes
entries. `context.md` is different: it is the session's working view and
keeps only its section caps, so durable decisions and facts must reach the
records.


## Update records

`owrap updr start` updates durable records associated with the current session.
For a project target, goals, status, and decisions belong in its project or
subproject Markdown file. Shared architecture belongs in each associated
repository's `memory.md`. An update must preserve user-owned `## Notes`, must
not infer an association from a name alone, and must follow the
[top-level reference](../self.md#formatting)'s section-spacing rule.

`owrap pctx start` requests a record and context update from one transcript
excerpt. Existing research and area routing remains during migration; use the
new project, subproject, and repository identity fields for new sessions.
