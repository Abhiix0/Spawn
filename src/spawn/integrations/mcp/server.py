"""Optional stdio protocol adapter for an approved repository."""

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from importlib.util import find_spec

from spawn import __version__
from spawn.integrations.mcp import ApprovedRepository, RootAuthorizationError
from spawn.integrations.mcp._projection import encode_response
from spawn.integrations.mcp._schema import EMPTY_OBJECT, output_schema

_TOOLS = {
    "inspect_repository": "Inspect static repository evidence for languages, frameworks, dependencies, and structure.",
    "onboard_repository": "Find static entry points and suggested commands. Commands are neither executed nor verified.",
    "diagnose_repository": "Apply Spawnio's existing static diagnostic rules within their supported coverage.",
}
_INTERNAL_ERROR = "Repository analysis failed."
_ROOT_ERROR = "The approved repository is unavailable or its identity changed."


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(
            2, "spawn-mcp: supply an explicit repository directory with --root PATH.\n"
        )


def _serve(repository: ApprovedRepository) -> None:
    # Limit configuration to a no-op provider and propagator before the SDK
    # imports its OpenTelemetry helpers. Spawnio installs no exporter.
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["OTEL_PROPAGATORS"] = "none"
    os.environ.pop("OTEL_PYTHON_TRACER_PROVIDER", None)
    os.environ.pop("OTEL_PYTHON_CONTEXT", None)
    from opentelemetry.trace import (
        NoOpTracerProvider,
        get_tracer_provider,
        set_tracer_provider,
    )

    provider = NoOpTracerProvider()
    set_tracer_provider(provider)
    if get_tracer_provider() is not provider:
        raise RuntimeError("Unable to disable tracing for stdio.")

    import anyio
    from mcp import types
    from mcp.server import Server, ServerRequestContext
    from mcp.server.stdio import stdio_server

    from spawn.integrations.mcp._stdin import cancellable_stdin

    operations = {name: getattr(repository, name) for name in _TOOLS}

    def tool_error(message: str) -> types.CallToolResult:
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=message)], is_error=True
        )

    async def run() -> None:
        limiter = anyio.CapacityLimiter(1)
        tools = [
            types.Tool(
                name=name,
                description=description,
                input_schema=EMPTY_OBJECT,
                output_schema=output_schema(name),
                annotations=types.ToolAnnotations(
                    read_only_hint=True,
                    destructive_hint=False,
                    idempotent_hint=True,
                    open_world_hint=False,
                ),
            )
            for name, description in _TOOLS.items()
        ]

        async def list_tools(
            context: ServerRequestContext, params: types.PaginatedRequestParams | None
        ) -> types.ListToolsResult:
            return types.ListToolsResult(tools=tools)

        async def call_tool(
            context: ServerRequestContext, params: types.CallToolRequestParams
        ) -> types.CallToolResult:
            operation = operations.get(params.name)
            if operation is None:
                return tool_error("Unknown repository analysis tool.")
            if params.arguments:
                return tool_error(
                    "Repository analysis tools accept only an empty object."
                )
            try:
                limiter.acquire_nowait()
            except anyio.WouldBlock:
                return tool_error(
                    "Repository analysis is busy. Try again after the current call."
                )
            try:
                # The default worker behavior joins on cancellation. Keep
                # admission occupied until the boundary has released its handles.
                response = await anyio.to_thread.run_sync(operation)
                if response["status"] == "failed":
                    message = (
                        _ROOT_ERROR
                        if response["coverage"] == "root_unavailable"
                        else _INTERNAL_ERROR
                    )
                    return tool_error(message)
                encoded = encode_response(response)
                if len(encoded) > 128 * 1024:
                    return tool_error(_INTERNAL_ERROR)
                content = []
                if context.protocol_version < "2026-07-28":
                    content.append(
                        types.TextContent(type="text", text=encoded.decode("utf-8"))
                    )
                return types.CallToolResult(
                    content=content, structured_content=response
                )
            except RootAuthorizationError:
                return tool_error(_ROOT_ERROR)
            except Exception:
                return tool_error(_INTERNAL_ERROR)
            finally:
                limiter.release()

        server = Server(
            "Spawnio",
            version=__version__,
            on_list_tools=list_tools,
            on_call_tool=call_tool,
        )
        with cancellable_stdin() as stdin:
            async with stdio_server(stdin=stdin) as (reader, writer):
                await server.run(reader, writer, server.create_initialization_options())

    anyio.run(run)


def main(argv: Sequence[str] | None = None) -> int:
    parser = _Parser(
        prog="spawn-mcp",
        description="Serve read-only repository analysis over MCP stdio.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--root",
        required=True,
        metavar="PATH",
        help="Explicitly approved repository directory.",
    )
    args = parser.parse_args(argv)
    sdk = find_spec("mcp")
    if sdk is None or sdk.origin is None:
        print(
            'spawn-mcp: install the optional SDK with pip install "spawnio[mcp]".',
            file=sys.stderr,
        )
        return 2

    # The SDK can log malformed wire input. Only adapter-owned messages
    # should reach stderr in this standalone entry point.
    logging.disable(logging.CRITICAL)
    try:
        with ApprovedRepository(args.root) as repository:
            _serve(repository)
    except RootAuthorizationError:
        print("spawn-mcp: cannot authorize the repository root.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except Exception:
        print("spawn-mcp: the stdio server failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
