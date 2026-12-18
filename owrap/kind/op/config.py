import difflib
import json

from . import Op
from ...utils import config_keys
from ...utils.io.atomic import write_atomic
from ...utils.io.filelock import file_lock
from ...utils.log import rtlog
from ...utils.paths import (
    BASE_CONFIG_FILE, CONFIGS_DIR, _read_config, get_workspace_config,
)
from ...utils.staging import stage_all


def _key_help(settable: bool = False) -> list:
    """
    One help line per config key, from the template. `settable` leaves
    out the keys another command owns.
    """
    return [
        (key, config_keys.description(key) or config_keys.kind_of(key))
        for key in config_keys.keys()
        if not (settable and key in config_keys.OWNED_KEYS)
    ]


class Config(Op):
    """
    Reads and sets config values. A value is looked up in the workspace
    file, then the base file, then the template default. Keys another
    command owns (`permit`, `setup`) are read here but set there.
    """

    kind = "config"

    usage = {
        "get": {
            "usage": "[<key>|base|default] [--workspace <name>]",
            "args": [
                ("key", "one key with its description and range"),
                ("base", "only the keys whose value comes from the base file"),
                ("default", "only the keys still at the template default"),
                ("workspace", "only what that workspace's file sets"),
            ] + _key_help(),
            "examples": [
                "", "ctx_limit_chars", "base", "default", "--workspace marl",
            ],
            "purpose": "Show config values grouped by where each comes from",
            "group": "session",
        },
        "set": {
            "usage": "<key> <value|default> [--workspace <name>] [--base]",
            "args": [
                ("value", "true/false, a number, or `20%` for a fraction; "
                          "`default` drops the key from that file"),
                ("workspace", "the workspace file to write; defaults to "
                              "default_workspace"),
                ("base", "write the base file instead"),
            ] + _key_help(settable=True),
            "examples": [
                "ctx_limit_chars 200000", "ctx_start 25%",
                "decision_limit 80 --workspace marl", "ctx_start default --base",
            ],
            "purpose": "Set a config value for a workspace or the base",
            "group": "session",
        },
    }

    messages = {"get": "{text}", "set": "{message}"}


    # Public Methods

    def get(self, what: str = None, *, workspace: str = None) -> None:
        """
        Show every key grouped by where its value comes from (workspace
        file, base file, template default), or only one group: `base`,
        `default`, or `--workspace <name>`. A key name shows that key
        with its description and range.
        """
        if what in ("base", "default"):
            self._ok("get", text=self._group(what))
            return
        if what is not None:
            self._check_key(what)
            self._ok("get", text=self._detail(what))
            return
        if workspace:
            path = CONFIGS_DIR / f"{workspace}.json"
            if not path.exists():
                self._fail(f"no config file for workspace '{workspace}'")
            self._ok("get", text=self._section(f"workspace ({workspace})", {
                key: val for key, val in self._file(path).items()
                if key in config_keys.keys()
            }))
            return
        self._ok("get", text="\n".join(
            self._group(name) for name in ("workspace", "base", "default")
        ))

    def set(self, key: str = None, value: str = None, *, workspace: str = None,
            base: bool = False) -> None:
        """
        Write `key` to a workspace file (or the base file with `base`),
        after checking its type, range and order against its neighbours.
        """
        if key is None or value is None:
            self._usage("set")
        self._check_key(key)
        if key in config_keys.OWNED_KEYS:
            self._fail(
                f"{key} is set with `{config_keys.OWNED_KEYS[key]}`, not here",
            )
        if base and workspace:
            self._fail("give --workspace or --base, not both")
        path, scope = self._target(workspace, base)
        drop = value.strip().lower() == "default"
        parsed = None
        if not drop:
            try:
                parsed = config_keys.parse(key, value)
            except ValueError as exc:
                self._fail(exc)
            effective = {**_read_config(), **self._file(path)}
            bad = config_keys.problem(key, parsed, effective)
            if bad:
                self._fail(bad)
        old = config_keys.value(key)
        with file_lock(path.with_suffix(".lock")):
            data = self._file(path)
            if drop:
                data.pop(key, None)
            else:
                data[key] = parsed
            write_atomic(path, json.dumps(data, indent=2) + "\n")
        if scope != "base":
            stage_all(scope)
        new = config_keys.value(key)
        rtlog.log("config.set", key=key, old=old, new=new, scope=scope)
        self._ok("set", message=f"{key}: {old} -> {new} ({scope})")


    # Private Methods

    def _sources(self) -> dict:
        """
        Each template key's effective value and where it comes from.
        """
        base = self._file(BASE_CONFIG_FILE)
        name = base.get("default_workspace", "")
        workspace = get_workspace_config(name) if name else {}
        found = {}
        for key in config_keys.keys():
            if key in workspace:
                found[key] = ("workspace", name)
            elif key in base:
                found[key] = ("base", "")
            else:
                found[key] = ("default", "")
        return found

    def _detail(self, key: str) -> str:
        """
        One key's value and source with its description, range and owner.
        """
        source, name = self._sources()[key]
        where = f"workspace {name}" if source == "workspace" else source
        lines = [
            f"{key} = {config_keys.value(key)}  ({where})",
            config_keys.description(key),
        ]
        if key in config_keys.RANGES:
            low, high = config_keys.RANGES[key]
            lines.append(f"allowed: {low} to {high}")
        if key in config_keys.OWNED_KEYS:
            lines.append(f"set with: {config_keys.OWNED_KEYS[key]}")
        return "\n".join(line for line in lines if line)

    def _group(self, scope: str) -> str:
        """
        The keys whose effective value comes from `scope`, as one section.
        """
        found = self._sources()
        title = scope
        for source, name in found.values():
            if source == "workspace" and scope == "workspace":
                title = f"workspace ({name})"
        values = {
            key: config_keys.value(key)
            for key, (source, _) in found.items() if source == scope
        }
        return self._section(title, values)

    def _target(self, workspace: str, base: bool) -> tuple:
        """
        The file to write and its scope name.
        """
        if base:
            return BASE_CONFIG_FILE, "base"
        name = workspace or _read_config().get("default_workspace", "")
        if not name:
            self._fail("no workspace: give --workspace <name> or use --base")
        path = CONFIGS_DIR / f"{name}.json"
        if workspace and not path.exists():
            self._fail(f"no config file for workspace '{workspace}'")
        return path, name

    def _check_key(self, key: str) -> None:
        """
        Fail with the nearest key names when `key` does not exist.
        """
        if key in config_keys.keys():
            return
        near = difflib.get_close_matches(key, config_keys.keys(), n=3)
        hint = f" -- did you mean {', '.join(near)}?" if near else ""
        self._fail(f"unknown config key '{key}'{hint}")

    def _default_get(self) -> None:
        self.get()


    # Static Methods

    @staticmethod
    def _section(title: str, values: dict) -> str:
        """
        `title:` followed by one indented `key: value` line per key.
        """
        lines = [f"{key}: {val}" for key, val in values.items()]
        return "\n".join([f"{title}:"] + [f"    {line}" for line in lines])

    @staticmethod
    def _file(path) -> dict:
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return {}
