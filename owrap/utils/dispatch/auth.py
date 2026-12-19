"""
Shared password for the opencode servers owrap starts and talks to.
"""
import os
import secrets

from ..io.atomic import write_atomic
from ..paths import RUNTIME_DIR


def export_password() -> None:
    """
    Export the stored opencode server password to this process's
    environment as both `OPENCODE_SERVER_PASSWORD` and `OPENCODE_PASSWORD`,
    creating it on first use.
    """
    path = RUNTIME_DIR / "opencode.pw"
    if not path.exists():
        write_atomic(path, secrets.token_urlsafe(24))
        path.chmod(0o600)
    password = path.read_text().strip()
    os.environ["OPENCODE_SERVER_PASSWORD"] = password
    os.environ["OPENCODE_PASSWORD"] = password
