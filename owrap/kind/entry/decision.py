import re
import time
from pathlib import Path

from . import Entry
from ...utils import config_keys
from ...utils.io.filelock import file_lock
from ...utils.io.atomic import write_atomic
from ...utils.parser.sections import extract_section, replace_section
from ...utils.parser.text import preview


DATED = re.compile(r"(\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2}))? — ")


def prune_target() -> int:
    """
    The decision count a prune ends at or below.
    """
    return config_keys.decision_counts()["target"]


def prune_stop_text(count: int) -> str:
    """
    The hard-stop text for a record at `decision_limit`+
    decisions, or "" below it.
    """
    limit = config_keys.decision_counts()["limit"]
    if count < limit:
        return ""
    return (
        f"PRUNE REQUIRED ({count} decisions, limit "
        f"{limit}) -- stop and ask the user to prune. "
        f"End every response with this request until the record is "
        f"pruned down to {prune_target()}."
    )


class Decision(Entry):
    """
    A timestamped decision line-item under a project/subproject's
    `## Decisions` section; owns its own section editing.
    """

    kind = "decision"
    noun = "decisions"
    own_only_writes = True

    usage = {
        "add": {
            "usage": '<target> "<text>" ["<text>" ...]',
            "args": [
                ("target", "session id, or project/repository name"),
                ("text", "the decision text; several add in one edit"),
            ],
            "examples": ['myproject "Keep the dev/live split"'],
        },
        "remove": {
            "usage": "<target> <position> [<position> ...]",
            "args": [
                ("target", "session id, or project/repository name"),
                ("position", "1-indexed position to delete; 0/-1 for "
                             "first/last; several delete in one edit"),
            ],
            "examples": ["myproject 2", "myproject 3 7 12"],
        },
        "clear": {
            "usage": "[<target>]",
            "args": [
                ("target", "session id, or project/repository name; defaults "
                           "to the attached session"),
            ],
            "examples": ["myproject"],
        },
        "get": {
            "usage": "[<target> [<position|all>]]",
            "args": [
                ("target", "session id, or project/repository name; "
                           "omitted entirely reports the record's path"),
                ("position", "1-indexed position, 0/-1 for first/last, or "
                             "'all'/omitted for every decision"),
            ],
            "examples": ["myproject 1", "myproject all", "(no args)"],
            "purpose": "List decisions for a project/repository/session target",
            "group": "record",
        },
    }

    messages = {
        "add": 'DECISION added to {path}: "{text}"',
        "remove": 'DECISION removed from {path}: "{text}"',
        "clear": "DECISIONS cleared {count} entry(ies) from {path}",
        "get": "{text}",
        "path": "{path}",
    }


    # Public Methods

    def add(self, target, *texts) -> None:
        """
        Prepend one or several timestamped decisions in one edit, the
        first text topmost.
        """
        texts = tuple(text for text in texts if text is not None)
        if not texts:
            self._usage("add")
        memory_target = self._resolve_target(target, write=True)
        self._edit(self._add_many, memory_target.project_path, texts)
        self._touch(memory_target)
        text = texts[0] if len(texts) == 1 else f"{len(texts)} decisions"
        self._ok("add", path=memory_target.project_path, text=preview(text))

    def remove(self, target, *positions) -> None:
        """
        Delete the decisions at every given position in one edit. A bad
        position removes nothing.
        """
        if not positions:
            self._usage("remove")
        memory_target = self._resolve_target(target, write=True)
        values = [self._position(value) for value in positions]
        removed = self._edit(
            self._remove_many, memory_target.project_path, values,
        )
        self._touch(memory_target)
        text = removed[0] if len(removed) == 1 else f"{len(removed)} decisions"
        self._ok("remove", path=memory_target.project_path, text=preview(text))


    # Private Methods

    def _remove_many(self, path: Path, positions: list) -> list:
        """
        Remove the decisions at `positions` (0/-1 for first/last),
        returning their texts; nothing changes if any is out of range.
        """
        with file_lock(path.with_suffix(path.suffix + ".lock")):
            content = path.read_text()
            lines = Decision._lines(content)
            indexes = set()
            for position in positions:
                index = (
                    0 if position == 0 else
                    len(lines) - 1 if position == -1 else position - 1
                )
                if not 0 <= index < len(lines):
                    raise ValueError(f"position {position} out of range")
                indexes.add(index)
            removed = [lines[i].removeprefix("- ").strip() for i in sorted(indexes)]
            kept = [line for i, line in enumerate(lines) if i not in indexes]
            block = "\n".join(["## Decisions", ""] + kept)
            write_atomic(path, replace_section(content, "## Decisions", block))
        return removed

    def _add_many(self, path: Path, texts: tuple) -> None:
        """
        Add each text as a bullet. A text that starts with its own
        `YYYY-MM-DD[ HH:MM] — ` keeps that date and goes in date order
        (a merged decision keeps its latest original date); any other
        gets the current time and goes on top, in the order given.
        """
        with file_lock(path.with_suffix(path.suffix + ".lock")):
            content = path.read_text()
            stamp = time.strftime("%Y-%m-%d %H:%M")
            lines = Decision._lines(content)
            fresh = []
            for text in texts:
                if DATED.match(text):
                    lines = Decision._insert_dated(lines, f"- {text}")
                else:
                    fresh.append(f"- {stamp} — {text}")
            block = "\n".join(["## Decisions", ""] + fresh + lines)
            write_atomic(path, replace_section(content, "## Decisions", block))

    def _default_get(self) -> None:
        """
        Report this project's Decisions count, escalating from a notice to
        a prune demand past the configured thresholds.
        """
        path = self._resolve_target(None).project_path
        count = len(self.read(path))
        text = f"decisions: {count} ({path})"
        counts = config_keys.decision_counts()
        if count >= counts["limit"]:
            text += "\n" + prune_stop_text(count)
        elif count >= counts["escalate"]:
            text += (
                f"\nPRUNE NOW ({counts['escalate']}+) -- prune "
                f"down to {prune_target()}"
            )
        elif count >= counts["notice"]:
            text += (
                f"\nconsider pruning ({counts['notice']}+) -- "
                f"prune down to {prune_target()}"
            )
        self._ok("get", text=text)

    def _format_item(self, item) -> str:
        """
        Render one decision line, previewed if long.
        """
        return preview(item)

    def _add(self, path, text: str = None, arg3: str = None) -> dict:
        """
        Prepend one timestamped decision bullet to the project; decisions
        take no position argument.
        """
        if text is None:
            self._usage("add")

        self._edit(self._add_item, path, text)
        return {"text": preview(text)}

    def _add_item(self, path: Path, text: str) -> str:
        """
        Prepend one timestamped bullet to the Decisions section,
        returning the full bullet line written.
        """
        with file_lock(path.with_suffix(path.suffix + ".lock")):
            content = path.read_text()
            line = f"- {time.strftime('%Y-%m-%d %H:%M')} — {text}"
            lines = Decision._lines(content)
            new_block = "\n".join(["## Decisions", "", line] + lines)
            content = replace_section(content, "## Decisions", new_block)
            write_atomic(path, content)
        return line

    def _remove_item(self, path: Path, position: int) -> str:
        """
        Remove the decision at an arbitrary 1-indexed position (0 or
        -1 for first/last), returning the removed line's text.
        """
        with file_lock(path.with_suffix(path.suffix + ".lock")):
            content = path.read_text()
            lines = Decision._lines(content)
            if not lines:
                raise ValueError("no decision at that position")
            if position == 0:
                index = 0
            elif position == -1:
                index = len(lines) - 1
            else:
                index = position - 1
            if not 0 <= index < len(lines):
                raise ValueError("position out of range")
            removed = lines.pop(index)
            new_block = "\n".join(["## Decisions", ""] + lines)
            content = replace_section(content, "## Decisions", new_block)
            write_atomic(path, content)
        return removed.removeprefix("- ").strip()

    def _clear_items(self, path: Path) -> int:
        """
        Remove every decision from the Decisions section, returning
        the number removed.
        """
        with file_lock(path.with_suffix(path.suffix + ".lock")):
            content = path.read_text()
            lines = Decision._lines(content)
            content = replace_section(content, "## Decisions", "## Decisions\n")
            write_atomic(path, content)
        return len(lines)


    # Class Methods

    @classmethod
    def read(cls, path: Path) -> list:
        """
        Return every decision line (full bullet text, stripped) from
        a project or subproject Markdown file.
        """
        lines = cls._lines(path.read_text())
        return [line.removeprefix("- ").strip() for line in lines]


    # Static Methods

    @staticmethod
    def _date_key(line: str) -> str:
        """
        The sortable date of a bullet: `YYYY-MM-DD HH:MM`, midnight if the
        time is missing, "" if it has no date.
        """
        match = DATED.match(line.removeprefix("- "))
        return f"{match.group(1)} {match.group(2) or '00:00'}" if match else ""

    @staticmethod
    def _insert_dated(lines: list, line: str) -> list:
        """
        Put `line` before the first existing bullet that is not newer.
        """
        key = Decision._date_key(line)
        for index, other in enumerate(lines):
            if Decision._date_key(other) <= key:
                return lines[:index] + [line] + lines[index:]
        return lines + [line]

    @staticmethod
    def _lines(content: str) -> list:
        """
        Return the Decisions section's non-blank bullet lines, raw.
        """
        existing = extract_section(content, "## Decisions")
        return [
            line for line in (existing.splitlines()[1:] if existing else [])
            if line.strip()
        ]
