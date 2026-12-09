"""Regression tests for Issue 1: doctor --fix symlink write-escape prevention.

Covers:
- Symlink pointing outside the project root is rejected.
- Dangling symlink is rejected.
- Nested symlink that escapes is rejected.
- Safe symlink inside the root is allowed.
- Normal (non-symlink) paths continue to work.
"""

from __future__ import annotations

import errno
import os
import struct
import subprocess
import sys

import pytest

from spawn.core.exceptions import FilesystemError
from spawn.generators.project_files import add_ruff_config
from spawn.utils.doctor_fix import _safe_write_path

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_symlink(link: "os.PathLike[str]", target: "os.PathLike[str]") -> None:
    """Create a symlink, skipping on Windows if privileges are absent."""
    try:
        os.symlink(target, link)
    except (NotImplementedError, OSError) as e:
        if sys.platform == "win32" and "privilege" in str(e).lower():
            pytest.skip(
                f"Symlink creation requires elevated privileges on Windows: {e}"
            )
        raise


# ---------------------------------------------------------------------------
# Normal paths — must succeed
# ---------------------------------------------------------------------------


def test_safe_write_path_normal_file(tmp_path):
    """A plain filename with no symlinks returns a resolved path inside root."""
    result = _safe_write_path(tmp_path, "README.md")
    assert result.is_relative_to(tmp_path.resolve())


def test_safe_write_path_nested_normal(tmp_path):
    """A nested path with no symlinks is accepted."""
    result = _safe_write_path(tmp_path, ".github/workflows/ci.yml")
    assert result.is_relative_to(tmp_path.resolve())


@pytest.mark.parametrize("inside", [False, True])
def test_config_fix_refuses_symlinks(tmp_path, inside):
    root = tmp_path / "repo"
    root.mkdir()
    target = (root if inside else tmp_path) / "real.toml"
    original = b"[project]\nname = 'demo'\n"
    target.write_bytes(original)
    link = root / "pyproject.toml"
    _make_symlink(link, target)

    with pytest.raises(FilesystemError, match="regular file"):
        add_ruff_config(root)
    assert target.read_bytes() == original
    assert link.is_symlink()


def test_config_fix_refuses_hard_links(tmp_path):
    target = tmp_path / "other.toml"
    original = b"[project]\nname = 'demo'\n"
    target.write_bytes(original)
    os.link(target, tmp_path / "pyproject.toml")

    with pytest.raises(FilesystemError, match="hard links"):
        add_ruff_config(tmp_path)
    assert target.read_bytes() == original
    assert os.path.samefile(target, tmp_path / "pyproject.toml")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ACL test")
def test_config_fix_preserves_a_protected_windows_acl(tmp_path):
    manifest = tmp_path / "pyproject.toml"
    original = b"[project]\nname = 'demo'\n"
    manifest.write_bytes(original)
    command = ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
    env = {**os.environ, "SPAWN_TEST_MANIFEST": str(manifest)}
    get_acl = "(Get-Acl -LiteralPath $env:SPAWN_TEST_MANIFEST).Sddl"
    protect_acl = (
        "$ErrorActionPreference = 'Stop'\n"
        "$acl = Get-Acl -LiteralPath $env:SPAWN_TEST_MANIFEST\n"
        "$acl.SetAccessRuleProtection($true, $true)\n"
        "Set-Acl -LiteralPath $env:SPAWN_TEST_MANIFEST -AclObject $acl\n"
        f"{get_acl}"
    )
    before = subprocess.check_output([*command, protect_acl], env=env, timeout=30)

    with pytest.raises(FilesystemError, match="Cannot preserve.*Windows permissions"):
        add_ruff_config(tmp_path)

    assert subprocess.check_output([*command, get_acl], env=env, timeout=30) == before
    assert manifest.read_bytes() == original
    assert list(tmp_path.iterdir()) == [manifest]


