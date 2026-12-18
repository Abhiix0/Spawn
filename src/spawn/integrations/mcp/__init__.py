"""SDK-independent repository analysis boundary for MCP integration."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
from threading import Lock
from weakref import finalize

from spawn import api
from spawn.inspection._policy import (
    ACTIVE_POLICY,
    AnalysisLimitExceeded,
    AnalysisPolicy,
    RootAuthorizationError,
)
from spawn.inspection._reading import DIR_FLAGS, open_directory

from ._projection import allows_read, project

__all__ = ["AnalysisLimits", "ApprovedRepository", "RootAuthorizationError"]

_REQUEST_LOCK = Lock()
_ROOT_ERROR = "Repository root cannot be authorized."


@dataclass(frozen=True)
class AnalysisLimits:
    """Ceilings for a single integration request."""

    discovery_entries: int = 10_000
    file_read_attempts: int = 4_096
    file_read_bytes: int = 128 * 1024 * 1024
    response_bytes: int = 128 * 1024

    def __post_init__(self) -> None:
        for actual, minimum, maximum in (
            (self.discovery_entries, 0, 10_000),
            (self.file_read_attempts, 0, 4_096),
            (self.file_read_bytes, 0, 128 * 1024 * 1024),
            (self.response_bytes, 384, 128 * 1024),
        ):
            if type(actual) is not int or not minimum <= actual <= maximum:
                raise ValueError("Invalid integration resource ceiling.")


def _open(root: Path, *, approval: bool = False):
    if os.name == "nt":
        from spawn.inspection import _windows_fs

        _windows_fs.check_local_drive(root)
        return _windows_fs.open_root(root, share_delete=approval)
    return open_directory(root)


def _identity(handle: int) -> tuple[int, int | bytes]:
    if os.name == "nt":
        from spawn.inspection import _windows_fs

        return _windows_fs.directory_identity(handle)
    info = os.fstat(handle)
    if not info.st_ino:
        raise OSError("Stable directory identity is unavailable.")
    return info.st_dev, info.st_ino


def _check_backend(handle: int) -> None:
    if os.name != "nt":
        from spawn.inspection._linux_fs import open_beneath

        if os.scandir not in os.supports_fd:
            raise OSError("Descriptor-relative enumeration is unavailable.")
        fd = open_beneath(handle, (), DIR_FLAGS)
        try:
            with os.scandir(fd):
                pass
        finally:
            os.close(fd)


class ApprovedRepository:
    """Bind three parameterless analysis operations to one local directory."""

    def __init__(
        self, root: str | Path, *, limits: AnalysisLimits = AnalysisLimits()
    ) -> None:
        if root == "":
            raise RootAuthorizationError(_ROOT_ERROR)
        with ExitStack() as stack:
            try:
                path = Path(root).absolute()
                if os.name == "nt":
                    from spawn.inspection._windows_fs import check_local_drive

                    check_local_drive(path)
                self._root = path.resolve(strict=True)
                handle = stack.enter_context(_open(self._root, approval=True))
                self._identity = _identity(handle)
                _check_backend(handle)
            except (OSError, RuntimeError, TypeError, ValueError):
                raise RootAuthorizationError(_ROOT_ERROR) from None
            # Keep the original object alive so its file identity cannot be reused.
            self._release = finalize(self, stack.pop_all().close)
        self._limits = limits

    def __enter__(self) -> "ApprovedRepository":
        return self

    def __exit__(self, *_exc: object) -> None:
        with _REQUEST_LOCK:
            self._release()

    def inspect_repository(self) -> dict:
        return self._analyze("inspect_repository", api.inspect_repository)

    def onboard_repository(self) -> dict:
        return self._analyze("onboard_repository", api.onboard_repository)

    def diagnose_repository(self) -> dict:
        return self._analyze("diagnose_repository", api.diagnose_repository)

    def _analyze(
        self,
        operation: str,
        analyze: Callable[
            [Path], api.InspectionReport | api.OnboardingReport | api.DiagnosticsReport
        ],
    ) -> dict:
        limits = self._limits
        report = None
        limit = None
        failure = None
        if ACTIVE_POLICY.get() is not None:
            raise RootAuthorizationError("Nested integration requests are unavailable.")
        with _REQUEST_LOCK:
            try:
                if not self._release.alive:
                    raise RootAuthorizationError(_ROOT_ERROR)
                with _open(self._root) as handle:
                    if _identity(handle) != self._identity:
                        raise RootAuthorizationError(_ROOT_ERROR)
                    policy = AnalysisPolicy(
                        self._root,
                        handle,
                        limits.discovery_entries,
                        limits.file_read_attempts,
                        limits.file_read_bytes,
                        allows_read,
                    )
                    token = ACTIVE_POLICY.set(policy)
                    try:
                        report = analyze(self._root)
                        if policy.oversized:
                            limit = "per_file_bytes"
                    except AnalysisLimitExceeded as exc:
                        limit = exc.args[0]
                    except RootAuthorizationError:
                        raise
                    except Exception:
                        # The integration response never includes exception text.
                        failure = "analysis_failed"
                    finally:
                        ACTIVE_POLICY.reset(token)
                    # POSIX descriptors can survive renames. Discard the result
                    # if the configured path stopped naming the approved object.
                    with _open(self._root) as current:
                        if _identity(current) != self._identity:
                            raise RootAuthorizationError(_ROOT_ERROR)
            except (OSError, RootAuthorizationError):
                report, limit, failure = None, None, "root_unavailable"
            return project(
                operation, report, limits.response_bytes, limit=limit, failure=failure
            )
