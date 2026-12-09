# Command Reference

## Overview

| Command | Description |
|---|---|
| `spawn` | Show the banner, version, and command list |
| `spawn create` | Scaffold a new project (interactive or non-interactive) |
| `spawn doctor` | Score a project directory's health out of 135 |
| `spawn inspect` | Inspect a repository and report what it contains (read-only) |
| `spawn onboard` | Find entry points, developer commands, and key files (read-only) |
| `spawn diagnose` | Check a repository for static configuration issues (read-only) |
| `spawn version` | Print the installed version (also `spawn --version`) |

---

## `spawn` (no arguments)

Running `spawn` with no arguments prints the ASCII banner, the installed version, and the command list. It takes no arguments and no options other than `--help`, `--install-completion` and `--show-completion`, exits 0, and writes nothing.

```
<ASCII SPAWN banner — "scaffold your next project">

v1.3.0

Commands
  create    Scaffold a new project
  doctor    Check the health of a project directory
  version   Show the installed version
  inspect   Inspect a repository (read-only)
  onboard   Find entry points and developer commands
  diagnose  Check for static repository configuration issues

Run spawn COMMAND --help for details on a command.
```

---

## `spawn create`

Creates a new project directory, writes starter files, installs dependencies, and optionally runs `git init` and `uv init`.

**Contract**

