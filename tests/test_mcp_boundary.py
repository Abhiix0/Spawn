"""SDK-independent authorization, budgets and projections."""

import errno
import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from spawn import api
from spawn.inspection import _reading, orchestrator
from spawn.inspection import _policy
from spawn.inspection._policy import ACTIVE_POLICY
from spawn.integrations import mcp
from spawn.integrations.mcp import (
    AnalysisLimits,
    ApprovedRepository,
    RootAuthorizationError,
)
from spawn.integrations.mcp._projection import encode_response

OPERATIONS = ("inspect_repository", "onboard_repository", "diagnose_repository")
# The plain-terminal fixture clears GITHUB_ACTIONS during test setup.
_BACKEND_REQUIRED_IN_CI = (
    sys.platform in {"linux", "win32"} and os.environ.get("GITHUB_ACTIONS") == "true"
)


def _require_backend(reason):
    if _BACKEND_REQUIRED_IN_CI or os.environ.get("SPAWN_REQUIRE_MCP") == "1":
        pytest.fail(f"Required MCP backend unavailable: {reason}")
    pytest.skip(reason)


@pytest.fixture
def backend_tmp_path(tmp_path):
    root = tmp_path.resolve()
    if sys.platform == "win32":
        from spawn.inspection import _windows_fs

        if _windows_fs._drive_type(root.anchor) == 4:  # DRIVE_REMOTE
            _require_backend("MCP requires a local Windows volume")
        with _windows_fs.open_root(root, share_delete=True) as handle:
            try:
                _windows_fs.directory_identity(handle)
            except OSError as exc:
                if getattr(exc, "winerror", None) not in {1, 50}:
                    raise
                _require_backend("Windows volume does not support directory file IDs")
    elif sys.platform == "linux":
        from spawn.inspection import _linux_fs

        if (
            not _reading.HAS_DIR_FDS
            or os.scandir not in os.supports_fd
            or os.uname().machine not in {"x86_64", "aarch64"}
            or sys.maxsize != 2**63 - 1
            or _linux_fs._syscall is None
        ):
            _require_backend("MCP requires Linux descriptor operations and openat2")
        with _reading.open_directory(root) as handle:
            try:
                fd = _linux_fs.open_beneath(handle, (), _reading.DIR_FLAGS)
            except OSError as exc:
                if exc.errno not in {errno.ENOSYS, errno.EOPNOTSUPP}:
                    raise
                _require_backend("Linux kernel or filesystem does not support openat2")
            else:
                os.close(fd)
    else:
        _require_backend("MCP filesystem backend requires Windows or Linux")
    return tmp_path


@pytest.fixture
def repo(backend_tmp_path):
    root = backend_tmp_path / "repo"
    root.mkdir()
    (root / "tests").mkdir()
    (root / "app.py").write_text("import flask\n", encoding="utf-8", newline="\n")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "example"\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        encoding="utf-8",
    )
    return root


def _link(path, target):
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(path), str(target)],
            capture_output=True,
            check=False,
        )
        if result.returncode or not path.is_junction():
            pytest.fail("Native Windows junction setup failed")
    else:
        path.symlink_to(target, target_is_directory=True)


def _assert_root_rejected(boundary):
    for operation in OPERATIONS:
        result = getattr(boundary, operation)()
        assert result["status"] == "failed"
        assert result["coverage"] == "root_unavailable"
        assert result["results"] == {}


@pytest.mark.parametrize("operation", OPERATIONS)
def test_parameterless_delegation(repo, tmp_path, monkeypatch, operation):
    approved = ApprovedRepository(repo)
    run = getattr(approved, operation)
    for path in (tmp_path, "..", "../other", str(tmp_path)):
        with pytest.raises(TypeError):
            run(path)
        with pytest.raises(TypeError):
            run(path=path)
    original = getattr(api, operation)
    calls = []

    def spy(path):
        calls.append(path)
        return original(path)

    monkeypatch.setattr(api, operation, spy)
    result = run()
    assert calls == [repo.resolve()]
    assert result["operation"] == operation
    assert result["schema_version"] == result["report_schema_version"] == "1.0"
    assert result["status"] == "complete"
    assert not result["truncated"]


