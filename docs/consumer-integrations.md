# Repository analysis for consumers

Spawnio exposes the same static inspection, onboarding, and diagnostics
engines through the CLI, Python API, and optional MCP server.

| Interface | Installation | Example |
| --- | --- | --- |
| CLI and Python API | `python -m pip install spawnio` | [Python report consumer](../examples/python/repository_report.py) |
| Local stdio MCP | `python -m pip install "spawnio[mcp]"` | [MCP smoke client](../examples/mcp/smoke_client.py) |
| GitHub Actions gate | Pinned base package in the job | [Diagnostics workflow](../examples/ci/spawn-diagnostics.yml) |

Use a distribution that includes these interfaces. During development,
install the built candidate wheel in a clean environment and run the examples
from the source checkout.

## Cross-interface consistency

For the same repository state, `spawn inspect --json`, `spawn onboard --json`,
and `spawn diagnose --json` produce the same canonical reports as the
corresponding [public Python serializers](python-api.md), apart from generation
timestamps and platform line endings. The CLI also communicates the outcome
through its exit status. The API returns typed reports or raises
`RepositoryAnalysisError` for an unavailable root or fatal discovery.

[MCP](mcp.md) preserves the corresponding safe findings, detection states,
and evidence in its [projected schema](mcp-security.md). It can withhold
sensitive data or unsupported suggestions. Request ceilings can make an MCP
analysis partial even when the ordinary local API completes, and response
truncation can hide records from a complete analysis. Treat a partial result
as incomplete and a truncated result as missing records.

## GitHub Actions

Copy [`spawn-diagnostics.yml`](../examples/ci/spawn-diagnostics.yml) into
your repository's `.github/workflows/` directory **after Spawnio 1.4.0 is
published**. The example pins that intended release. To test a candidate
locally, install its wheel in a clean environment and run the diagnostics step
with that environment's `spawn` on `PATH`.

The job checks pull requests and pushes to `main` with read-only permissions.
It installs Spawnio and analyzes the checkout statically. The checkout's own
dependencies and suggested commands stay inert.

The workflow calls `spawn diagnose . --json --fail-on warning` and preserves
the exit code.

| Exit | CI decision |
| ---: | --- |
| 0 | Pass. Analysis completed without a warning or error threshold violation. |
| 8 | Fail the quality gate. Analysis confirmed a warning or error. |
| 9 | Fail as incomplete analysis. The report can still contain confirmed findings. |
| 7 | Fail for an invalid root or fatal discovery. |
| 2 | Fail for invalid CLI usage. |
| 10 | Fail for an unexpected internal error. |
| 130 | Fail for cancellation. |
| Other nonzero | Fail as an execution error. |

Standard output and standard error stay in private files under
`runner.temp`. The workflow prints only a short outcome and performs
no artifact upload. Exit codes 0, 8, and 9 supply a report. An execution
failure can leave the JSON file empty.

For local retention, redirect the report to a private location outside the
analyzed tree. On a trusted CI run, enable an explicit retention step only
after reviewing what the report contains and who can access it. Use restricted
storage and a short retention period if saving full reports. Filenames,
dependency details, and recorded metadata can be sensitive.
