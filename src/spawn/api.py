"""Stable, read-only repository analysis for local Python callers."""

from pathlib import Path

from spawn.diagnostics.models import DiagnosticsReport, ReportStatus
from spawn.diagnostics.serialization import to_json as diagnostics_to_json
from spawn.diagnostics.service import run_diagnostics
from spawn.inspection import (
    AnalysisStatus,
    InspectionError,
    InspectionReport,
    run_inspection,
)
from spawn.inspection.serialization import to_json as _inspection_to_json
from spawn.onboarding import (
    OnboardingReport,
    build_onboarding_report,
    onboarding_to_json,
)

__all__ = [
    "DiagnosticsReport",
    "InspectionReport",
    "OnboardingReport",
    "RepositoryAnalysisError",
    "diagnose_repository",
    "diagnostics_to_json",
    "inspect_repository",
    "inspection_to_json",
    "onboard_repository",
    "onboarding_to_json",
]

_FAILURE = "Repository analysis requires a readable directory that can be scanned."


class RepositoryAnalysisError(Exception):
    """The repository root was unavailable or discovery failed before analysis."""


def inspect_repository(path: str | Path = ".") -> InspectionReport:
    """Return the repository's static inspection report, including partial results."""
    try:
        report = run_inspection(path)
    except InspectionError:
        pass
    else:
        if report.status is not AnalysisStatus.FAILED:
            return report
    raise RepositoryAnalysisError(_FAILURE)


def onboard_repository(path: str | Path = ".") -> OnboardingReport:
    """Return entry points, suggested commands, and other onboarding evidence."""
    try:
        return build_onboarding_report(path)
    except InspectionError:
        pass
    raise RepositoryAnalysisError(_FAILURE)


def diagnose_repository(path: str | Path = ".") -> DiagnosticsReport:
    """Return static diagnostic outcomes, including findings in partial reports."""
    report = run_diagnostics(path)
    if report.status is ReportStatus.FAILED:
        raise RepositoryAnalysisError(_FAILURE)
    return report


def inspection_to_json(report: InspectionReport) -> str:
    """Serialize an inspection report using the canonical JSON format."""
    return _inspection_to_json(report)