def test_invalid_and_unsupported_roots(tmp_path, monkeypatch):
    file = tmp_path / "app.py"
    file.touch()
    for root in ("", tmp_path / "missing", file):
        with pytest.raises(
            RootAuthorizationError, match="cannot be authorized"
        ) as error:
            ApprovedRepository(root)
        if root:
            assert str(root) not in str(error.value)

    def unsupported(handle):
        raise OSError("unsupported-canary")

    monkeypatch.setattr(mcp, "_identity", unsupported)
    with pytest.raises(RootAuthorizationError) as error:
        ApprovedRepository(tmp_path)
    assert "unsupported-canary" not in str(error.value)


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX directory permissions")
def test_inaccessible_root(tmp_path):
    tmp_path.chmod(0)
    try:
        if os.access(tmp_path, os.R_OK | os.X_OK):
            pytest.skip("current user can bypass directory permissions")
        with pytest.raises(RootAuthorizationError):
            ApprovedRepository(tmp_path)
    finally:
        tmp_path.chmod(0o700)


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("ancestor", [False, True])
def test_root_or_ancestor_substitution(backend_tmp_path, linked, ancestor):
    tmp_path = backend_tmp_path
    parent = tmp_path / "parent"
    root = parent / "repo"
    root.mkdir(parents=True)
    (root / "app.py").write_text("import flask\n", encoding="utf-8")
    boundary = ApprovedRepository(root)
    original = parent if ancestor else root
    try:
        original.rename(tmp_path / "moved")
    except PermissionError as exc:
        if os.name != "nt" or not ancestor or exc.winerror not in {5, 32}:
            raise
        # NTFS can deny renaming a directory that has a live descendant handle.
        assert original.is_dir()
        assert b"flask" in encode_response(boundary.inspect_repository())
        return
    substitute = tmp_path / "different"
    replacement = substitute / "repo" if ancestor else substitute
    replacement.mkdir(parents=True)
    (replacement / "app.py").write_text("import django\n", encoding="utf-8")
    if linked:
        _link(original, substitute)
    else:
        substitute.rename(original)
    _assert_root_rejected(boundary)


def test_approved_root_link_and_descendant_escape(repo, tmp_path):
    alias, outside = tmp_path / "alias", tmp_path / "outside"
    outside.mkdir()
    (outside / "escape-only.py").write_text("import django\n", encoding="utf-8")
    _link(alias, repo)
    _link(repo / "escape", outside)
    boundary = ApprovedRepository(alias)
    alias.rmdir() if os.name == "nt" else alias.unlink()
    _link(alias, outside)

    result = boundary.inspect_repository()
    data = encode_response(result)
    assert b"flask" in data
    for operation in OPERATIONS:
        data = encode_response(getattr(boundary, operation)())
        assert b"django" not in data and b"escape-only" not in data


@pytest.mark.skipif(
    sys.platform != "linux", reason="requires POSIX rename of live handles"
)
def test_root_swap_during_analysis_reads_only_pinned_root(repo, monkeypatch):
    approved = ApprovedRepository(repo)
    moved = repo.with_name("moved")
    original = orchestrator.discover_repository

    def replace_after_discovery(target):
        inventory = original(target)
        repo.rename(moved)
        repo.mkdir()
        (repo / "app.py").write_text("import django\n", encoding="utf-8")
        assert _reading.read_inventory_text(repo, "app.py") == "import flask\n"
        return inventory

    monkeypatch.setattr(orchestrator, "discover_repository", replace_after_discovery)
    assert approved.inspect_repository()["coverage"] == "root_unavailable"


