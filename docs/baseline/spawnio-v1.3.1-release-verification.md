# Spawnio v1.3.1 release verification

## Source identity

- Branch `v131`. The working tree was clean at entry to the evidence refresh.
- Reviewed candidate and artifact source `9b1fbe349b486f88338945c279642184322271e1`
  (PR #124, version 1.3.1).
- Earlier S04 candidate `8d3eca61a823490ac5ece01feee6dff4cff1f5c7`.
  The historical local matrix, template verification and benchmarks below
  apply to that candidate.
- Published v1.3.0 source `cf6dd6393c10830851bb2fac55cb522679ef51a3`. The published wheel used for comparison had SHA-256 `fbd905059b9b5a2bdfd91431b61f1d841d0b5ef299e502503f31976b4f6a6ba7`.
- The maintenance baseline before S00 was `4ddb636b71c7098a1f1f605725e96f1f770a55d2`. The preceding changes from the release tag included branding, website synchronization and CI maintenance. S00 was `3858dc5761841a9e7a642082a2f707c30a21dc1e`.
- S01 Doctor integrity `24decb0d05bc4bf4fd7d4b8104def99a9ea431f0`.
- S02 creation reliability `4aa4c9f87a9f22572a6a5b0c86fab78aadcfb847`.
- S03 diagnostics contract `4066d0b2d26b7fbf090bbe127ae16b817fcb0902`. This was HEAD at S04 entry.
- The package entered S04 at 1.3.0. The tested release matrix targets CPython 3.12 and 3.13. The package metadata requires Python 3.12 or later.

## PR #124 review verification

The diff between the two candidates contains one commit and six changed
files. The review corrections were limited to these areas:

- Create configuration selection moved to a private helper. The existing
  configuration-file priority, explicit and default uv choices, template
  applicability checks, cancellation, generation, and publishing flow were
  preserved.
- Doctor recognizes pytest and Ruff declared in optional dependency groups.
  The shared lookup retains runtime and development dependency sources.
  Health checks count declarations and omit redundant fix recommendations.
  Generated CI continues to require explicit installation for optional tools.
- Interactive Create tests mock Questionary at the prompt boundary. They
  exercise the real wrappers, explicit and default uv choices, cancellation,
  and the early guard for inapplicable interactive flags.

### Local source verification

Locked Windows CPython 3.12.13 ran the review-focused suite with **406 passed,
0 failed, 8 skipped** and one full suite with **2,522 passed, 0 failed,
48 skipped**. Skips were for platform requirements or unavailable symbolic-link
privileges. Ruff lint, Ruff formatting, and `git diff --check` passed.

### Hosted checks for the reviewed SHA

GitHub's API reported PR #124 open with head
`9b1fbe349b486f88338945c279642184322271e1` and merge state `clean`.
The check runs attached to that SHA showed:

- Windows and Ubuntu on Python 3.12 and 3.13, integration, and package smoke
  passed. The website contract step passed on Ubuntu 3.12, the cell that
  runs it. [CI run](https://github.com/Abhiix0/Spawn/actions/runs/48329557085)
- Coverage & Format passed. [PR Check run](https://github.com/Abhiix0/Spawn/actions/runs/48329556969)
- CodeRabbit was skipped. The separate PR Label workflow ended in
  `startup_failure` and exposed no jobs through the API.
  [PR checks](https://github.com/Abhiix0/Spawn/pull/124/checks) ·
  [PR Label run](https://github.com/Abhiix0/Spawn/actions/runs/48329557388)

### Rebuilt distributions and provenance

The distributions were built offline with `uv build --python 3.12` from a Git
archive whose embedded source SHA was verified as
`9b1fbe349b486f88338945c279642184322271e1`. The review evidence
document has a separate documentation-only commit. The checksums identify
the artifact source SHA above, including that commit's packaged documentation.

| File | SHA-256 |
| --- | --- |
| `spawnio-1.3.1-py3-none-any.whl` | `9b3cc50930adbca3ce3d3242ebb141ec201b16aa146fe6c214cbe6b936b32d83` |
| `spawnio-1.3.1.tar.gz` | `a5cb441de6f9e128e78757fe633276c8ba31b1dc7e995099d738ec04c01e9bbe` |

The archives passed metadata, entry-point, license, dependency and resource
checks. Local outputs and `SHA256SUMS` are under
`dist/v1.3.1/9b1fbe349b48/`.

### Installed-wheel smoke verification

An isolated Windows CPython 3.12.13 environment installed the rebuilt wheel.
Outside the checkout, it reported version 1.3.1 and passed **17 smoke checks**.
The checks exercised help for all six registered commands, JSON configuration
precedence, CLI applicability checks, and dry-run safety. Actual Argparse
projects were created with default uv, explicit uv, and `--no-uv`. The first
two created uv environments and lockfiles. The last wrote the pip manifest.
Interactive dry runs supplied answers at the Questionary boundary and
exercised the real prompt wrappers for all three uv choices. Doctor recognized
optional pytest and Ruff declarations in an environment without either tool,
ignored malformed and similarly named requirements, and left the fixture
untouched during its dry run.

The release notes still describe the verified public behavior.

## External audit register

| ID and reported issue | Reproduction and cause | Classification and correction | Executed evidence and limits |
| --- | --- | --- | --- |
| B1 Doctor can corrupt valid TOML | Reproduced duplicate Mypy settings with an inline table. Textual header detection also mishandled dotted and quoted keys and apparent headers in comments. | FIXED. Parse the original and candidate, check existing values, append without rewriting, and refuse layouts that cannot be extended safely. | `test_project_files.py`, `test_doctor_fix.py`, and installed CLI inline, dotted, quoted, sealed and malformed fixtures. Sealed layouts need manual edits. |
| B2 Doctor alters line endings | Text I/O normalized some existing bytes, including nonuniform newlines. | FIXED. Append bytes using the last newline sequence, or LF when there is no existing sequence. | Helpers compared original raw prefixes for LF, CRLF, mixed, no trailing newline and Unicode. Installed CLI checked CRLF, original bytes and exact repeatability. |
| B3 Doctor adds Python tooling to a Node repository | Reproduced Python tests and hooks for Node projects. Checks and fix planning previously treated Python tooling as universal. | FIXED. Gate Python actions on readable, valid metadata with a named `[project]` table. | `test_doctor.py` and `test_doctor_fix.py` cover Node, Python, mixed, empty, ambiguous and malformed projects. Independent Node and mixed fixtures checked the result. Projects with other Python layouts can set up tooling manually. |
| B4 Incomplete Diagnose analysis exits 9 without `--fail-on` | Reproduced against v1.3.0. Incomplete analysis outranks the optional severity threshold. | INTENTIONAL BEHAVIOR. The command help and documentation now describe the precedence. | `test_diagnose_cli.py` and independent partial reports with findings reproduced exit 9 without a threshold and with warning or error thresholds. |
| B5 `--no-uv` loses dependency metadata and shows uv setup | Reproduced missing manifests and uv-centric documentation. Metadata generation was coupled to uv initialization. | FIXED. Use the same dependency declarations in a static manifest and document pip 25.1 or later with standard dependency groups. | `test_generator.py`, `test_templates.py`, and independent installed CLI creation fixtures. Installation availability still depends on dependency indexes and the platform. |
| B6 Discovery coverage can be complete when the report cannot certify a clean result | Reproduced complete discovery with a rule evaluation failure. All-not-applicable reports also have no findings and `is_clean=false`. | DOCUMENTATION CORRECTED. Preserve schema 1.0. Clarify the renderer and document coverage, status, outcomes and the clean result separately. | `test_diagnostics.py`, `test_diagnose_cli.py`, published-wheel comparison and independent partial/all-not-applicable fixtures. The five rule scopes remain bounded. |
| B7 Excessively long project names reach OS errors | Reproduced raw filesystem errors with hundreds of characters. Name validation did not constrain component length. | FIXED. Enforce the documented 128-character limit and portable name rules before creating files. Preserve exit 3 for destination/filesystem failures. | `test_create_flags.py` and independent long, non-ASCII, reserved, separator, whitespace and trailing-dot inputs. Parent paths remain subject to the host filesystem. |
| B8 Irrelevant template flags are accepted | Reproduced cross-template framework, provider, CLI and data options being ignored. The shared planner lacked applicability checks for explicit input. | FIXED. Validate explicit inputs from flags and config with the shared template planner. | `test_create_flags.py`, `test_noninteractive.py`, `test_config_strict_validation.py`, and independent rejection checks. Interactive defaults retain their existing behavior. |
| B9 Data type display names work while slugs fail | Reproduced label-only parsing. | FIXED. Accept the registry’s four documented slugs and retain all display labels as compatibility aliases. | Unit tests and independent equivalent generation for `data-analysis`, `dashboard`, `etl-pipeline` and `machine-learning`. |
| B10 A generated pytest suite may lack pytest | Reproduced for FastAPI, Flask and MCP. The CLI already declared pytest on its uv path. Django defaults to its built-in runner. | FIXED. Declare pytest where generated tests require it and preserve optional development tooling. Django uses its built-in runner by default. | `test_templates.py` and independent assertions for backend, MCP and CLI manifests. Runtime smoke results are tracked separately. |
| B11 Create returns different validation and conflict exit statuses | Reproduced deliberate separation in v1.3.0. | INTENTIONAL BEHAVIOR. Validation returns 1 and filesystem failures or existing destinations return 3. | `test_create_flags.py` and independent installed CLI validation and existing-destination checks. |

## Security and deferred scope

During S04, real Windows and Linux fixtures showed that replacing a manifest
could discard an explicit ACL. The replacement now refuses edits when the
staged file cannot preserve access permissions. The Windows test creates a
protected discretionary ACL. The Linux test creates a named POSIX ACL. Both
check original bytes, ACL equality and staging cleanup.

Path containment, staging, file identity and byte checks reduce concurrent
overwrite risk. The final interval between validation and replacement is not
an atomic compare-and-swap against arbitrary external writers.

Broader console-script resolution, additional Django entry-point layouts,
nested package discovery and execution of recommended development commands are
deferred. Inspect, Onboard and Diagnose perform local static analysis and
abstain when input or support is insufficient. An explicitly selected linked
root is resolved. Descendant links and junctions are subject to containment.

## Historical S04 installed-package and template verification

Separate clean Windows Python 3.12.13 environments installed the wheel and
source distribution. Each passed 64 independent checks outside the checkout.
The checks invoked all six public commands, covered the audit fixtures and
compared repository bytes before and after read-only commands, dry runs,
Doctor writes, rejected creates and destination conflicts. A disposable
secret marker and source-code execution marker remained absent from
diagnostic output and filesystem side effects. A held Windows file handle
forced a real replace failure while preserving the original bytes.

The installed wheel generated 40 registry variants in each mode, 80 projects
total, across Agent, Automation, Backend API, Chatbot, CLI, Data, MCP and
RAG. For all 80 it checked dependency declarations, TOML parsing, README and
CI instructions, Python compilation and existing-destination protection.
An instrumented uv subprocess verified call arguments in uv mode and zero
uv calls in pip mode. This was static verification of the full registry.

Thirteen clean installations across all eight families ran 34 generated
tests on Windows Python 3.12.13. The documented pip dependency-group
command was used for FastAPI, Argparse CLI and Automation. A second Argparse
CLI project used real uv during creation. Flask, both Django test selections,
MCP with and without the pytest selection, the OpenAI SDK chatbot, the OpenAI
Agents template, RAG and ETL installed the same declared groups with
`uv pip install --group runtime --group dev`. Django's default ran
`manage.py test`. The other twelve ran pytest. FastAPI emitted one upstream
Starlette TestClient deprecation warning. The tests exercised generated
test entry points without starting servers or calling third-party APIs.

## Historical S04 local platform matrix

The Windows cells used uv-managed CPython and Git Bash. The Linux cells
used Debian Bookworm CPython containers and the system Bash. The suite used
pytest 9.2.0 and Ruff 0.15.16. The verification sequence was:

```sh
uv lock --check --python <selected-python>
uv sync --frozen --all-groups --python <selected-python>
python -m pytest -q -rs --tb=short
ruff check .
ruff format --check .
python -m compileall -q src tests tools
python tools/evaluate_diagnostics.py
python tools/export_web_contract.py --source-only
```

The contract was exported twice, compared byte for byte to the source
snapshot and validated with JSON Schema Draft 2020-12 using jsonschema 4.26.0.
Windows repeated the destination, inspection, Diagnose and Doctor junction
cases explicitly. Linux repeated the diagnostics and inspection security
and permission cases and the Doctor containment cases as `nobody`.

| System | Actual CPython | Passed | Failed | Skipped | Additional security pass |
| --- | --- | ---: | ---: | ---: | --- |
| Windows | 3.12.13 | 2,506 | 0 | 48 | 12 junction cases passed |
| Windows | 3.13.13 | 2,506 | 0 | 48 | 12 junction cases passed |
| Linux | 3.12.16 | 2,543 | 0 | 11 | 353 passed, 4 Windows-only skips as `nobody` |
| Linux | 3.13.18 | 2,543 | 0 | 11 | 353 passed, 4 Windows-only skips as `nobody` |

The full Windows runs skipped POSIX-only cases and NTFS symbolic links
requiring privileges unavailable locally. Junctions and the protected
Windows ACL test ran. The full Linux runs skipped nine Windows-only cases
and two checks needing an unprivileged user. The unprivileged run executed
those two checks and the named POSIX ACL regression. Bash notification
coverage ran on both systems.

Ruff lint and formatting (184 files), frozen sync, lockfile checks and
compilation passed in all four cells. The diagnostics evaluation reported ten
fixtures with no failures and zero false positives or false negatives for
each of the five rules. Each cell produced the same deterministic, valid
website contract. For Linux downloads that timed out, the exact Ruff wheel
was verified against the lock and the compatible schema validator wheel
against the registry digest before use.

## Historical S04 performance comparison

The published wheel and candidate ran in the same locked Windows CPython
3.12.13 environment. Each command had a warmup and five alternating paired
runs on fresh equivalent fixtures. Wall-clock values include CLI startup.
Every median remained within the repository tolerance of 20% or 50 ms,
whichever was larger.

| Command | v1.3.0 median | v1.3.1 median | Change |
| --- | ---: | ---: | ---: |
| Create, no uv | 1.436 s | 1.468 s | +32 ms |
| Doctor | 1.453 s | 1.533 s | +80 ms |
| Inspect | 1.555 s | 1.567 s | +13 ms |
| Onboard | 1.435 s | 1.632 s | +197 ms |
| Diagnose | 1.582 s | 1.732 s | +150 ms |
| Doctor fix | 1.672 s | 1.491 s | −181 ms |

## Historical S04 packaging and release workflow

The version bump updates project metadata, its fallback, the lock entry,
live README examples, the changelog, release notes and the generated source
contract. Locked dependencies and the website schema are unchanged.

Archive inspection verifies the advertised Python requirement, the three
existing runtime dependencies, the console entry point, README metadata,
license and template sources. The wheel includes the diagnostic rule
catalog and the source distribution includes the release documentation.
The build output includes a SHA-256 checksum file.

The existing publishing workflow tests the release commit on its required
Windows/Linux and Python 3.12/3.13 matrix before using trusted PyPI
publishing. Spawnweb synchronization remains downstream of publication.
Neither workflow was triggered during local verification. `actionlint`
was unavailable locally.

## Remaining release gates and limitations

Publication requires the publishing workflow's checks against the actual
release commit. Checks on the later documentation commit, final tag
provenance, and release-triggered publishing and Spawnweb synchronization are
outside the observed evidence above. Privileged Windows symbolic-link cases
remain unverified on this workstation. The historical S04 Linux symbolic-link
checks and native Windows junction tests passed.
