"""Exercise Spawnio over real MCP SDK subprocess connections."""

import asyncio
from contextlib import asynccontextmanager
from importlib.machinery import ModuleSpec
from importlib.util import find_spec
import json
import os
import signal
import subprocess
import sys

import pytest

from spawn.integrations.mcp import server

NAMES = ("inspect_repository", "onboard_repository", "diagnose_repository")


@pytest.fixture
def sdk():
    installed = find_spec("mcp")
    if installed is None or installed.origin is None:
        if os.environ.get("SPAWN_REQUIRE_MCP") == "1":
            pytest.fail("MCP verification requires the mcp extra.")
        pytest.skip("Install the mcp extra to run real protocol tests.")
    import mcp

    return mcp


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname="example"\ndependencies=["flask @ https://user:password-canary@example.invalid/x?token=query-canary"]\n'
        '[tool.pytest.ini_options]\ntestpaths=["tests"]\n',
        encoding="utf-8",
    )
    (root / "tests").mkdir()
    (root / ".env").write_text("TOKEN=environment-canary\n", encoding="utf-8")
    (root / "app.py").write_text(
        "from flask import Flask\napp = Flask(__name__)\n"
        f'open({str(root / "executed")!r}, "w").close()\n',
        encoding="utf-8",
    )
    return root


def _snapshot(root):
    return {
        p.relative_to(root): p.read_bytes() if p.is_file() else None
        for p in root.rglob("*")
    }


def _command(root, *, child=None):
    if child is None and (installed := os.environ.get("SPAWN_MCP_TEST_EXECUTABLE")):
        return installed, ["--root", str(root)]
    args = [str(child)] if child else ["-m", "spawn.integrations.mcp.server"]
    return sys.executable, [*args, "--root", str(root)]


@asynccontextmanager
async def _client(sdk, root, *, mode="auto", child=None):
    command, args = _command(root, child=child)
    env = {
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:9",
        "OTEL_TRACES_EXPORTER": "otlp",
        "OTEL_SDK_DISABLED": "false",
        "OTEL_PYTHON_TRACER_PROVIDER": "invalid-provider-canary",
        "OTEL_PYTHON_CONTEXT": "invalid-context-canary",
        "PYTHONUTF8": "1",
    }
    stderr = root.parent / "mcp-stderr"
    with stderr.open("w+", encoding="utf-8") as log:
        params = sdk.StdioServerParameters(
            command=command, args=args, env=env, cwd=root.parent
        )
        async with sdk.Client(
            sdk.stdio_client(params, errlog=log), mode=mode, read_timeout_seconds=25
        ) as client:
            yield client
        log.seek(0)
        assert log.read() == ""


@pytest.mark.parametrize(
    "mode,revision", [("auto", "2026-07-28"), ("legacy", "2025-11-25")]
)
def test_real_tools_and_safe_projections(sdk, repo, mode, revision, caplog):
    before = _snapshot(repo)

    async def exercise():
        async with _client(sdk, repo, mode=mode) as client:
            assert client.protocol_version == revision
            assert client.session.server_capabilities.resources is None
            assert client.session.server_capabilities.prompts is None
            tools = (await client.list_tools()).tools
            assert [tool.name for tool in tools] == list(NAMES)
            first = {}
            for tool in tools:
                assert tool.input_schema["additionalProperties"] is False
                assert tool.input_schema["properties"] == {}
                assert tool.annotations.read_only_hint
                assert tool.annotations.idempotent_hint
                assert tool.annotations.destructive_hint is False
                assert (
                    tool.output_schema["properties"]["operation"]["const"] == tool.name
                )
                result = await client.call_tool(tool.name, {})
                assert not result.is_error
                projection = result.structured_content
                assert projection["operation"] == tool.name
                assert projection["schema_version"] == "1.0"
                assert projection["status"] == "complete"
                if tool.name == NAMES[0]:
                    assert "app.py" in json.dumps(projection)
                first[tool.name] = projection
                wire = result.model_dump_json(by_alias=True)
                for canary in (
                    "password-canary",
                    "query-canary",
                    "environment-canary",
                    "example.invalid",
                ):
                    assert canary not in wire
                if mode == "legacy":
                    assert json.loads(result.content[0].text) == projection
                else:
                    assert result.content == []

            for args in (
                {"path": str(repo.parent)},
                {"root": "../other"},
                {"key": "argument-canary"},
            ):
                result = await client.call_tool(NAMES[0], args)
                assert result.is_error and result.structured_content is None
                assert "argument-canary" not in result.content[0].text
                assert str(repo.parent) not in result.content[0].text
            result = await client.call_tool("unknown-tool-canary", {})
            assert (
                result.is_error and "unknown-tool-canary" not in result.content[0].text
            )
            assert (await client.call_tool(NAMES[0], {})).structured_content == first[
                NAMES[0]
            ]

    asyncio.run(exercise())
    assert _snapshot(repo) == before
    assert not (repo / "executed").exists()
    assert "Failed to parse JSONRPC message from server" not in caplog.text


