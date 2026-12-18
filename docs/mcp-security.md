# MCP repository analysis boundary

`spawn.integrations.mcp.ApprovedRepository` is the local, SDK-independent
analysis boundary used by the [stdio MCP adapter](mcp.md). Its constructor is for trusted
application configuration. Each instance approves one explicit repository
directory and exposes three parameterless operations.

| Operation | Projected data |
| --- | --- |
| `inspect_repository()` | Recognized languages and frameworks, dependency names, structure counts, and evidence references |
| `onboard_repository()` | Recognized entry-point targets, command categories and confidence, supported argument lists, configuration paths, and evidence references |
| `diagnose_repository()` | Registered rule IDs, outcomes, coverage, severity, catalog descriptions and recommendations, and evidence references |

Each operation calls `spawn.api` and projects the resulting typed report.
The inspection and onboarding engines may see less in bounded mode than
they do from the ordinary Python API or CLI. The diagnostics engine retains
its own rule and aggregate budgets.

## Approved root and containment

Initialization resolves an explicitly configured root link to its
destination and opens that directory. The boundary retains a handle to
the original object and records its filesystem identity. It opens the
resolved path without following any replacement links at request time,
compares the new handle's identity, and anchors all repository enumeration
and reads to the authenticated handle. It checks the path again before
returning results. A mismatch or unavailable root produces a failed
response without repository data. A root link's former alias is irrelevant
after approval.

On 64-bit x86 and ARM Linux, bounded requests require descriptor-relative
enumeration and the kernel's `openat2` beneath-root resolution. File and
directory opens refuse symlinks and descendant mount crossings. On Windows,
bounded requests require a local drive and stable volume and file IDs.
They use the existing component-by-component handle-relative backend,
refuse reparse points including junctions, and hold handles without
share-delete during access. Windows may also block ancestor renames while
the approval handle remains open. Other filesystems or platforms that cannot
provide the required primitives fail closed. File contents are read only
from regular files with one filesystem link.

## Resource ceilings

| Resource | Default | Accounting |
| --- | ---: | --- |
| Discovery entries | 10,000 | Counts entries returned by enumeration, including skipped ones. A one-entry lookahead detects exhaustion, and Windows enumerates in fixed-size batches. |
| File-read attempts | 4,096 | Counts text and binary attempts including cache hits, failed opens, and Git metadata requests. |
| Aggregate file-read bytes | 128 MiB | Counts bytes read from file streams. Each read reserves its maximum before I/O and refunds unused bytes on success. Cached text costs no additional bytes. At the byte ceiling, the request can stop before proving EOF. |
| Serialized response | 128 KiB | Counts actual UTF-8 bytes of compact JSON for the response object. Transport envelopes and client re-encoding have their own overhead. |

The engines keep their existing per-file limits. Bounded requests also
limit reads from Git's local exclude rules, ignore file, and index through
the same accounting. The request budget spans discovery, text-cache scopes,
and every analyzer and rule. Each request starts with a fresh budget.
Requests run serially in the process. These ceilings do not guarantee a
wall-clock duration or a stable snapshot of a checkout that is being edited.
Trusted callers can lower the defaults with `AnalysisLimits`. The response
ceiling has a 384-byte minimum to reserve room for the response envelope.
Relative paths may contain up to 64 components and 4,095 filesystem-encoded
bytes. This bounds path processing and Windows ancestor handles even for
deep trees.

## Response schema 1.0

Responses are JSON-compatible objects with stable field order and no
timestamps. The envelope uses the following fields.

| Field | Meaning |
| --- | --- |
| `schema_version` | Projection schema version, currently `"1.0"` |
| `operation` | One of the three registered operation names |
| `report_schema_version` | Existing engine report schema or `null` when analysis returns no report |
| `status` | `complete`, `partial`, or `failed` |
| `coverage` | Diagnostics coverage when available, a fixed failure code on failure, or `null` |
| `resource_limit` | `discovery_entries`, `path_complexity`, `file_read_attempts`, `file_read_bytes`, `per_file_bytes`, `diagnostics_engine`, or `null` |
| `omitted` | Eligible records, evidence, or command data were withheld |
| `truncated` | Whole records were omitted to fit the serialized byte ceiling |
| `results` | Operation-specific arrays of projected records, or an empty object when analysis returns no report |

Exhausting an outer limit ends analysis and returns a partial response with
the limit named. Oversized files and engine-local limits can leave usable
partial results. Diagnostics can report confirmed issues even when some
rules could not conclude. A lookup or identity failure uses
`root_unavailable`. An analysis failure uses `analysis_failed`.
Unexpected exception messages and tracebacks are excluded.

Truncation affects the response independently of analysis status. A
complete analysis with a truncated response may have additional findings.
Evidence records mark missing references with `evidence_omitted`, and
command records mark withheld suggestions with `suggestion_omitted`.
References on diagnostics outcomes describe rule scope. Each finding has
its own evidence. Outcomes retain the number of confirmed findings even
when some finding records are omitted.

## Data handling and limitations

Projections allowlist fields and validate names, paths, targets, and command
arguments in context. They exclude absolute paths, raw source and snippets,
dependency URLs and specifications, recorded project metadata, environment
values, and untrusted diagnostic messages. Each record can carry up to eight
screened relative evidence references. Diagnostics can also include typed
line or key selectors.
The boundary refuses reads
from recognized sensitive paths, with fixed exceptions for the bounded Git
metadata used by discovery. Command suggestions are static, inert argument
lists and can include commands that change state if a caller runs them.
The integration never executes them.

Repository-derived identifiers, paths, and arguments remain untrusted data.
Recognized token and credential patterns are screened, but arbitrary
secrets embedded in otherwise valid identifiers cannot be identified
reliably. A client should treat returned data as data, including when it
contains instructions or resembles a command. Use a trusted local
filesystem and root configuration. The boundary does not defend against
privileged changes to the kernel or filesystem provider, and it does not
prevent writers from changing the contents of an approved file.

Analysis opens local filesystem resources without running repository code,
starting subprocesses, querying the network, or changing repository files.
An MCP client may log, retain, upload, or otherwise forward returned
information. Local analysis alone cannot constrain that client behavior.
