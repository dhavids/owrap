CTX_IDLE_TIMEOUT_S = 60
# Wider idle budget, re-armed on every file read.
CTX_IDLE_TIMEOUT_AFTER_READ_S = 120
CTX_READ_MARKER = "Read"

CTX_SCOPED_TASK_TEMPLATE = (
    """\
You are in a directory containing ONLY these two files — nothing else \
exists for you, no other path is reachable or relevant:
- `transcript.txt` — recent activity since the last update: `[User]` lines \
(the user's prompts, clipped), assistant text, commands and file paths
- `context.md` — the session's current context, read only. Use it to \
continue the Focus, to keep Read Now useful and to avoid repeating what it \
already says. Never copy from it, and never edit it: your only output is \
`output.md`.

You have NOT been given the project or repository records — report ONLY what \
the transcript adds. Never mark anything stale, superseded or removable, and \
never restate a fact: owrap only appends your additions, and a separate \
prune step is the only thing that ever removes entries from project and \
repository records. Another process trims context.md to its section caps; \
that is not your job.

Write your complete output to `output.md` in this same directory (create \
it). Use exactly this structure — omit an entire top-level `# ` block if \
there is nothing new to say for it:
{blocks}
Do not invent content not supported by `transcript.txt`. Do not explain \
your reasoning in `output.md` — only the structure above."""
)

CTX_CONTEXT_BLOCK = (
    """

# Context
## Focus
<1-3 lines — what changed in this excerpt (this fully replaces the old """
    """Focus text, so it must stand alone). If the assistant offered options """
    """or next steps and is waiting for the user to choose ("say which", """
    """"I'd suggest", "want me to"), add one `Suggestions: ...` line """
    """listing them as still open.>
## Key Locations
### Read Now
<required whenever you write Focus: at most 3 lines, `- path — reason`, """
    """naming the files that must be opened to continue the Focus work. Files """
    """marked `[Read]`, `[Edit]`, `[Write]` or `[Touched]` all qualify. This """
    """fully replaces the old list. Use only exact paths shown in the """
    """excerpt, absolute where it shows them. Omit this heading only if the """
    """excerpt shows no file path.>
### Note
<NEW entries only, one per line — `- path — reason` ONLY for source-code """
    """paths relevant to ongoing/future work (e.g. a function that was """
    """added or changed) and not listed under Read Now. A `[Edit]`/`[Write]` """
    """marker, or a `[Touched]` line (a path the planner explicitly reported """
    """— may carry its own ` — note`), gives the exact real path — prefer """
    """either over paraphrasing one from prose. `path` must start with the """
    """actual file path, absolute where the excerpt shows it — never a bare """
    """function/class name alone; append ` — function_name()` after the path """
    """if a specific function matters. Do NOT list a file here just because """
    """it was mentioned or `[Read]` in this excerpt — only files actually """
    """changed. Never list transcript.txt, context.md, or memory record files """
    """themselves. Omit this heading if nothing new qualifies.>
## Decisions
<NEW entries only, one per line — `- decision — why`. A decision is """
    """a change the assistant actually made or a choice the user explicitly """
    """approved. Options, suggestions, and open questions are NOT """
    """decisions — they go in the Focus `Suggestions:` line. Omit this """
    """heading entirely if no new decision was made in this excerpt.>
## Environment
<only if venv/flags/constraints changed in this excerpt — the full new """
    """text, replacing the old. Otherwise omit this heading entirely.>
## How To
<NEW entries only, one per line — `- command — when to use it`, ONLY for """
    """a command shown verbatim after a `$ ` marker in the excerpt — never """
    """a paraphrase of assistant prose. A `-> ` line right after a `$ ` """
    """command is that command's real output; use it to judge whether the """
    """command actually worked before citing it. Omit this heading """
    """entirely if no real command appears.>"""
)

CTX_PROJECT_BLOCK = (
    """

# {record_kind}: {record_id}
## Status
<Current status supported by this excerpt. Omit this heading when the excerpt
does not establish a newer state. Never restate an older or superseded state.>
## Decisions
<New decisions only, one per line: `- decision — why`. Only changes """
    """actually made or choices the user explicitly approved; never """
    """options or suggestions still awaiting a choice. Omit if none.>
"""
)

CTX_REPOSITORY_BLOCK = (
    """

# Repository: {repo_id}
## Architecture
<New architecture facts only, one `- subject — fact` per line. Omit if none.>
## Components
<New file roles only, one `- path — role` per line. Omit if none.>
## Interfaces
<New interface facts only, one `- subject — fact` per line. Omit if none.>
## Environment
<New environment facts only, one `- subject — fact` per line. Omit if none.>
"""
)
