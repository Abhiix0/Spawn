import datetime
import errno
import os
import re
import stat
import tomllib
from pathlib import Path

from spawn.core.exceptions import ConfigError, FilesystemError, InvalidInputError
from spawn.templates.shared_content import (
    AGENTS_MD_FIX_CONTENT,
    CHANGELOG_CONTENT,
    GITHUB_ACTIONS_CI_BASE,
    GITHUB_ACTIONS_CI_PYTEST_STEP,
    GITHUB_ACTIONS_CI_RUFF_STEP,
    GITIGNORE_CONTENT,
    MIT_LICENSE_CONTENT,
    MYPY_INI_CONTENT,
    MYPY_PYPROJECT_SECTION,
    PRECOMMIT_CONFIG_CONTENT,
    PYTEST_PYPROJECT_SECTION,
    RUFF_PYPROJECT_SECTION,
)

SUPPORTED_LICENSES = ["mit", "none"]


def _write_new(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        file = path.open("x", encoding="utf-8")
    except FileExistsError:
        return False
    with file:
        file.write(content)
    return True


def _manifest_stat(path: Path, dir_fd: int | None) -> os.stat_result:
    info = os.lstat(path, dir_fd=dir_fd)
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if not stat.S_ISREG(info.st_mode) or reparse or info.st_nlink != 1:
        raise FilesystemError(
            "pyproject.toml must be a regular file without symlinks, reparse points, or hard links."
        )
    return info


def _same_file_state(before: os.stat_result, after: os.stat_result) -> bool:
    return (
        os.path.samestat(before, after)
        and before.st_mode == after.st_mode
        and before.st_uid == after.st_uid
        and before.st_gid == after.st_gid
        and before.st_nlink == after.st_nlink
        and before.st_size == after.st_size
        and before.st_mtime_ns == after.st_mtime_ns
        and before.st_ctime_ns == after.st_ctime_ns
    )


def _read_manifest(
    path: Path, dir_fd: int | None = None
) -> tuple[bytes, os.stat_result]:
    original = _manifest_stat(path, dir_fd)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), "rb") as file:
        opened = os.fstat(file.fileno())
        if not os.path.samestat(original, opened):
            raise FilesystemError("pyproject.toml changed while opening it.")
        content = file.read()
        if not _same_file_state(
            opened, os.fstat(file.fileno())
        ) or not _same_file_state(original, _manifest_stat(path, dir_fd)):
            raise FilesystemError("pyproject.toml changed while reading it.")
    return content, original


def read_pyproject(project_path: Path) -> dict:
    content, _ = _read_manifest(project_path / "pyproject.toml")
    return tomllib.loads(content.decode("utf-8"))


def _replace_manifest(
    path: Path,
    root_info: os.stat_result,
    original: bytes,
    initial: os.stat_result,
    candidate: bytes,
) -> None:
    root = path.parent
    if os.name == "posix":
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        dir_fd = os.open(root, flags)
        try:
            if not os.path.samestat(root_info, os.fstat(dir_fd)):
                raise FilesystemError(
                    "The project directory changed during the update."
                )
            _stage_manifest(path, root_info, original, initial, candidate, dir_fd)
        finally:
            os.close(dir_fd)
    else:
        _stage_manifest(path, root_info, original, initial, candidate, None)


def _windows_file_security(path: Path) -> bytes:
    from ctypes import (
        POINTER,
        WinDLL,
        WinError,
        byref,
        create_string_buffer,
        get_last_error,
    )
    from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPVOID

    get_security = WinDLL("advapi32", use_last_error=True).GetFileSecurityW
    get_security.argtypes = (LPCWSTR, DWORD, LPVOID, DWORD, POINTER(DWORD))
    get_security.restype = BOOL
    # OWNER_SECURITY_INFORMATION | GROUP_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    security_information = 0x00000007
    size = DWORD()
    get_security(str(path), security_information, None, 0, byref(size))
    error = get_last_error()
    if error != 122 or not size.value:  # ERROR_INSUFFICIENT_BUFFER
        raise WinError(error)
    descriptor = create_string_buffer(size.value)
    if not get_security(
        str(path), security_information, descriptor, size.value, byref(size)
    ):
        raise WinError(get_last_error())
    return descriptor.raw[: size.value]


def _file_security(path: Path, dir_fd: int | None) -> bytes | None:
    if os.name == "nt":
        return _windows_file_security(path)
    if not hasattr(os, "getxattr"):
        return None
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), "rb") as file:
        try:
            return os.getxattr(file.fileno(), "system.posix_acl_access")
        except OSError as exc:
            if exc.errno in (errno.ENODATA, errno.ENOTSUP):
                return None
            raise


