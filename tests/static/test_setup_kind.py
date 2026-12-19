import pytest

from owrap.kind.op import setup as setup_kind
from owrap.kind.op.setup import Setup


def test_dot_means_the_directory_owrap_was_run_from(tmp_path, monkeypatch):
    (tmp_path / "proj").mkdir()
    monkeypatch.setenv("OWRAP_CALLER_CWD", str(tmp_path / "proj"))
    workspace, name = Setup()._resolve_setup_target(".", None, None)
    assert (workspace, name) == (str(tmp_path / "proj"), "proj")


def test_setup_refuses_a_workspace_inside_the_checkout(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(setup_kind, "OWRAP_ROOT", tmp_path)
    monkeypatch.setattr(setup_kind, "is_development", lambda root: False)
    with pytest.raises(SystemExit):
        Setup()._check_not_checkout(tmp_path / "docs")
    assert "inside the owrap checkout" in capsys.readouterr().out
    Setup()._check_not_checkout(tmp_path.parent)
