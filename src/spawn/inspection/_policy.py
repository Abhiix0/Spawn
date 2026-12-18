"""Request-local limits and an already authenticated directory handle."""

import os
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

_MAX_PATH_COMPONENTS = 64
_MAX_PATH_BYTES = 4095


class AnalysisLimitExceeded(Exception):
    """Stop the outer analysis when its resource ceiling is reached."""


class RootAuthorizationError(Exception):
    """The request cannot use this root."""


@dataclass
class AnalysisPolicy:
    root: Path
    handle: int
    entries: int
    attempts: int
    bytes_left: int
    allow_read: Callable[[str], bool]
    oversized: bool = False

    def attempt_read(self, path: str) -> None:
        if self.attempts == 0:
            raise AnalysisLimitExceeded("file_read_attempts")
        self.attempts -= 1
        self.check_path(path)
        if not self.allow_read(path):
            raise OSError("Repository path is excluded from bounded reads.")

    def check_path(self, path: str) -> None:
        if (
            path.count("/") >= _MAX_PATH_COMPONENTS
            or len(os.fsencode(path)) > _MAX_PATH_BYTES
        ):
            raise AnalysisLimitExceeded("path_complexity")


ACTIVE_POLICY = ContextVar[AnalysisPolicy | None]("analysis_policy", default=None)


def policy_for(root: Path) -> AnalysisPolicy | None:
    policy = ACTIVE_POLICY.get()
    if policy is not None and root != policy.root:
        raise RootAuthorizationError("Analysis root is not authorized.")
    return policy
