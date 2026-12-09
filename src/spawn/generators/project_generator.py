from __future__ import annotations

import json
import signal
import sys
from pathlib import Path

from spawn.core.exceptions import TemplateError
from spawn.core.models import ProjectConfig
from spawn.core.registry import instantiate_template
from spawn.generators.destination import (
    assert_available,
    cleanup_created,
    creation_error,
    record_ownership,
    resolve_destination,
)
from spawn.generators.metadata import write_project_meta
from spawn.generators.project_files import (
    add_mypy_config,
    write_changelog,
    write_license,
    write_precommit_config,
)
from spawn.templates.shared_content import (
    AGENTS_MD_CONTENT,
    GITIGNORE_CONTENT,
    README_CONTENT,
)
from spawn.utils.console import console
from spawn.utils.git import get_git_user_name, initialize_git
from spawn.utils.uv import initialize_uv, install_packages

# Signals we want to handle for cleanup.  SIGHUP is not available on Windows;
# we guard with getattr so the module still imports cleanly there.
_CLEANUP_SIGNALS: list[signal.Signals] = [signal.SIGTERM]
if hasattr(signal, "SIGHUP"):
    _CLEANUP_SIGNALS.append(getattr(signal, "SIGHUP"))  # type: ignore[arg-type]


_PIP_UPGRADE = 'python -m pip install "pip>=25.1"'
_PIP_RUNTIME = "python -m pip install --group runtime"
_PIP_DEVELOPMENT = f"{_PIP_RUNTIME} --group dev"


def _write_static_manifest(
    path: Path, name: str, runtime: list[str], dev: list[str]
) -> None:
    # These applications run from the checkout. Dependency groups let pip
    # install their requirements without building or packaging that checkout.
    content = (
        f"[project]\nname = {json.dumps(name.strip('-_').lower())}\n"
        'version = "0.1.0"\nrequires-python = ">=3.12"\n\n'
        f"[dependency-groups]\nruntime = {json.dumps(runtime)}\ndev = {json.dumps(dev)}\n"
    )
    (path / "pyproject.toml").write_text(content, encoding="utf-8")


def _pip_commands(content: str) -> str:
    return (
        content.replace("uv run pytest", "python -m pytest")
        .replace("uv run ", "")
        .replace("uv sync", _PIP_DEVELOPMENT)
    )


def _pip_readme(content: str) -> str:
    title, _, body = content.partition("\n")
    dependencies = f"\n{_PIP_DEVELOPMENT}" if "uv sync" not in content else ""
    setup = (
        "\n## Python environment\n\n"
        "Use Python 3.12 or newer from the project directory.\n\n"
        "```bash\npython -m venv .venv\n```\n\n"
        "Activate the environment with `source .venv/bin/activate` on macOS or Linux, "
        "or `.\\.venv\\Scripts\\Activate.ps1` in Windows PowerShell.\n\n"
        f"```bash\n{_PIP_UPGRADE}{dependencies}\n```\n"
    )
    return f"{title}\n{setup}{_pip_commands(body)}"


def _configure_pip_automation(project_path: Path) -> None:
    workflow = project_path / ".github" / "workflows" / "ci.yml"
    if workflow.is_file():
        content = workflow.read_text(encoding="utf-8").replace(
            "      - uses: astral-sh/setup-uv@v5",
            "      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.12'",
        )
        content = content.replace(
            "run: uv sync",
            f"run: |\n          {_PIP_UPGRADE}\n          {_PIP_DEVELOPMENT}",
        )
        workflow.write_text(_pip_commands(content), encoding="utf-8")

    dockerfile = project_path / "Dockerfile"
    if dockerfile.is_file():
        content = dockerfile.read_text(encoding="utf-8")
        content = content.replace(
            "COPY pyproject.toml uv.lock ./", "COPY pyproject.toml ./"
        )
        content = content.replace(
            "pip install uv && uv sync --frozen --no-dev",
            f"{_PIP_UPGRADE} && {_PIP_RUNTIME}",
        )
        content = content.replace('ENV PATH="/app/.venv/bin:$PATH"\n\n', "")
        dockerfile.write_text(content, encoding="utf-8")