def test_root_substitution_is_a_recoverable_tool_error(sdk, repo):
    async def exercise():
        async with _client(sdk, repo) as client:
            assert len((await client.list_tools()).tools) == 3
            repo.rename(repo.with_name("displaced"))
            repo.mkdir()
            (repo / "outside-canary.py").write_text("import django\n", encoding="utf-8")
            for name in NAMES:
                result = await client.call_tool(name, {})
                assert result.is_error and result.structured_content is None
                assert "outside-canary" not in result.content[0].text
            assert len((await client.list_tools()).tools) == 3

    asyncio.run(exercise())


def test_partial_and_truncated_analysis(sdk, repo):
    manifest = repo / "pyproject.toml"
    manifest.write_text(
        '[project]\nname="example"\ndependencies=['
        + ",".join(f'"dependency-{i:04d}"' for i in range(1300))
        + ']\n[tool.pytest.ini_options]\ntestpaths=["absent"]\n',
        encoding="utf-8",
    )
    (repo / "Makefile").write_text("test:\n\tpytest -c $(CONFIG)\n", encoding="utf-8")

    async def exercise():
        async with _client(sdk, repo) as client:
            await client.list_tools()
            report = (
                await client.call_tool("diagnose_repository", {})
            ).structured_content
            assert report["status"] == "partial"
            assert report["results"]["findings"]
            inspection = (
                await client.call_tool("inspect_repository", {})
            ).structured_content
            assert inspection["status"] == "complete"
            assert inspection["omitted"] and inspection["truncated"]
            assert (
                len(
                    json.dumps(
                        inspection, ensure_ascii=False, separators=(",", ":")
                    ).encode()
                )
                <= 128 * 1024
            )

    asyncio.run(exercise())


def test_repeated_limited_calls_and_network_guard(sdk, repo):
    # A child-process audit hook inspects actual socket calls. On Windows the
    # asyncio event loop constructs its own loopback wake-up socket pair.
    child = repo.parent / "guarded-server.py"
    exited = repo.parent / "clean-exit"
    child.write_text(
        """
import os
from pathlib import Path
import sys

def guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind"}:
        if not (os.name == "nt" and sys._getframe(1).f_code.co_name in {"socketpair", "_fallback_socketpair"}):
            raise SystemExit("Unexpected network activity")
    if event in {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"}:
        raise SystemExit("Unexpected repository execution")

sys.addaudithook(guard)
from spawn.integrations.mcp import ApprovedRepository, AnalysisLimits
from spawn.integrations.mcp import server
repositories = []
def approve(path):
    repository = ApprovedRepository(path, limits=AnalysisLimits(discovery_entries=4))
    repositories.append(repository)
    return repository
server.ApprovedRepository = approve
code = server.main()
assert repositories[0].inspect_repository()["coverage"] == "root_unavailable"
"""
        + f"Path({str(exited)!r}).write_text(str(code), encoding='utf-8')\n"
        "raise SystemExit(code)\n",
        encoding="utf-8",
    )

    async def exercise():
        async with _client(sdk, repo, child=child) as client:
            await client.list_tools()
            for _ in range(2):
                response = (await client.call_tool(NAMES[0], {})).structured_content
                assert response["status"] == "complete"
            overflow = repo / "overflow"
            overflow.touch()
            response = (await client.call_tool(NAMES[0], {})).structured_content
            assert response["resource_limit"] == "discovery_entries"
            assert response["status"] == "partial"
            overflow.unlink()
            assert (await client.call_tool(NAMES[0], {})).structured_content[
                "status"
            ] == "complete"
            assert len((await client.list_tools()).tools) == 3

    asyncio.run(exercise())
    assert exited.read_text(encoding="utf-8") == "0"
    repo.rename(repo.with_name("released"))


