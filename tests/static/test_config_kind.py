"""
`owrap get config` / `owrap set config` and the key list behind them.
"""
import json

import pytest

from owrap.kind.op import config as config_module
from owrap.kind.op.config import Config
from owrap.utils import config_keys, paths


@pytest.fixture
def configs(monkeypatch, tmp_path):
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"default_workspace": "ws"}))
    (tmp_path / "ws.json").write_text(json.dumps({"workspace": "/w"}))
    for module in (paths, config_module):
        monkeypatch.setattr(module, "BASE_CONFIG_FILE", base)
        monkeypatch.setattr(module, "CONFIGS_DIR", tmp_path)
    monkeypatch.setattr(paths, "_config_cache", None)
    monkeypatch.setattr(config_module, "stage_all", lambda name: None)
    return tmp_path


def workspace_file(configs) -> dict:
    return json.loads((configs / "ws.json").read_text())


def test_every_template_key_has_a_description_and_help():
    missing = [key for key in config_keys.keys() if not config_keys.description(key)]
    helped = {name for name, _ in Config.usage["set"]["args"]}
    settable = set(config_keys.keys()) - set(config_keys.OWNED_KEYS)

    assert missing == []
    assert settable <= helped


def test_set_is_seen_at_once_and_default_drops_it(configs, capsys):
    assert config_keys.value("decision_limit") == 50

    Config().set("decision_limit", "80")

    assert workspace_file(configs)["decision_limit"] == 80
    assert config_keys.value("decision_limit") == 80
    capsys.readouterr()
    Config().get("decision_limit")
    assert "decision_limit = 80  (workspace ws)" in capsys.readouterr().out
    Config().set("decision_limit", "default")
    assert "decision_limit" not in workspace_file(configs)


@pytest.mark.parametrize("key,value,words", [
    ("ctx_start", "0.9", "must stay below pctx_start"),
    ("ctx_start", "5", "must be between"),
    ("ctx_start", "lots", "is a float"),
    ("ctx_limti_chars", "5", "did you mean ctx_limit_chars"),
    ("permit_bypass_all", "true", "owrap permit set"),
])
def test_a_bad_set_is_refused_and_writes_nothing(configs, capsys, key, value, words):
    before = workspace_file(configs)

    with pytest.raises(SystemExit):
        Config().set(key, value)

    assert words in capsys.readouterr().out
    assert workspace_file(configs) == before


def test_an_invalid_stored_value_falls_back_to_the_default(configs):
    (configs / "ws.json").write_text(json.dumps({"ctx_start": 7.0}))
    paths._config_cache = None

    assert config_keys.value("ctx_start") == 0.2


def test_get_groups_keys_by_source_and_filters_by_scope(configs, capsys):
    Config().set("decision_limit", "80")
    Config().set("ctx_start", "0.3", base=True)
    capsys.readouterr()

    Config().get()
    everything = capsys.readouterr().out
    Config().get("base")
    base_only = capsys.readouterr().out
    Config().get(workspace="ws")
    workspace_only = capsys.readouterr().out

    assert "workspace (ws):\n" in everything and "    decision_limit: 80" in everything
    assert "base:\n    ctx_start: 0.3" in everything
    assert "default:\n" in everything and "pctx_start: 0.6" in everything
    assert "ctx_start: 0.3" in base_only and "decision_limit" not in base_only
    assert "decision_limit: 80" in workspace_only and "ctx_start" not in workspace_only


@pytest.mark.parametrize("args", [
    ("get", "config", "--nonsense"), ("get", "config", "a", "b", "c"),
    ("set", "config", "ctx_start", "0.3", "extra"),
])
def test_wrong_arguments_print_usage_not_a_traceback(configs, capsys, args):
    from owrap.cli import main

    with pytest.raises(SystemExit) as exit_info:
        main(list(args))

    assert exit_info.value.code == 2
    assert "Usage:" in capsys.readouterr().out
