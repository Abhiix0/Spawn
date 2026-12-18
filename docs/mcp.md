# Spawnio MCP

Spawnio exposes static inspection, onboarding, and diagnostics over local
MCP stdio. Every server process authorizes one explicitly configured repository.
The tools read files and return filtered evidence. Suggested commands are
inert data, and diagnostic coverage is limited to the existing rules.

## Install and start

After v1.4.0 is published, install Spawnio with its optional MCP extra. Before
publication, use the development checkout instructions below or install the
candidate wheel with its `mcp` extra.

```sh
python -m pip install "spawnio[mcp]"
# Or install it as a uv tool
uv tool install "spawnio[mcp]"
```

To try it from the development checkout, use
`uv run --locked --extra mcp spawn-mcp --root /absolute/path/to/repository`.
In an installed environment, start the server with
`spawn-mcp --root /absolute/path/to/repository`. The root is required.

A generic host configuration can use an absolute path to the installed
executable and separate entries for each argument.

```json
{
  "mcpServers": {
    "spawnio": {
      "command": "/absolute/path/to/venv/bin/spawn-mcp",
      "args": ["--root", "/absolute/path/to/repository"]
    }
  }
}
```

On Windows use the absolute path to `Scripts\spawn-mcp.exe` and escape
backslashes in JSON. Hosts launch the executable as a subprocess and exchange
MCP messages over its standard streams. Configuration keys can vary by host.

## Tools and results

All three tools accept an empty object. The read-only, non-destructive, and
idempotent annotations describe these tools. The approved-root boundary
enforces the actual permissions and limits.

| Tool | Purpose |
| --- | --- |
| `inspect_repository` | Inspect static language, framework, dependency, and structure evidence. |
| `onboard_repository` | Find entry points, configuration files, and unverified command suggestions. |
| `diagnose_repository` | Report outcomes and confirmed findings from the implemented static rules. |

For example, hitting the discovery ceiling produces this structured result.

```json
{
  "schema_version": "1.0",
  "operation": "diagnose_repository",
  "report_schema_version": null,
  "status": "partial",
  "coverage": null,
  "resource_limit": "discovery_entries",
  "omitted": false,
  "truncated": false,
  "results": {}
}
```

Partial results can contain confirmed findings. `omitted` indicates that
eligible response content was withheld. `truncated` specifically indicates
that whole records were left out to meet the response ceiling. An unavailable
approved root, an internal failure, or an invalid tool call produces a tool
error. Concurrent analysis requests receive a busy tool error while work is
in progress.

The compact UTF-8 projection is limited to 128 KiB. The total protocol
message also includes JSON-RPC framing and may be larger. The 2026-07-28
protocol receives the projection in structured content. Handshake-era
connections also receive a safe JSON text representation for compatibility.
In that case the message carries two representations, with JSON escaping
in the text one.

## Troubleshooting and scope

- For a missing-SDK error, install the extra in the environment that owns
  the configured executable. `spawn-mcp --help` works in the base installation.
- For authorization errors, confirm the explicit path is a readable directory
  on a supported local filesystem. Restart with the desired root if the
  original directory was replaced.
- For connection errors, check the executable path, argument list, stderr,
  and that the host is configured for stdio. Leave stdout available for
  protocol messages.

The supported containment backends are Windows local drives with stable
file identities and x86-64 or ARM64 Linux with the required `openat2`
support. See [the security guide](mcp-security.md) for filesystem constraints,
limits, and the projection schema. Shutdown joins active analysis before
releasing the approved root. Resource ceilings do not guarantee a wall-clock
duration.

The adapter configures a no-op OpenTelemetry tracer and disables trace
propagation. It installs no exporter. Analysis stays local to the server
process. Hosts can log or transmit returned data to external providers.
Repository-derived paths, identifiers, and suggestions remain untrusted.

## Smoke client

The [smoke client](../examples/mcp/smoke_client.py) uses the official SDK
locked to MCP 2.3.0 in this checkout. From an environment with the MCP extra
installed, run it with the absolute path to the installed executable.

```sh
python examples/mcp/smoke_client.py --executable /absolute/path/to/spawn-mcp --root /absolute/path/to/repository
```

It checks the tool list, calls each tool with an empty object, and prints
analysis status and limit information. It exits 2 for a partial result and
1 for a connection or tool failure. The connection closes after the calls.
See [consumer integrations](consumer-integrations.md) for the other interfaces.

## Development verification

```sh
# Set SPAWN_REQUIRE_MCP=1 in the test environment to require the extra.
uv run --locked --extra mcp pytest tests/test_mcp_server.py
```

Protocol tests exercise the official MCP client and a server subprocess.
The base test suite skips cases that need the SDK when the extra is absent.