- **Arguments:** none. Options and defaults are in the flag table under *Non-interactive mode* (`--git`, `--uv`, `--no-claude-md`, `--license mit`).
- **Success:** the project is created in `./<name>`, a success panel is shown, exit code 0. `--dry-run` validates and prints the resolved config, writes nothing, exit code 0.
- **Failure:** Invalid input exits 1. An existing destination or another filesystem failure exits 3. Generation attempts to clean up its own partial output and preserves existing destinations. See [Exit codes](#exit-codes).
- **Filesystem:** writes only a new directory `./<name>`. It fails if that directory already exists (exit 3) and never modifies existing files.

### Interactive mode

Run with no flags to enter the arrow-key prompt flow:

```bash
spawn create
```

**Prompt sequence**

| Step | Prompt | When shown |
|---|---|---|
| 1 | `Project Name` | Always |
| 2 | `Choose a template` | Always |
| 3 | `Choose CLI Type` | CLI Application only |
| 4 | `Choose Project Type` | Data Project only |
| 5 | `Choose Framework` | Backend API, CLI Application, AI Chatbot, AI Agent |
| 6 | `Choose Provider` | AI Chatbot, AI Agent (filtered by framework) |
| 7 | `Select extras` | Templates with available extras |
| 8 | `Choose a license` | Always (`MIT`, `None`) |
| 9 | `Initialize Git? [Y/n]` | Always |
| 10 | `Also generate CLAUDE.md for Claude Code? [y/N]` | Always |
| 11 | `Publish to GitHub? [y/N]` | Only when Git was enabled and not in non-interactive mode |

Every menu (steps 2–8) is **arrow-key / spacebar** driven — no typed numbers.

**Template list**

```
? Choose a template (Use arrow keys)
 » Backend API
   CLI Application
   Automation Tool
   AI Chatbot
   AI Agent
   RAG System
   Data Project
   MCP Server
   Custom Structure
```

**Extras selection (checkbox)**

```
? Select extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ docker
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

Space toggles, Enter confirms. Empty selection is valid (skip all extras).

**Project Name validation**

| Rule | Detail |
|---|---|
| Allowed characters | Letters, numbers, hyphens (`-`), underscores (`_`) |
| Required | At least one letter or digit |
| Rejected examples | `my project` (space), `my/project` (slash), `---` (no alphanumeric) |

---

### Non-interactive mode

Pass `--name` to skip all prompts. `--template` is required when using `--name`.

```bash
spawn create --name my-api --template backend-api --framework fastapi --extras ruff,pytest --license mit
```

Pass `--config` to read settings from a JSON file instead of flags:

```bash
spawn create --config spawn.json
```

`--config` takes precedence over individual flags. The JSON file may contain:

```json
{
  "name": "my-api",
  "template": "backend-api",
  "framework": "fastapi",
  "provider": null,
  "cli_type": null,
  "data_type": null,
  "extras": ["ruff", "pytest"],
  "license": "mit",
  "git": true,
  "uv": true,
  "claude_md": false
}
```

**All `spawn create` flags**

| Flag | Default | Description |
|---|---|---|
| `--name` | — | Project name, up to 128 ASCII letters, digits, hyphens, or underscores. Setting this enables non-interactive mode. |
| `--template` | — | Template slug (see table below). Required with `--name`. |
| `--framework` | first available | Framework for templates that support it |
| `--provider` | first available | AI provider for chatbot/agent templates |
| `--cli-type` | `utility` | `utility` or `interactive` (CLI Application only) |
| `--data-type` | `data-analysis` | `data-analysis`, `dashboard`, `etl-pipeline`, or `machine-learning`. Display labels are accepted as aliases. |
| `--extras` | none | Comma-separated extras, e.g. `ruff,pytest` |
| `--license` | `mit` | Project license (`mit` or `none`) |
| `--git` / `--no-git` | `--git` | Initialize a Git repository |
| `--uv` / `--no-uv` | `--uv` | Initialize uv and install dependencies. `--no-uv` writes `pyproject.toml` and pip setup instructions without creating an environment or installing packages. |
| `--claude-md` / `--no-claude-md` | `--no-claude-md` | Also write `CLAUDE.md` alongside `AGENTS.md` |
| `--config` | — | Path to a JSON config file. Takes precedence over other flags; an explicit `--no-git`/`--no-uv` is ignored with a yellow warning |
| `--yes` / `-y` | false | Skip the GitHub publish prompt |
| `--dry-run` | false | Validate and print the config without creating anything |

**Template slugs**

| Slug | Display name | Frameworks | Providers | CLI types | Project types | Extras |
|---|---|---|---|---|---|---|
| `backend-api` | Backend API | fastapi, flask, django | — | — | — | ruff, pytest, docker, github-actions, pre-commit, mypy |
| `cli` | CLI Application | typer, click, argparse | — | utility, interactive | — | ruff, pytest, github-actions, pre-commit, mypy |
| `automation` | Automation Tool | — | — | — | — | ruff, pytest, github-actions, pre-commit, mypy |
| `chatbot` | AI Chatbot | pydantic-ai, openai-sdk, litellm | openai, anthropic, gemini, openrouter, ollama, groq | — | — | ruff, pytest, rich, github-actions, pre-commit, mypy |
| `agent` | AI Agent | pydantic-ai, openai-agents | openai, anthropic, gemini, openrouter, ollama, groq | — | — | ruff, pytest, github-actions, pre-commit, mypy |
| `rag` | RAG System | — | — | — | — | ruff, pytest, github-actions, pre-commit, mypy |
| `data` | Data Project | — | — | — | data-analysis, dashboard, etl-pipeline, machine-learning | ruff, pytest, github-actions, pre-commit, mypy |
| `mcp` | MCP Server | — | — | — | — | ruff, pytest, github-actions, pre-commit, mypy |

> Provider options are filtered per framework: `openai-sdk` supports `openai`, `gemini`, `openrouter`, and `groq` (`anthropic` and `ollama` are excluded). `openai-agents` supports `openai` and `openrouter`.

Pass framework, provider, CLI type, and data type only to templates that list those options. JSON fields follow the same rules. The data display labels `Data Analysis`, `Dashboard`, `ETL Pipeline`, and `Machine Learning` remain accepted in both forms.

The 128-character project-name limit leaves room for paths beneath the generated directory. Filesystem and tool limits also depend on the parent path and host configuration. If the destination path is too long, run `spawn create` from a shallower directory. Invalid names exit with code 1, and filesystem failures exit with code 3.

Blueprints generated with `--no-uv` run from the checkout. After activating the virtual environment described in the generated README, use pip 25.1 or newer and install the dependency groups:

```bash
python -m pip install "pip>=25.1"
python -m pip install --group runtime --group dev
```

Use `--group runtime` alone for application dependencies. The `dev` group includes the default test tools and any selected development tools. Blueprints that use pytest for their starter tests include it in development dependencies by default. Django uses `python manage.py test` by default and adds `pytest` and `pytest-django` when selected. The `pytest` extra still enables template-specific configuration and selected CI integration.

> Custom Structure is interactive-only. It is not available via `--template`.

---

### Per-template prompt flows

#### Backend API

```
? Choose a framework (Use arrow keys)
 » fastapi
   flask
   django

? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ docker
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

| Framework | Run command |
|---|---|
| fastapi | `uv run uvicorn app.main:app --reload` |
| flask | `uv run python run.py` |
| django | `uv run python manage.py runserver` |

---

#### CLI Application

```
? Choose CLI Type (Use arrow keys)
 » utility
   interactive

? Choose a framework (Use arrow keys)
 » typer
   click
   argparse

? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

| CLI type | Run command |
|---|---|
| utility | `uv run python -m src.main hello` |
| interactive | `uv run python -m src.main greet` |

---

#### Automation Tool

```
? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

Run: `uv run python -m src.main`

---

#### AI Chatbot

```
? Choose a framework (Use arrow keys)
 » pydantic-ai
   openai-sdk
   litellm

? Choose a provider (Use arrow keys)
 » openai
   anthropic   ← pydantic-ai, litellm
   gemini
   openrouter
   ollama      ← pydantic-ai, litellm
   groq

? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ rich
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

Run: add provider API key to `.env`, then `uv run python -m src.main`

---

#### AI Agent

```
? Choose a framework (Use arrow keys)
 » pydantic-ai
   openai-agents

? Choose a provider (Use arrow keys)
 » openai
   anthropic   ← pydantic-ai only
   ...

? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

Run: add provider API key to `.env`, then `uv run python -m src.main`

---

#### RAG System

No framework or provider prompt. Requires `OPENAI_API_KEY` in `.env`.

```
? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

Run: `uv run python -m src.main` (auto-ingests `data/` on first run)

---

#### Data Project

```
? Choose Project Type (Use arrow keys)
 » Data Analysis
   Dashboard
   ETL Pipeline
   Machine Learning

? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

| Type | Run command |
|---|---|
| Data Analysis | `uv run jupyter notebook` |
| Dashboard | `uv run streamlit run dashboard/app.py` |
| ETL Pipeline | `uv run python -m pipelines.run` |
| Machine Learning | `uv run python src/train.py` |

---

#### MCP Server

No framework or provider prompt.

```
? Select extras (space to toggle, enter to confirm)
 ○ ruff
 ○ pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

Run: `uv run python -m src.server` (waits on stdio for an MCP client to connect)

---

#### Custom Structure

The last option in the template picker. After selecting it, Spawn switches to a different flow:

1. Paste your folder/file layout (Tree, Markdown list, or Indented format) then Ctrl+D
2. Spawn previews the detected folder/file count
3. `Initialize Git? [Y/n]`
4. `Also generate CLAUDE.md for Claude Code? [y/N]`
5. `Initialize uv? [Y/n]`
6. *(if uv)* `Dependencies (comma separated, optional):`
7. *(if uv)* Optional Setup checkbox — `Ruff`, `Pytest`, `Pre-commit`, `Dockerfile`, `Mypy`
8. `Additional ignore patterns (optional, comma separated):`
9. `Proceed? [Y/n]`

If the pasted structure contains a `README.md` or `.gitignore` entry, Spawn populates those files with generated content instead of leaving them empty.

---

### Generated files (every project)

Every generated project includes:

| File | Contents |
|---|---|
| `README.md` | Template-specific content with project name, structure, setup, and run instructions |
| `AGENTS.md` | Agent context file with project structure, setup, and conventions |
| `CHANGELOG.md` | Keep a Changelog starter documenting the initial release |
| `LICENSE` | MIT license (when `--license mit`, the default) |
| `.gitignore` | Python defaults (`.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, etc.) |
| `.spawn/meta.json` | `intent`, `framework`, `provider`, `spawn_version`, `created_at`, `generator`, `git`, `uv`, `source` |

