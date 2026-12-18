"""Public Python API contract and boundary checks."""

import asyncio
import json
import os
import re
import subprocess
import sys
import traceback
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from spawn import api
from spawn.api import (
    DiagnosticsReport,
    InspectionReport,
    OnboardingReport,
    RepositoryAnalysisError,
    diagnose_repository,
    diagnostics_to_json,
    inspect_repository,
    inspection_to_json,
    onboard_repository,
    onboarding_to_json,
)
from spawn.cli.app import app
from spawn.diagnostics import service
from spawn.diagnostics.serialization import to_json as engine_diagnostics_json
from spawn.inspection import InspectionError, run_inspection
from spawn.inspection import onboarding as onboarding_engine
from spawn.inspection import orchestrator
from spawn.inspection import to_json as engine_inspection_json
from spawn.onboarding import build_onboarding_report
from spawn.onboarding import onboarding_to_json as engine_onboarding_json

CASES = (
    (
        "inspect",
        inspect_repository,
        InspectionReport,
        inspection_to_json,
        run_inspection,
        engine_inspection_json,
    ),
    (
        "onboard",
        onboard_repository,
        OnboardingReport,
        onboarding_to_json,
        build_onboarding_report,
        engine_onboarding_json,
    ),
    (
        "diagnose",
        diagnose_repository,
        DiagnosticsReport,
        diagnostics_to_json,
        service.run_diagnostics,
        engine_diagnostics_json,
    ),
)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "caf\u00e9"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "example"\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        encoding="utf-8",
    )
    (root / "tests").mkdir()
    (root / "app.py").write_text(
        'from pathlib import Path\nPath("executed").touch()\n', encoding="utf-8"
    )
    return root


def test_public_exports():
    assert set(api.__all__) == {
        "RepositoryAnalysisError",
        *(obj.__name__ for case in CASES for obj in case[1:3]),
        "inspection_to_json",
        "onboarding_to_json",
        "diagnostics_to_json",
    }


def _without_timestamp(report):
    if isinstance(report, (InspectionReport, OnboardingReport)):
        return replace(report, generated_at="2000-01-01T00:00:00Z")
    return report


def _without_json_timestamp(text):
    return re.sub(
        r'^  "generated_at": "[^"]+",\n',
        '  "generated_at": "2000-01-01T00:00:00Z",\n',
        text,
        flags=re.MULTILINE,
    )


def _assert_conformance(report, expected, serialize, canonical):
    assert _without_timestamp(report) == _without_timestamp(expected)
    assert serialize(report) == canonical(report)
    assert _without_json_timestamp(serialize(report)) == canonical(
        _without_timestamp(expected)
    )
    assert json.loads(serialize(report))["schema_version"] == "1.0"


@pytest.mark.parametrize(
    "command,analyze,report_type,serialize,engine,canonical", CASES
)
def test_complete_contract(
    command, analyze, report_type, serialize, engine, canonical, repo, monkeypatch
):
    monkeypatch.chdir(repo.parent)
    expected = engine(repo)
    assert expected.status.value == "complete"
    for path in (repo, str(repo), Path(repo.name), repo.name):
        report = analyze(path)
        assert type(report) is report_type
        _assert_conformance(report, expected, serialize, canonical)
    monkeypatch.chdir(repo)
    _assert_conformance(analyze(), expected, serialize, canonical)
    result = CliRunner().invoke(app, [command, "--json"])
    assert result.exit_code == 0
    assert _without_json_timestamp(result.stdout) == canonical(
        _without_timestamp(expected)
    )


@pytest.mark.parametrize(
    "command,analyze,report_type,serialize,engine,canonical", CASES
)
def test_partial_contract(
    command, analyze, report_type, serialize, engine, canonical, repo
):
    (repo / ".spawn").mkdir()
    (repo / ".spawn" / "meta.json").write_text("{", encoding="utf-8")
    manifest = repo / "pyproject.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace('"tests"', '"missing"'),
        encoding="utf-8",
    )
    (repo / "Makefile").write_text("test:\n\tpytest -c $(VARIABLE)\n", encoding="utf-8")

    report = analyze(repo)
    assert type(report) is report_type
    assert report.status.value == "partial"
    _assert_conformance(report, engine(repo), serialize, canonical)
    if isinstance(report, DiagnosticsReport):
        assert len(report.findings) == 1
        assert report.findings[0].evidence[0].path == "pyproject.toml"
        assert any(outcome.outcome.value == "unknown" for outcome in report.outcomes)
    elif isinstance(report, InspectionReport):
        assert report.findings
    else:
        assert report.languages

    result = CliRunner().invoke(app, [command, str(repo), "--json"])
    assert result.exit_code == (9 if command == "diagnose" else 0)
    assert _without_json_timestamp(result.stdout) == canonical(
        _without_timestamp(report)
    )


