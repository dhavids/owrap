"""
Filesystem sandbox for development checkouts.
"""
import os
import shutil
import sys
from pathlib import Path

from .checkout import is_development
from .paths import OWRAP_ROOT

SANDBOX_ENV = "OWRAP_SANDBOX"


def enter_dev_sandbox(module: str) -> None:
    """
    In a development checkout, restart `module` with every path read-only
    except the checkout's `files` directory. Exits if bubblewrap is missing.
    Does nothing in a live checkout or inside the sandbox.
    """
    if not is_development(OWRAP_ROOT) or os.environ.get(SANDBOX_ENV):
        return
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        sys.exit("ERROR: development owrap needs bubblewrap (`bwrap`) to run.")
    os.environ[SANDBOX_ENV] = "1"
    os.environ["TMPDIR"] = "/tmp"
    command = [sys.executable, "-m", module, *sys.argv[1:]]
    os.execv(bwrap, [bwrap, *sandbox_args(), "--", *command])


def sandbox_args() -> list:
    """
    Return the bubblewrap mounts. `/tmp` and opencode's data directories are
    redirected under `files/sandbox`; opencode's credentials stay read-only.
    """
    files = (OWRAP_ROOT / "files").resolve()
    store = files / "sandbox"
    home = Path.home()
    args = [
        "--ro-bind", "/", "/", "--dev", "/dev",
        "--bind", str(files), str(files),
    ]
    (store / "tmp").mkdir(parents=True, exist_ok=True)
    args += ["--bind", str(store / "tmp"), "/tmp"]
    for name in (".local/share/opencode", ".local/state/opencode", ".cache/opencode"):
        real = home / name
        if not real.is_dir():
            continue
        private = store / "home" / name
        private.mkdir(parents=True, exist_ok=True)
        args += ["--bind", str(private), str(real)]
        for shared in ("auth.json", "models.json"):
            source = real / shared
            if source.is_file():
                (private / shared).touch()
                args += ["--ro-bind", str(source.resolve()), str(source)]
    return args
