"""Offline Ruff regression coverage for every registered template variant."""

import shutil
import subprocess
import sys
import tomllib
from itertools import product
from pathlib import Path

import pytest

import spawn.generators.project_generator as project_generator
from spawn.core.models import ProjectConfig
from spawn.core.planning import plan_project, supported_providers
from spawn.core.registry import TEMPLATES, instantiate_template


def _ruff_matrix() -> list[tuple[str, dict[str, str]]]:
    cases: list[tuple[str, dict[str, str]]] = []
    for slug, metadata in TEMPLATES.items():
        for framework, cli_type, data_type in product(
            metadata.available_frameworks or [None],
            metadata.available_cli_types or [None],
            metadata.available_data_types or [None],
        ):
            providers = (
                supported_providers(slug, framework, metadata.available_providers)
                if framework and metadata.available_providers
                else [None]
            )
            for provider in providers:
                options = {
                    "framework": framework,
                    "cli_type": cli_type,
                    "data_type": data_type,
                    "provider": provider,
                }
                cases.append(
                    (
                        slug,
                        {
                            key: value
                            for key, value in options.items()
                            if value is not None
                        },
                    )
                )
    return cases


def test_all_ruff_variants_are_formatted_and_clean(tmp_path, monkeypatch):
    """Generate every registry variant without network or dependency installs."""
    ruff = shutil.which("ruff") or str(Path(sys.executable).parent / "ruff.exe")
    if not Path(ruff).exists():
        pytest.fail("Ruff is required for the generated-project lint regression")

    def fake_initialize_uv(project_path: Path) -> None:
        (project_path / "pyproject.toml").write_text(
            '[project]\nname = "generated"\nversion = "0.1.0"\n',
            encoding="utf-8",
        )

    monkeypatch.setattr(project_generator, "initialize_uv", fake_initialize_uv)
    monkeypatch.setattr(project_generator, "install_packages", lambda *a, **k: None)

    failures = []
    cases = _ruff_matrix()
    for index, (slug, options) in enumerate(cases):
        config = ProjectConfig(
            name=f"variant-{index}",
            template=slug,
            use_git=False,
            use_uv=True,
            extras=["ruff"],
            destination=tmp_path / f"variant-{index}",
            **options,
        )
        project_generator.ProjectGenerator().generate(config)
        check = subprocess.run(
            [ruff, "check", "."],
            cwd=config.destination,
            capture_output=True,
            text=True,
            check=False,
        )
        formatted = subprocess.run(
            [ruff, "format", "--check", "."],
            cwd=config.destination,
            capture_output=True,
            text=True,
            check=False,
        )
        if check.returncode or formatted.returncode:
            failures.append(
                f"{slug} {options}:\n{check.stdout}{check.stderr}"
                f"{formatted.stdout}{formatted.stderr}"
            )

    assert not failures, "\n\n".join(failures)


@pytest.mark.parametrize(("slug", "options"), _ruff_matrix())
@pytest.mark.parametrize("select_pytest", [False, True], ids=["defaults", "pytest"])
def test_registry_variant_manifest_and_setup_in_both_modes(
    tmp_path, monkeypatch, slug, options, select_pytest
):
    monkeypatch.chdir(tmp_path)
    uv_calls = []

    def initialize_uv(path):
        uv_calls.append("init")
        (path / "pyproject.toml").write_text(
            '[project]\nname = "with-uv"\nversion = "0.1.0"\n', encoding="utf-8"
        )

    def install_packages(path, deps, dev=False):
        uv_calls.append((dev, deps))

    monkeypatch.setattr(project_generator, "initialize_uv", initialize_uv)
    monkeypatch.setattr(project_generator, "install_packages", install_packages)
    extras = ["pytest"] if select_pytest else []

    for use_uv in (False, True):
        name = "with-uv" if use_uv else "without-uv"
        config = plan_project(
            name,
            slug,
            use_uv=use_uv,
            use_git=False,
            license="none",
            extras=extras,
            **options,
        )
        template = instantiate_template(config)
        expected_deps = template.get_dependencies()
        expected_dev = template.get_dev_dependencies()
        path = project_generator.ProjectGenerator().generate(config)
        manifest = tomllib.loads((path / "pyproject.toml").read_text(encoding="utf-8"))
        assert manifest["project"]["name"] == name
        readme = (path / "README.md").read_text(encoding="utf-8")
        if use_uv:
            assert uv_calls == [
                "init",
                *([(False, expected_deps)] if expected_deps else []),
                *([(True, expected_dev)] if expected_dev else []),
            ]
            assert "uv run" in readme
        else:
            assert uv_calls == []
            assert manifest["dependency-groups"] == {
                "runtime": expected_deps,
                "dev": expected_dev,
            }
            assert "python -m pip install --group runtime --group dev" in readme
            assert "uv run" not in readme
            assert not (path / ".venv").exists()
            assert not (path / "uv.lock").exists()
            if slug == "mcp":
                assert '"command": "uv"' not in readme
                assert "src/server.py" in readme
        if slug == "backend-api" and config.framework == "django" and not select_pytest:
            assert not expected_dev
            assert "manage.py test" in readme
        else:
            assert "pytest" in expected_dev
            assert ("uv run pytest" if use_uv else "python -m pytest") in readme
        for source in path.rglob("*.py"):
            compile(source.read_bytes(), str(source.relative_to(path)), "exec")
