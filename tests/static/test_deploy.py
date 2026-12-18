import importlib.util
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("deploy_script", ROOT / "deploy.py")
deploy = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy)


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _repository(path):
    path.mkdir()
    _git(path, "init", "-b", "dev")
    _git(path, "config", "user.name", "Test")
    _git(path, "config", "user.email", "test@example.com")
    (path / ".gitattributes").write_text(
        "/tests export-ignore\n"
        "/pytest.ini export-ignore\n"
        "/deploy.py export-ignore\n"
        "/files export-ignore\n"
    )
    (path / ".gitignore").write_text("__pycache__/\n")
    (path / "app.py").write_text("print('live')\n")
    (path / "README.md").write_text(
        "# App\n\nLive-facing text.\n\n## Tests-Dev\n\nDev-only notes.\n"
    )
    (path / "deploy.py").write_text("dev only\n")
    (path / "pytest.ini").write_text("[pytest]\n")
    (path / "tests").mkdir()
    (path / "tests" / "test_app.py").write_text("def test_app(): pass\n")
    (path / "files").mkdir()
    (path / "files" / "state").write_text("private\n")
    _git(path, "add", "--all")
    _git(path, "commit", "-m", "development")


def test_build_release_omits_development_files(tmp_path):
    source = tmp_path / "source"
    release = tmp_path / "release"
    _repository(source)

    deploy.build_release(source, _git(source, "rev-parse", "HEAD"), release)

    assert (release / "app.py").is_file()
    assert (release / ".gitattributes").is_file()
    assert (release / ".gitignore").is_file()
    assert not (release / "tests").exists()
    assert not (release / "pytest.ini").exists()
    assert not (release / "deploy.py").exists()
    assert not (release / "files").exists()
    readme_text = (release / "README.md").read_text()
    assert "Live-facing text." in readme_text
    assert "Tests-Dev" not in readme_text
    assert "Dev-only notes" not in readme_text


def test_strip_dev_sections_removes_every_dev_suffixed_heading(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(
        "# owrap\n\nIntro text.\n\n"
        "## Install\n\nInstall text.\n\n"
        "## Tests-Dev\n\nDev-only test notes.\n\n"
        "## Reference\n\nReference text.\n\n"
        "## Promotion-dev\n\nLowercase-suffixed dev notes.\n"
    )

    deploy.strip_dev_sections(readme)

    text = readme.read_text()
    assert "## Install" in text
    assert "## Reference" in text
    assert "Tests-Dev" not in text
    assert "Dev-only test notes" not in text
    assert "Promotion-dev" not in text
    assert "Lowercase-suffixed dev notes" not in text


def test_changes_reports_release_delta(tmp_path):
    release = tmp_path / "release"
    target = tmp_path / "target"
    release.mkdir()
    target.mkdir()
    (release / "add.py").write_text("new\n")
    (release / "same.py").write_text("new\n")
    (target / "same.py").write_text("old\n")
    (target / "delete.py").write_text("old\n")

    assert deploy.changes(release, target) == [
        "add     add.py",
        "delete  delete.py",
        "update  same.py",
    ]


def test_promote_commits_filtered_snapshot_to_separate_main_repo(tmp_path):
    source = tmp_path / "source"
    target = tmp_path / "target"
    _repository(source)
    target.mkdir()
    _git(target, "init", "-b", "main")
    _git(target, "config", "user.name", "Test")
    _git(target, "config", "user.email", "test@example.com")
    (target / "old.py").write_text("old\n")
    _git(target, "add", "--all")
    _git(target, "commit", "-m", "live")

    assert deploy.promote(
        source,
        target,
        apply=True,
        install=False,
    ) == 0

    assert _git(target, "branch", "--show-current") == "main"
    assert (target / "app.py").is_file()
    assert not (target / "old.py").exists()
    assert not (target / "tests").exists()
    assert not (target / "pytest.ini").exists()
    assert not (target / "deploy.py").exists()
    parents = _git(target, "show", "-s", "--format=%P", "HEAD").split()
    assert len(parents) == 2
    source_commit = _git(source, "rev-parse", "HEAD")
    assert parents[1] == source_commit


def test_validate_target_preserves_first_live_snapshot(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    _git(target, "init", "-b", "live")
    _git(target, "config", "user.name", "Test")
    _git(target, "config", "user.email", "test@example.com")
    (target / "app.py").write_text("print('live')\n")
    _git(target, "add", "--all")
    _git(target, "commit", "-m", "live snapshot")
    live_commit = _git(target, "rev-parse", "HEAD")

    deploy.validate_target(target, apply=True)

    assert _git(target, "branch", "--show-current") == "main"
    assert _git(target, "rev-parse", "HEAD") == live_commit
    assert _git(target, "rev-parse", "live") == live_commit


def _live(tmp_path, source):
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "--bare", "-b", "main")
    target = tmp_path / "target"
    target.mkdir()
    _git(target, "init", "-b", "main")
    _git(target, "config", "user.name", "Test")
    _git(target, "config", "user.email", "test@example.com")
    (target / "old.py").write_text("old\n")
    _git(target, "add", "--all")
    _git(target, "commit", "-m", "live")
    _git(target, "remote", "add", "origin", str(origin))
    _git(target, "push", "-u", "origin", "main")
    return target


def test_apply_refuses_over_unpushed_promotion(tmp_path):
    source = tmp_path / "source"
    _repository(source)
    target = _live(tmp_path, source)
    deploy.promote(source, target, apply=True, install=False)
    (source / "app.py").write_text("print('two')\n")
    _git(source, "commit", "-am", "second")

    try:
        deploy.promote(source, target, apply=True, install=False)
    except RuntimeError as exc:
        assert "--reapply" in str(exc)
    else:
        raise AssertionError("apply stacked on an unpushed promotion")


def test_reapply_collapses_unpushed_promotions_and_fails_once_pushed(tmp_path):
    source = tmp_path / "source"
    _repository(source)
    target = _live(tmp_path, source)
    base = _git(target, "rev-parse", "HEAD")
    deploy.promote(source, target, apply=True, install=False)
    (source / "app.py").write_text("print('two')\n")
    _git(source, "commit", "-am", "second")

    deploy.promote(
        source, target, reapply=True, install=False, message="One promotion",
    )

    assert _git(target, "rev-list", "--first-parent", "--count", "HEAD") == "2"
    assert _git(target, "rev-parse", "HEAD^1") == base
    assert _git(target, "log", "-1", "--format=%s") == "One promotion"
    assert (target / "app.py").read_text() == "print('two')\n"
    _git(target, "push", "origin", "main")
    try:
        deploy.promote(source, target, reapply=True, install=False)
    except RuntimeError as exc:
        assert "nothing to reapply" in str(exc)
    else:
        raise AssertionError("reapply rewrote pushed history")


def test_require_idle_fails_on_active_jobs(monkeypatch):
    monkeypatch.setattr(deploy, "active_jobs", lambda: ["abc123"])

    try:
        deploy.require_idle(wait=False)
    except RuntimeError as exc:
        assert "abc123" in str(exc) and "--wait" in str(exc)
    else:
        raise AssertionError("promotion ran over an active job")


def test_require_idle_waits_for_jobs_to_finish(monkeypatch):
    runs = iter([["abc123"], []])
    monkeypatch.setattr(deploy, "active_jobs", lambda: next(runs))
    monkeypatch.setattr(deploy.time, "sleep", lambda s: None)

    deploy.require_idle(wait=True)