@pytest.mark.skipif(not hasattr(os, "setxattr"), reason="POSIX ACL xattr test")
def test_config_fix_preserves_a_named_posix_acl(tmp_path):
    manifest = tmp_path / "pyproject.toml"
    original = b"[project]\nname = 'demo'\n"
    manifest.write_bytes(original)
    # ACL version 2 with a named user entry, followed by the mask and other.
    entries = [(1, 6, -1), (2, 4, 12345), (4, 4, -1), (16, 4, -1), (32, 0, -1)]
    acl = struct.pack("<I", 2) + b"".join(
        struct.pack("<HHi", *entry) for entry in entries
    )
    attribute = "system.posix_acl_access"
    try:
        os.setxattr(manifest, attribute, acl)
    except OSError as exc:
        if exc.errno == errno.ENOTSUP:
            pytest.skip("Fixture filesystem does not support POSIX ACLs")
        raise
    before = os.getxattr(manifest, attribute)

    with pytest.raises(FilesystemError, match="Cannot preserve.*permissions"):
        add_ruff_config(tmp_path)

    assert os.getxattr(manifest, attribute) == before
    assert manifest.read_bytes() == original
    assert list(tmp_path.iterdir()) == [manifest]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows junction test")
def test_config_fix_refuses_junction_at_manifest_path(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    target = tmp_path / "outside"
    target.mkdir()
    manifest = root / "pyproject.toml"
    created = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(manifest), str(target)],
        capture_output=True,
    )
    if created.returncode:
        pytest.skip("Windows runner could not create a junction")

    with pytest.raises(FilesystemError, match="reparse points"):
        add_ruff_config(root)
    assert manifest.is_junction()
    assert list(target.iterdir()) == []


# ---------------------------------------------------------------------------
# Symlink pointing outside the project root — must be rejected
# ---------------------------------------------------------------------------


def test_symlink_escaping_root_rejected(tmp_path):
    """A symlink inside the project that points outside must be rejected."""
    outside = tmp_path.parent / "outside_target.txt"
    outside.write_text("secret", encoding="utf-8")

    link = tmp_path / ".gitignore"
    _make_symlink(link, outside)

    with pytest.raises(
        FilesystemError, match="escapes the project root|outside the project root"
    ):
        _safe_write_path(tmp_path, ".gitignore")


def test_nested_symlink_escaping_root_rejected(tmp_path):
    """A directory component that is a symlink pointing outside must be rejected."""
    outside_dir = tmp_path.parent / "outside_dir"
    outside_dir.mkdir()

    link_dir = tmp_path / "subdir"
    _make_symlink(link_dir, outside_dir)

    with pytest.raises(
        FilesystemError, match="escapes the project root|outside the project root"
    ):
        _safe_write_path(tmp_path, "subdir/secrets.txt")


# ---------------------------------------------------------------------------
# Dangling symlink — must be rejected
# ---------------------------------------------------------------------------


def test_dangling_symlink_rejected(tmp_path):
    """A symlink pointing to a non-existent target must be rejected."""
    link = tmp_path / ".gitignore"
    _make_symlink(link, tmp_path / "nonexistent_target")

    with pytest.raises(FilesystemError, match="dangling symlink"):
        _safe_write_path(tmp_path, ".gitignore")


# ---------------------------------------------------------------------------
# Safe symlink inside the root — must succeed
# ---------------------------------------------------------------------------


def test_symlink_inside_root_allowed(tmp_path):
    """A symlink that stays within the project root must be accepted."""
    real_file = tmp_path / "real_readme.md"
    real_file.write_text("# Real", encoding="utf-8")

    link = tmp_path / "README.md"
    _make_symlink(link, real_file)

    # Should not raise — the symlink resolves inside the root.
    result = _safe_write_path(tmp_path, "README.md")
    assert result.is_relative_to(tmp_path.resolve())


# ---------------------------------------------------------------------------
# plan_fixes / apply_fixes integration: symlink escape is caught as "failed"
# ---------------------------------------------------------------------------


def test_plan_apply_symlink_escape_reports_failed(tmp_path):
    """apply_fixes must report status='failed' when the target escapes the root."""
    outside = tmp_path.parent / "escape_target.md"
    outside.write_text("owned by OS", encoding="utf-8")

    project = tmp_path / "project"
    project.mkdir()

    link = project / "README.md"
    _make_symlink(link, outside)

    from spawn.utils.doctor import ProjectHealthChecker
    from spawn.utils.doctor_fix import apply_fixes, plan_fixes

    checker = ProjectHealthChecker(project)
    checks = checker.run_all_checks()
    actions, _ = plan_fixes(project, checks, license_kind=None)

    readme_actions = [a for a in actions if a.check == "README.md"]
    # README.md already "exists" as a symlink so the checker sees it as present —
    # the action may not exist.  If it does exist, it must fail safely.
    if readme_actions:
        results = apply_fixes(readme_actions)
        for r in results:
            assert r.status in ("failed", "skipped")
        # The outside file must be unmodified.
        assert outside.read_text(encoding="utf-8") == "owned by OS"
