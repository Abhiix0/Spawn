"""Read the three typed Spawnio reports from a local checkout."""

import argparse
from pathlib import Path
import sys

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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--json", choices=("inspect", "onboard", "diagnose"))
    args = parser.parse_args()

    try:
        inspection: InspectionReport = inspect_repository(args.root)
        onboarding: OnboardingReport = onboard_repository(args.root)
        diagnostics: DiagnosticsReport = diagnose_repository(args.root)
    except RepositoryAnalysisError as error:
        print(error, file=sys.stderr)
        return 1

    if args.json == "inspect":
        sys.stdout.write(inspection_to_json(inspection))
    elif args.json == "onboard":
        sys.stdout.write(onboarding_to_json(onboarding))
    elif args.json == "diagnose":
        sys.stdout.write(diagnostics_to_json(diagnostics))
    else:
        print(
            f"Inspection {inspection.status.value} | language {inspection.summary.primary_language}"
        )
        print(
            f"Onboarding {onboarding.status.value} | {len(onboarding.entry_points)} entry points"
        )
        print(
            f"Diagnostics {diagnostics.status.value} | coverage {diagnostics.coverage.value}"
        )
        for finding in diagnostics.findings:
            print(
                f"{finding.rule_id} {finding.description.severity.value} - {finding.description.title}"
            )

    return (
        2
        if any(
            report.status.value == "partial"
            for report in (inspection, onboarding, diagnostics)
        )
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
