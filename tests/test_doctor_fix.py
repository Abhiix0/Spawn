import os
import tomllib
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from spawn.cli.app import app
from spawn.core.exceptions import SpawnError
from spawn.generators.project_files import (
    write_gitignore,
    write_readme_from_project,
)
from spawn.utils.doctor import ProjectHealthChecker
from spawn.utils.doctor_fix import (
    FixAction,
    FixResult,
    apply_fixes,
    plan_fixes,
    tool_hints,
)

runner = CliRunner()


@pytest.mark.parametrize(
    ("files", "python_project"),
    [
        ({"pyproject.toml": '[project]\nname = "demo"\n'}, True),
        ({"package.json": '{"name":"demo"}', "index.js": "export {};"}, False),
        ({"package.json": "{}", "pyproject.toml": '[project]\nname = "demo"\n'}, True),
        ({}, False),
        ({"pyproject.toml": "[tool.custom]\nvalue = 1\n", "main.py": ""}, False),
        ({"pyproject.toml": "[project\n", "main.py": ""}, False),
        ({"pyproject.toml": '[project]\nname = "demo"\nversion = 1\n'}, False),
        ({"pyproject.toml": '[project]\nname = "invalid name"\n'}, False),
    ],
    ids=[
        "python",
        "node",
        "mixed",
        "empty",
        "ambiguous",
        "malformed",
        "invalid-version",
        "invalid-name",
    ],
)
def test_doctor_fix_python_applicability(tmp_path, files, python_project):
    for name, content in files.items():
        (tmp_path / name).write_bytes(content.encode())
    (tmp_path / ".git").mkdir()
    manifest = tmp_path / "pyproject.toml"
    original = manifest.read_bytes() if manifest.exists() else None

    result = runner.invoke(app, ["doctor", str(tmp_path), "--fix", "--yes"])

    assert result.exit_code == 0, result.output
    for filename in (
        "tests/__init__.py",
        ".pre-commit-config.yaml",
        "AGENTS.md",
        ".github/workflows/ci.yml",
    ):
        assert (tmp_path / filename).exists() == python_project
    assert (tmp_path / "README.md").is_file()
    assert (tmp_path / "CHANGELOG.md").is_file()
    if python_project:
        assert set(tomllib.loads(manifest.read_bytes().decode())["tool"]) == {
            "pytest",
            "ruff",
            "mypy",
        }
    elif original is not None:
        assert manifest.read_bytes() == original
    else:
        assert not manifest.exists()


