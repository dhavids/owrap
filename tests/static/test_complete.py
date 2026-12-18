"""
`owrap complete`: what can come next, read from the registries.
"""
from owrap.utils import config_keys
from owrap.utils.complete import candidates


def test_the_first_word_offers_actions_and_kinds():
    words = candidates([""])

    assert {"get", "set", "start", "ctx", "pctx", "config"} <= set(words)


def test_an_action_offers_only_the_kinds_that_accept_it():
    assert "config" in candidates(["set", ""])
    assert "ctx" not in candidates(["set", ""])


def test_config_keys_complete_from_the_template():
    assert set(candidates(["get", "config", ""])) == {
        *config_keys.keys(), "base", "default",
    }
    typed = candidates(["set", "config", "decision_"])
    assert typed == sorted(k for k in config_keys.keys() if k.startswith("decision_"))


def test_a_bool_key_offers_true_false_and_default():
    assert candidates(["set", "config", "runner_allow_all", ""]) == [
        "default", "false", "true",
    ]


def test_flags_follow_the_value():
    assert candidates(["set", "config", "decision_limit", "80", "--"]) == [
        "--base", "--workspace",
    ]