class ProjectGenerator:
    def _apply_quality_extras(self, project_path: Path, extras: list[str]) -> None:
        # Dev tool *packages* (mypy, pre-commit, ruff, pytest, ...) are installed
        # from the template's get_dev_dependencies() in generate(); this method
        # only writes the tool configuration files that go with those extras.
        if "mypy" in extras:
            add_mypy_config(project_path)
        if "pre-commit" in extras:
            write_precommit_config(project_path)

    def generate(self, config: ProjectConfig) -> Path:
        template = instantiate_template(config)

        if template is None:
            raise TemplateError(f"Unknown template: {config.template}")

        try:
            project_path = resolve_destination(config.name, config.destination)
            assert_available(project_path, f"Directory '{config.name}' already exists.")
        except OSError as e:
            raise creation_error(e) from e

        created = False
        token = None
        old_handlers: dict[signal.Signals, object] = {}

        def _signal_cleanup(signum: int, frame: object) -> None:
            """Clean up the partial project and exit with a non-zero status."""
            if created:
                cleanup_created(project_path, token=token)
            # Restore the original handler before re-raising so that callers
            # higher up the stack (e.g. shells) see the correct signal.
            sig = signal.Signals(signum)
            prev = old_handlers.get(sig, signal.SIG_DFL)
            signal.signal(sig, prev)  # type: ignore[arg-type]
            # Exit 128 + signum — standard Unix convention for signal termination.
            sys.exit(128 + signum)

        try:
            # Install cleanup handlers for SIGTERM (and SIGHUP on Unix).
            # We do this after assert_available but before any filesystem work
            # so the window where a signal could leave debris is as small as
            # possible.
            for sig in _CLEANUP_SIGNALS:
                try:
                    old_handlers[sig] = signal.signal(sig, _signal_cleanup)
                except (OSError, ValueError):
                    # signal() can fail in non-main threads or on platforms
                    # that don't support the signal; ignore and continue.
                    pass

            project_path.mkdir()
            created = True
            token = record_ownership(project_path)

            context = {"project_name": config.name, "use_uv": config.use_uv}
            template.generate(project_path, context)

            readme_content = template.get_readme_content(context)
            if readme_content is None:
                readme_content = README_CONTENT.format(project_name=config.name)
            if not config.use_uv:
                readme_content = _pip_readme(readme_content)

            readme_path = project_path / "README.md"
            readme_path.write_text(readme_content, encoding="utf-8")

            agents_md_content = template.get_agents_md_content(context)
            if agents_md_content is None:
                agents_md_content = AGENTS_MD_CONTENT.format(project_name=config.name)
            if not config.use_uv:
                agents_md_content = _pip_commands(agents_md_content).replace(
                    "Dependencies are managed with uv, not pip directly.",
                    "See README.md for Python environment setup.",
                )

            agents_md_path = project_path / "AGENTS.md"
            agents_md_path.write_text(agents_md_content, encoding="utf-8")

            if config.generate_claude_md:
                claude_md_path = project_path / "CLAUDE.md"
                claude_md_path.write_text(agents_md_content, encoding="utf-8")

            write_changelog(project_path)
            if config.license != "none":
                holder = get_git_user_name() or f"{config.name} contributors"
                write_license(project_path, config.license, holder)

            gitignore_path = project_path / ".gitignore"
            gitignore_path.write_text(GITIGNORE_CONTENT, encoding="utf-8")

            if config.use_git:
                console.print("[yellow]Initializing Git...[/yellow]")
                initialize_git(project_path)

            deps = template.get_dependencies()
            dev_deps = template.get_dev_dependencies()
            if config.use_uv:
                initialize_uv(project_path)

                if deps:
                    console.print("[yellow]Installing dependencies...[/yellow]")
                    install_packages(project_path, deps)

                if dev_deps:
                    console.print("[yellow]Installing dev tools...[/yellow]")
                    install_packages(project_path, dev_deps, dev=True)

            else:
                _write_static_manifest(project_path, config.name, deps, dev_deps)

            template.post_install(project_path)
            self._apply_quality_extras(project_path, config.extras)
            if not config.use_uv:
                _configure_pip_automation(project_path)

            write_project_meta(project_path, config, generator="blueprint")

        except OSError as e:
            if created:
                cleanup_created(project_path, token=token)
            raise creation_error(e) from e

        except BaseException:
            if created:
                cleanup_created(project_path, token=token)
            raise

        finally:
            # Always restore the previous signal handlers.
            for sig, prev in old_handlers.items():
                try:
                    signal.signal(sig, prev)  # type: ignore[arg-type]
                except (OSError, ValueError):
                    pass

        return project_path
