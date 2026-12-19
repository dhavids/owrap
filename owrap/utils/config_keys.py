"""
Config keys: the template's defaults, types, descriptions and checks, and
the effective value of a key (workspace file, then base file, then default).
"""
import json

from .log import rtlog
from .paths import OWRAP_ROOT, _read_config

CONFIG_TEMPLATE = OWRAP_ROOT / "templates" / "config.json"

# Keys another command owns; `owrap set config` refuses them.
OWNED_KEYS = {
    "permit_bypass_all": "owrap permit set bypass-all on|off",
    "workspace": "owrap do setup",
    "docs_root": "owrap do setup",
    "default_research": "owrap do setup",
    "research_root": "owrap do setup",
    "default_workspace": "owrap do setup",
}

# Allowed range of a numeric key, as (low, high); a fraction is 0 < x <= 1.
FRACTION = (0.01, 1.0)
RANGES = {
    "ctx_start": FRACTION, "pctx_start": FRACTION, "decision_notice": FRACTION,
    "decision_escalate": FRACTION, "decision_target": FRACTION,
    "ctx_limit_chars": (1000, 10_000_000), "decision_limit": (5, 10_000),
    "inject_decisions": (0, 50), "inject_readnow": (0, 50),
    "inject_notes": (0, 50), "inject_frequent": (0, 50),
}
# Pairs that must stay in order: the first below the second
ORDER = (
    ("ctx_start", "pctx_start"),
    ("decision_target", "decision_notice"),
    ("decision_notice", "decision_escalate"),
)

_warned = set()


# (key(s), type, description) for every documented config.json entry.
# A tuple of keys shares one row (e.g. the three kill timeouts); their
# defaults are pulled from config.json in the same order, joined by "/".
# `string`-typed keys keep a "—" default -- config.json's value there is
# an example, not a shipped default worth advertising.
CONFIG_ROWS = (
    (("owrap_runner_enabled",), "bool",
     "Runner on/off switch. When `false`, dispatch tooling (`owrap "
     "read`/`exec`/`agent`/`task`, or `owrap fallback start`) is "
     "disabled and planner works directly."),
    (("owrap_context_manager_enabled",), "bool",
     "Gates the context-manager pipeline (Update Context/Update "
     "Protocol dispatch, including PreCompact), independent of the "
     "runner switch above."),
    (("permit_bypass_all",), "bool",
     "When `true`, `owrap p` auto-approves every Bash/Write/Edit call "
     "with no rule matching. Explicit opt-in only -- never implied by "
     "the runner switch."),
    (("runner_allow_all",), "bool",
     "Pass `--auto` to opencode dispatches, approving every permission "
     "request not explicitly denied."),
    (("runner_use_oread",), "bool",
     "Require file reads through `owrap read` (enables Read in "
     "permission matcher)."),
    (("context_injection_enabled",), "bool",
     "Inject session context file into task/msg prompts."),
    (("default_research",), "string",
     "Default target for legacy positional `start`."),
    (("workspace",), "string", "Path to the project root."),
    (("docs_root",), "string",
     "Root for projects, repositories, and the user-owned "
     "`instruction.md`."),
    (("research_root",), "string", "Legacy alias read during migration."),
    (("use_multiple_servers",), "bool", "Enable server pool mode."),
    (("max_servers",), "int", "Maximum concurrent opencode servers."),
    (("min_servers",), "int",
     "Minimum live servers the daemon maintains."),
    (("max_requests_per_server",), "int",
     "Request quota per server before graceful eviction."),
    (("idle_shutdown_s",), "float", "Idle seconds before server shutdown."),
    (("daemon_interval_s",), "float",
     "Seconds between daemon pool-lifecycle checks."),
    # Descriptions below are built from code constants
    (("ctx_check_interval_s",), "float", None),
    (("stale_detach_check_interval_s",), "float", None),
    (("pending_check_interval_s",), "float",
     "Seconds between the daemon's refreshes of each attached window's "
     "pending-transcript size while opencode is down, which the reminder "
     "hook reads. The hook measures it itself when none is saved."),
    (("housekeeping_interval_s",), "float",
     "Seconds between the daemon's sweeps that trash bare sessions and "
     "remove session folders no session file owns. These no longer run "
     "inside `owrap refresh`."),
    (("docs_copy_interval_s",), "float",
     "Seconds between the daemon's refreshes of the local `.docs` copy of "
     "each workspace's docs root, which another machine can read. Also "
     "refreshed after every record update."),
    (("runner_model",), "string",
     "Model for regular runner dispatch (`owrap task start`/`owrap "
     "exec start`)."),
    (("context_manager_model",), "string",
     "Model for context-manager tasks (Update Context/Update Protocol "
     "dispatch)."),
    (("context_fallback_model",), "string",
     "Fallback model when `context_manager_model` isn't set."),
    (("daemon_default_model",), "string",
     "Reserved for the daemon; not currently consumed (the daemon is "
     "pure lifecycle management, no model calls)."),
    (("msg_kill_s", "task_kill_s", "exec_kill_s"), "int",
     "No output kill timeouts for msg, task, exec jobs."),
    (("stall_notify_s",), "int",
     "Seconds before notification for a stalled job."),
    (("watchdog_poll_s",), "int", "Watchdog polling interval."),
    (("expected_duration_*",), "int",
     "Expected duration thresholds for msg/read/task/exec."),
    (("ctx_limit_chars",), "int",
     "The most transcript one update reads, in characters; the oldest text "
     "is dropped past it."),
    (("ctx_start",), "float",
     "Fraction of `ctx_limit_chars` of new transcript at which `ctx` "
     "starts, and repeats (0.2 = every 20%)."),
    (("pctx_start",), "float",
     "Fraction of `ctx_limit_chars` of new transcript at which `pctx` "
     "starts trying (0.6 = 60%); it also runs at compaction."),
    (("decision_limit",), "int",
     "Decisions at which a prune is required: every response ends with a "
     "request to prune."),
    (("decision_notice",), "float",
     "Fraction of `decision_limit` at which a prune is suggested."),
    (("decision_escalate",), "float",
     "Fraction of `decision_limit` at which the prune is called urgent."),
    (("decision_target",), "float",
     "Fraction of `decision_limit` a prune ends at or below."),
    (("inject_decisions",), "int",
     "Newest context decisions printed by refresh and after compaction; "
     "0 prints none."),
    (("inject_readnow",), "int",
     "Read Now files printed by refresh and after compaction; 0 prints none."),
    (("inject_notes",), "int",
     "Newest Note files printed by refresh and after compaction; 0 prints "
     "none."),
    (("inject_frequent",), "int",
     "Most worked-on files printed by refresh and after compaction, ranked "
     "from the transcript; 0 prints none."),
)


