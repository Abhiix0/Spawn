"""Security and dispatch validation tests for Spawn release automation."""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
NOTIFY_SCRIPT = ROOT / ".github" / "scripts" / "notify-spawnweb.sh"


def _bash_candidates() -> Iterator[str]:
    if sys.platform == "win32":
        git = shutil.which("git")
        git_roots = [Path(git).parent.parent] if git else []
        git_roots.extend(
            Path(os.environ[key]) / "Git"
            for key in ("ProgramFiles", "ProgramFiles(x86)")
            if key in os.environ
        )
        if local_app_data := os.environ.get("LOCALAPPDATA"):
            git_roots.append(Path(local_app_data) / "Programs" / "Git")
        for root in git_roots:
            bash = root / "bin" / "bash.exe"
            if bash.is_file():
                yield str(bash)

    for directory in os.get_exec_path():
        if candidate := shutil.which("bash", path=directory or os.curdir):
            yield os.path.abspath(candidate)


def _bash_executable(candidates: Iterable[str]) -> str | None:
    for candidate in dict.fromkeys(candidates):
        try:
            probe = subprocess.run(
                [
                    candidate,
                    "--noprofile",
                    "--norc",
                    "-c",
                    '[[ -n "$BASH_VERSION" && -f "$1" ]] && printf bash-ready',
                    "bash-probe",
                    NOTIFY_SCRIPT.as_posix(),
                ],
                env={
                    key: value for key, value in os.environ.items() if key != "BASH_ENV"
                },
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0 and probe.stdout == b"bash-ready":
            return candidate
    return None


@pytest.mark.parametrize("unusable", ["nonzero", "wrong-output", "timeout", "missing"])
def test_bash_discovery_falls_back_from_unusable_candidate(monkeypatch, unusable):
    launcher = "path with spaces/unusable bash.exe"
    bash = "another path with spaces/bin/bash.exe"
    attempted = []

    def run(args, **kwargs):
        attempted.append(args[0])
        assert kwargs["timeout"] > 0
        assert args[-1] == NOTIFY_SCRIPT.as_posix()
        if args[0] == launcher:
            if unusable == "timeout":
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            if unusable == "missing":
                raise FileNotFoundError(launcher)
            if unusable == "nonzero":
                return subprocess.CompletedProcess(args, 1, b"", b"WSL launch failed")
            return subprocess.CompletedProcess(args, 0, b"", b"")
        return subprocess.CompletedProcess(args, 0, b"bash-ready", b"")

    monkeypatch.setattr(subprocess, "run", run)
    assert _bash_executable([launcher]) is None
    assert _bash_executable([launcher, bash]) == bash
    assert attempted == [launcher, launcher, bash]


def _setup_mock_tools(tmp_path: Path, gh_script: str) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)

    gh_path = bin_dir / "gh"
    gh_path.write_text(gh_script, encoding="utf-8", newline="\n")
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    if shutil.which("jq") is None:
        jq_path = bin_dir / "jq"
        jq_py = bin_dir / "jq_shim.py"
        jq_py.write_text(
            "import json, sys\n"
            "args = sys.argv[1:]\n"
            "vals = {}\n"
            "i = 0\n"
            "while i < len(args):\n"
            "    if args[i] == '--arg' and i + 2 < len(args):\n"
            "        vals[args[i + 1]] = args[i + 2]\n"
            "        i += 3\n"
            "    else:\n"
            "        i += 1\n"
            "print(json.dumps({'event_type': 'spawn-release-published', 'client_payload': {\n"
            "    'version': vals['version'], 'tag': vals['tag'],\n"
            "    'source': vals['source'], 'commit': vals['commit']\n"
            "}}, separators=(',', ':')))\n",
            encoding="utf-8",
            newline="\n",
        )
        import sys

        py_exe = Path(sys.executable).as_posix()
        jq_path.write_text(
            f'#!/usr/bin/env bash\n"{py_exe}" "{jq_py.as_posix()}" "$@"\n',
            encoding="utf-8",
            newline="\n",
        )
        jq_path.chmod(jq_path.stat().st_mode | stat.S_IXUSR)

    return bin_dir


def test_all_workflows_pin_third_party_actions_to_full_commit_shas():
    for workflow in sorted(WORKFLOWS_DIR.glob("*.yml")):
        text = workflow.read_text(encoding="utf-8")
        uses_refs = re.findall(r"^\s*-?\s*uses:\s*([^\s#]+)", text, re.MULTILINE)
        for ref in uses_refs:
            if ref.startswith("./"):
                continue
            assert re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}", ref), (
                f"{workflow.name} has unpinned action reference: {ref}"
            )


def test_publish_workflow_isolates_credentials_and_guards_dispatch():
    text = (WORKFLOWS_DIR / "publish.yml").read_text(encoding="utf-8")
    build_block = text.split("build-and-publish:", 1)[1].split("notify-spawnweb:", 1)[0]
    notify_block = text.split("notify-spawnweb:", 1)[1]

    assert "environment: pypi" in build_block
    assert "if: github.repository == 'Abhiix0/Spawn'" in text
    assert "id-token: write" in build_block
    assert "SPAWNWEB_" not in build_block

    assert "needs: build-and-publish" in notify_block
    assert "success()" in notify_block
    assert "vars.SPAWNWEB_SYNC_ENABLED == 'true'" in notify_block
    assert "!github.event.release.prerelease" in notify_block
    assert "!github.event.release.draft" in notify_block
    assert "environment: spawnweb-sync" in notify_block
    assert "id-token: write" not in notify_block
    assert "contents: read" in notify_block
    assert "timeout-minutes:" in notify_block


