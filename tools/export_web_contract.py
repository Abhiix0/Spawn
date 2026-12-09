"""Export the website contract from a Spawn checkout and its installed CLI."""

import argparse
import enum
import hashlib
import json
import re
import subprocess
import tomllib
from importlib import metadata
from pathlib import Path
from sys import stdout
from zipfile import BadZipFile, ZipFile

from typer.main import get_command

import spawn
from spawn.cli.app import app
from spawn.cli.errors import UNEXPECTED_EXIT_CODE
from spawn.core import exceptions
from spawn.core.planning import supported_providers
from spawn.core.registry import list_templates
from spawn.generators.project_files import SUPPORTED_LICENSES
from spawn.inspection.exceptions import InspectionError

ROOT = Path(__file__).resolve().parents[1]

# Runtime metadata describes accepted parameters. These annotations capture
# relationships enforced by the handlers and not expressed in Typer metadata.
CONDITIONS = {
    "create": {
        "--name": "Enables non-interactive mode. Requires --template without --config.",
        "--config": "Enables non-interactive mode and takes precedence over template flags.",
        "--template": "Required with --name without --config. Custom structure uses the interactive flow.",
        "--framework": "Choices and the resolved default depend on the template.",
        "--provider": "Choices and the resolved default depend on the template and framework.",
        "--cli-type": "Applies to the cli template.",
        "--data-type": "Applies to the data template. Accepts the listed slugs and their display labels.",
        "--uv": "With --no-uv, write a static dependency manifest without installing packages.",
        "--extras": "Comma-separated choices depend on the template.",
    },
    "doctor": {
        "--fix": "Python-specific fixes require a named Python project. TOML edits preserve existing configuration or are left for manual action.",
        "--dry-run": "Requires --fix.",
        "--yes": "Requires --fix.",
        "--license": "Requires --fix. Accepts mit.",
    },
    "diagnose": {
        "--fail-on": "Applies to complete analysis. Partial analysis exits 9 even without this option and retains confirmed findings.",
        "--verbose": "Affects human output only.",
        "--no-color": "Affects human output only.",
    },
}

DOCUMENTATION = {
    "spawn": ("docs/commands.md", "spawn-no-arguments"),
    "create": ("docs/commands.md", "spawn-create"),
    "doctor": ("docs/commands.md", "spawn-doctor"),
    "inspect": ("docs/commands.md", "spawn-inspect"),
    "onboard": ("docs/commands.md", "spawn-onboard"),
    "version": ("docs/commands.md", "spawn-version"),
    "diagnose": ("docs/commands.md", "spawn-diagnose"),
    "getting-started": ("docs/getting-started.md", None),
    "architecture": ("docs/architecture.md", None),
    "changelog": ("docs/changelog.md", None),
    "exit-codes": ("docs/commands.md", "exit-codes"),
    "inspection-contract": ("docs/inspection/inspection-contract.md", None),
    "safe-discovery": ("docs/inspection/safe-discovery.md", None),
    "supported-technologies": ("docs/inspection/supported-technologies.md", None),
    "onboarding-report": ("docs/onboarding-report.md", None),
    "diagnostics-report": ("docs/diagnostics-report.md", None),
}


def command_contract(command_id, command):
    context = command.context_class(command, info_name=command_id)
    conditions = CONDITIONS.get(command_id, {})
    options = []
    arguments = []
    for param in command.get_params(context):
        if getattr(param, "hidden", False):
            continue
        fields = {"default": param.default, "required": param.required}
        if not hasattr(param, "is_flag"):
            arguments.append({"id": param.name, **fields})
            continue
        option_id, *_ = param.opts
        param_type = getattr(param, "type", None)
        choices = getattr(param_type, "choices", None)
        if choices is None:
            annotation = getattr(
                getattr(param, "type_descriptor", None), "annotation", None
            )
            if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
                choices = [member.value for member in annotation]
        if option_id == "--license":
            if command_id == "create":
                choices = SUPPORTED_LICENSES
            elif command_id == "doctor":
                choices = ["mit"]
        options.append(
            {
                "id": option_id,
                "flags": [*param.opts, *param.secondary_opts],
                "takesValue": not param.is_flag,
                "choices": list(choices) if choices is not None else None,
                "condition": conditions.get(option_id),
                **fields,
            }
        )
    if conditions.keys() - {option["id"] for option in options}:
        raise ValueError(f"Stale option annotations for {command_id}")
    invocation = "spawn" if command_id == "spawn" else f"spawn {command_id}"
    return {
        "id": command_id,
        "usage": " ".join([invocation, *command.collect_usage_pieces(context)]),
        "options": sorted(options, key=lambda option: option["id"]),
        "arguments": arguments,
    }


