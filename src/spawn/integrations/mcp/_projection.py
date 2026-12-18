"""Allowlisted, size-bounded response data for the MCP integration."""

import json
import re

from spawn.api import DiagnosticsReport, InspectionReport, OnboardingReport
from spawn.diagnostics.checks import RULES
from spawn.diagnostics.models import Evidence as DiagnosticEvidence
from spawn.diagnostics.models import safe_evidence_path, sensitive_path
from spawn.inspection.frameworks import PACKAGE_RULES
from spawn.inspection.languages import EXTENSIONS, MANIFESTS
from spawn.onboarding import ONBOARD_SCHEMA_VERSION

_RECOGNIZED_LANGUAGES = frozenset(EXTENSIONS.values()) | {
    language for language, _ in MANIFESTS.values()
}
_ENTRY_KINDS = {
    "asgi",
    "console_script",
    "django_asgi",
    "django_manage",
    "django_wsgi",
    "flask_app",
    "flask_factory",
    "module",
}
_CATALOG = {rule.rule_id: rule for rule in RULES}
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_DEPENDENCY = re.compile(
    r"@?[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)?"
)
_COMPONENT = re.compile(r"\.?[A-Za-z0-9_][A-Za-z0-9_.-]*")
_DOTTED = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_MODULE = re.compile(_DOTTED)
_OBJECT = re.compile(rf"{_DOTTED}:{_DOTTED}")
_TOKEN = re.compile(
    r"(?i)(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-|AIza)[a-z0-9_-]{12,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
)
_FIXED_COMMANDS = {
    ("uv", "sync"),
    ("uv", "sync", "--locked"),
    ("poetry", "install"),
    ("pipenv", "sync"),
    ("hatch", "env", "create"),
    ("python", "-m", "pip", "install", "."),
    ("python", "manage.py", "runserver"),
    ("python", "."),
    ("ruff", "check", "."),
    ("ruff", "format", "."),
}


def encode_response(response: dict) -> bytes:
    return json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


def _path(value: str) -> bool:
    return (
        len(value) <= 240
        and safe_evidence_path(value)
        and not _TOKEN.search(value)
        and all(_COMPONENT.fullmatch(part) for part in value.split("/"))
    )


def _identifier(value: str, pattern: re.Pattern[str]) -> bool:
    # A neutral path-shaped representation applies the existing secret screen
    # to identifier tokens without accepting path separators or punctuation
    # beyond what each identifier grammar authorizes.
    return (
        0 < len(value) <= 120
        and pattern.fullmatch(value) is not None
        and safe_evidence_path(value.removeprefix("@").replace(":", "/"))
        and not _TOKEN.search(value)
    )


def allows_read(path: str) -> bool:
    # The engine's Git-local exclusions use these fixed, bounded files.
    return path in {".git/info/exclude", ".git/index"} or (
        not sensitive_path(path) and not _TOKEN.search(path)
    )


def _target(kind: str, target: str) -> bool:
    if kind == "console_script":
        name, sep, value = target.partition(" -> ")
        return _identifier(name, _NAME) and (not sep or _identifier(value, _OBJECT))
    if kind == "module":
        return (
            _identifier(target[3:], _MODULE)
            if target.startswith("-m ")
            else target.endswith(".py") and _path(target)
        )
    if kind == "django_manage":
        return target == "manage.py" or (
            target.endswith("/manage.py") and _path(target)
        )
    return _identifier(target, _OBJECT)


def _safe_command(argv: tuple[str, ...]) -> bool:
    if argv in _FIXED_COMMANDS:
        return True
    if len(argv) == 3 and argv[:2] == ("python", "-m"):
        return _identifier(argv[2], _MODULE)
    if len(argv) in (4, 6) and argv[:3] == ("python", "-m", "uvicorn"):
        return _identifier(argv[3], _OBJECT) and argv[4:] in ((), ("--app-dir", "src"))
    if len(argv) == 6 and argv[:4] == ("python", "-m", "flask", "--app"):
        return argv[5] == "run" and _identifier(argv[4], _OBJECT)
    if len(argv) == 2 and argv[0] == "gunicorn":
        return _identifier(argv[1], _OBJECT)
    return (
        len(argv) == 6
        and argv[:5] == ("python", "-m", "pip", "install", "-r")
        and _path(argv[5])
        and re.fullmatch(r"requirements[A-Za-z0-9_.-]*\.txt", argv[5]) is not None
    )


