# Spawnio v1.4.0 release verification

## Independent audit follow-up (I06)

The independent Claude audit of `f5c3ff1420053d32319dff9d18b9af2151ee7cf3`
reported 2,630 passed, 13 skipped, and zero failures. It statically
verified all 40 supported registry variants and smoke-tested all eight
template families. It reported two low-severity findings and no confirmed
critical, high-severity, or release-blocking defects.

The follow-up fixes the onboarding warning and error plurals and explains
possible causes of incomplete inventory in Diagnose. The control-character
filename reproduced exit 9 with `inventory_incomplete`, partial status,
and `is_clean: false` on Linux. Both JSON and terminal output withheld the
unsafe name. Create help now describes the command and links to supported
template, framework, and provider choices. Contributor documentation
clarifies that the committed lockfile is available in the Git checkout.
The version, dependency resolutions, report schemas, and source website
contract remain unchanged.

Fresh focused verification on Windows CPython 3.12.13 passed 282 tests
with five skips and zero failures. The new control-character filename
regression passed on Linux CPython 3.12.16 under UID 65534. The Windows
filesystem rejected the name. Other focused skips covered unavailable
symlinks, POSIX directory permissions, and another unsupported filename.

The full Windows suite with `SPAWN_REQUIRE_MCP=1` passed 2,594 tests,
with 53 platform-specific skips and zero failures (424.94 seconds).
It ran using `uv run --locked --extra mcp pytest -q -ra`. Real stdio,
conformance, and Windows junction tests passed. The POSIX SIGINT
test was among the expected Windows skips.

Locked Ruff lint and format checks, Python compilation, and
`git diff --check` passed. The existing website export matched the checked-in
manifest byte for byte after normalizing Windows line endings and passed
JSON schema validation. The wheel and sdist passed clean offline installation
and smoke checks for the base package, all three MCP tools, and the consumer
recipe's complete, finding, and partial exit paths. Installed CLI checks
also exercised the three user-facing corrections.

The I05 matrix and measurements below describe the earlier candidate.
The I06 wheel and source distribution have separate checksums and source
provenance alongside the rebuilt artifacts.

## Source identity

- Compatibility and performance baseline is the `v1.3.1` tag at
  `d3df5818d9fbe508d55a5e0b0cd06a2ff1af3bc8`.
- Interoperability implementation is `45cd0ed4007d2046c991225c6a80c661e867e493`
  on `v140`, including I01 `65676a4`, I02 `48c8d4e`, and I03 `f54fc75`.
- The release candidate adds version metadata and documentation. The
  distribution checksum file records the exact source commit.

SPAWN-012 / #107 provides the typed API and canonical serializers.
SPAWN-013 / #108 provides approved-root containment, per-request budgets,
privacy projections, and the opt-in stdio executable. SPAWN-014 / #109
provides cross-interface verification, the consumer examples, and required
MCP CI jobs.

## Local matrix

| Platform | CPython | Full base suite | Required MCP suite |
| --- | --- | --- | --- |
| Native Windows | 3.12.13 | 2575 passed, 0 failed, 68 skipped (513.38 s) | 77 passed, 0 failed, 11 skipped (259.86 s) |
| Native Windows | 3.13.13 | 2575 passed, 0 failed, 68 skipped (298.87 s) | 77 passed, 0 failed, 11 skipped (227.69 s) |
| Linux Docker, UID 65534 | 3.12.16 | 2617 passed, 0 failed, 26 skipped (89.97 s) | 87 passed, 0 failed, 1 skipped (253.13 s) |
| Linux Docker, UID 65534 | 3.13.18 | 2617 passed, 0 failed, 26 skipped (83.86 s) | 87 passed, 0 failed, 1 skipped (172.57 s) |

