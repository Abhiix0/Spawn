"""Compare CLI bytes, public reports, and independent MCP evidence expectations."""

import asyncio
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from fixtures.mcp import connect_mcp, snapshot_repository
from spawn import api

SURFACES = (
    ("inspect", api.inspect_repository, api.inspection_to_json),
    ("onboard", api.onboard_repository, api.onboarding_to_json),
    ("diagnose", api.diagnose_repository, api.diagnostics_to_json),
)
PROJECT = '[project]\nname = "example"\n'
TESTPATHS = '[tool.pytest.ini_options]\ntestpaths = ["missing"]\n'
FINDING = {"pyproject.toml": PROJECT + TESTPATHS}
FIXTURES = {
    "fastapi": {
        "pyproject.toml": PROJECT + 'dependencies = ["fastapi"]\n',
        "app.py": "from fastapi import FastAPI\napp = FastAPI()\n",
    },
    "django": {
        "pyproject.toml": PROJECT + 'dependencies = ["django"]\n',
        "manage.py": (
            "import os\nfrom django.core.management import execute_from_command_line\n"
            "if __name__ == '__main__':\n"
            "    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'siteapp.settings')\n"
            "    execute_from_command_line()\n"
        ),
        "siteapp/settings.py": "INSTALLED_APPS = []\n",
    },
    "packaged-cli": {
        "pyproject.toml": (
            PROJECT + '[project.scripts]\nhello = "hello:main"\n'
            '[build-system]\nrequires = ["setuptools"]\n'
            'build-backend = "setuptools.build_meta"\n'
            '[tool.setuptools]\npy-modules = ["hello"]\n'
        ),
        "hello.py": "def main():\n    return 0\n",
    },
    "finding": FINDING,
    "partial": {
        **FINDING,
        "package.json": "{ invalid",
        "Makefile": "test:\n\tpytest -c $(CONFIG)\n",
        "app.py": "pass\n",
    },
    "empty": {},
    "secret": {
        "pyproject.toml": (
            PROJECT
            + 'dependencies = ["safe-dep @ https://user:password-canary@example.invalid/a?token=query-canary"]\n'
        ),
        ".env": "TOKEN=env-canary\n",
        "app.py": "pass\n",
    },
}

_TIMESTAMP = re.compile(r'^  "generated_at": "[^"]+",$', re.MULTILINE)


def _cli(root, command, *options):
    exe = Path(sys.executable).with_name("spawn.exe" if os.name == "nt" else "spawn")
    return subprocess.run(
        [str(exe), command, str(root), "--json", *options],
        cwd=root.parent,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _repository(tmp_path, case):
    root = tmp_path / case
    root.mkdir()
    for name, content in FIXTURES[case].items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="")
    return root


def _canonical_reports(root, statuses):
    reports = {}
    for (command, analyze, serialize), status in zip(SURFACES, statuses, strict=True):
        report = analyze(root)
        assert report.status.value == status
        canonical = serialize(report)
        cli = _cli(root, command)
        assert cli.returncode == (
            9 if command == "diagnose" and status == "partial" else 0
        )
        # subprocess text mode normalizes the operating system's line endings.
        # Keep the serialized field order, evidence arrays, and JSON formatting.
        assert _TIMESTAMP.sub("", cli.stdout) == _TIMESTAMP.sub("", canonical)
        reports[command] = json.loads(canonical)
    return reports


async def _mcp_reports(sdk, root, *, child=None):
    async with connect_mcp(sdk, root, child=child) as client:
        assert [tool.name for tool in (await client.list_tools()).tools] == [
            f"{command}_repository" for command, *_ in SURFACES
        ]
        reports = {}
        for command, *_ in SURFACES:
            result = await client.call_tool(f"{command}_repository", {})
            assert not result.is_error
            reports[command] = result.structured_content
        return reports


def _fields(row, *names):
    return {name: row[name] for name in names}


def _paths(evidence):
    return [_fields(item, "path") for item in evidence]


def _locations(evidence):
    return [
        {key: value for key, value in item.items() if value is not None}
        for item in evidence
    ]


def _compare_shared_facts(reports, projected, case):
    for command, original in reports.items():
        response = projected[command]
        assert response["operation"] == f"{command}_repository"
        assert response["schema_version"] == "1.0"
        assert response["report_schema_version"] == original["schema_version"]
        assert response["status"] == original["status"]
        assert response["resource_limit"] is None
        assert response["truncated"] is False
        assert response["omitted"] is (case == "packaged-cli" and command == "onboard")
        assert response["coverage"] == original.get("coverage")

    inspect = reports["inspect"]
    projected_inspect = projected["inspect"]["results"]
    assert projected_inspect["structure"] == [
        _fields(inspect["structure"], "file_count", "directory_count")
    ]
    assert projected_inspect["findings"] == [
        {
            "category": row["category"],
            "name": row["subject"],
            "state": row["detection_state"],
            "evidence": _paths(row["evidence"]),
            "evidence_omitted": False,
        }
        for row in inspect["findings"]
        if row["category"] in {"language", "framework", "dependency"}
    ]

    onboard = reports["onboard"]
    projected_onboard = projected["onboard"]["results"]
    assert projected_onboard["config_files"] == [
        {"path": path} for path in onboard["structure"]["config_files"]
    ]
    assert projected_onboard["entry_points"] == [
        {
            **_fields(row, "kind", "target", "state"),
            "evidence": _paths(row["evidence"]),
            "evidence_omitted": False,
        }
        for row in onboard["entry_points"]
    ]
    for row, safe in zip(
        onboard["commands"], projected_onboard["commands"], strict=True
    ):
        omit = case == "packaged-cli" and row["argv"] == ["hello"]
        assert safe == {
            **_fields(row, "category", "cwd"),
            "confidence": row["status"],
            "argv": None if omit else row["argv"],
            "suggestion_omitted": omit,
            "evidence": _paths(row["evidence"]),
            "evidence_omitted": False,
        }

    diagnose = reports["diagnose"]
    projected_diagnose = projected["diagnose"]["results"]
    assert projected_diagnose["outcomes"] == [
        {
            **_fields(row, "rule_id", "outcome", "reason"),
            "finding_count": len(row["findings"]),
            "evidence": _locations(row["scope_evidence"]),
            "evidence_omitted": False,
        }
        for row in diagnose["outcomes"]
    ]
    assert projected_diagnose["findings"] == [
        {
            **_fields(
                finding,
                "rule_id",
                "kind",
                "severity",
                "title",
                "problem",
                "recommendation",
            ),
            "evidence": _locations(finding["evidence"]),
            "evidence_omitted": False,
        }
        for outcome in diagnose["outcomes"]
        for finding in outcome["findings"]
    ]