def _stage_manifest(
    path: Path,
    root_info: os.stat_result,
    original: bytes,
    initial: os.stat_result,
    candidate: bytes,
    dir_fd: int | None,
) -> None:
    # Exclusive creation also serializes cooperating writers. A failed or
    # interrupted update never grants permission to reuse someone else's file.
    root = path.parent
    target = Path(path.name) if dir_fd is not None else path
    staging = target.with_name(".pyproject.toml.spawn-tmp")
    _verify_manifest_parent(root, root_info)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(staging, flags, 0o600, dir_fd=dir_fd)
    except FileExistsError as exc:
        raise FilesystemError(
            "Cannot update pyproject.toml while .pyproject.toml.spawn-tmp exists."
        ) from exc

    metadata = None
    try:
        with os.fdopen(fd, "wb") as file:
            metadata = os.fstat(fd)
            _verify_manifest_parent(root, root_info)
            if (metadata.st_uid, metadata.st_gid) != (initial.st_uid, initial.st_gid):
                raise FilesystemError("Cannot preserve pyproject.toml ownership.")
            expected_security = _file_security(target, dir_fd)
            if os.name == "nt" and expected_security != _file_security(staging, dir_fd):
                raise FilesystemError(
                    "Cannot preserve pyproject.toml Windows permissions. Edit the file manually."
                )
            file.write(candidate)
            file.flush()
            if dir_fd is not None:
                os.fchmod(fd, stat.S_IMODE(initial.st_mode))
            else:
                staging.chmod(stat.S_IMODE(initial.st_mode))
            os.fsync(fd)

        _verify_manifest_parent(root, root_info)
        staged, staged_stat = _read_manifest(staging, dir_fd)
        if staged != candidate or not os.path.samestat(metadata, staged_stat):
            raise FilesystemError(
                "The staged pyproject.toml changed during the update."
            )
        current, current_stat = _read_manifest(target, dir_fd)
        if current != original or not _same_file_state(initial, current_stat):
            raise FilesystemError(
                "pyproject.toml changed during the update. Run Doctor again."
            )
        if _file_security(target, dir_fd) != expected_security:
            raise FilesystemError(
                "pyproject.toml permissions changed during the update. Run Doctor again."
            )
        if _file_security(staging, dir_fd) != expected_security:
            raise FilesystemError(
                "Cannot preserve pyproject.toml permissions. Edit the file manually."
            )
        _verify_manifest_parent(root, root_info)
        os.replace(staging, target, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        # On Windows, avoid deleting a file at a replacement project path.
        if dir_fd is None:
            _verify_manifest_parent(root, root_info)
        try:
            current_staging = os.lstat(staging, dir_fd=dir_fd)
            if metadata is None or os.path.samestat(metadata, current_staging):
                os.unlink(staging, dir_fd=dir_fd)
        except FileNotFoundError:
            pass
        raise


def _verify_manifest_parent(root: Path, initial: os.stat_result) -> None:
    if root.resolve() != root or not os.path.samestat(initial, root.lstat()):
        raise FilesystemError(
            "The project directory changed during the pyproject.toml update."
        )


def _append_section(
    project_path: Path, tool_name: str, section: str, *, dry_run: bool = False
) -> bool:
    pyproject = project_path.resolve() / "pyproject.toml"
    try:
        root_info = pyproject.parent.lstat()
        original, initial = _read_manifest(pyproject)
    except FileNotFoundError:
        return False

    # Keep float literals comparable, including TOML's valid NaN values.
    def parse_float(literal: str) -> tuple[str]:
        return (literal,)

    try:
        parsed = tomllib.loads(original.decode("utf-8"), parse_float=parse_float)
    except ValueError as exc:
        raise ConfigError(
            "Repair invalid pyproject.toml manually before adding tool configuration."
        ) from exc

    tools = parsed.get("tool", {})
    if isinstance(tools, dict) and isinstance(tools.get(tool_name), dict):
        return False

    manual = (
        f"Add tool.{tool_name} to pyproject.toml manually. "
        "The existing tool configuration cannot be safely extended."
    )
    if not isinstance(tools, dict) or tool_name in tools:
        raise ConfigError(manual)

    last_newline = original.rfind(b"\n")
    uses_crlf = last_newline > 0 and original[last_newline - 1 : last_newline] == b"\r"
    newline = b"\r\n" if uses_crlf else b"\n"
    candidate = original + section.encode("utf-8").replace(b"\n", newline)
    added = tomllib.loads(section, parse_float=parse_float)["tool"][tool_name]
    expected = {**parsed, "tool": {**tools, tool_name: added}}
    try:
        updated = tomllib.loads(candidate.decode("utf-8"), parse_float=parse_float)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(manual) from exc
    if updated != expected:
        raise ConfigError(manual)

    if not initial.st_mode & stat.S_IWUSR:
        raise FilesystemError(
            "pyproject.toml is read-only. Edit it manually after restoring write access."
        )
    if not dry_run:
        _replace_manifest(pyproject, root_info, original, initial, candidate)
    return True


def write_license(
    project_path: Path,
    kind: str,
    holder: str,
    year: int | None = None,
) -> bool:
    if kind == "none":
        return False
    if kind == "mit":
        target_year = year or datetime.datetime.now(datetime.UTC).year
        content = MIT_LICENSE_CONTENT.format(year=target_year, holder=holder)
        return _write_new(project_path / "LICENSE", content)
    raise InvalidInputError(f"Unsupported license: '{kind}'.")


def write_changelog(project_path: Path) -> bool:
    return _write_new(project_path / "CHANGELOG.md", CHANGELOG_CONTENT)


def write_precommit_config(project_path: Path) -> bool:
    return _write_new(
        project_path / ".pre-commit-config.yaml", PRECOMMIT_CONFIG_CONTENT
    )


def write_gitignore(project_path: Path) -> bool:
    return _write_new(project_path / ".gitignore", GITIGNORE_CONTENT)


def add_ruff_config(project_path: Path, *, dry_run: bool = False) -> bool:
    return _append_section(
        project_path, "ruff", RUFF_PYPROJECT_SECTION, dry_run=dry_run
    )


def add_mypy_config(project_path: Path, *, dry_run: bool = False) -> bool:
    return _append_section(
        project_path, "mypy", MYPY_PYPROJECT_SECTION, dry_run=dry_run
    )


def add_pytest_config(project_path: Path, *, dry_run: bool = False) -> bool:
    return _append_section(
        project_path, "pytest", PYTEST_PYPROJECT_SECTION, dry_run=dry_run
    )


def write_mypy_ini(project_path: Path) -> bool:
    return _write_new(project_path / "mypy.ini", MYPY_INI_CONTENT)


def declares_dependency(project_path: Path, name: str) -> bool:
    try:
        data = read_pyproject(project_path)
    except (OSError, ValueError, FilesystemError):
        return False

    return has_dependency(data, name)


def has_dependency(data: dict, name: str, *, include_optional: bool = False) -> bool:
    """Find a declared requirement, optionally including extras not installed by default."""
    sources = []
    project = data.get("project")
    if isinstance(project, dict):
        sources.append(project.get("dependencies"))
        optional = project.get("optional-dependencies")
        if include_optional and isinstance(optional, dict):
            sources.extend(optional.values())

    dep_groups = data.get("dependency-groups")
    if isinstance(dep_groups, dict):
        sources.extend(dep_groups.values())

    tool = data.get("tool")
    if isinstance(tool, dict):
        uv = tool.get("uv")
        if isinstance(uv, dict):
            sources.append(uv.get("dev-dependencies"))

    target = name.lower()
    for group in sources:
        if not isinstance(group, list):
            continue
        for req in group:
            if not isinstance(req, str):
                continue
            match = re.match(
                r"([A-Za-z0-9_.-]+)\s*(?:\[[^\]]*\]\s*)?"
                r"(?=$|(?:===|==|~=|!=|<=|>=|<|>|[@;(])\s*[^\s<>=!~])",
                req.strip(),
            )
            if match and match.group(1).lower() == target:
                return True
    return False


def write_ci_workflow(project_path: Path) -> bool:
    workflows_dir = project_path / ".github" / "workflows"
    if workflows_dir.is_dir() and (
        any(workflows_dir.glob("*.yml")) or any(workflows_dir.glob("*.yaml"))
    ):
        return False
    content = GITHUB_ACTIONS_CI_BASE
    if declares_dependency(project_path, "ruff"):
        content += GITHUB_ACTIONS_CI_RUFF_STEP
    if declares_dependency(project_path, "pytest"):
        content += GITHUB_ACTIONS_CI_PYTEST_STEP
    return _write_new(workflows_dir / "ci.yml", content)


def write_readme_from_project(project_path: Path) -> bool:
    name = project_path.name
    description = None
    try:
        project = read_pyproject(project_path).get("project")
        if isinstance(project, dict):
            proj_name = project.get("name")
            if isinstance(proj_name, str) and proj_name.strip():
                name = proj_name
            proj_desc = project.get("description")
            if isinstance(proj_desc, str) and proj_desc:
                description = proj_desc
    except (OSError, ValueError, FilesystemError):
        pass

    content = f"# {name}\n"
    if description:
        content += f"\n{description}\n"
    return _write_new(project_path / "README.md", content)


def write_agents_md_generic(project_path: Path) -> bool:
    uv = (project_path / "uv.lock").exists()
    install_cmd = "uv sync" if uv else "pip install -e ."
    test_cmd = "uv run pytest" if uv else "pytest"
    content = AGENTS_MD_FIX_CONTENT.format(
        project_name=project_path.name,
        install_cmd=install_cmd,
        test_cmd=test_cmd,
    )
    return _write_new(project_path / "AGENTS.md", content)


def write_tests_dir(project_path: Path) -> bool:
    tests_dir = project_path / "tests"
    try:
        tests_dir.mkdir()
    except FileExistsError:
        return False
    return _write_new(tests_dir / "__init__.py", "")