Each cell used a separate base and MCP environment, `uv sync --locked --python`
with the selected interpreter, `uv lock --check`, `ruff check .`,
`ruff format --check .`, and `python -m compileall -q src tests tools`.
The full base run asserted the SDK was absent. The targeted run set
`SPAWN_REQUIRE_MCP=1` and ran:

```sh
python -m pytest -q -ra --tb=short -p no:cacheprovider \
  tests/test_mcp_server.py tests/test_mcp_boundary.py tests/test_interface_conformance.py \
  tests/test_inspection_containment.py tests/test_api.py tests/test_web_contract.py
```

Base-only protocol skips were expected and the MCP-enabled jobs executed
those tests. The remaining skips were platform-specific.
Linux skips native Windows junction and ACL fixtures.
Windows skips POSIX-only fixtures and symlink cases where the host denies creation.
The real SIGINT shutdown regression runs on Linux. Windows covers EOF and handle release.

The complete skip reasons remain in the local `matrix-*.log` verification output.

## Controlled performance

Each row uses two warmup pairs followed by seven measured pairs with
alternating arm order. Cold CLI subprocesses include startup. Core calls
reuse a warmed interpreter. Linux sources and fixtures occupy the same
native container filesystem, and Linux analysis runs under UID 65534.
No full test suite ran during the measurements.

The small fixture is a synthetic FastAPI project. The large fixture is
the repository's deterministic 2,000-file corpus. The excluded variant
adds two 2,000-file trees, one standard exclusion and one Git-local
exclusion. Both arms use the same fixture paths and separately locked
environments with the same Python version. Cells report median and
[min–max] in milliseconds. The unrestricted median tolerance is the
larger of 20% or 50 ms. MCP boundary and live stdio round trips are
reported separately because they include authorization, budget accounting,
and projection. The stdio round trip also includes transport and SDK costs.

### Windows unrestricted

| Fixture | Operation | Baseline | candidate |
| --- | --- | ---: | ---: |
| small | startup/cli | 5081.87 [4701.56–6185.38] | 5309.41 [4771.03–6074.55] |
| small | inspect/core | 7.58 [6.56–9.97] | 20.94 [7.85–34.33] |
| small | inspect/json | 4217.27 [4064.08–5330.90] | 4371.02 [3976.18–6148.36] |
| small | onboard/core | 10.83 [9.67–12.96] | 29.32 [12.39–61.35] |
| small | onboard/json | 4408.62 [4029.57–5764.89] | 4412.32 [3992.63–5158.79] |
| small | diagnose/core | 9.06 [7.53–14.47] | 23.23 [7.00–33.77] |
| small | diagnose/json | 4486.64 [4036.30–5132.57] | 5331.18 [4660.31–6123.00] |
| large_tree | inspect/core | 5038.56 [4774.51–5778.48] | 5199.76 [4681.69–6297.10] |

### Linux unrestricted and MCP

| Fixture | Operation | Baseline | candidate |
| --- | --- | ---: | ---: |
| small | startup/cli | 2548.56 [2327.96–3871.45] | 2528.63 [2412.55–2927.96] |
| small | inspect/core | 3.26 [2.91–4.21] | 3.28 [2.83–3.84] |
| small | inspect/json | 2181.34 [2054.36–2270.47] | 2188.03 [2067.42–2376.08] |
| small | onboard/core | 4.36 [3.74–5.73] | 4.46 [4.12–5.01] |
| small | onboard/json | 2086.01 [2018.70–2269.45] | 2240.86 [2080.72–2299.95] |
| small | diagnose/core | 1.88 [1.68–3.01] | 1.93 [1.62–2.69] |
| small | diagnose/json | 2062.23 [2013.66–2287.83] | 2023.47 [1957.85–2229.84] |
| large_tree | inspect/core | 450.89 [272.96–484.02] | 432.24 [278.71–565.44] |
| large_tree | inspect/json | 2655.47 [2609.66–3758.69] | 2821.19 [2575.28–4981.59] |
| large_tree | onboard/core | 828.68 [616.91–1319.12] | 893.69 [693.22–1933.51] |
| large_tree | onboard/json | 3376.31 [2978.81–4032.62] | 3226.82 [3010.51–3716.37] |
| large_tree | diagnose/core | 67.25 [65.32–72.17] | 66.55 [63.37–73.73] |
| large_tree | diagnose/json | 2469.33 [2401.66–2673.87] | 2589.19 [2458.40–2976.13] |
| excluded | inspect/core | 510.41 [313.25–569.36] | 425.54 [350.13–601.57] |
| excluded | inspect/json | 2743.63 [2694.10–2870.28] | 2774.52 [2647.16–2956.45] |
| excluded | onboard/core | 787.05 [646.59–808.83] | 862.55 [698.46–939.32] |
| excluded | onboard/json | 3064.53 [2930.81–3164.79] | 3055.52 [2952.62–4900.57] |
| excluded | diagnose/core | 75.81 [63.93–84.15] | 72.67 [59.95–83.59] |
| excluded | diagnose/json | 2530.36 [2376.70–3337.12] | 2565.23 [2050.93–2931.76] |