@pytest.mark.parametrize("operation", OPERATIONS)
def test_descendant_link_swapped_after_discovery(
    repo, tmp_path, monkeypatch, operation
):
    from spawn.diagnostics import service
    from spawn.inspection import onboarding

    module = {
        "inspect_repository": orchestrator,
        "onboard_repository": onboarding,
        "diagnose_repository": service,
    }[operation]
    nested = repo / "nested"
    nested.mkdir()
    (nested / "app.py").write_text("import flask\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "app.py").write_text("import django\n", encoding="utf-8")
    original = module.discover_repository

    def swap(*args, **kwargs):
        inventory = original(*args, **kwargs)
        nested.rename(tmp_path / "moved")
        _link(nested, outside)
        with pytest.raises(OSError):
            _reading.read_inventory_text(repo.resolve(), "nested/app.py")
        return inventory

    monkeypatch.setattr(module, "discover_repository", swap)
    result = getattr(ApprovedRepository(repo), operation)()
    assert result["status"] != "failed"
    assert b"django" not in encode_response(result)


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize(
    "ceiling,value",
    [("discovery_entries", 1), ("file_read_attempts", 0), ("file_read_bytes", 1)],
)
def test_request_limits_include_all_operations(repo, operation, ceiling, value):
    boundary = ApprovedRepository(repo, limits=AnalysisLimits(**{ceiling: value}))
    run = getattr(boundary, operation)
    first = run()
    assert first["status"] == "partial"
    assert first["resource_limit"] == ceiling
    assert first["results"] == {}
    assert not first["truncated"]
    assert run() == first
    assert getattr(api, operation)(repo).status.value == "complete"


@pytest.mark.parametrize(
    "ceiling,value", [("_MAX_PATH_COMPONENTS", 2), ("_MAX_PATH_BYTES", 18)]
)
def test_path_complexity_limit_during_traversal(repo, monkeypatch, ceiling, value):
    monkeypatch.setattr(_policy, ceiling, value)
    deep = repo / "nested" / "directory"
    deep.mkdir(parents=True)
    (deep / "app.py").write_text("pass\n", encoding="utf-8")
    result = ApprovedRepository(repo).inspect_repository()
    assert (
        result["status"] == "partial" and result["resource_limit"] == "path_complexity"
    )
    assert api.inspect_repository(repo).status.value == "complete"


def test_fresh_requests_and_cached_read_accounting(repo, monkeypatch):
    original = api.inspect_repository
    expected = original(repo)
    observations = []
    permitted = AnalysisLimits(file_read_attempts=2, file_read_bytes=32)

    def read_twice(root):
        policy = ACTIVE_POLICY.get()
        assert policy.attempts == 2
        with _reading.repository_reads(root):
            assert _reading.read_inventory_text(root, "app.py") == "import flask\n"
            with _reading.repository_reads(root):
                assert ACTIVE_POLICY.get() is policy
            assert _reading.read_inventory_text(root, "app.py") == "import flask\n"
        observations.append((policy.attempts, policy.bytes_left))
        return expected

    monkeypatch.setattr(api, "inspect_repository", read_twice)
    boundary = ApprovedRepository(repo, limits=permitted)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(lambda _: boundary.inspect_repository(), range(2))
    assert first == second and first["status"] == "complete"
    assert observations == [(0, 19), (0, 19)]


def test_request_cannot_reuse_a_cache_from_outside_its_policy(repo, monkeypatch):
    repo = repo.resolve()
    expected = api.inspect_repository(repo)

    def verify(root):
        assert _reading.read_inventory_text(root, "app.py") == "import django\n"
        return expected

    monkeypatch.setattr(api, "inspect_repository", verify)
    with _reading.repository_reads(repo):
        assert _reading.read_inventory_text(repo, "app.py") == "import flask\n"
        (repo / "app.py").write_bytes(b"import django\n")
        assert ApprovedRepository(repo).inspect_repository()["status"] == "complete"


def test_git_metadata_is_charged_before_analyzer_scope(repo):
    info = repo / ".git" / "info"
    info.mkdir(parents=True)
    (info / "exclude").write_text("/scratch/\n", encoding="utf-8")
    (repo / ".gitignore").write_text("# keep absent index fallback\n", encoding="utf-8")
    (repo / ".git" / "index").write_bytes(b"invalid git index")
    for limit, reason in (
        (AnalysisLimits(file_read_attempts=2), "file_read_attempts"),
        (AnalysisLimits(file_read_bytes=40), "file_read_bytes"),
    ):
        result = ApprovedRepository(repo, limits=limit).inspect_repository()
        assert result["resource_limit"] == reason and result["status"] == "partial"


def test_growing_file_cannot_exceed_byte_budget(repo, monkeypatch):
    file = repo / "app.py"
    file.write_bytes(b"a")
    original_open = _reading._open_file
    returned = []

    @contextmanager
    def watch(handle, parts, *, bounded=False):
        with original_open(handle, parts, bounded=bounded) as stream:

            class GrowingStream:
                def fileno(self):
                    return stream.fileno()

                def read(self, size):
                    with file.open("ab") as writer:
                        writer.write(b"x" * 64)
                    data = stream.read(size)
                    returned.append(len(data))
                    return data

            yield GrowingStream()

    def check(root):
        _reading.read_inventory_text(root, "app.py")
        pytest.fail("A growing file should exhaust the request budget.")

    monkeypatch.setattr(_reading, "_open_file", watch)
    monkeypatch.setattr(api, "inspect_repository", check)
    result = ApprovedRepository(
        repo, limits=AnalysisLimits(file_read_bytes=8)
    ).inspect_repository()
    assert (result["status"], result["resource_limit"], returned) == (
        "partial",
        "file_read_bytes",
        [8],
    )


def test_oversized_file_and_hard_link(repo, tmp_path):
    (repo / "big.py").write_bytes(b"x" * (_reading.MAX_FILE_SIZE + 1))
    boundary = ApprovedRepository(repo)
    result = boundary.inspect_repository()
    assert result["status"] == "partial"
    assert result["resource_limit"] == "per_file_bytes"
    assert b"flask" in encode_response(result)

    (repo / "big.py").unlink()
    outside = tmp_path / "outside.py"
    outside.write_text("import django\n", encoding="utf-8")
    os.link(outside, repo / "linked.py")
    result = boundary.inspect_repository()
    assert b"django" not in encode_response(result)
    assert result["status"] == "partial"


def test_size_cap_is_separate_from_analysis_completion(repo):
    path = repo / "pyproject.toml"
    path.write_text(
        "[project]\nname='project'\ndependencies=["
        + ",".join(f"'dependency-{i}'" for i in range(60))
        + "]\n",
        encoding="utf-8",
    )
    ceiling = 512
    boundary = ApprovedRepository(repo, limits=AnalysisLimits(response_bytes=ceiling))
    result = boundary.inspect_repository()
    assert result == boundary.inspect_repository()
    assert result["status"] == "complete"
    assert result["omitted"] and result["truncated"]
    assert result["resource_limit"] is None
    assert 0 < len(result["results"]["findings"]) < 60
    assert len(encode_response(result)) <= ceiling


def test_actual_utf8_size_with_catalog_text(repo, monkeypatch):
    # Exercise the encoder's UTF-8 accounting independently of ASCII path policy.
    from spawn.integrations.mcp import _projection

    def unicode_rows(report, response):
        for _ in range(12):
            response.add("findings", {"description": "é" * 30})

    monkeypatch.setattr(_projection, "_inspection", unicode_rows)
    result = ApprovedRepository(
        repo, limits=AnalysisLimits(response_bytes=384)
    ).inspect_repository()
    assert result["truncated"] and len(encode_response(result)) <= 384


def test_canaries_and_inert_analysis(repo, monkeypatch):
    (repo / ".env").write_text("password=env-content-canary\n", encoding="utf-8")
    (repo / "credentials.json").write_text(
        "credential-content-canary", encoding="utf-8"
    )
    (repo / "package.json").write_text(
        '{"dependencies": {"lodash": "line 123"}}', encoding="utf-8"
    )
    (repo / ".spawn").mkdir()
    (repo / ".spawn" / "meta.json").write_text(
        '{"intent":"metadata-canary","spawn_version":"metadata-version-canary"}',
        encoding="utf-8",
    )
    (repo / "src").mkdir()
    (repo / "src" / "app.py").write_text(
        "from flask import Flask\nfrom pathlib import Path\napp = Flask(__name__)\n"
        f"Path({str(repo / 'executed')!r}).touch()\n# source-comment-canary\n",
        encoding="utf-8",
    )
    (repo / "foo_ghp_abcdefghijklmnopqrstuvwxyz.py").write_text(
        "import flask\n", encoding="utf-8"
    )
    if os.name != "nt":
        (repo / "untrusted\x1b[31m.py").write_text("import flask\n", encoding="utf-8")
    manifest = repo / "pyproject.toml"
    manifest.write_text(
        '[project]\nname="example"\ndependencies=['
        '"flask @ https://url-user-canary:url-password-canary@example.invalid/a'
        '?token=query-secret-canary", "requests>=2"]\n'
        '[tool.pytest.ini_options]\ntestpaths=["absent"]\n',
        encoding="utf-8",
    )
    (repo / "Makefile").write_text(
        "test:\n\tpytest -c $(command-content-canary)\n", encoding="utf-8"
    )
    monkeypatch.setenv("SPAWN_SECRET", "process-env-canary")

    def snapshot():
        return {
            p.relative_to(repo): p.read_bytes() if p.is_file() else None
            for p in repo.rglob("*")
        }

    def forbidden(*args, **kwargs):
        pytest.fail("Analysis attempted execution or network I/O")

    before = snapshot()
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(os, "system", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    approved = ApprovedRepository(repo)
    inspection, onboarding, diagnostics = [
        getattr(approved, operation)() for operation in OPERATIONS
    ]
    for response in (inspection, onboarding, diagnostics):
        data = encode_response(response)
        assert b"canary" not in data
        assert b"example.invalid" not in data and b">=2" not in data
        assert b"ghp_" not in data and b"untrusted" not in data
        assert b"\\u001b" not in data and b"credentials.json" not in data
        assert str(repo).replace("\\", "\\\\").encode() not in data
    assert any(row["name"] == "requests" for row in inspection["results"]["findings"])
    dependency = next(
        row for row in inspection["results"]["findings"] if row["name"] == "lodash"
    )
    assert dependency["evidence"] == [{"path": "package.json"}]
    assert inspection["omitted"]
    assert b"src/app.py" in encode_response(onboarding)
    assert any(
        row["argv"] == ["python", "-m", "pytest"]
        for row in onboarding["results"]["commands"]
    )
    assert diagnostics["status"] == "partial" and diagnostics["results"]["outcomes"]
    assert snapshot() == before
    assert not (repo / "executed").exists()


def test_diagnostics_preserve_confirmed_findings_in_partial_results(repo):
    manifest = repo / "pyproject.toml"
    text = manifest.read_text(encoding="utf-8").replace('"tests"', '"absent"')
    manifest.write_text(text, encoding="utf-8")
    (repo / "Makefile").write_text("test:\n\tpytest -c $(CONFIG)\n", encoding="utf-8")
    report = ApprovedRepository(repo).diagnose_repository()
    assert report["status"] == "partial" and report["coverage"] == "complete"
    outcomes = {row["rule_id"]: row for row in report["results"]["outcomes"]}
    assert outcomes["py-test-001"]["outcome"] == "finding"
    assert outcomes["py-test-002"]["outcome"] == "unknown"
    (finding,) = report["results"]["findings"]
    assert finding["rule_id"] == "py-test-001" and finding["severity"] == "warning"
    assert finding["evidence"] == [
        {"path": "pyproject.toml", "key": "tool.pytest.ini_options.testpaths"}
    ]


def test_sanitized_errors(repo, monkeypatch):
    def fail(path):
        raise RuntimeError(f"{path}/exception-canary\x1b")

    monkeypatch.setattr(api, "inspect_repository", fail)
    result = ApprovedRepository(repo).inspect_repository()
    assert result["coverage"] == "analysis_failed" and result["status"] == "failed"
    assert b"canary" not in encode_response(result)
