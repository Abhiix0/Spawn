# Python API

## Installation

Use Python 3.12 or newer. After v1.4.0 is published, install Spawnio into the
environment that runs your Python application.

```sh
python -m pip install spawnio
```

To try the release candidate before publication, run `python -m pip install .`
from this checkout, or pass the candidate wheel to `python -m pip install`.

The runnable [repository report example](../examples/python/repository_report.py)
uses the base package. Run `python examples/python/repository_report.py PATH`
for a summary across all three engines, or add `--json diagnose` to emit one
canonical report. The example exits 2 for partial analysis and 1 when the
root cannot be analyzed. See [consumer integrations](consumer-integrations.md)
for the CLI and MCP comparison.

## Public imports and usage

```python
from pathlib import Path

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

root = Path(".")
inspection: InspectionReport = inspect_repository(root)
onboarding: OnboardingReport = onboard_repository(root)
diagnostics: DiagnosticsReport = diagnose_repository(root)

print(inspection.summary.primary_language)
for entry in onboarding.entry_points:
    print(entry.target)
for finding in diagnostics.findings:
    print(finding.rule_id, finding.description.title)

inspection_json: str = inspection_to_json(inspection)
onboarding_json: str = onboarding_to_json(onboarding)
diagnostics_json: str = diagnostics_to_json(diagnostics)
```

Each analysis function accepts a relative or absolute `str` or `Path`.
Omitting the argument analyzes the current working directory at call time.
The serializers return the same schema 1.0 JSON as the corresponding CLI
command, including the final newline. Inspection and onboarding include a
`generated_at` timestamp.

## Status and errors

Use `report.status.value` to read the status consistently across all three
report types.

- `complete` means the engine completed its supported analysis. A complete
  diagnostics report can contain confirmed findings.
- `partial` means some inputs or checks could not be fully analyzed. Reports
  retain the evidence and findings the engine confirmed. Inspection and
  onboarding expose diagnostics. Diagnostics exposes coverage and per-rule
  outcomes.
- An unusable root or fatal discovery failure raises
  `RepositoryAnalysisError`. Its message excludes repository paths and
  underlying exception details.

Unexpected exceptions and cancellation that escape an engine propagate to the
caller. The engines retain their existing isolation of individual analyzer and
rule failures, which can produce partial reports.

```python
from spawn.api import RepositoryAnalysisError, diagnose_repository

try:
    report = diagnose_repository()
except RepositoryAnalysisError as exc:
    print(exc)
else:
    print(report.status.value, report.coverage.value)
    for finding in report.findings:
        print(finding.rule_id, finding.description.title)
```

## Local analysis and limits

Analysis reads local files within the selected repository using the engines'
existing containment and resource limits. A linked root resolves to its
destination. Discovery skips descendant symlinks and junctions. Analysis
performs no repository writes, subprocess execution, package installation,
or network access. Importing the API starts no analysis and needs no terminal.

Diagnostics cover only the [implemented rules](diagnostics-report.md).
Onboarding commands are inferred from static evidence. Spawnio neither runs
them nor verifies their runtime behavior. Reports and JSON are intended for
trusted local callers and can contain repository information, including the
inspection root and evidence. Review them before sharing.

## Compatibility

The imports shown above are the supported Python surface. Compatible releases
preserve these names, call signatures, return types, and expected fatal-error
behavior. New capabilities may add report fields or outcomes. Internal engine
entry points and implementation details are outside this API guarantee.

JSON schemas are versioned independently of the package. Each schema's
`schema_version` identifies the wire contract. Compatible additions may
extend it. Breaking changes require a new schema major version. Consumers
should check the major version and tolerate unfamiliar additive fields.