| Fixture | Operation | Boundary | stdio |
| --- | --- | ---: | ---: |
| small | inspect/mcp | 2.54 [1.88–4.06] | 7.42 [6.79–9.82] |
| small | onboard/mcp | 4.61 [2.39–5.35] | 11.15 [8.87–11.95] |
| small | diagnose/mcp | 2.87 [2.48–3.19] | 9.20 [8.49–10.33] |
| large_tree | inspect/mcp | 356.56 [334.66–460.02] | 359.01 [325.13–401.84] |
| large_tree | onboard/mcp | 575.48 [527.36–654.29] | 592.64 [548.24–709.61] |
| large_tree | diagnose/mcp | 66.83 [59.93–82.99] | 79.68 [71.23–105.16] |
| excluded | inspect/mcp | 346.67 [295.80–432.61] | 363.08 [301.78–456.17] |
| excluded | onboard/mcp | 604.64 [505.97–671.40] | 617.05 [539.81–1155.25] |
| excluded | diagnose/mcp | 87.71 [73.63–98.83] | 96.09 [88.51–106.54] |

### Windows MCP

| Fixture | Operation | Boundary | stdio |
| --- | --- | ---: | ---: |
| small | inspect/mcp | 8.64 [5.84–13.67] | 23.04 [18.70–34.66] |
| small | onboard/mcp | 9.72 [8.62–11.76] | 24.61 [20.65–29.85] |
| small | diagnose/mcp | 10.45 [5.63–20.21] | 20.53 [14.98–24.87] |

Every comparable row passed. Native Windows covered all small workloads and
large inspection core. Linux covered every workload. The Linux benchmark finished all rows before
its PowerShell-to-shell wrapper encountered a trailing carriage return.
The Windows small
bounded onboarding median was 9.72 ms and the real stdio median was 24.61 ms.
This separate fixture did not reproduce the I02 spike. Wide spreads remain
in several rows, especially Windows process startup and Linux onboarding,
so the results establish tolerance on these fixtures rather than a latency
guarantee.

## Security and compatibility

The fresh matrix exercised native Windows junctions and real Linux
symlinks, including approved-root and ancestor substitution, handle release,
hard-link rejection, and Linux fail-closed behavior without the required
backend. Linux tests ran unprivileged. Windows uses local handle-relative
opens that reject junctions. Linux requires a supported kernel and filesystem
with `openat2`. macOS and other unsupported filesystems remain unverified.

The stdio tests verified three parameterless tools, rejection of unapproved
arguments, serial work admission, fresh limits, fixed errors, graceful
shutdown, and negotiated earlier-protocol compatibility. The protocol and
boundary canaries exercised environment files, dependency URLs, sensitive
paths and filenames, and effect-free source payloads. A server-process
audit hook rejected socket and subprocess activity with telemetry-related
environment settings present. The privacy projection marked omissions and
truncation independently of report completeness. See
[known filesystem and privacy limits](../mcp-security.md).

