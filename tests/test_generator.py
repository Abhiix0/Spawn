import errno
from unittest.mock import patch

import pytest

from spawn.core.exceptions import SpawnError
from spawn.core.models import ProjectConfig
from spawn.generators.project_generator import ProjectGenerator
from spawn.templates.shared_content import RUFF_PRECOMMIT_REV

# ---------------------------------------------------------------------------

# Helpers
# ---------------------------------------------------------------------------


def _cli_config(name="demo", **kwargs):
    """Return a minimal ProjectConfig using the cli template."""
    return ProjectConfig(name=name, template="cli", use_git=False, **kwargs)


def _patch_post_install():
    """Context manager that silences CLITemplate.post_install."""
    from spawn.templates.cli_application import CLITemplate

    return patch.object(CLITemplate, "post_install")


def _automation_config(name="demo", **kwargs):
    """Return a minimal ProjectConfig using the automation template."""
    return ProjectConfig(name=name, template="automation", use_git=False, **kwargs)


def _patch_automation_post_install():
    """Context manager that silences AutomationTemplate.post_install."""
    from spawn.templates.automation import AutomationTemplate

    return patch.object(AutomationTemplate, "post_install")


def _chatbot_config(name="demo", **kwargs):
    """Return a minimal ProjectConfig using the chatbot template."""
    return ProjectConfig(name=name, template="chatbot", use_git=False, **kwargs)


def _patch_chatbot_post_install():
    """Context manager that silences ChatbotTemplate.post_install."""
    from spawn.templates.chatbot import ChatbotTemplate

    return patch.object(ChatbotTemplate, "post_install")


