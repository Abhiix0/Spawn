"""Atomic beneath-root opens for bounded Linux requests."""

import ctypes
import os
import sys


class _OpenHow(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_uint64),
        ("mode", ctypes.c_uint64),
        ("resolve", ctypes.c_uint64),
    ]


_syscall = getattr(ctypes.CDLL(None, use_errno=True), "syscall", None)
if _syscall is not None:
    _syscall.restype = ctypes.c_long


def open_beneath(root: int, parts: tuple[str, ...], flags: int) -> int:
    """Refuse links, mount crossings and paths that leave the root during lookup."""
    if (
        _syscall is None
        or sys.platform != "linux"
        or os.uname().machine not in {"x86_64", "aarch64"}
        or ctypes.sizeof(ctypes.c_void_p) != 8
    ):
        raise OSError("Atomic repository containment is unavailable.")
    # openat2 is syscall 437 on both supported 64-bit Linux architectures.
    # RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_XDEV
    how = _OpenHow(flags | os.O_CLOEXEC, 0, 0x08 | 0x04 | 0x01)
    fd = _syscall(
        ctypes.c_long(437),
        ctypes.c_int(root),
        ctypes.c_char_p(os.fsencode("/".join(parts) or ".")),
        ctypes.byref(how),
        ctypes.c_size_t(ctypes.sizeof(how)),
    )
    if fd < 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return fd


def entry_mode(root: int, parts: tuple[str, ...]) -> int:
    # O_PATH + O_NOFOLLOW can open the final symlink itself. The rest of the
    # lookup still refuses links and mount crossings.
    fd = open_beneath(root, parts, os.O_PATH | os.O_NOFOLLOW)
    try:
        return os.fstat(fd).st_mode
    finally:
        os.close(fd)