If `--claude-md` was passed (or `"claude_md": true` in the config file), a `CLAUDE.md` file identical to `AGENTS.md` is also written.

`.spawn/meta.json` example:

```json
{
  "intent": "backend-api",
  "framework": "fastapi",
  "provider": null,
  "spawn_version": "1.3.0",
  "created_at": "2026-01-01T00:00:00+00:00",
  "generator": "blueprint",
  "git": true,
  "uv": true,
  "source": null
}
```

---

### GitHub publishing

After a successful creation, if Git was enabled, Spawn asks:

```
Publish to GitHub? [y/N]: y
Repository URL: https://github.com/your-username/my-project
```

Supported URL formats: `https://github.com/user/repo`, `https://github.com/user/repo.git`, `git@github.com:user/repo.git`.

Spawn stages all files, creates the initial commit, renames the branch to `main`, adds the remote, and pushes.

> The repository must already exist on GitHub. Spawn connects to it; it does not create it.

In non-interactive mode or when `--yes` / `-y` is passed, the publish prompt is skipped automatically.

---

### Error cases

Create errors use the exit code for their failure category. Generation attempts to clean up only the directory created during the run. See [Exit codes](#exit-codes) for invalid input (1), usage errors (2), destination conflicts and filesystem errors (3), toolchain errors (4), generation errors (5), and cancellation (130).

---

## `spawn doctor`

Scores the current directory (or a given path) for project health. All checks are filesystem-based — nothing is executed or sent over the network.

**Contract**

- **Arguments:** `[PATH]`, default `.`.
- **Options:** `--fix`, `--dry-run`, `--yes` / `-y`, `--license TEXT`; all off/unset by default, and the last three only apply with `--fix`.
- **Success:** prints the health report (score out of 135, rating, recommendations). Exits code 0 when the project health rating is Fair, Good, or Excellent (≥ 50%).
- **Failure:** a path that does not exist or is not a directory prints `❌ message`, exit code 1. A project whose health rating is 'Needs Attention' (< 50%) exits code 1 (providing an automated gate for CI workflows). Declining the `--fix` confirmation exits 130.
- **Filesystem:** plain `spawn doctor` is read-only. `spawn doctor --fix` creates missing files and can append missing Python tool sections to a valid `pyproject.toml`. `--fix --dry-run` writes nothing.

```bash
spawn doctor
spawn doctor ./path/to/project
```

### Remediation with `--fix`

`spawn doctor --fix` scans the project and automatically creates missing standard files and configuration.

```bash
# Automatically create missing files and config
spawn doctor --fix
spawn doctor ./path/to/project --fix

# Preview what would change without writing to disk
spawn doctor --fix --dry-run

# Run non-interactively without the confirmation prompt
spawn doctor --fix --yes

# Also add an MIT license if missing
spawn doctor --fix --license mit
```

**Doctor flags**

| Flag | Default | Description |
|---|---|---|
| `path` | `.` | Path to the project directory to check |
| `--fix` | false | Create missing files and append missing tool configuration when safe |
| `--dry-run` | false | With `--fix`: show what would change without writing |
| `--yes` / `-y` | false | With `--fix`: skip the confirmation prompt |
| `--license` | — | With `--fix`: also add a LICENSE (`mit`) |

**Guarantees**

- Automatic Python fixes require a readable, valid `pyproject.toml` with a named `[project]` table. This includes mixed-language repositories with that metadata. Python test scaffolding, CI, Ruff hooks, agent setup instructions, and the Python `.gitignore` are left for manual setup in other repositories. README, changelog, Git initialization, and an explicitly requested license remain available.
- Doctor preserves existing tool settings, comments, and line endings. New content follows the last newline convention in the file, defaulting to LF. If adding a section requires editing an inline table or other existing configuration, Doctor lists it under manual actions.
- For TOML updates, Doctor stages and validates the append before replacing the file. It rejects linked or unsupported targets. If the staged file cannot preserve the original ownership or access permissions, including Windows discretionary ACLs and Linux POSIX ACLs, Doctor leaves the update for manual editing. It checks for concurrent changes before replacement. Filesystem replacement cannot exclude every change made by an external writer in the final interval before the replacement.
- Doctor prints commands such as `uv add --dev ...` after applying relevant fixes. You run those commands separately to install packages.

**All checks**

| Check | Category | Weight |
|---|---|---|
| README.md | Documentation | 10 |
| AGENTS.md | Documentation | 5 |
| LICENSE | Documentation | 5 |
| CHANGELOG.md | Documentation | 5 |
| Git repository | Version Control | 15 |
| .gitignore | Version Control | 10 |
| Tests directory | Testing | 15 |
| Pytest configured | Testing | 10 |
| pyproject.toml | Configuration | 10 |
| .env.example | Configuration | 5 |
| Ruff configured | Code Quality | 10 |
| Type checker | Code Quality | 10 |
| Pre-commit | Code Quality | 5 |
| Dockerfile | Automation | 10 |
| GitHub Actions | Automation | 10 |

**Max score: 135**

**Score tiers**

| Score | Label |
|---|---|
| ≥ 90% | Excellent |
| 70–89% | Good |
| 50–69% | Fair |
| < 50% | Needs Attention |

---

## `spawn inspect`

```
spawn inspect [PATH] [--json] [--verbose | -v]
```

Statically inspects a repository and reports its languages, frameworks, declared dependencies, package managers, engineering tooling and layout. `PATH` defaults to `.`. Every positive finding carries repository-relative evidence.

| Option | Effect |
|---|---|
| `--json` | Print the full report as JSON on stdout (`schema_version` `"1.0"`); errors go to stderr |
| `--verbose`, `-v` | Show all dependencies, all top-level entries and evidence paths |

### Safety

`spawn inspect` is read-only and static. It never executes or imports repository code, installs dependencies, uses the network or writes to the repository. Symbolic links and directory junctions are listed as skipped, never followed. Files are read with a 1 MB cap. `.env` files are never read.

### Human output

Sections, in order: header, **Project overview** (primary language, framework, package manager, origin, Spawn version for Spawn-generated projects), **Technology** (languages, other frameworks, dependencies), **Tooling** (tools, CI, containers, databases), **Repository structure** (file/directory counts, top-level entries, structure markers), **Diagnostics**, and a final status line.

State markers:

| Marker (ASCII) | State | Meaning |
|---|---|---|
| `✓` (`+`) | detected | A direct static indicator exists |
| `~` | inferred | Indirect evidence only (for example a declared dependency without config); the detail says why |
| `?` | unknown | The check could not be completed |
| `○` (`-`) | not detected / not checked | Looked for and absent, or not looked for |

The framework line is suffixed `inferred` when the primary framework rests on a dependency declaration alone. Diagnostics list warnings and errors with a stable code (for example `discovery.permission_denied`, `framework.malformed_manifest`) and the affected path. A report with warnings ends `Inspection partial: findings may be incomplete`.

### JSON output

`--json` writes one JSON document to stdout and nothing else. `target.root` is always `"."`; no absolute path is emitted. Fields: `schema_version`, `status`, `generated_at`, `target`, `recorded_metadata`, `summary`, `structure`, `findings`, `analyzer_results`, `diagnostics`.

```bash
spawn inspect ./my-project --json
```

### Inspect exit codes

| Code | When |
|---|---|
| 0 | Inspection complete or partial (a partial report still prints) |
| 7 | Path missing, not a directory or unreadable; or the repository root could not be scanned (status `failed`) |
| 10 | Unexpected error |

With `--json`, an invalid path prints the message to stderr, leaves stdout empty and exits 7. An unexpected error in `--json` mode also prints to stderr only (`SPAWN_DEBUG=1` raises the traceback).

### Limitations

See [Supported technologies](inspection/supported-technologies.md#limitations) for what is and is not detected.

---

## `spawn onboard`

```bash
spawn onboard [PATH] [--json] [--verbose] [--no-color]
```

The path defaults to the current directory. The terminal view shows a compact overview, suggested commands, key files and folders, and notes. `--verbose` reveals evidence and alternate commands, and expands stderr diagnostic summaries to individual codes with relative paths. `--no-color` and `NO_COLOR` disable terminal styling. Redirected output is plain text.

`--json` emits one object on stdout with the complete set of projected alternatives. `--verbose` only changes diagnostic detail on stderr in JSON mode. See the [onboarding report contract](onboarding-report.md).

| Exit | Meaning |
| --- | --- |
| `0` | Complete or partial report, including empty repositories and recoverable warnings |
| `2` | Invalid command-line syntax or options |
| `7` | Invalid, unreadable, or non-directory root, or fatal discovery failure |
| `10` | Unexpected onboarding failure |
| `130` | Interrupted |

Onboarding reads static evidence and leaves the repository untouched. Suggested commands are for review. Their tools, dependencies, and runtime behavior have not been verified.

## `spawn version`

Prints the installed version. `spawn --version` prints the same line. No other arguments or options; exit code 0; writes nothing.

```bash
spawn version
# Spawn v1.3.0
spawn --version
# Spawn v1.3.0
```

---

## `spawn diagnose`

```text
spawn diagnose [PATH] [--json] [--verbose] [--no-color] [--fail-on warning|error]
```

The default path is the current directory. Diagnose reports static Python
configuration issues and the coverage of the checks it ran. Use `--verbose`
for rule IDs and coverage reasons. Use `--no-color` for plain terminal text.
The [rule catalog](diagnostics-report.md#python-checks) explains the evidence
and supported configurations. Installed wheels ship the same catalog at
`spawn/diagnostics/report.md`. Run `python -m pip show -f spawnio` in the
installation environment to locate it.

Use `--json` for a single UTF-8 schema 1.0 object with a trailing newline.
`--verbose` and `--no-color` leave JSON bytes unchanged. Complete analysis
and partial analysis both emit a report. Fatal root or discovery errors leave
stdout empty and print a generic message to stderr. Reports with zero findings
can still be incomplete or have no applicable checks. `coverage: complete`
can coexist with `status: partial` when a rule cannot reach a conclusion.
`is_clean` requires a complete report, at least one passing rule, and zero findings.

An explicitly supplied root symlink or Windows junction is resolved to the
repository to analyze. Links encountered inside that repository are skipped,
including links whose targets are inside the repository.

By default, complete analysis exits 0 even with findings. The optional
threshold exits 8 for complete analysis with a warning or error at
`--fail-on warning`, or with an error at `--fail-on error`. Partial
analysis always exits 9, even without `--fail-on`. Partial reports retain
confirmed findings, including those at or above the requested threshold.

```bash
status=0
spawn diagnose . --json --fail-on warning > diagnostics.json || status=$?
case "$status" in
  0) echo "Analysis complete. Review report status and findings in diagnostics.json" ;;
  8) echo "Review findings in diagnostics.json" >&2 ;;
  9) echo "Review unresolved checks and any confirmed findings in diagnostics.json" >&2 ;;
  *) echo "Diagnose failed with exit $status" >&2 ;;
esac
exit "$status"
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success (including a valid `--dry-run`, and GitHub publishing skipped) |
| 1 | Invalid input or config (bad name, option value, config file, unknown template; `spawn doctor` bad path/flags, or project score in 'Needs Attention' [< 50%]) |
| 2 | CLI usage error (such as an unknown option or invalid option choice) |
| 3 | Filesystem error (directory already exists, OS error while writing) |
| 4 | Toolchain error (`git` or `uv` missing or failed) |
| 5 | Generation / template error |
| 6 | Publish error (GitHub publishing failed) |
| 7 | Invalid or unreadable repository path, or failed discovery (inspect, onboard, diagnose) |
| 8 | Diagnose completed with a finding at or above the requested threshold |
| 9 | Diagnose produced a partial report, even without `--fail-on` |
| 10 | Unexpected error. Diagnose reports a generic error on stderr even with `SPAWN_DEBUG=1` |
| 130 | Cancelled (Ctrl+C, EOF, or declining the final prompt) |

Failures that happen after the project was created (for example a failed
GitHub publish) exit non-zero while the generated project remains on disk.
`spawn doctor --fix` action failures are reported in the output and do not
change the exit code.