def template_contract():
    templates = []
    for template in sorted(list_templates(), key=lambda item: item.slug):
        providers = (
            {
                framework: supported_providers(
                    template.slug, framework, template.available_providers
                )
                for framework in template.available_frameworks
            }
            if template.available_providers
            else {}
        )
        templates.append(
            {
                "id": template.slug,
                "name": template.display_name,
                "mode": "registry",
                "frameworks": template.available_frameworks,
                "providersByFramework": providers,
                "cliTypes": template.available_cli_types,
                "dataTypes": template.available_data_types,
                "extras": template.available_extras,
            }
        )
    templates.append(
        {"id": "custom", "name": "Custom Structure", "mode": "interactive"}
    )
    return sorted(templates, key=lambda item: item["id"])


def exit_contract(commands):
    codes = {
        0: "Success.",
        exceptions.InvalidInputError.exit_code: "Invalid input or config, or a Doctor score below 50%.",
        2: "CLI usage error.",
        exceptions.FilesystemError.exit_code: "Filesystem error, including an existing create destination.",
        exceptions.ToolchainError.exit_code: "Toolchain error.",
        exceptions.GenerationError.exit_code: "Generation or template error.",
        exceptions.PublishError.exit_code: "GitHub publish error.",
        InspectionError.exit_code: "Invalid repository path or failed discovery.",
        UNEXPECTED_EXIT_CODE: "Unexpected error.",
        130: "Cancelled.",
    }
    if "diagnose" in commands:
        from spawn.cli.app import (
            DIAGNOSE_FINDINGS_EXIT_CODE,
            DIAGNOSE_PARTIAL_EXIT_CODE,
        )

        codes[DIAGNOSE_FINDINGS_EXIT_CODE] = (
            "Complete analysis has a finding at or above the requested threshold."
        )
        codes[DIAGNOSE_PARTIAL_EXIT_CODE] = (
            "Partial analysis, even without --fail-on. Confirmed findings remain in the report."
        )
    return [{"code": code, "meaning": codes[code]} for code in sorted(codes)]


def export_contract(project, source_root):
    root = get_command(app)
    commands = {"spawn": root, **root.commands}
    docs = {
        key: {"path": path, "anchor": anchor}
        for key, (path, anchor) in DOCUMENTATION.items()
        if key not in {"diagnose", "diagnostics-report"} or "diagnose" in commands
    }
    missing_docs = commands.keys() - docs.keys()
    if missing_docs:
        raise ValueError(
            f"Missing command documentation mappings: {sorted(missing_docs)}"
        )
    release_notes = f"docs/release-notes/v{project['version']}.md"
    if (source_root / release_notes).is_file():
        docs["release-notes"] = {"path": release_notes, "anchor": None}
    for source in docs.values():
        if not (source_root / source["path"]).is_file():
            raise ValueError(f"Missing canonical document: {source['path']}")
    return {
        "schemaVersion": 1,
        "package": {
            "name": project["name"],
            "version": project["version"],
            "requiresPython": project["requires-python"],
        },
        "releaseReferences": {
            "repository": project["urls"]["Repository"],
            "pypiProject": f"https://pypi.org/project/{project['name']}/",
        },
        "commands": [
            command_contract(command_id, commands[command_id])
            for command_id in sorted(commands)
        ],
        "templates": template_contract(),
        "exitCodes": exit_contract(commands),
        "documentation": docs,
    }


def git(source_root, *args):
    return subprocess.check_output(["git", *args], cwd=source_root, text=True).strip()


