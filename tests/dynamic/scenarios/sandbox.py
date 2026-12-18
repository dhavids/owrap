"""
Sandbox blocks writes outside files
"""
import subprocess
from pathlib import Path

from harness import DEV_ROOT


def run(env) -> None:
    from owrap.utils.sandbox import sandbox_args

    home = Path.home()
    outside = [
        home, home / ".claude", home / "bin", DEV_ROOT, DEV_ROOT.parents[1],
        DEV_ROOT.parents[1] / DEV_ROOT.name,
    ]
    pointer = home / ".owrap_home"
    if pointer.is_file():
        outside.append(Path(pointer.read_text().strip()))
    probes = [folder / f".sandbox-probe-{env.root.name}" for folder in outside
              if folder.is_dir()]
    inside = env.root / "probe"
    script = 'for f in "$@"; do touch "$f" 2>/dev/null && echo "$f"; done; true'
    result = subprocess.run(
        ["bwrap", *sandbox_args(), "--", "sh", "-c", script, "sh",
         *map(str, [*probes, inside])],
        text=True, capture_output=True, timeout=30,
    )
    written = result.stdout.split()
    for probe in probes:
        env.check(f"blocked: {probe.parent}", str(probe) not in written)
        probe.unlink(missing_ok=True)
    env.check("writable: files folder", str(inside) in written, result.stderr)
    launcher = (DEV_ROOT / "files" / "bin" / "owrap").read_text()
    env.check(
        "dev launcher keeps its state and temp files under files",
        f"OWRAP_HOME={DEV_ROOT / 'files'}" in launcher
        and f"TMPDIR={DEV_ROOT / 'files'}" in launcher,
    )