OSV returned no matching advisories for the 30 added locked versions,
including MCP 2.3.0 and its transitive dependencies. The SDK advisories
reviewed covered prior versions, HTTP/OAuth, and client behavior. The local
server exposes stdio. See the [SDK advisory list](https://github.com/modelcontextprotocol/python-sdk/security/advisories)
and [OSV](https://osv.dev/).

The native Windows comparison matched v1.3.1 for 16 CLI invocations after
normalizing only the version banner. This included help, Doctor repair
dry-run, error codes 2 and 7, and both version entry points. The paired
benchmark CLI reports were equivalent after dropping timestamps. The
pytest suites verified the eight template families, existing project
configuration and Doctor behavior, v1.0 CLI schemas, canonical Python API
serialization, and finding and coverage semantics across real CLI, API
and MCP runs. The MCP projection schema remains separate.

## Packaging and CI

`uv build` produced the wheel and sdist. Both metadata records identified
Spawnio 1.4.0 and declared the MCP extra. The wheel carried the CLI entry
points, template package files, typing marker, and diagnostics rule
catalog. The sdist carried the source, release documentation and consumer
examples. The source fallback, installed metadata, and both CLI version
commands agreed. Dependency resolutions and report schemas were unchanged.

Clean wheel and sdist base installs exercised Create, Doctor, Doctor repair
dry-run, all three Python API-using reports, and the missing-extra hint.
Separate MCP-extra installs used MCP 2.3.0 and a real stdio client. They
verified the tool list, structured reports, argument rejection, partial
analysis, canary filtering, repository integrity, and shutdown. The
independent Python consumer identified Python, one entry point, and
complete diagnostic coverage in an unfamiliar generated FastAPI fixture.
The independent MCP consumer listed and invoked the three tools on the
same fixture.

The exact consumer workflow shell step ran against an installed candidate.
Exit 0 passed, exit 8 reported threshold findings, and exit 9 reported
incomplete analysis. The execution-error branches preserved codes 2, 7,
10, 130, and an unrecognized 42. The workflow kept the raw report outside
the logs.

Actionlint 1.7.12, Bash syntax checks, and `git diff --check` passed. The
Spawnweb exporter and Draft 2020-12 validation passed, with only the package
version and release-notes link changing. The release workflow calls the
required base and MCP verification before publishing, pins checkout to the
release SHA, compares wheel version to the tag, and smoke-tests the base
and extra installs. The publishing job has the trusted publishing grant,
and Spawnweb notification follows successful publication.

## Gate decisions

| Gate | Decision | Local evidence |
| --- | --- | --- |
| A. Functional correctness | PASS | Full base and MCP-required suites on all four cells. |
| B. Automated quality | PASS | Ruff lint and format, compilation, Actionlint, Bash syntax, and diff checks. |
| C. Compatibility | PASS | Tagged CLI comparison, schema and template tests, cross-interface conformance, and Spawnweb validation. |
| D. Security | PASS | Real junction and symlink cases, unprivileged Linux, stdio canaries, bounds, and dependency advisory review. |
| E. Performance | PASS | Each paired unrestricted median stayed within the established tolerance. |
| F. Developer experience | PASS | Base and extra installs, missing-extra guidance, and both runnable consumers. |
| G. Release engineering | PASS | Local lock, metadata, archive, smoke, and workflow checks. |
| H. Product value | PASS | Independent installed consumers produced entry-point and diagnostic evidence for a FastAPI fixture. |

## Remaining remote checks

Hosted CI and publication remain blocked pending release-owner authorization.
Run the required CI jobs on the exact candidate SHA before authorizing
publication. If publication succeeds, verify the Spawnweb notification
and downstream ingestion for that same release.
