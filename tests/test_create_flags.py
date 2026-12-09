"""`spawn create` flag correctness: --no-uv extras, interactive --dry-run, --config conflicts."""

import errno
import json
import tomllib
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from spawn.cli.app import app
from spawn.core.models import ProjectConfig
from spawn.core.registry import get_metadata
from spawn.generators import project_generator
from spawn.templates.data_project import DATA_TYPE_LABELS

runner = CliRunner()

# slug -> extra CLI options selecting one framework/type
TEMPLATES = {
    "backend-api": ["--framework", "fastapi"],
    "cli": ["--framework", "typer", "--cli-type", "utility"],
    "automation": [],
    "chatbot": ["--framework", "pydantic-ai"],
    "agent": ["--framework", "pydantic-ai"],
    "rag": [],
    "data": ["--data-type", "Data Analysis"],
    "mcp": [],
}


def _fake_uv_init(project_path):
    (Path(project_path) / "pyproject.toml").write_text("[project]\n", encoding="utf-8")


@pytest.fixture
def offline(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    spies = {
        "initialize_uv": MagicMock(side_effect=_fake_uv_init),
        "install_packages": MagicMock(),
        "initialize_git": MagicMock(),
    }
    for name, spy in spies.items():
        monkeypatch.setattr(project_generator, name, spy)
    return spies


def _flat(output: str) -> str:
    return " ".join(output.split())


def _create(slug, extras, *flags):
    args = ["create", "--name", "p", "--template", slug, *TEMPLATES[slug]]
    if extras:
        args += ["--extras", ",".join(extras)]
    return runner.invoke(app, [*args, *flags])


def _meta():
    return json.loads(Path("p/.spawn/meta.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("slug", TEMPLATES)
def test_no_uv_keeps_dependencies_and_configuration_without_subprocesses(offline, slug):
    extras = get_metadata(slug).available_extras
    result = _create(slug, extras, "--no-git", "--no-uv", "--yes")

    assert result.exit_code == 0, result.output
    project = Path("p")
    assert (project / ".pre-commit-config.yaml").is_file()
    manifest = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    assert manifest["project"]["name"] == "p"
    groups = manifest["dependency-groups"]
    assert {"pytest", "mypy", "pre-commit"} <= set(groups["dev"])
    assert "pytest" not in groups["runtime"]
    assert set(manifest["tool"]) >= {"ruff", "pytest", "mypy"}
    readme = (project / "README.md").read_text(encoding="utf-8")
    assert "python -m pip install --group runtime --group dev" in readme
    assert "python -m pytest" in readme
    assert "uv run" not in readme
    ci = (project / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "python -m pip install --group runtime --group dev" in ci
    assert "uv sync" not in ci
    assert "Skipped without uv" not in result.output
    if slug == "backend-api":
        docker = (project / "Dockerfile").read_text(encoding="utf-8")
        assert "python -m pip install --group runtime" in docker
        assert "uv.lock" not in docker
        assert (project / ".dockerignore").is_file()
    offline["initialize_uv"].assert_not_called()
    offline["install_packages"].assert_not_called()
    assert _meta()["uv"] is False


@pytest.mark.parametrize("slug", TEMPLATES)
def test_no_uv_without_extras_no_warning(offline, slug):
    result = _create(slug, [], "--no-git", "--no-uv", "--yes")
    assert result.exit_code == 0, result.output
    assert "Skipped without uv" not in result.output
    assert not Path("p/.pre-commit-config.yaml").exists()


def test_no_uv_only_precommit_has_no_warning(offline):
    result = _create("mcp", ["pre-commit"], "--no-git", "--no-uv", "--yes")
    assert result.exit_code == 0, result.output
    assert Path("p/.pre-commit-config.yaml").is_file()
    assert "Skipped without uv" not in result.output


@pytest.mark.parametrize(
    ("flags", "uses_uv"), [(["--no-uv"], False), (["--uv"], True), ([], True)]
)
def test_interactive_uv_selection_reaches_creation(offline, flags, uses_uv):
    args = ["create", "--yes", *flags]
    with (
        patch("spawn.cli.prompts.typer.prompt", return_value="demo"),
        patch("spawn.cli.prompts.questionary.select") as select,
        patch("spawn.cli.prompts.questionary.checkbox") as checkbox,
        patch("spawn.cli.prompts.typer.confirm", return_value=False),
        patch("spawn.cli.prompts.Confirm.ask", return_value=False),
    ):
        select.return_value.ask.side_effect = ["MCP Server", "None"]
        checkbox.return_value.ask.return_value = []
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert Path("demo/pyproject.toml").is_file()
    assert select.return_value.ask.call_count == 2
    checkbox.return_value.ask.assert_called_once_with(kbi_msg="")
    assert (
        json.loads(Path("demo/.spawn/meta.json").read_text(encoding="utf-8"))["uv"]
        is uses_uv
    )
    if uses_uv:
        offline["initialize_uv"].assert_called_once()
        assert offline["install_packages"].called
    else:
        offline["initialize_uv"].assert_not_called()
        offline["install_packages"].assert_not_called()


@pytest.mark.parametrize("cancel_at", ["select", "checkbox"])
def test_interactive_prompt_cancellation_writes_nothing(offline, cancel_at):
    with (
        patch("spawn.cli.prompts.typer.prompt", return_value="demo"),
        patch("spawn.cli.prompts.questionary.select") as select,
        patch("spawn.cli.prompts.questionary.checkbox") as checkbox,
    ):
        select.return_value.ask.return_value = (
            None if cancel_at == "select" else "MCP Server"
        )
        checkbox.return_value.ask.return_value = None
        result = runner.invoke(app, ["create", "--no-uv"])

    assert result.exit_code == 130, result.output
    assert "Cancelled." in result.output
    assert not Path("demo").exists()
    offline["initialize_uv"].assert_not_called()


@pytest.mark.parametrize(
    ("flag", "value"),
    [
        ("--framework", "fastapi"),
        ("--provider", "openai"),
        ("--cli-type", "utility"),
        ("--data-type", "data-analysis"),
        ("--extras", "pytest"),
    ],
)
def test_interactive_template_options_are_rejected_before_prompting(flag, value):
    with patch("spawn.cli.app.get_project_config") as prompt:
        result = runner.invoke(app, ["create", flag, value, "--dry-run"])

    assert result.exit_code == 1, result.output
    assert "Use --name with --template" in _flat(result.output)
    prompt.assert_not_called()


@pytest.mark.parametrize(
    ("slug", "flag", "value"),
    [
        ("backend-api", "provider", "openai"),
        ("mcp", "framework", "fastapi"),
        ("mcp", "cli-type", "utility"),
        ("cli", "data-type", "data-analysis"),
    ],
)
@pytest.mark.parametrize("config_file", [False, True])
def test_inapplicable_options_fail_cli_and_json(
    tmp_path, monkeypatch, slug, flag, value, config_file
):
    monkeypatch.chdir(tmp_path)
    if config_file:
        path = tmp_path / "config.json"
        path.write_text(
            json.dumps(
                {"name": "demo", "template": slug, flag.replace("-", "_"): value}
            ),
            encoding="utf-8",
        )
        args = ["--config", str(path)]
    else:
        args = ["--name", "demo", "--template", slug, "--" + flag, value]
    result = runner.invoke(app, ["create", *args, "--dry-run"])
    assert result.exit_code == 1, result.output
    assert f"--{flag}" in result.output
    assert slug in result.output
    assert not (tmp_path / "demo").exists()


def test_overlong_project_name_fails_before_generating(offline):
    result = runner.invoke(
        app, ["create", "--name", "x" * 350, "--template", "mcp", "--no-uv", "--no-git"]
    )
    assert result.exit_code == 1, result.output
    assert "characters" in result.output
    assert "WinError" not in result.output
    assert list(Path.cwd().iterdir()) == []


@pytest.mark.parametrize(
    "name",
    ["café", "has space", "x?", "NUL", "a/b", r"a\b", "ends.", "ends ", "ends\n"],
)
def test_invalid_name_does_not_create_files(offline, name):
    result = runner.invoke(
        app, ["create", "--name", name, "--template", "mcp", "--no-uv", "--no-git"]
    )
    assert result.exit_code == 1, result.output
    assert list(Path.cwd().iterdir()) == []


def test_long_parent_valid_name_preserves_filesystem_exit_code(tmp_path, monkeypatch):
    parent = tmp_path / ("a" * 60) / ("b" * 60)
    parent.mkdir(parents=True)
    monkeypatch.chdir(parent)
    original = Path.mkdir

    def fail_for_project(path, *args, **kwargs):
        if path == parent / "project":
            raise OSError(errno.ENAMETOOLONG, "path too long", path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_for_project)
    result = runner.invoke(
        app, ["create", "--name", "project", "--template", "mcp", "--no-uv", "--no-git"]
    )
    assert result.exit_code == 3, result.output
    assert "shallower parent directory" in _flat(result.output)
    assert str(parent) not in result.output
    assert not list(parent.iterdir())


@pytest.mark.parametrize(("slug", "label"), DATA_TYPE_LABELS.items())
def test_data_types_accept_cli_and_json_aliases(offline, slug, label):
    from spawn.cli.noninteractive import build_config_from_file

    for value in (slug, label):
        result = runner.invoke(
            app,
            [
                "create",
                "--name",
                "demo",
                "--template",
                "data",
                "--data-type",
                value,
                "--dry-run",
            ],
        )
        assert result.exit_code == 0, result.output
        path = Path("config.json")
        path.write_text(
            json.dumps({"name": "demo", "template": "data", "data_type": value}),
            encoding="utf-8",
        )
        assert build_config_from_file(path).data_type == slug
    assert not Path("demo").exists()


@pytest.mark.parametrize("slug", TEMPLATES)
def test_with_uv_all_extras_still_applied(offline, slug):
    extras = get_metadata(slug).available_extras
    result = _create(slug, extras, "--no-git", "--yes")

    assert result.exit_code == 0, result.output
    assert "Skipped without uv" not in result.output
    project = Path("p")
    assert (project / ".pre-commit-config.yaml").is_file()
    assert (project / ".github" / "workflows" / "ci.yml").is_file()
    assert "[tool.mypy]" in (project / "pyproject.toml").read_text(encoding="utf-8")
    offline["initialize_uv"].assert_called_once()
    dev_calls = [
        c for c in offline["install_packages"].call_args_list if c.kwargs.get("dev")
    ]
    assert dev_calls
    all_dev = dev_calls[0].args[1]
    # All dev tools selected via extras land in the dev group, not runtime deps
    assert "pytest" in all_dev
    assert "mypy" in all_dev
    assert "pre-commit" in all_dev
    assert any(p.startswith("ruff") for p in all_dev)
    # Runtime deps must not be polluted by dev tools
    runtime_calls = [
        c for c in offline["install_packages"].call_args_list if not c.kwargs.get("dev")
    ]
    if runtime_calls:
        runtime_pkgs = runtime_calls[0].args[1]
        assert "pytest" not in runtime_pkgs
        assert not any(p.startswith("ruff") for p in runtime_pkgs)
        assert "mypy" not in runtime_pkgs
        assert "pre-commit" not in runtime_pkgs
    if slug == "backend-api":
        assert (project / "Dockerfile").is_file()
        assert (project / ".dockerignore").is_file()
    assert _meta()["uv"] is True


# ---------------------------------------------------------------------------
# Interactive --dry-run
# ---------------------------------------------------------------------------

_INTERACTIVE_CONFIG = ProjectConfig(name="demo", template="cli", use_git=False)


@patch("spawn.cli.app.generate_project")
@patch("spawn.cli.app.get_project_config", return_value=_INTERACTIVE_CONFIG)
def test_interactive_dry_run_writes_nothing(
    mock_get, mock_generate, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["create", "--dry-run"])

    assert list(tmp_path.iterdir()) == []
    assert result.exit_code == 0, result.output
    assert "Config valid" in result.output
    mock_get.assert_called_once_with()
    mock_generate.assert_not_called()


# ---------------------------------------------------------------------------
# --config combined with --no-git / --no-uv
# ---------------------------------------------------------------------------


@pytest.fixture
def config_file(tmp_path):
    path = tmp_path / "spawn.json"
    path.write_text(
        json.dumps({"name": "demo", "template": "mcp", "git": True, "uv": True}),
        encoding="utf-8",
    )
    return path


@pytest.mark.parametrize(
    "flag, other",
    [("--no-git", "--no-uv"), ("--no-uv", "--no-git")],
)
def test_config_with_conflicting_flag_warns(config_file, flag, other):
    with patch("spawn.cli.app.generate_project") as mock_generate:
        mock_generate.return_value = Path("demo")
        result = runner.invoke(
            app, ["create", "--config", str(config_file), flag, "--dry-run"]
        )

    assert result.exit_code == 0, result.output
    assert f"{flag} ignored: --config takes precedence" in result.output
    assert f"{other} ignored" not in result.output
    assert "use_git=True" in _flat(result.output)
    assert "use_uv=True" in _flat(result.output)


def test_config_with_both_flags_warns_for_each(config_file):
    result = runner.invoke(
        app,
        ["create", "--config", str(config_file), "--no-git", "--no-uv", "--dry-run"],
    )
    assert result.exit_code == 0, result.output
    assert "--no-git ignored: --config takes precedence" in result.output
    assert "--no-uv ignored: --config takes precedence" in result.output


def test_config_without_flags_no_warning(config_file):
    result = runner.invoke(app, ["create", "--config", str(config_file), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "ignored" not in result.output


def test_config_values_used_for_generation(config_file):
    with patch("spawn.cli.app.generate_project") as mock_generate:
        mock_generate.return_value = Path("demo")
        result = runner.invoke(
            app, ["create", "--config", str(config_file), "--no-git", "--no-uv"]
        )

    assert result.exit_code == 0, result.output
    config = mock_generate.call_args.args[0]
    assert config.use_git is True and config.use_uv is True
