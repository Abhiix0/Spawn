"""Security and dispatch validation tests for Spawn release automation."""

import json
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
NOTIFY_SCRIPT = ROOT / ".github" / "scripts" / "notify-spawnweb.sh"


def _bash_executable() -> str | None:
    git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    if git_bash.is_file():
        return str(git_bash)
    candidate = shutil.which("bash")
    if candidate and "WindowsApps" not in candidate:
        return candidate
    return None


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
    bash = _bash_executable()
    if bash is None:
        return

    gh_calls = tmp_path / "gh_calls.log"
    bin_dir = _setup_mock_tools(
        tmp_path,
        f'#!/usr/bin/env bash\ncat >> "{gh_calls.as_posix()}"\nexit 0\n',
    )
    project_ver = re.search(
        r'^version = "([^"]+)"',
        (ROOT / "pyproject.toml").read_text(encoding="utf-8"),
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
        [bash, str(NOTIFY_SCRIPT)],
        cwd=ROOT,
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
            [bash, str(NOTIFY_SCRIPT)],
            cwd=ROOT,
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
        [bash, str(NOTIFY_SCRIPT)],
        cwd=ROOT,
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
        [bash, str(NOTIFY_SCRIPT)],
        cwd=ROOT,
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
        [bash, str(NOTIFY_SCRIPT)],
        cwd=ROOT,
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
        [bash, str(NOTIFY_SCRIPT)],
        cwd=ROOT,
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
        [bash, str(NOTIFY_SCRIPT)],
        cwd=ROOT,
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
