"""Official SDK client connected to a real Spawnio subprocess."""

from contextlib import asynccontextmanager
import os
import sys


def snapshot_repository(root):
    return {
        p.relative_to(root): p.read_bytes() if p.is_file() else None
        for p in root.rglob("*")
    }


def server_command(root, *, child=None):
    if child is None and (installed := os.environ.get("SPAWN_MCP_TEST_EXECUTABLE")):
        return installed, ["--root", str(root)]
    args = [str(child)] if child else ["-m", "spawn.integrations.mcp.server"]
    return sys.executable, [*args, "--root", str(root)]


@asynccontextmanager
async def connect_mcp(sdk, root, *, mode="auto", child=None):
    command, args = server_command(root, child=child)
    env = {
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:9",
        "OTEL_TRACES_EXPORTER": "otlp",
        "OTEL_SDK_DISABLED": "false",
        "OTEL_PYTHON_TRACER_PROVIDER": "invalid-provider-canary",
        "OTEL_PYTHON_CONTEXT": "invalid-context-canary",
        "PYTHONUTF8": "1",
    }
    with (root.parent / "mcp-stderr").open("w+", encoding="utf-8") as log:
        params = sdk.StdioServerParameters(
            command=command, args=args, env=env, cwd=root.parent
        )
        async with sdk.Client(
            sdk.stdio_client(params, errlog=log), mode=mode, read_timeout_seconds=25
        ) as client:
            yield client
        log.seek(0)
        assert log.read() == ""
