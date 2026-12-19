#!/usr/bin/env python3
"""
Install owrap command launchers for the current checkout.
"""

import shutil
import sys
from pathlib import Path

from update import SHIMS, install_shims, is_development, runtime_ready


def main() -> int:
    """
    Check the Python dependency and install command launchers.
    """
    if not runtime_ready():
        return 1

    root = Path(__file__).resolve().parent
    destination = install_shims(root, sys.executable, Path.home())
    print(f"Installed {len(SHIMS)} launchers in {destination}")
    if shutil.which("opencode") is None:
        print(
            "opencode is unavailable: context will not update by itself "
            "(use --mctx/--mpctx) and runner commands are off."
        )
    launcher = destination / "owrap"
    command = str(launcher)
    if is_development(root):
        print(f"Development runtime: {root / 'files' / 'state'}")
    else:
        found = shutil.which("owrap")
        if found is None:
            print(
                f"{destination} is not on PATH: add "
                f'export PATH="{destination}:$PATH" to your shell profile.'
            )
        elif Path(found).resolve() != launcher.resolve():
            print(f"owrap on PATH is {found}, not the launcher just installed.")
        else:
            command = "owrap"
    workspace_hint = (
        root / "files" / "workspace"
        if is_development(root) else Path("<workspace-path>")
    )
    print(f"Next: {command} setup {workspace_hint}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
