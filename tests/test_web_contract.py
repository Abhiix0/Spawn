import json
import re
import subprocess
import sys
import tomllib
from importlib.metadata import distribution
from pathlib import Path

from typer.testing import CliRunner

from spawn.cli.app import app
from spawn.core.planning import plan_project
from spawn.core.registry import list_templates

ROOT = Path(__file__).resolve().parents[1]


def source_contract():
    return subprocess.check_output(
        [sys.executable, str(ROOT / "tools/export_web_contract.py"), "--source-only"],
        cwd=ROOT,
    )


def test_source_contract_is_deterministic_and_matches_installed_metadata():
    output = source_contract()
    assert output == source_contract()
    envelope = json.loads(output)
    sample = ROOT / "docs/baseline/spawn-web-contract-source.json"
    assert envelope == json.loads(sample.read_bytes())
    assert envelope["provenance"] == {"kind": "source-only"}
    assert envelope["contract"]["schemaVersion"] == 1
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    dist = distribution(project["name"])
    assert envelope["contract"]["package"] == {
        "name": dist.metadata["Name"],
        "version": dist.version,
        "requiresPython": dist.metadata["Requires-Python"],
    }


def test_command_and_option_ids_agree_with_cli_help_and_docs(monkeypatch):
    monkeypatch.setenv("COLUMNS", "160")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    contract = json.loads(source_contract())["contract"]
    runner = CliRunner()
    root = runner.invoke(app, ["--help"])
    assert root.exit_code == 0, root.output
    command_ids = [entry["id"] for entry in contract["commands"]]
    assert command_ids == sorted(set(command_ids))
    assert set(command_ids) == {
        "spawn",
        *re.findall(r"^\s*│\s+(\w+)\s+[^│\r\n]+│\s*$", root.output, re.M),
    }

    for entry in contract["commands"]:
        command = entry["id"]
        args = [] if command == "spawn" else [command]
        result = runner.invoke(app, [*args, "--help"])
        assert result.exit_code == 0, result.output
        expected = {flag for option in entry["options"] for flag in option["flags"]}
        actual = set(
            re.findall(r"─+\s*│|--[a-z][a-z-]*|(?<![-\w])-[a-z]\b", result.output)
        )
        assert expected <= actual
        ids = [option["id"] for option in entry["options"]]
        assert ids == sorted(set(ids))
        source = contract["documentation"][command]
        assert (ROOT / source["path"]).is_file()

    commands = {entry["id"]: entry for entry in contract["commands"]}
    options = {option["id"]: option for option in commands["diagnose"]["options"]}
    assert options["--fail-on"]["choices"] == ["warning", "error"]
    assert options["--fail-on"]["default"] is None
    assert "partial" in options["--fail-on"]["condition"].lower()
    assert runner.invoke(app, ["diagnose", "--fail-on", "info"]).exit_code == 2

    options = {option["id"]: option for option in commands["doctor"]["options"]}
    for flag in ("--dry-run", "--yes", "--license"):
        assert options[flag]["condition"].startswith("Requires --fix.")
    assert runner.invoke(app, ["doctor", "--dry-run"]).exit_code == 1
    assert options["--license"]["choices"] == ["mit"]
    assert runner.invoke(app, ["doctor", "--fix", "--license", "none"]).exit_code == 1
    assert runner.invoke(app, ["create", "--name", "contract-sample"]).exit_code == 1
    assert [row["code"] for row in contract["exitCodes"]] == [
        0,
        1,
        2,
        3,
        4,
        5,
        6,
        7,
        8,
        9,
        10,
        130,
    ]


def test_documentation_mappings_resolve():
    docs = json.loads(source_contract())["contract"]["documentation"]
    for source in docs.values():
        path = ROOT / source["path"]
        assert path.is_file()
        if source["anchor"] is not None:
            headings = re.findall(
                r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.M
            )
            anchors = {
                re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")
                for heading in headings
            }
            assert source["anchor"] in anchors


def test_source_mode_rejects_release_evidence():
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/export_web_contract.py"),
            "--source-only",
            "--commit",
            "0" * 40,
        ],
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert not result.stdout
    assert b"Source-only export cannot include wheel evidence" in result.stderr


def test_template_combinations_match_noninteractive_planning(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    templates = json.loads(source_contract())["contract"]["templates"]
    ids = [entry["id"] for entry in templates]
    assert ids == sorted({entry.slug for entry in list_templates()} | {"custom"})
    for entry in templates:
        if entry["id"] == "custom":
            assert entry["mode"] == "interactive"
            continue
        default = plan_project("example", entry["id"])
        for key, field in [
            ("frameworks", "framework"),
            ("cliTypes", "cli_type"),
            ("dataTypes", "data_type"),
        ]:
            assert getattr(default, field) == next(iter(entry[key]), None)
        for framework, providers in entry["providersByFramework"].items():
            assert (
                plan_project("example", entry["id"], framework=framework).provider
                == providers[0]
            )
            for provider in providers:
                cfg = plan_project(
                    "example", entry["id"], framework=framework, provider=provider
                )
                assert cfg.provider == provider
        cfg = plan_project("example", entry["id"], extras=entry["extras"])
        assert cfg.extras == entry["extras"]