def test_notify_script_dry_run_prerelease_validation_and_missing_secret(tmp_path):
    bash = _bash_executable(_bash_candidates())
    if bash is None:
        reason = "No functioning Bash interpreter with access to the Spawn checkout was found"
        if sys.platform == "linux" and os.environ.get("CI", "").lower() == "true":
            pytest.fail(reason)
        pytest.skip(reason)

    # Git Bash needs LF shell input and the version check expects an LF TOML line.
    script = tmp_path / NOTIFY_SCRIPT.name
    script.write_text(
        NOTIFY_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8", newline="\n"
    )
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(project, encoding="utf-8", newline="\n")
    command = [bash, script.as_posix()]

    gh_calls = tmp_path / "gh_calls.log"
    bin_dir = _setup_mock_tools(
        tmp_path,
        f'#!/usr/bin/env bash\ncat >> "{gh_calls.as_posix()}"\nexit 0\n',
    )
    project_ver = re.search(
        r'^version = "([^"]+)"',
        project,
        re.M,
    ).group(1)

    base_env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "GITHUB_REPOSITORY": "Abhiix0/Spawn",
        "GITHUB_SHA": "a" * 40,
        "SPAWNWEB_REPOSITORY": "Abhiix0/Spawnweb",
    }

    # 1. Valid dry-run prints only minimal release identifiers and does not call gh
    dry = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            **base_env,
            "RELEASE_TAG": f"v{project_ver}",
            "SPAWNWEB_DISPATCH_DRY_RUN": "true",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry.returncode == 0, dry.stderr
    payload_line = dry.stdout.strip().splitlines()[-1]
    payload = json.loads(payload_line)
    assert payload == {
        "event_type": "spawn-release-published",
        "client_payload": {
            "version": project_ver,
            "tag": f"v{project_ver}",
            "source": "Abhiix0/Spawn",
            "commit": "a" * 40,
        },
    }
    assert not gh_calls.exists()

    for source in ("Vedikgannoji/Spawn", "other/Spawn", "", "invalid source"):
        rejected = subprocess.run(
            command,
            cwd=tmp_path,
            env={
                **base_env,
                "GITHUB_REPOSITORY": source,
                "RELEASE_TAG": f"v{project_ver}",
                "SPAWNWEB_DISPATCH_DRY_RUN": "true",
            },
            capture_output=True,
            text=True,
            check=False,
        )
        assert rejected.returncode == 1
        assert "canonical Abhiix0/Spawn" in rejected.stderr
        assert not gh_calls.exists()

    # 2. Prerelease tags are skipped cleanly without calling gh
    pre = subprocess.run(
        command,
        cwd=tmp_path,
        env={**base_env, "RELEASE_TAG": f"v{project_ver}rc1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert pre.returncode == 0
    assert "skipped" in pre.stdout.lower()
    assert not gh_calls.exists()

    # 3. Missing GH_TOKEN fails cleanly without leaking credentials
    missing_secret = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            **base_env,
            "RELEASE_TAG": f"v{project_ver}",
            "SPAWNWEB_DISPATCH_DRY_RUN": "false",
            "GH_TOKEN": "",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing_secret.returncode == 1
    assert "SPAWNWEB_DISPATCH_TOKEN" in missing_secret.stderr

    # 4. Mismatched version or invalid repo/commit fails cleanly
    mismatch = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            **base_env,
            "RELEASE_TAG": "v9.9.9",
            "SPAWNWEB_DISPATCH_DRY_RUN": "true",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert mismatch.returncode == 1

    bad_repo = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            **base_env,
            "RELEASE_TAG": f"v{project_ver}",
            "SPAWNWEB_REPOSITORY": "invalid repo name!",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_repo.returncode == 1

    # 5. Live dispatch retries transient gh failures and never logs the token
    attempts_file = tmp_path / "attempts.txt"
    summary_file = tmp_path / "summary.md"
    bin_retry = _setup_mock_tools(
        tmp_path,
        "#!/usr/bin/env bash\n"
        f'count_file="{attempts_file.as_posix()}"\n'
        'count=0; [[ -f "$count_file" ]] && count=$(cat "$count_file")\n'
        "count=$((count + 1))\n"
        'echo "$count" > "$count_file"\n'
        "cat > /dev/null\n"
        'if [[ "$count" -eq 1 ]]; then exit 1; fi\n'
        "exit 0\n",
    )
    secret_val = "ghp_secret_must_never_appear_in_logs"
    live = subprocess.run(
        command,
        cwd=tmp_path,
        env={
            **base_env,
            "PATH": f"{bin_retry}{os.pathsep}{os.environ.get('PATH', '')}",
            "RELEASE_TAG": f"v{project_ver}",
            "SPAWNWEB_DISPATCH_DRY_RUN": "false",
            "GH_TOKEN": secret_val,
            "GITHUB_STEP_SUMMARY": str(summary_file),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert live.returncode == 0, live.stderr
    assert attempts_file.read_text(encoding="utf-8").strip() == "2"
    assert secret_val not in live.stdout
    assert secret_val not in live.stderr
    assert secret_val not in summary_file.read_text(encoding="utf-8")
