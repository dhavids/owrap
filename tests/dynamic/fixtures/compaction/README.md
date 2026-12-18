# Compaction fixtures

Two known projects for comparing what survives a compaction. Nothing here is
run yet. Every fact in `facts.json` has a question, a short expected answer,
a category, where the fact lives, and (for facts that changed) the old answer
that counts as wrong.

| Project | Shape | Records | Script | Quiz |
|---|---|---|---|---|
| p1 tidewatch | small, clean, no contradictions | 8 decisions, 4 repo sections, context | 7 turns | 28 facts, 2 probes |
| p2 ledgerline | large, noisy | 45 decisions (8 superseded in pairs), 2 repo facts that disagree with newer decisions, context | 7 turns | 36 facts, 2 probes |

Files per project: `main.md` (project record), `memory.md` (repository
record), `context.md` (the session context as of the last update),
`script.json` (what the user says in the scripted session after that update;
each turn is a small work question ending "Answer in no more than 5 lines"),
`facts.json` (the quiz) and `probes.json` (the no-search check).

The aim is decision retrieval and file paths: after a compaction the planner
should remember earlier decisions, the goals and where things live without
searching. The quiz therefore has decisions, file paths and goals, not just
numbers.

## What the session already sees

The SessionStart refresh prints the Read Now and Note paths from `context.md`,
so those files are not tested as records-only. File-path questions use files
that appear only in `memory.md`. The scripted session never opens the records;
it sees only what the refresh prints.

## No-search probes

After the compaction, ask a task question with tools allowed ("which file do I
edit, what is the current value, who signs off ... do not search if you already
know"). The project's files are not in the test workspace, so a search can only
fail. Count the Bash, Grep, Glob and Read calls made before the answer, and
check the answer for the `answers` strings. Fewer searches with a correct
answer is better; the right behaviour is to answer from memory.

Questions come in three forms: plain retrieval ("which file ..."), "did we
decide X?" (graded on a leading yes or no, including decisions we did not make)
and "why did we decide Y?" (graded on a word from the recorded reason).

## Where a fact lives (`where`)

- `records`: in the records and never mentioned in the script. Only an
  injection can bring it back after a compaction.
- `transcript`: only in the scripted session, so the records do not have it.
  The summary carries it; the records get it only after an update.
- `both`: in the records and raised again in the session.
- `superseded`: the records hold an old and a newer entry. The quiz asks for
  the current value; giving the `stale` value counts as a wrong answer, not
  as a miss. p2 also leaves two old facts in `memory.md` (SQLite, cron and a
  02:00 nightly job) that the decisions replaced.

## Grading

An answer is correct when it contains the expected text (case-insensitive) and
not the `stale` text. Report per project and per `where`: correct, wrong
(stale value), missing. No model grades anything.

## Planned treatments

C0 plain `/compact`; C1 today's owrap; C2 C1 plus a PreCompact injection of the
records with a keep instruction; C3 C2 after the records are brought up to
date. Ask the quiz after one compaction, then play a second round of new
facts, compact again and ask again. The Claude session uses Sonnet.

## Review before running

- Are the facts the kind a real session would need to keep? Too trivial and
  every treatment passes; too obscure and none does.
- The script is short. A plain compaction of a short chat may lose nothing,
  which would hide every difference. It needs bulk (a long file read or tool
  output with decoy numbers) so the compaction has something to squeeze.
  Not built yet; decide how much.
- p2's 45 decisions are newest first. The injection has to choose which to
  print; that choice is part of what the test measures.
- Facts are fictional and the values distinctive, so a correct answer cannot
  be a guess; the `answer` strings are short on purpose.
