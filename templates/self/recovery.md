# Recovery

## Context recovery

If a session's `context.md` is missing, run `{{BIN_DIR}}/owrap refresh` for
that session. If a required section is missing, restore the headings listed
in [Context](context.md#context-file) before resuming context updates.


## Decision pruning

Pruning is the only step that removes entries from a target's `## Decisions`
and from a linked repository's `## Architecture`/`## Components`/
`## Interfaces`/`## Environment` facts. Updates — `--ctx`, `--pctx` and the
automatic ones — only add, because they see one transcript excerpt and cannot
tell what is stale. A fact that has turned wrong, such as a renamed flag,
stays until a prune; during an update, leave it alone. Prune when the user
asks (`--prune`) or when `owrap get decision` reports a notice, `PRUNE NOW`
or `PRUNE REQUIRED`. At `PRUNE REQUIRED` (50 decisions) end every response
with a request to prune until the count is at or below the target.

Do not guess, and do not ask about what the records or the code can settle.
Ask the user only about an entry that is both unverifiable and truly
ambiguous: the code cannot settle it, no later record settles it, and it could
reasonably still be true next to the newer entry. Everything else you decide
yourself.

1. Before the first removal, back up the project with `owrap add backup` and
   each linked repository with `owrap add backup <repository>`. Leave the user's `## Notes` alone.
2. Repository facts first, since the code settles them. Check each against
   the repository itself: the path or function exists, the flag or command is
   still accepted, the behaviour matches. Remove a fact that is wrong,
   renamed, superseded by a newer fact or decision on the same subject, or a
   repeat, by editing its `memory.md`; keep the rest. When the code does not
   show the thing at all, a later decision that replaces it settles the
   question. No approval is needed.
3. Then decisions, in this order, until the count is at or below the target
   (half the limit, 25 at the default 50):
   a. Remove what the code or a repository record settles: a later decision
      supersedes it, or the thing it chose no longer exists or was reversed.
      Keep what the code still shows. No approval is needed.
   b. Combine related decisions. Where several decisions are about one
      subject (the match window changed three times; four entries about
      retries), replace them with one line that holds the current rule, the
      reason that still applies. Start the line with the latest date and time
      among the entries it replaces, written `YYYY-MM-DD HH:MM — `, never
      today's: `owrap add` keeps a date you give it and files the line in
      date order, so the merge does not look newer than it is. Lose as little as
      possible: keep every distinct fact, number, name and reason, and drop
      only history that no longer matters. A merged line must say the same
      thing as the entries it replaces; if you cannot tell that it does, put
      it on the ask list instead.
   c. Ask the user only about what is both unverifiable and truly ambiguous
      (a preference, a reason, an agreement, an outside fact, or two entries
      that might both hold) and still above the target: list those once,
      numbered, each with a one-line reason, and ask which to remove or merge.
      Keep every one the user does not clear. Do not list anything you could
      settle yourself, and do not leave an entry in place only because you
      are unsure of it: unsure and ambiguous means ask. If the user would rather keep them all, they can raise
      `decision_limit`; say so.
4. Never remove or merge the newest five decisions; they cannot be stale yet.
5. Apply the changes with `owrap add decision <target> "<merged>" ...` for the
   merged lines, then one `owrap remove decision <target> 3 7 12` with the
   positions from `owrap get decision <target>`. All positions are checked
   first, so a wrong one removes nothing. Add the merged lines first, so
   nothing is lost if a step fails.
6. Add the audit trail in the same call as the merges, as one more decision
   with no date, so it gets today's: "pruned N decisions and M facts:
   <why>". Run `owrap get decision` to
   confirm the count is at or below the target.

Check `{{DOCS_ROOT}}/instruction.md`'s `## Self` section for any
workspace-specific pruning rules and follow those too.


## DO NOW

`#DO NOW` identifies a recovery action in an owrap response. Read the named
section in this reference and perform that action. Session counters live under
`{{OWRAP_HOME}}/sessions/` and are maintained by owrap.


## Fallback dispatch

If the server-backed runner is unavailable, `owrap fallback start <path>`
runs a task or plan file directly. A filename containing `task` selects task
mode; other filenames select plan mode. The fallback writes output and
status under `{{OWRAP_HOME}}/docs/f/<task|exec>/`. The input file must
already exist.

Use `owrap fallback done task` or `owrap fallback done exec` to stop the
corresponding fallback. `owrap fallback get task` / `get exec` reports its
`status.json` state: `running`, `stalled`, `done`, or `crashed`.