def defaults() -> dict:
    """
    The template's value for every key.
    """
    data = json.loads(CONFIG_TEMPLATE.read_text())
    return {key: val for key, val in data.items() if not key.startswith("_")}


def keys() -> list:
    """
    Every config key, in template order.
    """
    return list(defaults())


def description(key: str) -> str:
    """
    One line on what `key` does, from the row that lists it.
    """
    for names, _, text in CONFIG_ROWS:
        for name in names:
            if name == key or (name.endswith("*") and key.startswith(name[:-1])):
                return text or "see commands.md"
    return ""


def kind_of(key: str) -> str:
    """
    `bool`, `int`, `float` or `string`, from the template's default.
    """
    default = defaults()[key]
    if isinstance(default, bool):
        return "bool"
    if isinstance(default, int):
        return "int"
    if isinstance(default, float):
        return "float"
    return "string"


def parse(key: str, text: str):
    """
    `text` as `key`'s type; `20%` is accepted for a float. Raises
    ValueError with a plain message when it does not fit.
    """
    kind = kind_of(key)
    text = str(text).strip()
    if kind == "bool":
        if text.lower() in ("true", "on", "yes", "1"):
            return True
        if text.lower() in ("false", "off", "no", "0"):
            return False
        raise ValueError(f"{key} is true or false, got '{text}'")
    try:
        if kind == "int":
            return int(text)
        if kind == "float":
            return float(text[:-1]) / 100 if text.endswith("%") else float(text)
    except ValueError:
        raise ValueError(f"{key} is a {kind}, got '{text}'") from None
    return text


def problem(key: str, value, others: dict = None) -> str:
    """
    Why `value` is not allowed for `key`, or "". `others` gives the other
    keys' values for the order checks; the effective config by default.
    """
    if key in RANGES:
        low, high = RANGES[key]
        if not low <= value <= high:
            return f"{key} must be between {low} and {high}, got {value}"
    config = {**defaults(), **(others if others is not None else _read_config())}
    config[key] = value
    for first, second in ORDER:
        if key in (first, second) and config[first] >= config[second]:
            return (
                f"{first} ({config[first]}) must stay below {second} "
                f"({config[second]})"
            )
    return ""


def value(key: str):
    """
    The effective value of `key`. A value that fails the key's checks is
    logged once and the template default is used instead.
    """
    default = defaults()[key]
    found = _read_config().get(key, default)
    if isinstance(default, bool) or not isinstance(default, (int, float)):
        return found
    if isinstance(found, bool) or not isinstance(found, (int, float)):
        bad = f"{key} is not a number"
    else:
        bad = problem(key, found)
    if not bad:
        return found
    if key not in _warned:
        _warned.add(key)
        rtlog.log("config.invalid", key=key, reason=bad, using=default)
    return default


def ctx_limit() -> int:
    """
    The most transcript one update reads, in characters.
    """
    return int(value("ctx_limit_chars"))


def ctx_min_chars() -> int:
    """
    New transcript at which `ctx` starts (and its step).
    """
    return int(ctx_limit() * value("ctx_start"))


def pctx_start_chars() -> int:
    """
    New transcript at which `pctx` starts trying.
    """
    return int(ctx_limit() * value("pctx_start"))


def decision_counts() -> dict:
    """
    The decision counts for the limit, notice, escalation and prune target.
    """
    limit = int(value("decision_limit"))
    return {
        "limit": limit,
        "notice": int(limit * value("decision_notice")),
        "escalate": int(limit * value("decision_escalate")),
        "target": int(limit * value("decision_target")),
    }
