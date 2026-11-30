"""Documentation consistency checks."""

import re
from pathlib import Path

from spawn.cli.app import DIAGNOSE_FINDINGS_EXIT_CODE, DIAGNOSE_PARTIAL_EXIT_CODE
from spawn.cli.errors import UNEXPECTED_EXIT_CODE
from spawn.core import exceptions
from spawn.inspection import exceptions as inspection_exceptions
from spawn.utils.doctor import ProjectHealthChecker

ROOT = Path(__file__).resolve().parent.parent
COMMANDS = ROOT / "docs" / "commands.md"


def _documented_codes() -> set[int]:
    text = COMMANDS.read_text(encoding="utf-8")
    section = text.split("## Exit codes", 1)[1]
    section = re.split(r"\n## ", section, maxsplit=1)[0]
    return {int(m) for m in re.findall(r"^\|\s*(\d+)\s*\|", section, re.MULTILINE)}


def test_exit_codes_table_matches_code():
    expected = {
        cls.exit_code
        for module in (exceptions, inspection_exceptions)
        for cls in vars(module).values()
        if isinstance(cls, type) and issubclass(cls, exceptions.SpawnError)
    }
    expected |= {0, 2, 130, UNEXPECTED_EXIT_CODE}
    expected |= {DIAGNOSE_FINDINGS_EXIT_CODE, DIAGNOSE_PARTIAL_EXIT_CODE}
    assert _documented_codes() == expected


def test_no_stale_exit_code_text():
    assert "0 (error printed)" not in COMMANDS.read_text(encoding="utf-8")


def test_no_load_project_references():
    files = [*(ROOT / "docs").rglob("*.md")]
    for n in ("README.md", "CLAUDE.md", "CONTRIBUTING.md"):
        p = ROOT / n
        if p.is_file():
            files.append(p)
    offenders = [
        str(f.relative_to(ROOT))
        for f in files
        if "load_project" in f.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_doctor_weights_table_matches_code():
    text = COMMANDS.read_text(encoding="utf-8")
    section = text.split("**All checks**", 1)[1].split("**Max score:", 1)[0]
    weights = [
        int(m)
        for m in re.findall(r"^\|\s*[^|]+\|\s*[^|]+\|\s*(\d+)\s*\|$", section, re.M)
    ]
    checks = ProjectHealthChecker().run_all_checks()
    assert len(weights) == len(checks)
    assert sorted(weights) == sorted(check.weight for check in checks)
    assert sum(weights) == sum(check.weight for check in checks) == 135
