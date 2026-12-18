#!/usr/bin/env bash
# Install the built wheel into independent base and MCP environments.
# Usage: smoke.sh [EXPECTED_VERSION]   (run from the repo root after `uv build`)
# SPAWN_SMOKE_WHEEL can select a candidate outside dist/.
set -euo pipefail

root="$PWD"
work="$(mktemp -d)"
if [ -n "${SPAWN_SMOKE_WHEEL:-}" ]; then
  wheel="$SPAWN_SMOKE_WHEEL"
else
  wheels=("$root"/dist/*.whl)
  [ "${#wheels[@]}" -eq 1 ] || { echo "Select one wheel with SPAWN_SMOKE_WHEEL" >&2; exit 1; }
  wheel="${wheels[0]}"
fi
[ -f "$wheel" ] || { echo "Candidate wheel was not found" >&2; exit 1; }
wheel="$(cd "$(dirname "$wheel")" && pwd)/$(basename "$wheel")"
uv venv "$work/venv"
if [ -d "$work/venv/Scripts" ]; then bin="$work/venv/Scripts"; else bin="$work/venv/bin"; fi
uv pip install --python "$work/venv" "$wheel"

spawn="$bin/spawn"
version_out="$("$spawn" version)"
echo "$version_out"
[ "$("$spawn" --version)" = "$version_out" ] || { echo "Version commands disagree" >&2; exit 1; }
installed="$("$bin/python" -c 'from importlib.metadata import version; print(version("spawnio"))')"
[ "${version_out##*v}" = "$installed" ] || { echo "CLI and wheel versions disagree" >&2; exit 1; }
if [ -n "${1:-}" ]; then
  built="${version_out##*v}"
  if [ "$built" != "$1" ]; then
    echo "Built version '$built' does not match expected '$1'" >&2
    exit 1
  fi
fi
"$spawn" --help > /dev/null
"$bin/python" -c 'from importlib.resources import files; from pathlib import Path; import sys; assert files("spawn.diagnostics").joinpath("report.md").read_bytes() == Path(sys.argv[1]).read_bytes()' "$root/docs/diagnostics-report.md"
"$bin/python" - <<'PY'
from importlib.metadata import metadata, requires
from importlib.util import find_spec

assert find_spec("mcp") is None
assert "mcp" in metadata("spawnio").get_all("Provides-Extra")
requirement, = [row for row in requires("spawnio") if row.startswith("mcp")]
assert 'extra == "mcp"' in requirement or "extra == 'mcp'" in requirement
PY

cd "$work"
"$spawn" create --name ci-smoke --template mcp --no-git --no-uv --yes
for f in README.md AGENTS.md .spawn/meta.json; do
  test -f "ci-smoke/$f" || { echo "missing ci-smoke/$f" >&2; exit 1; }
done
"$bin/python" -c 'import json,sys; assert json.load(open("ci-smoke/.spawn/meta.json", encoding="utf-8"))["spawn_version"] == sys.argv[1]' "$installed"

# inspect must be valid JSON and must not touch the project
before="$(cd ci-smoke && find . -type f | sort)"
(cd ci-smoke && "$spawn" inspect . --json) | "$bin/python" -c 'import json,sys; assert "schema_version" in json.load(sys.stdin)'
(cd ci-smoke && "$spawn" onboard . --json) | "$bin/python" -c 'import json,sys; r=json.load(sys.stdin); assert r["schema_version"] == "1.0" and r["repository"]["name"] == "ci-smoke" and "commands" in r'
after="$(cd ci-smoke && find . -type f | sort)"
[ "$before" = "$after" ] || { echo "Read-only commands changed ci-smoke" >&2; exit 1; }

expect_exit() {
  want="$1"; shift
  set +e; "$@" > /dev/null 2>&1; got=$?; set -e
  [ "$got" -eq "$want" ] || { echo "'$*' exited $got, expected $want" >&2; exit 1; }
}
expect_exit 1 "$spawn" create --name x --template nope
expect_exit 2 "$spawn" create --bogus
expect_exit 7 "$spawn" onboard missing --json

mkdir -p diagnose-smoke/tests diagnose-partial
printf '[project]\nname = "diagnose-smoke"\n[tool.pytest.ini_options]\ntestpaths = ["tests"]\n[tool.ruff]\nline-length = 88\n' > diagnose-smoke/pyproject.toml
for f in README.md AGENTS.md LICENSE CHANGELOG.md .gitignore; do
  touch "diagnose-smoke/$f"
done
"$spawn" doctor diagnose-smoke > /dev/null
(cd diagnose-smoke && "$spawn" diagnose --json) |
  "$bin/python" -c 'import json,sys; r=json.load(sys.stdin); assert r["schema_version"] == "1.0" and r["status"] == "complete" and r["is_clean"]'
printf '[project]\nname = "diagnose-smoke"\n[tool.pytest.ini_options]\ntestpaths = ["missing"]\n' > diagnose-smoke/pyproject.toml
"$spawn" diagnose diagnose-smoke --json |
  "$bin/python" -c 'import json,sys; r=json.load(sys.stdin); row=next(x for x in r["outcomes"] if x["rule_id"] == "py-test-001"); assert row["findings"][0]["evidence"] == [{"path": "pyproject.toml", "line": None, "key": "tool.pytest.ini_options.testpaths"}]'
expect_exit 8 "$spawn" diagnose diagnose-smoke --json --fail-on warning
printf '[project]\nname = "diagnose-partial"\n[tool.pytest.ini_options]\ntestpaths = ["tests/*"]\n' > diagnose-partial/pyproject.toml
expect_exit 9 "$spawn" diagnose diagnose-partial --json --fail-on warning
expect_exit 9 "$spawn" diagnose diagnose-partial --json
expect_exit 7 "$spawn" diagnose missing --json

status=0
"$bin/spawn-mcp" --root diagnose-smoke > "$work/mcp-stdout" 2> "$work/mcp-hint" || status=$?
if [ "$status" -ne 2 ] || [ -s "$work/mcp-stdout" ] || ! grep -Fq 'spawnio[mcp]' "$work/mcp-hint"; then
  echo "Base spawn-mcp did not provide the optional installation hint" >&2
  exit 1
fi

snapshot() {
  "$bin/python" - "$1" <<'PY'
from hashlib import sha256
from pathlib import Path
import sys

root = Path(sys.argv[1])
for path in sorted(root.rglob("*")):
    digest = sha256(path.read_bytes()).hexdigest() if path.is_file() else "directory"
    print(path.relative_to(root).as_posix(), digest)
PY
}

before="$(snapshot diagnose-smoke)"
python_example="$root/examples/python/repository_report.py"
"$bin/python" "$python_example" diagnose-smoke --json diagnose |
  "$bin/python" -c 'import json,sys; r=json.load(sys.stdin); assert r["status"] == "complete" and r["severity_counts"]["warning"] == 1'
expect_exit 2 "$bin/python" "$python_example" diagnose-partial
expect_exit 1 "$bin/python" "$python_example" missing

# A constraint pins the SDK while leaving the wheel's extra responsible for
# selecting it. An incomplete extra therefore fails the import below.
"$bin/python" - "$root/uv.lock" > "$work/mcp-constraint.txt" <<'PY'
from pathlib import Path
import sys
import tomllib

lock = tomllib.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
sdk, = [package["version"] for package in lock["package"] if package["name"] == "mcp"]
print(f"mcp=={sdk}")
PY
wheel_uri="$("$bin/python" -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).as_uri())' "$wheel")"
uv venv --python "$bin/python" "$work/mcp-venv"
if [ -d "$work/mcp-venv/Scripts" ]; then
  mcp_bin="$work/mcp-venv/Scripts"
  mcp_executable="$mcp_bin/spawn-mcp.exe"
else
  mcp_bin="$work/mcp-venv/bin"
  mcp_executable="$mcp_bin/spawn-mcp"
fi
uv pip install --python "$work/mcp-venv" --constraint "$work/mcp-constraint.txt" "spawnio[mcp] @ $wheel_uri"
"$mcp_bin/python" -c 'from importlib.metadata import version; from pathlib import Path; import sys; assert "mcp==" + version("mcp") == Path(sys.argv[1]).read_text().strip()' "$work/mcp-constraint.txt"
mcp_example="$root/examples/mcp/smoke_client.py"
"$mcp_bin/python" "$mcp_example" --executable "$mcp_executable" --root diagnose-smoke
expect_exit 2 "$mcp_bin/python" "$mcp_example" --executable "$mcp_executable" --root diagnose-partial
[ "$(snapshot diagnose-smoke)" = "$before" ] || { echo "Consumers changed diagnose-smoke" >&2; exit 1; }

echo "smoke OK"