# ---------------------------------------------------------------------------
# Basic project structure
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_project_generator_creates_project(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_project_generator_creates_folders(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo" / "src").exists()
    assert (tmp_path / "demo" / "tests").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_project_generator_creates_readme(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo" / "README.md").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_project_generator_creates_gitignore(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo" / ".gitignore").exists()


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


def test_invalid_template_raises_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = ProjectConfig(name="demo", template="banana", use_git=False)
    with pytest.raises(SpawnError):
        ProjectGenerator().generate(config)


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_existing_directory_raises_error(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "demo").mkdir()
    with pytest.raises(SpawnError):
        ProjectGenerator().generate(_cli_config())


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_uv_failure_cleans_up_directory(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    mock_uv.side_effect = SpawnError("uv not found")
    with _patch_post_install(), pytest.raises(SpawnError):
        ProjectGenerator().generate(_cli_config())
    assert not (tmp_path / "demo").exists()


@patch("spawn.generators.project_generator.initialize_uv")
@patch("spawn.generators.project_generator.initialize_git")
def test_git_failure_cleans_up_directory(mock_git, mock_uv, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    mock_git.side_effect = SpawnError("Git is not installed or not available in PATH.")
    config = ProjectConfig(name="demo", template="cli", use_git=True)
    with (
        _patch_post_install(),
        patch("spawn.generators.project_generator.install_packages"),
        pytest.raises(SpawnError),
    ):
        ProjectGenerator().generate(config)
    assert not (tmp_path / "demo").exists()


# ---------------------------------------------------------------------------
# Starter file content
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_cli_template_creates_main(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo" / "src" / "main.py").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_backend_api_fastapi_creates_main(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config = ProjectConfig(
        name="demo",
        template="backend-api",
        use_git=False,
        framework="fastapi",
    )
    from spawn.templates.backend_api import BackendAPITemplate

    with patch.object(BackendAPITemplate, "post_install"):
        ProjectGenerator().generate(config)
    assert (tmp_path / "demo" / "app" / "main.py").exists()


def test_removed_template_slugs_raise_error(tmp_path, monkeypatch):
    """data-science and ml slugs have been retired — generator must raise SpawnError."""
    monkeypatch.chdir(tmp_path)
    for slug in ("data-science", "ml"):
        config = ProjectConfig(name="demo", template=slug, use_git=False)
        with pytest.raises(SpawnError, match=f"Unknown template: {slug}"):
            ProjectGenerator().generate(config)


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_starter_file_contains_project_name(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config(name="my-app"))
    content = (tmp_path / "my-app" / "src" / "main.py").read_text(encoding="utf-8")
    assert "my-app" in content


# ---------------------------------------------------------------------------
# Phase 2 additions
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_mkdir_failure_raises_spawn_error_not_raw_exception(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """project_path.mkdir() raising PermissionError must surface as SpawnError."""
    from pathlib import Path

    monkeypatch.chdir(tmp_path)

    original_mkdir = Path.mkdir

    def _failing_mkdir(self, *args, **kwargs):
        if self.name == "demo" and not kwargs.get("exist_ok", False):
            raise PermissionError("Permission denied: 'demo'")
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", _failing_mkdir)

    with pytest.raises(SpawnError):
        ProjectGenerator().generate(_cli_config())

    assert not (tmp_path / "demo").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_write_text_failure_raises_spawn_error_and_cleans_up(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """A write_text OSError mid-generation must wrap as SpawnError and remove the dir."""
    from pathlib import Path

    monkeypatch.chdir(tmp_path)

    original_write_text = Path.write_text
    call_count = 0

    def _failing_write_text(self, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise OSError(errno.ENOSPC, "No space left on device", self)
        return original_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", _failing_write_text)

    with (
        _patch_post_install(),
        pytest.raises(SpawnError, match="No space left on device"),
    ):
        ProjectGenerator().generate(_cli_config())

    assert not (tmp_path / "demo").exists()


@patch("spawn.generators.project_generator.initialize_uv")
def test_nested_folder_path_is_created(mock_uv, tmp_path, monkeypatch):
    """A template that declares a nested folder like 'src/api' must create it."""
    monkeypatch.chdir(tmp_path)

    from spawn.templates.base import BaseTemplate

    nested_template = BaseTemplate(
        name="Nested Test",
        folders=["src/api"],
        starter_files=[],
    )

    with patch(
        "spawn.generators.project_generator.instantiate_template",
        return_value=nested_template,
    ):
        config = ProjectConfig(name="demo", template="nested", use_git=False)
        ProjectGenerator().generate(config)

    assert (tmp_path / "demo" / "src" / "api").is_dir()


# ---------------------------------------------------------------------------
# Phase 5D extras flow tests
# ---------------------------------------------------------------------------


def test_backend_api_extras_reach_template():
    """extras from ProjectConfig must be forwarded to BackendAPITemplate."""
    from spawn.core.registry import instantiate_template
    from spawn.templates.backend_api import BackendAPITemplate

    config = ProjectConfig(
        name="demo",
        template="backend-api",
        use_git=False,
        framework="fastapi",
        extras=["ruff", "pytest"],
    )
    template = instantiate_template(config)
    assert isinstance(template, BackendAPITemplate)
    assert template.extras == ["ruff", "pytest"]
    assert template.framework == "fastapi"


def test_backend_api_extras_in_dependencies():
    """ruff, pytest, and httpx must appear in dev dependencies when selected."""
    from spawn.core.registry import instantiate_template

    config = ProjectConfig(
        name="demo",
        template="backend-api",
        use_git=False,
        framework="fastapi",
        extras=["ruff", "pytest"],
    )
    template = instantiate_template(config)
    dev = template.get_dev_dependencies()
    assert any(d.startswith("ruff") for d in dev)
    assert "pytest" in dev
    assert "httpx" in dev
    # Runtime deps stay clean of dev tools
    runtime = template.get_dependencies()
    assert "ruff" not in runtime
    assert "pytest" not in runtime
    assert "httpx" not in runtime


def test_backend_api_no_extras_excludes_optional_deps():
    """Default test dependencies stay out of runtime dependencies."""
    from spawn.core.registry import instantiate_template

    config = ProjectConfig(
        name="demo",
        template="backend-api",
        use_git=False,
        framework="fastapi",
        extras=[],
    )
    template = instantiate_template(config)
    deps = template.get_dependencies()
    assert "ruff" not in deps
    assert "pytest" not in deps
    assert "httpx" not in deps
    assert "fastapi" in deps
    assert "uvicorn[standard]" in deps
    assert template.get_dev_dependencies() == ["pytest", "httpx"]


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_generator_passes_extras_to_install_packages(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """ProjectGenerator must install runtime deps and dev deps (dev=True)."""
    monkeypatch.chdir(tmp_path)
    config = ProjectConfig(
        name="demo",
        template="backend-api",
        use_git=False,
        framework="fastapi",
        extras=["ruff", "pytest"],
    )
    from spawn.templates.backend_api import BackendAPITemplate

    with patch.object(BackendAPITemplate, "post_install"):
        ProjectGenerator().generate(config)
    assert mock_install.called
    # Dev tools (pytest, ruff) are installed with dev=True, not as runtime deps
    dev_calls = [c for c in mock_install.call_args_list if c.kwargs.get("dev")]
    runtime_calls = [c for c in mock_install.call_args_list if not c.kwargs.get("dev")]
    assert dev_calls, "dev dependencies must be installed with dev=True"
    dev_pkgs = dev_calls[0].args[1]
    assert "pytest" in dev_pkgs
    assert "httpx" in dev_pkgs
    assert any(p.startswith("ruff") for p in dev_pkgs)
    # Runtime call must not include dev tools
    assert runtime_calls, "runtime dependencies must be installed"
    assert "pytest" not in runtime_calls[0].args[1]
    assert not any(p.startswith("ruff") for p in runtime_calls[0].args[1])


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_argparse_template_no_runtime_deps_only_dev(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """argparse has no runtime deps; only the pytest dev dep may be installed."""
    monkeypatch.chdir(tmp_path)
    config = ProjectConfig(
        name="demo",
        template="cli",
        use_git=False,
        framework="argparse",
    )
    with _patch_post_install():
        ProjectGenerator().generate(config)
    # No runtime install (argparse ships no runtime deps)
    runtime_calls = [c for c in mock_install.call_args_list if not c.kwargs.get("dev")]
    assert not runtime_calls
    # CLI projects always ship a working test setup, so pytest is a dev dep
    dev_calls = [c for c in mock_install.call_args_list if c.kwargs.get("dev")]
    assert dev_calls
    assert "pytest" in dev_calls[0].args[1]


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_generator_creates_spawn_meta_json(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """Every generated project must have .spawn/meta.json."""
    import json

    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())

    meta_path = tmp_path / "demo" / ".spawn" / "meta.json"
    assert meta_path.exists(), ".spawn/meta.json was not created"

    data = json.loads(meta_path.read_text(encoding="utf-8"))
    assert data["intent"] == "cli"
    assert data["framework"] is None
    assert "spawn_version" in data


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_backend_api_meta_json_has_framework(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """Backend API meta.json must record the selected framework."""
    import json

    monkeypatch.chdir(tmp_path)
    config = ProjectConfig(
        name="demo",
        template="backend-api",
        use_git=False,
        framework="fastapi",
        extras=[],
    )
    from spawn.templates.backend_api import BackendAPITemplate

    with patch.object(BackendAPITemplate, "post_install"):
        ProjectGenerator().generate(config)

    data = json.loads(
        (tmp_path / "demo" / ".spawn" / "meta.json").read_text(encoding="utf-8")
    )
    assert data["intent"] == "backend-api"
    assert data["framework"] == "fastapi"


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_gitignore_contains_spawn_dir(mock_uv, mock_install, tmp_path, monkeypatch):
    """.gitignore in generated projects must exclude .spawn/."""
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    gitignore = (tmp_path / "demo" / ".gitignore").read_text(encoding="utf-8")
    assert ".spawn/" in gitignore


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_meta_json_rollback_on_failure(mock_uv, mock_install, tmp_path, monkeypatch):
    """If meta.json write fails, rollback must remove the project dir."""
    from pathlib import Path

    monkeypatch.chdir(tmp_path)

    original_mkdir = Path.mkdir
    call_count = 0

    def failing_mkdir(self, *args, **kwargs):
        nonlocal call_count
        call_count += 1
        if self.name == ".spawn":
            raise OSError("Simulated .spawn mkdir failure")
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", failing_mkdir)

    with _patch_post_install(), pytest.raises(SpawnError):
        ProjectGenerator().generate(_cli_config())

    assert not (tmp_path / "demo").exists()


# ---------------------------------------------------------------------------
# Automation Tool generator tests
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_automation_generator_creates_project(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_automation_post_install():
        ProjectGenerator().generate(_automation_config())
    assert (tmp_path / "demo").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_automation_generator_creates_folders(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_automation_post_install():
        ProjectGenerator().generate(_automation_config())
    assert (tmp_path / "demo" / "src" / "workflows").exists()
    assert (tmp_path / "demo" / "src" / "tasks").exists()
    assert (tmp_path / "demo" / "src" / "integrations").exists()
    assert (tmp_path / "demo" / "src" / "utils").exists()
    assert (tmp_path / "demo" / "logs").exists()
    assert (tmp_path / "demo" / "tests").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_automation_generator_creates_main(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_automation_post_install():
        ProjectGenerator().generate(_automation_config())
    assert (tmp_path / "demo" / "src" / "main.py").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_automation_generator_creates_env_example(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_automation_post_install():
        ProjectGenerator().generate(_automation_config())
    assert (tmp_path / "demo" / ".env.example").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_automation_generator_creates_meta_json(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    import json

    monkeypatch.chdir(tmp_path)
    with _patch_automation_post_install():
        ProjectGenerator().generate(_automation_config())
    meta = json.loads((tmp_path / "demo" / ".spawn" / "meta.json").read_text())
    assert meta["intent"] == "automation"


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_automation_main_contains_project_name(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_automation_post_install():
        ProjectGenerator().generate(_automation_config(name="my-bot"))
    content = (tmp_path / "my-bot" / "src" / "main.py").read_text(encoding="utf-8")
    assert "my-bot" in content


def test_automation_extras_in_dependencies():
    from spawn.core.registry import instantiate_template

    config = ProjectConfig(
        name="demo", template="automation", use_git=False, extras=["ruff", "pytest"]
    )
    template = instantiate_template(config)
    dev = template.get_dev_dependencies()
    assert any(d.startswith("ruff") for d in dev)
    assert "pytest" in dev
    runtime = template.get_dependencies()
    assert "requests" in runtime
    assert "python-dotenv" in runtime
    assert "ruff" not in runtime
    assert "pytest" not in runtime


# ---------------------------------------------------------------------------
# AI Chatbot generator tests
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_generator_creates_project(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(_chatbot_config())
    assert (tmp_path / "demo").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_generator_creates_folders(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(_chatbot_config())
    assert (tmp_path / "demo" / "src" / "chatbot").exists()
    assert (tmp_path / "demo" / "src" / "providers").exists()
    assert (tmp_path / "demo" / "src" / "prompts").exists()
    assert (tmp_path / "demo" / "tests").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_generator_creates_main(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(_chatbot_config())
    assert (tmp_path / "demo" / "src" / "main.py").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_generator_creates_env_example(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(_chatbot_config())
    assert (tmp_path / "demo" / ".env.example").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_generator_creates_meta_json(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    import json

    monkeypatch.chdir(tmp_path)
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(_chatbot_config())
    meta = json.loads((tmp_path / "demo" / ".spawn" / "meta.json").read_text())
    assert meta["intent"] == "chatbot"
    assert meta["framework"] is None


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_generator_with_openai_sdk_framework(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    import json

    monkeypatch.chdir(tmp_path)
    config = ProjectConfig(
        name="demo", template="chatbot", use_git=False, framework="openai-sdk"
    )
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(config)
    meta = json.loads((tmp_path / "demo" / ".spawn" / "meta.json").read_text())
    assert meta["framework"] == "openai-sdk"


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_chatbot_env_example_contains_project_name(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_chatbot_post_install():
        ProjectGenerator().generate(_chatbot_config(name="my-bot"))
    content = (tmp_path / "my-bot" / ".env.example").read_text(encoding="utf-8")
    assert "my-bot" in content


def test_chatbot_pydantic_ai_extras_in_dependencies():
    from spawn.core.registry import instantiate_template

    config = ProjectConfig(
        name="demo",
        template="chatbot",
        use_git=False,
        framework="pydantic-ai",
        extras=["ruff", "pytest"],
    )
    template = instantiate_template(config)
    dev = template.get_dev_dependencies()
    assert any(d.startswith("ruff") for d in dev)
    assert "pytest" in dev
    runtime = template.get_dependencies()
    assert "pydantic-ai" in runtime
    assert "python-dotenv" in runtime
    assert "ruff" not in runtime
    assert "pytest" not in runtime


def test_chatbot_openai_sdk_extras_in_dependencies():
    from spawn.core.registry import instantiate_template

    config = ProjectConfig(
        name="demo",
        template="chatbot",
        use_git=False,
        framework="openai-sdk",
        extras=["pytest"],
    )
    template = instantiate_template(config)
    dev = template.get_dev_dependencies()
    assert "pytest" in dev
    runtime = template.get_dependencies()
    assert "openai" in runtime
    assert "python-dotenv" in runtime
    assert "pytest" not in runtime
    assert "pydantic-ai" not in runtime


# ---------------------------------------------------------------------------
# Phase 4: expanded meta.json schema
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_meta_json_has_new_keys(mock_uv, mock_install, tmp_path, monkeypatch):
    """meta.json must contain the 5 new keys added in Phase 4."""
    import json

    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())

    data = json.loads(
        (tmp_path / "demo" / ".spawn" / "meta.json").read_text(encoding="utf-8")
    )
    for key in ("created_at", "generator", "git", "uv", "source"):
        assert key in data, f"Missing key: {key}"
    assert data["generator"] == "blueprint"
    assert data["git"] is False
    assert data["uv"] is True
    assert data["source"] is None


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_meta_json_backward_compatible(mock_uv, mock_install, tmp_path, monkeypatch):
    """The 4 original meta.json keys must still be present and correct."""
    import json

    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())

    data = json.loads(
        (tmp_path / "demo" / ".spawn" / "meta.json").read_text(encoding="utf-8")
    )
    assert data["intent"] == "cli"
    assert data["framework"] is None
    assert data["provider"] is None
    assert "spawn_version" in data


# ---------------------------------------------------------------------------
# AGENTS.md / CLAUDE.md
# ---------------------------------------------------------------------------


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_project_generator_creates_agents_md(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    """Every generated project must have AGENTS.md."""
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo" / "AGENTS.md").is_file()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_agents_md_contains_project_name(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config(name="my-proj"))
    content = (tmp_path / "my-proj" / "AGENTS.md").read_text(encoding="utf-8")
    assert "my-proj" in content


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_claude_md_absent_by_default(mock_uv, mock_install, tmp_path, monkeypatch):
    """Without generate_claude_md=True, CLAUDE.md must not be created."""
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert not (tmp_path / "demo" / "CLAUDE.md").exists()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_claude_md_created_when_flag_set(mock_uv, mock_install, tmp_path, monkeypatch):
    """With generate_claude_md=True, CLAUDE.md must be created and identical to AGENTS.md."""
    monkeypatch.chdir(tmp_path)
    config = _cli_config(generate_claude_md=True)
    with _patch_post_install():
        ProjectGenerator().generate(config)
    agents = (tmp_path / "demo" / "AGENTS.md").read_text(encoding="utf-8")
    claude = (tmp_path / "demo" / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude == agents


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_default_generation_creates_license_and_changelog(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    assert (tmp_path / "demo" / "LICENSE").is_file()
    assert (tmp_path / "demo" / "CHANGELOG.md").is_file()


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_license_none_produces_no_license(mock_uv, mock_install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config(license="none"))
    assert not (tmp_path / "demo" / "LICENSE").exists()
    assert (tmp_path / "demo" / "CHANGELOG.md").is_file()


@patch(
    "spawn.generators.project_generator.get_git_user_name",
    return_value="Alice Developer",
)
@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_license_holder_from_git_user_name(
    mock_uv, mock_install, mock_git_user, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config())
    content = (tmp_path / "demo" / "LICENSE").read_text(encoding="utf-8")
    assert "Alice Developer" in content


@patch("spawn.generators.project_generator.get_git_user_name", return_value=None)
@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_license_holder_fallback_when_git_user_name_none(
    mock_uv, mock_install, mock_git_user, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config(name="my-app"))
    content = (tmp_path / "my-app" / "LICENSE").read_text(encoding="utf-8")
    assert "my-app contributors" in content


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_extras_mypy_installs_and_configures(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)

    def _create_pyproject(path):
        (path / "pyproject.toml").write_text(
            "[project]\nname = 'demo'\n", encoding="utf-8"
        )

    mock_uv.side_effect = _create_pyproject
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config(extras=["mypy"]))

    dev_calls = [c for c in mock_install.call_args_list if c.kwargs.get("dev")]
    assert dev_calls
    assert "mypy" in dev_calls[0].args[1]
    content = (tmp_path / "demo" / "pyproject.toml").read_text(encoding="utf-8")
    assert "[tool.mypy]" in content


@patch("spawn.generators.project_generator.install_packages")
@patch("spawn.generators.project_generator.initialize_uv")
def test_extras_precommit_installs_and_writes_config(
    mock_uv, mock_install, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    with _patch_post_install():
        ProjectGenerator().generate(_cli_config(extras=["pre-commit"]))

    dev_calls = [c for c in mock_install.call_args_list if c.kwargs.get("dev")]
    assert dev_calls
    assert "pre-commit" in dev_calls[0].args[1]
    cfg_file = tmp_path / "demo" / ".pre-commit-config.yaml"
    assert cfg_file.is_file()
    assert RUFF_PRECOMMIT_REV in cfg_file.read_text(encoding="utf-8")