def test_concurrent_call_is_refused_and_internal_failure_is_safe(sdk, repo):
    child = repo.parent / "slow-server.py"
    child.write_text(
        """
from pathlib import Path
import time
from spawn.integrations.mcp import ApprovedRepository
from spawn.integrations.mcp import server

class ControlledRepository(ApprovedRepository):
    def inspect_repository(self):
        Path("entered").touch()
        deadline = time.monotonic() + 15
        while not Path("released").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        return super().inspect_repository()

    def diagnose_repository(self):
        raise RuntimeError("internal-private-canary")

server.ApprovedRepository = ControlledRepository
raise SystemExit(server.main())
""",
        encoding="utf-8",
    )

    async def exercise():
        async with _client(sdk, repo, child=child) as client:
            await client.list_tools()
            task = asyncio.create_task(client.call_tool(NAMES[0], {}))
            try:
                async with asyncio.timeout(12):
                    while not (repo.parent / "entered").exists():
                        await asyncio.sleep(0.01)
                busy = await client.call_tool(NAMES[1], {})
                assert busy.is_error and "busy" in busy.content[0].text
            finally:
                (repo.parent / "released").touch()
            assert not (await task).is_error
            failure = await client.call_tool(NAMES[2], {})
            assert (
                failure.is_error
                and failure.content[0].text == "Repository analysis failed."
            )
            assert not (await client.call_tool(NAMES[1], {})).is_error

    asyncio.run(exercise())


def test_startup_has_safe_stderr_and_no_protocol_output(sdk, repo):
    command, args = _command(repo / "private-root-canary")
    result = subprocess.run(
        [command, *args], input=b"", capture_output=True, check=False, timeout=30
    )
    assert result.returncode != 0 and result.stdout == b""
    assert b"cannot authorize" in result.stderr
    assert b"private-root-canary" not in result.stderr

    command, args = _command(repo)
    result = subprocess.run(
        [command, *args], input=b"", capture_output=True, check=False, timeout=30
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")


@pytest.mark.parametrize("spec", [None, ModuleSpec("mcp", loader=None)])
def test_missing_extra_and_cli_validation(monkeypatch, repo, capsys, spec):
    monkeypatch.setattr(server, "find_spec", lambda name: spec)
    assert server.main(["--root", str(repo)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and 'pip install "spawnio[mcp]"' in captured.err
    for args in ([], ["--root", str(repo), "--host", "private-canary"]):
        with pytest.raises(SystemExit, match="2"):
            server.main(args)
        captured = capsys.readouterr()
        assert captured.out == "" and "private-canary" not in captured.err
    with pytest.raises(SystemExit, match="0"):
        server.main(["--help"])
    assert "--root PATH" in capsys.readouterr().out


@pytest.mark.skipif(os.name != "posix", reason="requires a subprocess POSIX SIGINT")
def test_sigint_releases_server_while_client_is_connected(sdk, repo):
    child = repo.parent / "signal-server.py"
    child.write_text(
        "import os\nfrom pathlib import Path\n"
        "from spawn.integrations.mcp.server import main\n"
        'Path("server-pid").write_text(str(os.getpid()), encoding="utf-8")\n'
        "code = main()\n"
        'Path("server-exit").write_text(str(code), encoding="utf-8")\n'
        "raise SystemExit(code)\n",
        encoding="utf-8",
    )

    async def exercise():
        async with _client(sdk, repo, child=child) as client:
            assert len((await client.list_tools()).tools) == 3
            os.kill(int((repo.parent / "server-pid").read_text()), signal.SIGINT)
            exit_file = repo.parent / "server-exit"
            async with asyncio.timeout(8):
                while not exit_file.exists():
                    await asyncio.sleep(0.01)
            assert exit_file.read_text(encoding="utf-8") == "130"

    asyncio.run(exercise())
