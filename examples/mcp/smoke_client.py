"""Call all three tools on an installed Spawnio stdio server."""

import argparse
import asyncio
from pathlib import Path
import sys

from mcp import Client, StdioServerParameters

TOOLS = ("inspect_repository", "onboard_repository", "diagnose_repository")


async def smoke(executable: Path, root: Path) -> int:
    server = StdioServerParameters(
        command=str(executable), args=["--root", str(root.absolute())]
    )
    failed = partial = False
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        if {tool.name for tool in tools} != set(TOOLS) or len(tools) != len(TOOLS):
            print("Unexpected Spawnio tool list.", file=sys.stderr)
            return 1
        print(f"Tools: {', '.join(TOOLS)}")
        for name in TOOLS:
            result = await client.call_tool(name, {})
            report = result.structured_content
            if (
                result.is_error
                or report is None
                or report.get("schema_version") != "1.0"
                or report.get("operation") != name
                or report.get("status") not in {"complete", "partial"}
            ):
                print(f"{name} failed.", file=sys.stderr)
                failed = True
                continue
            partial |= report["status"] == "partial"
            print(
                f"{name} {report['status']} | coverage {report['coverage']} "
                f"| limit {report['resource_limit']} | truncated {report['truncated']}"
            )
    if failed:
        return 1
    return 2 if partial else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Explicit repository directory.")
    parser.add_argument(
        "--executable",
        required=True,
        type=Path,
        help="Absolute path to installed spawn-mcp.",
    )
    args = parser.parse_args()
    if not args.root or not args.executable.is_absolute():
        parser.error("Supply an explicit --root and an absolute --executable.")
    try:
        return asyncio.run(smoke(args.executable, Path(args.root)))
    except Exception:
        print("Spawnio MCP connection or tool call failed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