def wheel_provenance(
    project, source_root, tag, expected_commit, wheel, expected_sha256
):
    version = project["version"]
    if tag != f"v{version}" or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Expected the stable version tag matching pyproject.toml")
    if not re.fullmatch(r"[0-9a-f]{40}", expected_commit):
        raise ValueError("Expected a full upstream tag commit SHA")
    if (
        git(source_root, "rev-parse", "HEAD") != expected_commit
        or git(source_root, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
        != expected_commit
    ):
        raise ValueError(
            "HEAD and the local tag must match the supplied upstream commit"
        )
    if git(source_root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Tagged export requires a clean checkout")

    dist = metadata.distribution(project["name"])
    if (
        dist.version != version
        or spawn.__version__ != version
        or dist.metadata["Requires-Python"] != project["requires-python"]
    ):
        raise ValueError("Installed package metadata disagrees with the source tag")
    filename = f"{project['name']}-{version}-py3-none-any.whl"
    if wheel.name != filename:
        raise ValueError(f"Expected {filename}")
    with wheel.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected_sha256:
        raise ValueError("Wheel SHA-256 does not match the supplied digest")

    installed = Path(spawn.__file__).resolve().parent
    if installed != dist.locate_file("spawn").resolve():
        raise ValueError(
            "Tagged export must import the installed wheel, not the checkout"
        )
    dist_info = f"{project['name']}-{version}.dist-info/METADATA"
    source_files = {
        path.removeprefix("src/"): path
        for path in git(source_root, "ls-files", "--", "src/spawn").splitlines()
    }
    manifest = tomllib.loads(
        (source_root / "pyproject.toml").read_text(encoding="utf-8")
    )
    wheel_config = (
        manifest.get("tool", {})
        .get("hatch", {})
        .get("build", {})
        .get("targets", {})
        .get("wheel", {})
    )
    for source, name in wheel_config.get("force-include", {}).items():
        if name.startswith("spawn/"):
            if name in source_files:
                raise ValueError(f"Conflicting wheel source paths for {name}")
            source_files[name] = source
    with ZipFile(wheel) as archive:
        names = archive.namelist()
        package_files = {name for name in names if name.startswith("spawn/")}
        if len(names) != len(set(names)) or package_files != source_files.keys():
            raise ValueError("Wheel package file list disagrees with tagged source")
        for name, source in sorted(source_files.items()):
            contents = archive.read(name)
            relpath = name.removeprefix("spawn/")
            tagged = subprocess.check_output(
                ["git", "cat-file", "blob", f"{expected_commit}:{source}"],
                cwd=source_root,
            )
            if contents != tagged or contents != (installed / relpath).read_bytes():
                raise ValueError(
                    f"Tagged, wheel and installed package bytes disagree: {name}"
                )
        if archive.read(dist_info) != dist.locate_file(dist_info).read_bytes():
            raise ValueError("Installed metadata does not match the supplied wheel")

    return {
        "kind": "tagged-wheel",
        "tag": tag,
        "commit": expected_commit,
        "wheel": {"filename": filename, "sha256": digest},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source-only", action="store_true")
    mode.add_argument("--tag")
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--commit")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--wheel-sha256")
    args = parser.parse_args()
    source_root = args.source_root.resolve()
    try:
        project = tomllib.loads(
            (source_root / "pyproject.toml").read_text(encoding="utf-8")
        )["project"]
        if args.source_only:
            if args.wheel or args.wheel_sha256 or args.commit:
                parser.error("Source-only export cannot include wheel evidence")
            source = source_root / "src" / "spawn" / "__init__.py"
            if Path(spawn.__file__).resolve() != source:
                raise ValueError("Run source-only export against this checkout")
            provenance = {"kind": "source-only"}
        else:
            if not args.wheel or not args.wheel_sha256 or not args.commit:
                parser.error(
                    "Tagged export requires --commit, --wheel and --wheel-sha256"
                )
            provenance = wheel_provenance(
                project,
                source_root,
                args.tag,
                args.commit,
                args.wheel,
                args.wheel_sha256,
            )
        envelope = {
            "contract": export_contract(project, source_root),
            "provenance": provenance,
        }
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    output = json.dumps(envelope, indent=2, sort_keys=True, allow_nan=False)
    stdout.buffer.write((output + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