@pytest.mark.parametrize("inline_parent", [False, True])
def test_doctor_fix_preserves_config_and_dry_run(tmp_path, inline_parent):
    (tmp_path / ".git").mkdir()
    manifest = tmp_path / "pyproject.toml"
    project = b'[project]\r\nname = "example"\nversion = "0.1.0"\r\n'
    if inline_parent:
        original = b"tool = {mypy = {strict = true}}\n" + project
    else:
        original = project + b"\n[tool]\nmypy = {strict = true}\n# [tool.ruff]\n"
    manifest.write_bytes(original)
    args = ["doctor", str(tmp_path), "--fix", "--yes"]

    preview = runner.invoke(app, [*args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert {path.name for path in tmp_path.iterdir()} == {"pyproject.toml", ".git"}
    assert manifest.read_bytes() == original

    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    updated = manifest.read_bytes()
    tools = tomllib.loads(updated.decode())["tool"]
    assert tools["mypy"] == {"strict": True}
    if inline_parent:
        assert updated == original
        assert "manually" in result.output
        assert "uv add --dev pytest" not in result.output
    else:
        assert updated.startswith(original)
        assert set(tools) == {"mypy", "ruff", "pytest"}
    assert runner.invoke(app, args).exit_code == 0
    assert manifest.read_bytes() == updated


def test_doctor_fix_reports_failed_config_writes(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    manifest = tmp_path / "pyproject.toml"
    original = b'[project]\nname = "demo"\n'
    manifest.write_bytes(original)

    def fail_sync(fd):
        raise OSError("simulated flush error")

    monkeypatch.setattr(os, "fsync", fail_sync)
    result = runner.invoke(app, ["doctor", str(tmp_path), "--fix", "--yes"])

    assert result.exit_code == 0, result.output
    assert result.output.count("simulated flush error") == 3
    assert "uv add --dev pytest" not in result.output
    assert manifest.read_bytes() == original
    assert not (tmp_path / ".pyproject.toml.spawn-tmp").exists()


def test_bare_project_plan_apply_and_recheck(tmp_path):
    project = tmp_path / "my_proj"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        '[project]\nname = "my_proj"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (project / "src").mkdir()
    (project / "src" / "main.py").write_text('print("hello")\n', encoding="utf-8")

    checker = ProjectHealthChecker(project)
    initial_checks = checker.run_all_checks()

    def fake_git(p):
        (p / ".git").mkdir()

    with patch("spawn.utils.doctor_fix.initialize_git", side_effect=fake_git):
        actions, _manual = plan_fixes(project, initial_checks, license_kind="mit")
        results = apply_fixes(actions)

    assert all(r.status == "applied" for r in results)

    fresh_checker = ProjectHealthChecker(project)
    post_checks = {c.name: c for c in fresh_checker.run_all_checks()}

    fixed_check_names = [a.check for a in actions]
    for name in fixed_check_names:
        assert post_checks[name].passed is True

    second_checks = fresh_checker.run_all_checks()
    second_actions, _ = plan_fixes(project, second_checks, license_kind="mit")
    assert second_actions == []


def test_preexisting_files_byte_identical(tmp_path):
    project = tmp_path / "my_proj"
    project.mkdir()
    readme = project / "README.md"
    readme_content = "# Custom Readme\nDo not overwrite.\n"
    readme.write_text(readme_content, encoding="utf-8")

    gitignore = project / ".gitignore"
    gi_content = "*.custom\n"
    gitignore.write_text(gi_content, encoding="utf-8")

    (project / "pyproject.toml").write_text(
        '[project]\nname = "my_proj"\n',
        encoding="utf-8",
    )

    action_readme = FixAction(
        "README.md", "desc", lambda: write_readme_from_project(project)
    )
    action_gi = FixAction(".gitignore", "desc", lambda: write_gitignore(project))
    results = apply_fixes([action_readme, action_gi])

    assert all(r.status == "skipped" for r in results)
    assert all(r.detail == "already exists" for r in results)
    assert readme.read_text(encoding="utf-8") == readme_content
    assert gitignore.read_text(encoding="utf-8") == gi_content


def test_no_pyproject_sends_config_fixers_to_manual(tmp_path):
    project = tmp_path / "no_pyproject"
    project.mkdir()

    checker = ProjectHealthChecker(project)
    checks = checker.run_all_checks()

    actions, manual = plan_fixes(project, checks)
    manual_dict = dict(manual)

    assert manual_dict["Pytest"] == "no pyproject.toml"
    assert manual_dict["Ruff"] == "no pyproject.toml"
    assert manual_dict["Type Checking"] == "no pyproject.toml"
    assert manual_dict["GitHub Actions"] == "no pyproject.toml"
    assert manual_dict["pyproject.toml"] == "for Python projects, run 'uv init'"

    action_checks = {a.check for a in actions}
    assert "Pytest" not in action_checks
    assert "Ruff" not in action_checks
    assert "Type Checking" not in action_checks
    assert "GitHub Actions" not in action_checks


def test_license_manual_without_license_kind(tmp_path):
    project = tmp_path / "lic_test"
    project.mkdir()
    checker = ProjectHealthChecker(project)
    checks = checker.run_all_checks()

    actions, manual = plan_fixes(project, checks, license_kind=None)
    manual_dict = dict(manual)
    assert manual_dict["LICENSE"] == "pass --license mit to add one"
    assert not any(a.check == "LICENSE" for a in actions)


def test_license_written_with_mit(tmp_path):
    project = tmp_path / "lic_test_mit"
    project.mkdir()
    checker = ProjectHealthChecker(project)
    checks = checker.run_all_checks()

    actions, _ = plan_fixes(project, checks, license_kind="mit")
    lic_action = next(a for a in actions if a.check == "LICENSE")
    results = apply_fixes([lic_action])

    assert results[0].status == "applied"
    lic_file = project / "LICENSE"
    assert lic_file.is_file()
    assert "MIT License" in lic_file.read_text(encoding="utf-8")


def test_ci_workflow_step_inclusion(tmp_path):
    p1 = tmp_path / "p1"
    p1.mkdir()
    (p1 / "pyproject.toml").write_text('[project]\nname = "p1"\n', encoding="utf-8")
    checker1 = ProjectHealthChecker(p1)
    actions1, _ = plan_fixes(p1, checker1.run_all_checks())
    ci_action1 = next(a for a in actions1 if a.check == "GitHub Actions")
    apply_fixes([ci_action1])
    ci_content1 = (p1 / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pytest" not in ci_content1
    assert "ruff" not in ci_content1

    p2 = tmp_path / "p2"
    p2.mkdir()
    (p2 / "pyproject.toml").write_text(
        '[project]\nname = "p2"\ndependencies = ["ruff", "pytest"]\n',
        encoding="utf-8",
    )
    checker2 = ProjectHealthChecker(p2)
    actions2, _ = plan_fixes(p2, checker2.run_all_checks())
    ci_action2 = next(a for a in actions2 if a.check == "GitHub Actions")
    apply_fixes([ci_action2])
    ci_content2 = (p2 / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uv run pytest" in ci_content2
    assert "uv run ruff check" in ci_content2


def test_git_init_mock_and_failure_path(tmp_path):
    project = tmp_path / "git_fail"
    project.mkdir()
    checker = ProjectHealthChecker(project)
    actions, _ = plan_fixes(project, checker.run_all_checks())
    git_action = next(a for a in actions if a.check == "Git Repository")

    with patch("spawn.utils.doctor_fix.initialize_git") as mock_init:
        res = apply_fixes([git_action])
        assert res[0].status == "applied"
        assert res[0].detail == ""
        mock_init.assert_called_once_with(project)

    with patch(
        "spawn.utils.doctor_fix.initialize_git",
        side_effect=SpawnError("Git not found"),
    ):
        res = apply_fixes([git_action])
        assert res[0].status == "failed"
        assert res[0].detail == "Git not found"

    with patch(
        "spawn.utils.doctor_fix.initialize_git",
        side_effect=OSError("Disk error"),
    ):
        res = apply_fixes([git_action])
        assert res[0].status == "failed"
        assert res[0].detail == "Disk error"


def test_tool_hints():
    a_pytest = FixAction("Pytest", "", lambda: True)
    a_ruff = FixAction("Ruff", "", lambda: True)
    a_mypy = FixAction("Type Checking", "", lambda: True)
    a_precommit = FixAction("Pre-commit", "", lambda: True)
    a_readme = FixAction("README.md", "", lambda: True)

    results = [
        FixResult(a_pytest, "applied"),
        FixResult(a_ruff, "applied"),
        FixResult(a_mypy, "applied"),
        FixResult(a_precommit, "applied"),
    ]
    assert tool_hints(results) == [
        "uv add --dev pytest ruff mypy pre-commit",
        "pre-commit install",
    ]

    results_sub = [
        FixResult(a_pytest, "applied"),
        FixResult(a_precommit, "applied"),
    ]
    assert tool_hints(results_sub) == [
        "uv add --dev pytest pre-commit",
        "pre-commit install",
    ]

    results_non_tool = [
        FixResult(a_readme, "applied"),
    ]
    assert tool_hints(results_non_tool) == []

    results_skipped = [
        FixResult(a_pytest, "skipped", "already exists"),
    ]
    assert tool_hints(results_skipped) == []
