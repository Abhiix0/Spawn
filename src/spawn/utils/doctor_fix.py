import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from spawn.core.exceptions import FilesystemError, SpawnError
from spawn.generators.project_files import (
    add_mypy_config,
    add_pytest_config,
    add_ruff_config,
    read_pyproject,
    write_agents_md_generic,
    write_changelog,
    write_ci_workflow,
    write_gitignore,
    write_license,
    write_precommit_config,
    write_readme_from_project,
    write_tests_dir,
)
from spawn.utils.doctor import HealthCheck
from spawn.utils.git import get_git_user_name, initialize_git


def _safe_write_path(project_path: Path, filename: str) -> Path:
    """Return the resolved write target, raising FilesystemError if it would
    escape *project_path* or write through a symlink to outside it.

    Rules
    -----
    - The final path must be a strict descendant of ``project_path.resolve()``.
    - Neither the target file itself nor any of its ancestor components (between
      the project root and the file) may be a symlink whose resolved destination
      lies outside the project root.
    - Dangling symlinks (symlinks that point to a non-existent target) are
      rejected unconditionally because we cannot verify where they point.
    """
    root = project_path.resolve()
    try:
        target = (project_path / filename).resolve()
    except RuntimeError as exc:
        raise FilesystemError(
            f"Doctor --fix could not resolve '{filename}': {exc}"
        ) from exc

    # The resolved target must be inside the project root.
    if target == root or not target.is_relative_to(root):
        raise FilesystemError(
            f"Doctor --fix refused: '{filename}' resolves outside the project root."
        )

    # Walk every path component between root and the final target.
    # Any intermediate symlink that exits the root is rejected.
    # Also reject dangling symlinks anywhere on the path.
    parts = Path(filename).parts
    partial = project_path
    for part in parts:
        partial = partial / part
        if partial.is_symlink() or partial.is_junction():
            # Dangling symlink — target does not exist.
            if not partial.exists():
                raise FilesystemError(
                    f"Doctor --fix refused: '{filename}' contains a dangling symlink "
                    f"at '{partial.relative_to(project_path)}'."
                )
            # Symlink exists; ensure it resolves inside the root.
            resolved_part = partial.resolve()
            if not resolved_part.is_relative_to(root):
                raise FilesystemError(
                    f"Doctor --fix refused: '{filename}' contains a symlink that "
                    f"escapes the project root at "
                    f"'{partial.relative_to(project_path)}'."
                )
    return target


@dataclass
class FixAction:
    check: str
    description: str
    apply: Callable[[], bool]


@dataclass
class FixResult:
    action: FixAction
    status: str
    detail: str = ""


_ALWAYS_MANUAL: dict[str, str] = {
    "Dockerfile": "needs your app's entrypoint",
    ".env.example": "depends on your project's variables",
    "pyproject.toml": "for Python projects, run 'uv init'",
}

_DEV_TOOL_PACKAGES: list[tuple[str, str]] = [
    ("Pytest", "pytest"),
    ("Ruff", "ruff"),
    ("Type Checking", "mypy"),
    ("Pre-commit", "pre-commit"),
]


def _python_fix_blocker(project_path: Path) -> str | None:
    try:
        manifest = read_pyproject(project_path)
    except FileNotFoundError:
        return "no pyproject.toml"
    except ValueError:
        return "repair invalid pyproject.toml manually before applying Python fixes"
    except (SpawnError, OSError) as exc:
        return f"cannot use pyproject.toml for Python fixes: {exc}"

    project = manifest.get("project")
    if not isinstance(project, dict):
        return "pyproject.toml does not declare a named Python project"
    name = project.get("name")
    if not isinstance(name, str) or not re.fullmatch(
        r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?", name
    ):
        return "pyproject.toml does not declare a valid Python project name"
    if "version" in project and (
        not isinstance(project["version"], str) or not project["version"].strip()
    ):
        return "repair the invalid project version in pyproject.toml manually"
    return None


def _guarded(
    project_path: Path,
    filename: str,
    write_fn: Callable[[], bool],
    *,
    requires_python: bool = False,
) -> Callable[[], bool]:
    """Return a lambda that validates the write path before calling *write_fn*."""

    def _apply() -> bool:
        _safe_write_path(project_path, filename)
        if requires_python and (reason := _python_fix_blocker(project_path)):
            raise FilesystemError(f"Python fix refused: {reason}.")
        return write_fn()

    return _apply