@pytest.mark.parametrize(
    "case,statuses,framework,entry",
    [
        ("fastapi", ("complete",) * 3, "fastapi", ("asgi", "app:app")),
        ("django", ("complete",) * 3, "django", ("django_manage", "manage.py")),
        (
            "packaged-cli",
            ("complete",) * 3,
            None,
            ("console_script", "hello -> hello:main"),
        ),
        ("finding", ("complete",) * 3, None, None),
        ("partial", ("partial",) * 3, None, None),
        ("empty", ("complete", "complete", "partial"), None, None),
        ("secret", ("complete",) * 3, None, None),
    ],
)
def test_cli_api_and_stdio_conformance(tmp_path, sdk, case, statuses, framework, entry):
    root = _repository(tmp_path, case)
    before = snapshot_repository(root)
    reports = _canonical_reports(root, statuses)
    projected = asyncio.run(_mcp_reports(sdk, root))
    _compare_shared_facts(reports, projected, case)

    summary = reports["inspect"]["summary"]
    assert summary["primary_language"] == (None if case == "empty" else "python")
    assert summary["primary_framework"] == framework
    if framework:
        assert any(
            row["name"] == framework and row["state"] == "detected"
            for row in projected["inspect"]["results"]["findings"]
        )
    if entry:
        assert any(
            (row["kind"], row["target"], row["state"]) == (*entry, "detected")
            for row in projected["onboard"]["results"]["entry_points"]
        )
    if case in {"finding", "partial"}:
        (finding,) = projected["diagnose"]["results"]["findings"]
        assert finding["rule_id"] == "py-test-001"
        assert finding["severity"] == "warning"
        assert finding["evidence"] == [
            {"path": "pyproject.toml", "key": "tool.pytest.ini_options.testpaths"}
        ]
        assert _cli(root, "diagnose", "--fail-on", "warning").returncode == (
            8 if case == "finding" else 9
        )
    elif case == "empty":
        assert projected["inspect"]["results"]["findings"] == []
        assert projected["inspect"]["results"]["structure"] == [
            {"file_count": 0, "directory_count": 0}
        ]
        assert not reports["diagnose"]["is_clean"]
    elif case == "secret":
        assert "query-canary" in json.dumps(reports["inspect"])
        assert ".env" in reports["inspect"]["structure"]["top_level_files"]
        wire = json.dumps(projected)
        for secret in (
            "query-canary",
            "password-canary",
            "example.invalid",
            ".env",
            "env-canary",
        ):
            assert secret not in wire
        assert any(
            row["name"] == "safe-dep"
            for row in projected["inspect"]["results"]["findings"]
        )
    assert snapshot_repository(root) == before


@pytest.mark.parametrize("limit", ["discovery_entries=0", "response_bytes=384"])
def test_limits_are_visible_across_interfaces(tmp_path, sdk, limit):
    root = _repository(tmp_path, "finding")
    reports = _canonical_reports(root, ("complete",) * 3)
    child = tmp_path / "limited_server.py"
    child.write_text(
        "from functools import partial\n"
        "from spawn.integrations.mcp import AnalysisLimits, ApprovedRepository, server\n"
        f"server.ApprovedRepository = partial(ApprovedRepository, limits=AnalysisLimits({limit}))\n"
        "raise SystemExit(server.main())\n",
        encoding="utf-8",
    )
    projected = asyncio.run(_mcp_reports(sdk, root, child=child))
    if limit == "discovery_entries=0":
        for response in projected.values():
            assert response["status"] == "partial"
            assert response["resource_limit"] == "discovery_entries"
            assert response["report_schema_version"] is None
            assert response["results"] == {}
            assert not response["truncated"]
    else:
        for response in projected.values():
            assert response["status"] == "complete"
            assert response["resource_limit"] is None
            assert (
                len(
                    json.dumps(
                        response, ensure_ascii=False, separators=(",", ":")
                    ).encode("utf-8")
                )
                <= 384
            )
        diagnosis = projected["diagnose"]
        assert diagnosis["coverage"] == "complete"
        assert diagnosis["omitted"] and diagnosis["truncated"]
        assert diagnosis["results"]["findings"] == []
        assert "is_clean" not in diagnosis and reports["diagnose"]["is_clean"] is False


def test_invalid_root_preserves_cli_and_api_failure(tmp_path):
    root = tmp_path / "missing"
    for command, analyze, _ in SURFACES:
        with pytest.raises(api.RepositoryAnalysisError):
            analyze(root)
        result = _cli(root, command)
        assert result.returncode == 7 and result.stdout == "" and result.stderr
