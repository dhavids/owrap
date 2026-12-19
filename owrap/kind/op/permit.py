import json

from . import Op
from ...utils.paths import CONFIGS_DIR, _read_config
from ...utils.permit import run_hook
from ...utils.staging import stage_all

FLAGS = {"bypass-all": "permit_bypass_all"}
DEFAULT_FLAG = "bypass-all"


class Permit(Op):
    """
    Answer opencode's per-tool-call permission hook against a
    workspace's staged rules, or inspect/toggle a named permission
    flag. `do` is the hook itself -- it reads one tool-call payload
    as JSON from stdin and writes its allow/deny decision to stdout,
    the shape opencode invokes directly with no action word.
    """

    kind = "permit"
    bare_args = True

    usage = {
        "set": {
            "usage": "<on|off> | <name> <on|off>",
            "args": [
                ("on|off", f"shorthand for '{DEFAULT_FLAG} <on|off>'"),
                ("name", f"one of {', '.join(FLAGS)}"),
            ],
            "examples": ["on", "bypass-all off"],
        },
        "get": {
            "usage": "[<workspace>]",
            "args": [("workspace", "defaults to default_workspace")],
            "examples": ["", "myworkspace"],
        },
    }

    messages = {"set": "{message}", "get": "{message}"}


    # Public Methods

    def do(self, workspace: str = None) -> None:
        run_hook(workspace)

    def set(self, first: str = None, second: str = None) -> None:
        """
        `set <on|off>` toggles `bypass-all`; `set <name> <on|off>`
        toggles any other flag in `FLAGS`.
        """
        if first is None:
            self._usage("set")
        name, state = (DEFAULT_FLAG, first) if second is None else (first, second)
        if name not in FLAGS:
            self._fail(f"unknown flag '{name}'. Valid: {', '.join(FLAGS)}")
        if state not in ("on", "off"):
            self._fail(f"expected 'on' or 'off', got '{state}'")

        ws_name = _read_config().get("default_workspace", "")
        cfg_path = CONFIGS_DIR / f"{ws_name}.json"
        if not cfg_path.exists():
            self._fail(f"no config file for workspace '{ws_name}'")

        cfg = json.loads(cfg_path.read_text())
        cfg[FLAGS[name]] = (state == "on")
        cfg_path.write_text(json.dumps(cfg, indent=2))
        stage_all(ws_name)

        if state == "on":
            message = (
                f"PERMIT {name.upper()}: now ON for '{ws_name}' — owrap permit will "
                f"auto-approve every Bash/Write/Edit call. Turn off with "
                f"`owrap permit set {name} off`."
            )
        else:
            message = f"PERMIT {name.upper()}: now off for '{ws_name}'."
        self._ok("set", message=message)

    def get(self, workspace: str = None) -> None:
        ws_name = workspace or _read_config().get("default_workspace", "")
        permit_path = CONFIGS_DIR / f"{ws_name}_permit.json"
        if not permit_path.exists():
            self._ok("get", message=f"No permit file staged for '{ws_name}' — run "
                                     f"`owrap sync`.")
            return
        permit = json.loads(permit_path.read_text())
        if permit.get("bypass_all"):
            message = (
                f"PERMIT BYPASS ALL: ON for '{ws_name}' — owrap permit auto-approves "
                f"every Bash/Write/Edit call, no rule matching. Turn off with "
                f"`owrap permit set bypass-all off`."
            )
        else:
            message = f"PERMIT BYPASS ALL: off for '{ws_name}' — normal rules apply."
        self._ok("get", message=message)