class _Response:
    def __init__(
        self,
        operation: str,
        schema: str | None,
        status: str,
        coverage: str | None,
        limit: str | None,
        maximum: int,
        sections: tuple[str, ...],
    ):
        self.results: dict[str, list[dict]] = {section: [] for section in sections}
        self.data = {
            "schema_version": "1.0",
            "operation": operation,
            "report_schema_version": schema,
            "status": status,
            "coverage": coverage,
            "resource_limit": limit,
            "omitted": False,
            "truncated": False,
            "results": self.results,
        }
        self.remaining = maximum - len(encode_response(self.data))

    def omit(self) -> None:
        self.data["omitted"] = True

    def add(self, section: str, record: dict) -> None:
        rows = self.results[section]
        size = len(encode_response(record)) + bool(rows)
        if size > self.remaining:
            self.omit()
            self.data["truncated"] = True
            return
        self.remaining -= size
        rows.append(record)

    def evidence(self, items: tuple, *, keys: tuple[str, ...] = ()) -> dict:
        references = []
        for item in items:
            if not _path(item.path):
                continue
            row = {"path": item.path}
            if isinstance(item, DiagnosticEvidence):
                if item.line is not None:
                    row["line"] = item.line
                if item.key is not None and item.key not in keys:
                    continue
                if item.key is not None:
                    row["key"] = item.key
            references.append(row)
            if len(references) == 8:
                break
        omitted = len(items) != len(references)
        if omitted:
            self.omit()
        return {"evidence": references, "evidence_omitted": omitted}


def _inspection(report: InspectionReport, response: _Response) -> None:
    structure = report.structure
    response.add(
        "structure",
        {
            "file_count": structure.file_count,
            "directory_count": structure.directory_count,
        },
    )
    allowed = {"language": _RECOGNIZED_LANGUAGES, "framework": PACKAGE_RULES}
    for finding in report.findings:
        category = finding.category.value
        if category in allowed:
            safe = finding.subject in allowed[category]
        elif category == "dependency":
            safe = _identifier(finding.subject, _DEPENDENCY)
        else:
            continue
        if safe:
            response.add(
                "findings",
                {
                    "category": category,
                    "name": finding.subject,
                    "state": finding.detection_state.value,
                    **response.evidence(finding.evidence),
                },
            )
        else:
            response.omit()


def _onboarding(report: OnboardingReport, response: _Response) -> None:
    for entry in report.entry_points:
        if entry.kind not in _ENTRY_KINDS or not _target(entry.kind, entry.target):
            response.omit()
            continue
        response.add(
            "entry_points",
            {
                "kind": entry.kind,
                "target": entry.target,
                "state": entry.state.value,
                **response.evidence(entry.evidence),
            },
        )
    for command in report.commands:
        cwd = command.cwd if command.cwd == "." or _path(command.cwd) else None
        argv = (
            command.argv
            if cwd is not None and command.argv and _safe_command(command.argv)
            else None
        )
        omitted = cwd is None or (command.argv is not None and argv is None)
        if omitted:
            response.omit()
        response.add(
            "commands",
            {
                "category": command.category.value,
                "confidence": command.status.value,
                "argv": list(argv) if argv is not None else None,
                "cwd": cwd,
                "suggestion_omitted": omitted,
                **response.evidence(command.evidence),
            },
        )
    for path in report.config_files:
        if _path(path):
            response.add("config_files", {"path": path})
        else:
            response.omit()


def _diagnostics(report: DiagnosticsReport, response: _Response) -> None:
    for outcome in report.outcomes:
        rule = _CATALOG.get(outcome.rule_id)
        if rule is None or rule.category != outcome.category:
            response.omit()
            continue
        response.add(
            "outcomes",
            {
                "rule_id": rule.rule_id,
                "outcome": outcome.outcome.value,
                "reason": outcome.reason.value,
                "finding_count": len(outcome.findings),
                **response.evidence(outcome.scope_evidence, keys=rule.evidence_keys),
            },
        )
        for issue in outcome.findings:
            description = issue.description
            if description not in rule.descriptions:
                response.omit()
                continue
            response.add(
                "findings",
                {
                    "rule_id": rule.rule_id,
                    "kind": description.kind,
                    "severity": description.severity.value,
                    "title": description.title,
                    "problem": description.problem,
                    "recommendation": description.recommendation,
                    **response.evidence(issue.evidence, keys=rule.evidence_keys),
                },
            )


def project(
    operation: str,
    report: InspectionReport | OnboardingReport | DiagnosticsReport | None,
    maximum: int,
    *,
    limit: str | None = None,
    failure: str | None = None,
) -> dict:
    if isinstance(report, InspectionReport):
        sections = ("structure", "findings")
        coverage = None
    elif isinstance(report, OnboardingReport):
        sections = ("entry_points", "commands", "config_files")
        coverage = None
    elif isinstance(report, DiagnosticsReport):
        sections = ("outcomes", "findings")
        coverage = report.coverage.value
        if coverage == "limit_reached" and limit is None:
            limit = "diagnostics_engine"
    else:
        sections = ()
        coverage = failure
    schema = (
        ONBOARD_SCHEMA_VERSION
        if isinstance(report, OnboardingReport)
        else report.schema_version
        if report is not None
        else None
    )
    status = "failed" if failure else "partial" if limit else report.status.value
    response = _Response(operation, schema, status, coverage, limit, maximum, sections)
    if isinstance(report, InspectionReport):
        _inspection(report, response)
    elif isinstance(report, OnboardingReport):
        _onboarding(report, response)
    elif isinstance(report, DiagnosticsReport):
        _diagnostics(report, response)
    return response.data