def _assert_safe_error(analyze, path):
    with pytest.raises(RepositoryAnalysisError) as caught:
        analyze(path)
    error = caught.value
    assert str(error) == (
        "Repository analysis requires a readable directory that can be scanned."
    )
    rendered = "".join(traceback.format_exception(error))
    assert str(path) not in rendered
    assert "private-canary" not in rendered


@pytest.mark.parametrize(
    "command,analyze,report_type,serialize,engine,canonical", CASES
)
def test_invalid_root(
    command, analyze, report_type, serialize, engine, canonical, repo
):
    for path in (repo / "private-canary", repo / "app.py"):
        _assert_safe_error(analyze, path)
        result = CliRunner().invoke(app, [command, str(path), "--json"])
        assert (result.exit_code, result.stdout) == (7, "")


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX directory permissions")
def test_unreadable_root(repo):
    repo.chmod(0)
    try:
        if os.access(repo, os.R_OK | os.X_OK):
            pytest.skip("current user can bypass directory permissions")
        for _, analyze, *_ in CASES:
            _assert_safe_error(analyze, repo)
    finally:
        repo.chmod(0o700)


def test_fatal_discovery(repo, monkeypatch):
    def fail(*args, **kwargs):
        raise InspectionError(f"{repo}/private-canary")

    for module in (orchestrator, onboarding_engine, service):
        monkeypatch.setattr(module, "discover_repository", fail)
    for command, analyze, *_ in CASES:
        _assert_safe_error(analyze, repo)
        result = CliRunner().invoke(app, [command, str(repo), "--json"])
        assert result.exit_code == 7
        if command == "inspect":
            assert json.loads(result.stdout)["status"] == "failed"
        else:
            assert result.stdout == ""


@pytest.mark.parametrize(
    "error_type", [RuntimeError, OSError, KeyboardInterrupt, asyncio.CancelledError]
)
def test_unexpected_error_propagates(error_type, repo, monkeypatch):
    error = error_type("unexpected")

    def fail(*args, **kwargs):
        raise error

    for module in (orchestrator, onboarding_engine, service):
        monkeypatch.setattr(module, "discover_repository", fail)
    for _, analyze, *_ in CASES:
        with pytest.raises(error_type) as caught:
            analyze(repo)
        assert caught.value is error


def test_clean_process_import_and_analysis(repo):
    def snapshot():
        return {
            path.relative_to(repo): path.read_bytes() if path.is_file() else None
            for path in repo.rglob("*")
        }

    before = snapshot()
    script = r"""
import os
import sys

root = os.getcwd()
importing = True

def audit(event, args):
    if event.startswith(("subprocess.", "socket.")) or event in {
        "os.system", "os.exec", "os.posix_spawn", "os.startfile", "os.fork",
        "os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.chmod",
    }:
        raise AssertionError(event)
    if event == "open":
        flags = args[2]
        assert not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC)
    if importing and event in {"os.listdir", "os.scandir"}:
        path = args[0]
        if path is None or isinstance(path, int):
            raise AssertionError((event, path))
        assert os.path.abspath(os.fsdecode(path)) != root

sys.addaudithook(audit)
from spawn import api

def assert_no_terminal_imports():
    for prefix in ("spawn.cli", "rich", "typer", "questionary"):
        assert not any(name == prefix or name.startswith(prefix + ".")
                       for name in sys.modules)

assert_no_terminal_imports()
importing = False
api.inspection_to_json(api.inspect_repository())
api.onboarding_to_json(api.onboard_repository())
api.diagnostics_to_json(api.diagnose_repository())
assert_no_terminal_imports()
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script],
        cwd=repo,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")
    assert snapshot() == before
    assert not (repo / "executed").exists()


def test_descendant_link_containment(repo):
    outside = repo.parent / "outside"
    outside.mkdir()
    (outside / "outside-only.py").write_text("import flask\n", encoding="utf-8")
    (outside / "requirements.txt").write_text("flask\n", encoding="utf-8")
    link = repo / "escape"
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            capture_output=True,
            check=False,
        )
        if result.returncode or not link.is_junction():
            pytest.skip("creating Windows junctions is unavailable")
    else:
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("creating directory symlinks is unavailable")
    for _, analyze, _, serialize, engine, canonical in CASES:
        report = analyze(repo)
        _assert_conformance(report, engine(repo), serialize, canonical)
        serialized = serialize(report)
        assert "flask" not in serialized
        assert "outside-only.py" not in serialized