def plan_fixes(
    project_path: Path,
    checks: list[HealthCheck],
    license_kind: str | None = None,
) -> tuple[list[FixAction], list[tuple[str, str]]]:
    failed = {c.name for c in checks if not c.passed}
    python_blocker = _python_fix_blocker(project_path)

    actions: list[FixAction] = []
    manual: list[tuple[str, str]] = []

    def plan_python_file(
        check: str, description: str, filename: str, write_fn: Callable[[Path], bool]
    ) -> None:
        if check not in failed:
            return
        if python_blocker:
            manual.append((check, python_blocker))
            return
        actions.append(
            FixAction(
                check,
                description,
                _guarded(
                    project_path,
                    filename,
                    partial(write_fn, project_path),
                    requires_python=True,
                ),
            )
        )

    if "README.md" in failed:
        actions.append(
            FixAction(
                check="README.md",
                description="Create README.md",
                apply=_guarded(
                    project_path,
                    "README.md",
                    lambda: write_readme_from_project(project_path),
                ),
            )
        )

    plan_python_file(
        "AGENTS.md", "Create AGENTS.md", "AGENTS.md", write_agents_md_generic
    )
    plan_python_file(".gitignore", "Create .gitignore", ".gitignore", write_gitignore)

    if "CHANGELOG.md" in failed:
        actions.append(
            FixAction(
                check="CHANGELOG.md",
                description="Create CHANGELOG.md",
                apply=_guarded(
                    project_path, "CHANGELOG.md", lambda: write_changelog(project_path)
                ),
            )
        )

    if "LICENSE" in failed:
        if license_kind == "mit":

            def _apply_license() -> bool:
                _safe_write_path(project_path, "LICENSE")
                holder = get_git_user_name() or f"{project_path.name} contributors"
                return write_license(project_path, "mit", holder)

            actions.append(
                FixAction(
                    check="LICENSE",
                    description="Create LICENSE (MIT)",
                    apply=_apply_license,
                )
            )
        else:
            manual.append(("LICENSE", "pass --license mit to add one"))

    plan_python_file("Tests", "Create tests/ directory", "tests", write_tests_dir)

    for check, tool, add_config in (
        ("Pytest", "Pytest", add_pytest_config),
        ("Ruff", "Ruff", add_ruff_config),
        ("Type Checking", "Mypy", add_mypy_config),
    ):
        if check not in failed:
            continue
        if python_blocker:
            manual.append((check, python_blocker))
            continue
        try:
            if not add_config(project_path, dry_run=True):
                continue
        except (SpawnError, OSError) as exc:
            manual.append((check, str(exc)))
            continue
        plan_python_file(
            check,
            f"Add {tool} configuration to pyproject.toml",
            "pyproject.toml",
            add_config,
        )

    plan_python_file(
        "Pre-commit",
        "Create .pre-commit-config.yaml",
        ".pre-commit-config.yaml",
        write_precommit_config,
    )
    plan_python_file(
        "GitHub Actions",
        "Create GitHub Actions CI workflow",
        ".github/workflows/ci.yml",
        write_ci_workflow,
    )

    if "Git Repository" in failed:

        def _apply_git() -> bool:
            initialize_git(project_path)
            return True

        actions.append(
            FixAction(
                check="Git Repository",
                description="Initialize Git repository",
                apply=_apply_git,
            )
        )

    for check_name, reason in _ALWAYS_MANUAL.items():
        if check_name in failed:
            manual.append((check_name, reason))

    return actions, manual


def apply_fixes(actions: list[FixAction]) -> list[FixResult]:
    results: list[FixResult] = []
    for action in actions:
        try:
            ok = action.apply()
            if ok:
                results.append(FixResult(action=action, status="applied", detail=""))
            else:
                results.append(
                    FixResult(action=action, status="skipped", detail="already exists")
                )
        except (SpawnError, OSError) as e:
            results.append(FixResult(action=action, status="failed", detail=str(e)))
    return results


def tool_hints(results: list[FixResult]) -> list[str]:
    applied = {r.action.check for r in results if r.status == "applied"}
    tools = [pkg for check, pkg in _DEV_TOOL_PACKAGES if check in applied]
    hints: list[str] = []
    if tools:
        hints.append(f"uv add --dev {' '.join(tools)}")
    if "Pre-commit" in applied:
        hints.append("pre-commit install")
    return hints
