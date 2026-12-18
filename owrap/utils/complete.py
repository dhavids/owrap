"""
Tab completion: the words that can come next on an owrap command line,
read from the kind registry and the config keys.
"""
from . import config_keys
from .paths import CONFIGS_DIR
from .session.resolver import session_files


def candidates(words: list) -> list:
    """
    The completions for the last word of `words` (the command line after
    `owrap`, the word being typed last, possibly empty).
    """
    from ..kind import ACTION_REGISTRY, KIND_ALIASES, KIND_REGISTRY
    *prior, cur = words or [""]
    found = _next(prior, ACTION_REGISTRY, KIND_ALIASES, KIND_REGISTRY)
    return sorted(word for word in set(found) if word.startswith(cur))


def _next(prior, actions, aliases, kinds) -> list:
    """
    Every word that could follow `prior`.
    """
    if not prior:
        return [*actions, *kinds, *aliases]
    first = aliases.get(prior[0], prior[0])
    action_first = first in actions and _second_is_kind(prior, kinds, aliases)
    if first in kinds and not action_first:
        kind, action = first, (prior[1] if len(prior) > 1 else None)
        rest = prior[2:]
    elif first in actions:
        if len(prior) == 1:
            return [aliases.get(k, k) for k in actions[first]]
        kind, action, rest = aliases.get(prior[1], prior[1]), first, prior[2:]
    else:
        return []
    if action is None:
        return _actions_of(kind, kinds, actions)
    return _arguments(kind, action, rest)


def _second_is_kind(prior, kinds, aliases) -> bool:
    """
    True when the word after a word that is both an action and a kind
    names a kind (`update ctx`).
    """
    return len(prior) > 1 and aliases.get(prior[1], prior[1]) in kinds


def _actions_of(kind, kinds, actions) -> list:
    """
    The actions a kind accepts.
    """
    return [action for action, owners in actions.items() if kind in owners]


def _arguments(kind: str, action: str, rest: list) -> list:
    """
    The words that can follow `kind action rest`.
    """
    if rest and rest[-1] in ("--session-id", "--session", "-i"):
        return [path.parent.name for path in session_files()]
    if kind == "config" and action in ("get", "set"):
        return _config_arguments(action, rest)
    return []


def _config_arguments(action: str, rest: list) -> list:
    """
    Keys, values and flags for `get config` and `set config`.
    """
    if rest and rest[-1] == "--workspace":
        return [
            path.stem for path in CONFIGS_DIR.glob("*.json")
            if path.stem != "base" and not path.stem.endswith("_permit")
            and not path.stem.endswith("_codex_permit")
        ]
    words = []
    skip = False
    for word in rest:
        if skip:
            skip = False
        elif word == "--workspace":
            skip = True
        elif not word.startswith("-"):
            words.append(word)
    flags = ["--workspace", "--base"] if action == "set" else ["--workspace"]
    if not words:
        if action == "get":
            return [*config_keys.keys(), "base", "default"]
        return [key for key in config_keys.keys() if key not in config_keys.OWNED_KEYS]
    if action == "set" and len(words) == 1 and words[0] in config_keys.OWNED_KEYS:
        return []
    if action == "set" and len(words) == 1 and words[0] in config_keys.keys():
        kind = config_keys.kind_of(words[0])
        return ["default"] + (["true", "false"] if kind == "bool" else [])
    return flags
