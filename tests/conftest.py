from importlib.util import find_spec
import os
from pathlib import Path
import sys

import pytest

import spawn.cli.app  # noqa: F401  (load every module that holds toolchain hooks)
from spawn.core.models import ProjectConfig
from spawn.core.planning import plan_project
from spawn.generators.custom_structure import parse_structure
from spawn.generators.pipeline import generate_project

CUSTOM_TREE = "src/\n  app.py\ntests/\n  test_a.py\nREADME.md\n"

_MANDATORY_PROTOCOL_MODULES = {"test_mcp_server.py", "test_interface_conformance.py"}


def _required_protocol(nodeid):
    path, _, _ = nodeid.partition("::")
    return (
        os.environ.get("SPAWN_REQUIRE_MCP") == "1"
        and Path(path).name in _MANDATORY_PROTOCOL_MODULES
    )


def _fail_unexpected_skip(report):
    report.longrepr = f"Unexpected skip in required MCP verification: {report.longrepr}"
    report.outcome = "failed"


@pytest.hookimpl(tryfirst=True)
def pytest_collectreport(report):
    if report.skipped and _required_protocol(report.nodeid):
        _fail_unexpected_skip(report)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.skipped and _required_protocol(report.nodeid):
        windows_signal_skip = (
            os.name == "nt"
            and item.name == "test_sigint_releases_server_while_client_is_connected"
        )
        if not windows_signal_skip:
            _fail_unexpected_skip(report)
    return report


@pytest.fixture
def sdk():
    installed = find_spec("mcp")
    if installed is None or installed.origin is None:
        if os.environ.get("SPAWN_REQUIRE_MCP") == "1":
            pytest.fail("MCP verification requires the mcp extra.")
        pytest.skip("Install the mcp extra to run real protocol tests.")
    import mcp

    return mcp


@pytest.fixture
def no_toolchain(monkeypatch):
    """Make generation offline: no git, no uv, no package installs."""
    for mod in list(sys.modules.values()):
        if mod and getattr(mod, "__name__", "").startswith("spawn"):
            for attr in ("initialize_uv", "install_packages", "initialize_git"):
                if hasattr(mod, attr):
                    monkeypatch.setattr(mod, attr, lambda *a, **k: None)


@pytest.fixture
def spawn_project(tmp_path, no_toolchain):
    """Factory: make(template, name="fx", **options) -> generated project Path."""

    def make(template: str, name: str = "fx", **options) -> Path:
        if template == "custom":
            config = ProjectConfig(
                name=name,
                template="custom",
                use_git=False,
                use_uv=False,
                custom_entries=parse_structure(CUSTOM_TREE),
                custom_source_format="tree",
            )
        else:
            config = plan_project(
                name, template, use_git=False, use_uv=False, **options
            )
        config.destination = tmp_path / name
        return generate_project(config)

    return make


@pytest.fixture(autouse=True)
def plain_terminal(monkeypatch):
    """CI sets GITHUB_ACTIONS/FORCE_COLOR, which makes Rich emit ANSI into CliRunner output."""
    for var in ("GITHUB_ACTIONS", "FORCE_COLOR", "CI", "TTY_COMPATIBLE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("NO_COLOR", "1")
