"""
Atomic file writes and one-way tree copies, shared by any kind that
edits files in place.
"""
import os
import shutil
import tempfile
from pathlib import Path


def write_atomic(path: Path, content: str) -> None:
    """
    Write `content` to `path` atomically: write to a temp file in
    the same directory, copy over the original's permissions (if it
    already exists), then rename over it.
    """
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(content)
        try:
            os.chmod(tmp, path.stat().st_mode)
        except FileNotFoundError:
            pass
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def mirror_tree(source: Path, dest: Path) -> int:
    """
    Make `dest` an exact copy of `source` (skipping `.git`): copy each file
    whose size or mtime differs, through a temp file so a reader never sees
    half a file, and drop files `source` no longer has. Return the number
    of files changed.
    """
    changed = 0
    wanted = set()
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if ".git" in relative.parts or not path.is_file():
            continue
        wanted.add(relative)
        target = dest / relative
        info = path.stat()
        if target.exists():
            old = target.stat()
            # Shared folders keep whole seconds only.
            if (old.st_size, int(old.st_mtime)) == (info.st_size, int(info.st_mtime)):
                continue
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
        os.close(fd)
        try:
            shutil.copy2(path, tmp)
            os.replace(tmp, target)
        finally:
            Path(tmp).unlink(missing_ok=True)
        changed += 1
    if dest.is_dir():
        for path in sorted(dest.rglob("*"), reverse=True):
            relative = path.relative_to(dest)
            if path.is_file() and relative not in wanted:
                path.unlink()
                changed += 1
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()
    return changed
