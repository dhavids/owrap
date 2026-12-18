from pathlib import Path

from owrap.session.orientation import print_orientation
from owrap.utils.memory.records import MemoryTarget


def _project_target(
    project_id, subproject_id="", project_path=None, high_risk=False,
):
    return MemoryTarget(
        kind="project", project_id=project_id, subproject_id=subproject_id,
        project_path=project_path or Path("/tmp/main.md"),
        repository_ids=(), repository_paths=(), high_risk=high_risk,
    )


def _repository_target(repository_id):
    return MemoryTarget(
        kind="repository", project_id="", subproject_id="",
        project_path=None,
        repository_ids=(repository_id,),
        repository_paths=(Path("/tmp/memory.md"),),
    )


def test_self_referential_project_gets_self_md_note(
    monkeypatch, capsys, tmp_path,
):
    self_path = tmp_path / "self.md"
    monkeypatch.setattr(
        "owrap.utils.paths.resolve_general_instruction_path", lambda sid: None,
    )
    monkeypatch.setattr(
        "owrap.utils.paths.get_self_path", lambda: self_path,
    )
    print_orientation(
        "sid1", target=_project_target("owrap"),
    )
    out = capsys.readouterr().out
    assert "READ NOW" in out
    assert str(self_path) in out
    assert "self-referential session" in out


def test_non_owrap_project_gets_no_self_md_note(monkeypatch, capsys):
    monkeypatch.setattr(
        "owrap.utils.paths.resolve_general_instruction_path", lambda sid: None,
    )
    monkeypatch.setattr(
        "owrap.utils.paths.get_self_path",
        lambda: (_ for _ in ()).throw(AssertionError("should not be called")),
    )
    print_orientation(
        "sid1", target=_project_target("myproject"),
    )
    out = capsys.readouterr().out
    assert "self-referential session" not in out


def test_repository_only_session_gets_no_self_md_note(monkeypatch, capsys):
    monkeypatch.setattr(
        "owrap.utils.paths.resolve_general_instruction_path", lambda sid: None,
    )
    monkeypatch.setattr(
        "owrap.utils.paths.get_self_path",
        lambda: (_ for _ in ()).throw(AssertionError("should not be called")),
    )
    print_orientation(
        "sid1", target=_repository_target("owrap"),
    )
    out = capsys.readouterr().out
    assert "self-referential session" not in out


def test_owrap_subproject_still_gets_self_md_note(monkeypatch, capsys, tmp_path):
    self_path = tmp_path / "self.md"
    monkeypatch.setattr(
        "owrap.utils.paths.resolve_general_instruction_path", lambda sid: None,
    )
    monkeypatch.setattr(
        "owrap.utils.paths.get_self_path", lambda: self_path,
    )
    print_orientation(
        "sid1", target=_project_target("owrap", subproject_id="migration"),
    )
    out = capsys.readouterr().out
    assert str(self_path) in out


def test_high_risk_target_shows_the_manual_only_warning(capsys):
    print_orientation(
        "sid1", target=_project_target("myproj", high_risk=True),
    )
    out = capsys.readouterr().out
    assert "high-risk" in out
    assert "owrap ctx get template" in out


def test_low_risk_target_shows_no_warning(capsys):
    print_orientation(
        "sid1", target=_project_target("myproj", high_risk=False),
    )
    out = capsys.readouterr().out
    assert "high-risk" not in out


def test_empty_sections_do_not_print_the_next_heading(
    monkeypatch, capsys, tmp_path,
):
    monkeypatch.setattr(
        "owrap.utils.paths.resolve_general_instruction_path", lambda sid: None,
    )
    context = tmp_path / "context.md"
    context.write_text(
        "## Focus\n\n## Active Plan\n\n## Environment\n\n## How To\n\n",
    )
    print_orientation("sid1", context_path=context)
    out = capsys.readouterr().out
    assert "## " not in out


def _banner(monkeypatch, capsys, tmp_path, text):
    monkeypatch.setattr(
        "owrap.utils.paths.resolve_general_instruction_path", lambda sid: None,
    )
    context = tmp_path / "context.md"
    context.write_text(text)
    print_orientation("sid1", context_path=context)
    return capsys.readouterr().out


def test_banner_shows_the_newest_decisions_clipped(
    monkeypatch, capsys, tmp_path,
):
    monkeypatch.setattr(
        "owrap.utils.config_keys._read_config", lambda: {"inject_decisions": 2},
    )
    decisions = "".join(f"- decision {i}\n" for i in range(4))
    decisions += "- " + "x" * 300 + "\n"
    out = _banner(
        monkeypatch, capsys, tmp_path,
        f"## Focus\n\nwork\n\n\n## Decisions\n\n{decisions}\n\n## How To\n",
    )
    assert "DECISIONS" in out
    assert "decision 3" in out and "decision 2" not in out
    assert "x" * 200 not in out and "…" in out


def test_banner_shows_context_age_and_hides_decisions_at_zero(
    monkeypatch, capsys, tmp_path,
):
    monkeypatch.setattr(
        "owrap.utils.config_keys._read_config", lambda: {"inject_decisions": 0},
    )
    out = _banner(
        monkeypatch, capsys, tmp_path,
        "## Session\nlast_updated: 2020-01-02 03:04\n\n\n"
        "## Focus\n\nwork\n\n\n## Decisions\n\n- kept out\n",
    )
    assert "context.md updated 2020-01-02 03:04" in out
    assert "days ago" in out
    assert "DECISIONS" not in out


def test_banner_honours_the_note_cap(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(
        "owrap.utils.config_keys._read_config", lambda: {"inject_notes": 1},
    )
    out = _banner(
        monkeypatch, capsys, tmp_path,
        "## Key Locations\n\n### Note\n\n- a.py — first\n- b.py — last\n\n\n"
        "## Decisions\n",
    )
    assert "b.py — last" in out and "a.py" not in out


def test_missing_opencode_shows_the_manual_update_line(monkeypatch, capsys):
    monkeypatch.setattr(
        "owrap.ctx.dispatch.read_opencode_status_detail",
        lambda: {"status": "down", "reason": "not_installed", "since": None},
    )

    print_orientation("sid1", target=_project_target("demo"))

    out = capsys.readouterr().out
    assert "opencode is not installed" in out and "--mpctx" in out
