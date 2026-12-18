<div align="center">
  <img src="./assets/spawn-logo.svg" alt="Spawn" width="420" />
</div>

> **Start with your repo.**

Spawn is an open-source, local-first developer toolkit built to simplify how you start, understand, and work with software projects.

<div align="center">

[![PyPI](https://img.shields.io/pypi/v/spawnio?style=flat-square&color=blue)](https://pypi.org/project/spawnio/)
[![Downloads](https://img.shields.io/pypi/dm/spawnio?style=flat-square&color=brightgreen)](https://pypi.org/project/spawnio/)
[![CI](https://img.shields.io/github/actions/workflow/status/Abhiix0/Spawn/ci.yml?style=flat-square&label=build)](https://github.com/Abhiix0/Spawn/actions)
[![License](https://img.shields.io/github/license/Abhiix0/Spawn?style=flat-square&color=blueviolet)](LICENSE)

</div>

---

## Contents

- [The Problem Spawn Solves](#the-problem-spawn-solves)
- [Features](#features)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Usage](#usage)
- [Project Templates](#project-templates)
  - [1. Backend API](#1-backend-api)
  - [2. CLI Application](#2-cli-application)
  - [3. Automation Tool](#3-automation-tool)
  - [4. AI Chatbot](#4-ai-chatbot)
  - [5. AI Agent](#5-ai-agent)
  - [6. RAG System](#6-rag-system)
  - [7. Data Project](#7-data-project)
  - [8. MCP Server](#8-mcp-server)
- [Bring Your Own Structure](#bring-your-own-structure)
- [Other Commands](#other-commands)
  - [spawn doctor](#spawn-doctor)
  - [spawn version](#spawn-version)
  - [spawn onboard](#spawn-onboard)
  - [spawn diagnose](#spawn-diagnose)
  - [spawn inspect](#spawn-inspect)
  - [Publish to GitHub](#publish-to-github)
- [Running the Tests](#running-the-tests)
- [Roadmap](#roadmap)
- [What's next](#whats-next)
- [Contributing](#contributing)
- [License](#license)

---

## The Problem Spawn Solves

Starting a new project and stepping into an existing repository come with different kinds of friction.

New Python projects often begin with the same manual ritual:

```bash
mkdir my-project && cd my-project
mkdir src tests docs
touch README.md .gitignore
git init
python -m venv .venv && source .venv/bin/activate
...
```

It's repetitive. It's inconsistent. And you haven't written a single line of *real* code yet.

Existing repositories present a different challenge: understanding the structure, finding entry points and development commands, and identifying missing configuration or potential issues before you can contribute.

**Spawn simplifies both workflows, from creating a project foundation to understanding and maintaining an existing repository.**

---

## Features

| Feature | What it does |
|---|---|
| **Intent-based templates** | Backend API (FastAPI / Flask / Django), CLI Application (Typer / Click / Argparse), Automation Tool, AI Chatbot, AI Agent, RAG System, Data Project (Analysis / Dashboard / ETL / Machine Learning), MCP Server |
| **Bring your own structure** | Paste any folder layout — Tree, Markdown list, or Indented — and Spawn builds exactly that, no blueprint required |
| **Extras system** | Optional Ruff, pytest configuration, Docker, and GitHub Actions support |
| **Dependency installation** | `uv add` runs automatically with the right packages for your choices |
| **Git + uv** | Optionally runs `git init`, `uv init`, and `uv venv` |
| **Non-interactive mode** | Scaffold with `--name`/`--template`/etc. flags or a `--config` JSON file — zero prompts, safe for scripts and agents |
| **Agent context files** | Every project ships an `AGENTS.md`; add `--claude-md` for an identical `CLAUDE.md` alongside it |
| **Arrow-key menus** | Every prompt in `spawn create` is arrow-key/spacebar driven, not typed numbers |
| **GitHub publishing** | Connects your project to an existing GitHub repo and pushes the initial commit |
| **spawn doctor** | Scores your project's health out of 135, with per-category breakdowns and a prioritized next step |
| **spawn doctor --fix** | Fixes missing files and config automatically — never overwrites, never installs packages |
| **spawn inspect** | Static, read-only summary of a repository: languages, frameworks, dependencies, package managers, tooling and layout, as text or JSON |
| **spawn onboard** | Quick read-only guide to a repository's entry points, developer commands and key files |
| **spawn diagnose** | Read-only Python configuration checks with evidence and suggested next steps |

---

## Prerequisites

- **Python 3.12+** — [Download here](https://python.org/downloads)
  > `pip install spawnio` will silently return "no matching distribution" on Python < 3.12. If you're using uv, run `uv python install 3.12` to get a compatible interpreter in seconds.
- **uv** — [Install guide](https://github.com/astral-sh/uv)
- **Git** — [Download here](https://git-scm.com/downloads)

> **First time with uv?** Run `pip install uv` or check their [quickstart](https://github.com/astral-sh/uv#getting-started).

---

## Installation

**Option 1 — Install from PyPI (recommended)**

```bash
pip install spawnio
```

or, using `uv`:

```bash
uv tool install spawnio
```

or run it without installing:

```bash
uvx --from spawnio spawn create
```

You can now run `spawn` from anywhere on your machine.

**Option 2 — Install from source (for contributing)**

```bash
git clone https://github.com/Abhiix0/spawn.git
cd spawn
uv sync
uv tool install .
```

---

## Usage

### Quick overview — `spawn` with no arguments

Running `spawn` with no arguments shows the banner, the installed version, and the list of available commands — useful when you just want a reminder of what's available without starting a project flow.

```
SPAWN — scaffold your next project
v1.4.0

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

### `spawn create`

```bash
spawn create
```

Spawn walks you through a short prompt sequence. The number of steps depends on the template you pick.

**Step 1 — Name your project**

```
Project Name: my-api
```

Spawn rejects names with spaces or special characters, and tells you immediately if that directory already exists.

**Step 2 — Pick a template**

Use the arrow keys to move, Enter to select — the same pattern every prompt in Spawn follows.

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

**Step 3 — Additional prompts** *(template-dependent — framework, provider, project type, and/or extras, depending on what you picked. See [Project Templates](#project-templates) below for each one's exact flow.)*

**Step 4 — License**

```
? Choose a license (Use arrow keys)
 » MIT
   None
```

**Step 5 — Git**

```
Initialize Git? [Y/n]: Y
```

That's it. Spawn generates the project, installs dependencies, and shows you exactly what to run next.

```
╭────── ✨ Project Created Successfully ──────╮
│                                              │
│  Project      my-api                         │
│  Template     Backend API                    │
│  Git          ✓ Enabled                      │
│  UV           ✓ Initialized                  │
│  Virtual Env  ✓ Created                      │
│                                              │
│  Next Steps                                  │
│    cd my-api                                 │
│    uv run uvicorn app.main:app --reload      │
│                                              │
╰──────────────────────────────────────────────╯
```

---

## Project Templates

Every template below follows the same shape: **best for**, **structure**, **prompts you'll see**, **available extras**, and **how to run it**.

### 1. Backend API

Best for: REST APIs, microservices, backend web apps.

```
my-api/
├── app/
│   ├── api/routes/health.py   # GET / → {"status": "running"}
│   ├── core/config.py         # pydantic-settings config
│   ├── models/
│   ├── schemas/
│   ├── services/
│   └── main.py
├── tests/
│   └── test_health.py
├── .env.example
├── README.md
└── .gitignore
```

**Prompts:**

```
? Choose a framework (Use arrow keys)
 » fastapi
   flask
   django

? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ docker
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

**Available extras:** `ruff` `pytest` `docker` `github-actions` `pre-commit` `mypy`

**Run it:**

| Framework | Start command |
|---|---|
| FastAPI | `uv run uvicorn app.main:app --reload` |
| Flask | `uv run python run.py` |
| Django | `uv run python manage.py runserver` |

```bash
cd my-api
uv run uvicorn app.main:app --reload
# GET http://localhost:8000/ → {"status": "running"}
```

---

### 2. CLI Application

Best for: developer tools, automation commands, project generators, setup wizards.

```
my-cli/
├── src/
│   ├── commands/
│   ├── prompts/     # Interactive type only
│   ├── ui/           # Interactive type only
│   ├── utils/
│   └── main.py
├── tests/
├── README.md
└── .gitignore
```

**Prompts:**

```
? Choose CLI Type (Use arrow keys)
 » utility
   interactive

? Choose a framework (Use arrow keys)
 » typer
   click
   argparse

? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

**Available extras:** `ruff` `pytest` `github-actions` `pre-commit` `mypy`

**Run it:**

```bash
cd my-cli
uv run python -m src.main hello       # Utility
uv run python -m src.main greet       # Interactive
```

---

### 3. Automation Tool

Best for: scheduled jobs, data pipelines, reporting systems, integration automation.

```
my-automation/
├── src/
│   ├── workflows/
│   ├── tasks/
│   ├── integrations/
│   ├── utils/
│   └── main.py
├── logs/
├── tests/
├── .env.example
└── README.md
```

**Prompts:**

```
? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

**Available extras:** `ruff` `pytest` `github-actions` `pre-commit` `mypy`

**Run it:**

```bash
cd my-automation
uv run python -m src.main
```

---

### 4. AI Chatbot

Best for: customer support bots, study assistants, conversational AI tools.

```
my-chatbot/
├── src/
│   ├── chatbot/
│   ├── providers/
│   ├── prompts/
│   ├── memory/
│   ├── config/
│   └── main.py
├── tests/
├── .env.example
└── README.md
```

**Prompts:**

```
? Choose a framework (Use arrow keys)
 » pydantic-ai
   openai-sdk
   litellm

? Choose a provider (Use arrow keys)
 » openai
   anthropic
   gemini
   openrouter
   ollama
   groq

? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ rich
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

**Available extras:** `ruff` `pytest` `rich` `github-actions` `pre-commit` `mypy`

**Run it:**

```bash
cd my-chatbot
# Add your provider's API key to .env
uv run python -m src.main
```

---

### 5. AI Agent

Best for: task automation, research assistants, tool-calling workflows.

```
my-agent/
├── src/
│   ├── agent/
│   ├── tools/
│   ├── prompts/
│   ├── config/
│   └── main.py
├── tests/
├── .env.example
└── README.md
```

**Prompts:**

```
? Choose a framework (Use arrow keys)
 » pydantic-ai
   openai-agents

? Choose a provider (Use arrow keys)
 » openai
   anthropic
   gemini
   openrouter
   ollama
   groq

? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

> If you pick `openai-agents`, only `openai` and `openrouter` appear as provider choices — the list is filtered per framework.

**Available extras:** `ruff` `pytest` `github-actions` `pre-commit` `mypy`

**Run it:**

```bash
cd my-agent
# Add your provider's API key to .env
uv run python -m src.main
```

Every generated AI Agent project ships with one working tool (a calculator), so you can see tool-calling work immediately — no external services or extra setup beyond your chosen provider's API key.

---

### 6. RAG System

Best for: documentation Q&A, knowledge base search, document retrieval.

```
my-rag/
├── data/
│   └── sample_knowledge.md
├── src/
│   ├── knowledge/
│   ├── ingestion/
│   ├── retrieval/
│   ├── config/
│   └── main.py
├── tests/
├── chroma_db/        # created on first run
├── .env.example
└── README.md
```

**Prompts:**

```
? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

RAG System uses a fixed stack — **LlamaIndex + ChromaDB + OpenAI** — so there's no framework or provider prompt, unlike Chatbot and Agent. On first run, it automatically ingests documents from `data/` into a local ChromaDB index, then lets you ask questions against them. Requires an `OPENAI_API_KEY` (used for both the LLM and embeddings).

**Available extras:** `ruff` `pytest` `github-actions` `pre-commit` `mypy`

**Run it:**

```bash
cd my-rag
# Add OPENAI_API_KEY to .env
uv run python -m src.main
# Documents are ingested automatically on first run
```

---

### 7. Data Project

Best for: exploratory data analysis, internal dashboards, data cleaning pipelines, quick ML prototyping.

```
my-data-project/
├── data/
├── notebooks/    # Data Analysis
├── reports/      # Data Analysis
├── dashboard/    # Dashboard
├── pipelines/    # ETL Pipeline
├── models/       # Machine Learning
├── experiments/  # Machine Learning
├── src/
├── tests/
└── .env.example  # ETL Pipeline
```

**Prompts:**

```
? Choose Project Type (Use arrow keys)
 » Data Analysis
   Dashboard
   ETL Pipeline
   Machine Learning

? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

**Available extras:** `ruff` `pytest` `github-actions` `pre-commit` `mypy`

**Run it:**

| Type | Ships with | Start command |
|---|---|---|
| Data Analysis | Sample CSV + starter notebook (summary stats, saved chart) | `uv run jupyter notebook` |
| Dashboard | Streamlit app with sidebar filter + Plotly chart | `uv run streamlit run dashboard/app.py` |
| ETL Pipeline | Intentionally messy sample CSV + cleaning script (`INPUT_PATH`/`OUTPUT_PATH` via `.env`) | `uv run python -m pipelines.run` |
| Machine Learning | Labeled sample dataset + training script (`RandomForestClassifier`, logs to `experiments/`) | `uv run python src/train.py` |

```bash
# Example — Machine Learning
cd my-data-project
uv run python src/train.py
# Test accuracy: 1.0000
# Model saved to models/model.joblib
# Experiment logged to experiments/20260711_113233.json
```

---

### 8. MCP Server

Best for: exposing tools and data to Claude Desktop, Claude Code, or any MCP-compatible client.

```
my-mcp-server/
├── src/
│   ├── server.py   # FastMCP instance, one example tool + resource
│   └── __init__.py
├── tests/
│   └── test_server.py
├── .env.example
└── README.md
```

**Prompts:**

```
? Choose extras (space to toggle, enter to confirm)
 ● ruff
 ● pytest
 ○ github-actions
 ○ pre-commit
 ○ mypy
```

MCP Server uses a fixed stack — the official `mcp` Python SDK's `FastMCP` — so there's no framework or provider prompt, the same as RAG System.

**Available extras:** `ruff` `pytest` `github-actions` `pre-commit` `mypy`

**Run it:**

```bash
cd my-mcp-server
uv run python -m src.server
# Waits on stdio for an MCP client to connect
```

Then add it to your MCP client's config — see the generated project's own README.md for the exact JSON snippet.

---

## Bring Your Own Structure

None of the eight templates above fit? **Custom Structure** shows up as the last option in the same `spawn create` picker — it's not a separate command, just a different path through the same flow.

Paste any of three text formats — Unix `tree` output, a Markdown list, or plain indented hierarchy — and Spawn parses it, previews the detected folders and files, then creates the structure with the same Git and uv setup as every other template.

```
spawn create
# → Custom Structure
```

```
Paste your project structure.
Supported formats: Tree (├──/└──), Markdown list (- item), Indented hierarchy
Finish with Ctrl+D (Ctrl+Z then Enter on Windows)

app/
├── api/
├── services/
└── tests/
README.md
.gitignore
^Z

Detected
Folders : 4
Files   : 2

Initialize Git? [Y/n]: Y
Initialize uv? [Y/n]: Y
Dependencies (comma separated, optional): fastapi, uvicorn

? Optional Setup (space to toggle, enter to confirm)
 ● Ruff
 ● Pytest
 ○ Pre-commit
 ○ Dockerfile
 ○ Mypy

Additional ignore patterns (optional, comma separated): data/, *.csv

Proceed? [Y/n]: Y
```

**What Spawn does automatically when it sees these files:**

- `README.md` — generated with your project name, a structure tree, and setup instructions (not left empty)
- `.gitignore` — populated with Python defaults (`.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, etc.) plus any patterns you added, deduplicated

**The Dependencies prompt** (shown only when uv is enabled) installs packages immediately via `uv add`.

**The Optional Setup menu** installs dev tools via `uv add --dev` and generates their config files: `ruff.toml`, `tests/__init__.py`, `.pre-commit-config.yaml`, `Dockerfile`, and/or `[tool.mypy]` in `pyproject.toml`.

### Non-Interactive Mode

Skip all prompts by passing flags directly or pointing to a JSON config file.

**Using flags:**

```bash
spawn create --name my-api --template backend-api --framework fastapi --extras ruff,pytest --license mit --git
```

**Using a config file:**

```json
{
  "name": "my-api",
  "template": "backend-api",
  "framework": "fastapi",
  "extras": ["ruff", "pytest"],
  "license": "mit",
  "git": true,
  "uv": true
}
```

```bash
spawn create --config spawn.json
```

`--config` takes precedence over individual flags (an explicit `--no-git`/`--no-uv` is ignored with a warning). Add `--dry-run` to either form to validate the config and print it without creating any files.

> Custom Structure is interactive-only in this version.

---

## Other Commands

### `spawn doctor`

Scores your project's health out of 135 — percentage and per-category breakdowns, tiered recommendations, and a single prioritized next step.

```bash
spawn doctor
spawn doctor ./path/to/project
```

```
╭─────────────── 🏥 Project Health Report ─────────────────╮
│                                                           │
│  🟡 Good                                                  │
│  Some improvements recommended.                           │
│                                                           │
│  Project Score: 82%                                       │
│                                                           │
│  Documentation — 67                                       │
│  Version Control — 100                                    │
│  Configuration — 75                                       │
│  Testing — 80                                             │
│  Automation — 50                                          │
│  Code Quality — 100                                       │
│                                                           │
╰───────────────────────────────────────────────────────────╯

╭──────────────────── Recommendations ───────────────────────╮
│                                                            │
│  Critical                                                  │
│    • Initialize a git repository with 'git init'.          │
│                                                            │
│  Recommended                                               │
│    • Add a CHANGELOG.md to document project history.       │
│    • Configure GitHub Actions for CI/CD.                   │
│                                                            │
│  Optional                                                  │
│    • Add a Dockerfile for containerized deployment.        │
│                                                            │
╰────────────────────────────────────────────────────────────╯

╭──────────────────── 🎯 Next Best Step ─────────────────────╮
│                                                             │
│  Initialize a git repository with 'git init'.               │
│  Estimated effort: 30 seconds                               │
│                                                             │
╰─────────────────────────────────────────────────────────────╯
```

Checks span six categories — Documentation, Version Control, Configuration, Testing, Automation, and Code Quality (Ruff, type checking, pre-commit) — all filesystem-based, nothing is executed or sent over the network.

#### Automatic Remediation with `--fix`

`spawn doctor --fix` creates missing files and config automatically. It **never overwrites** pre-existing files and **never installs packages** directly (instead printing `uv add` commands for optional tools).

```bash
# Automatically create missing files and config
spawn doctor --fix
spawn doctor ./path/to/project --fix

# Preview what would be created without touching disk
spawn doctor --fix --dry-run

# Run non-interactively without the confirmation prompt
spawn doctor --fix --yes

# Also add an MIT license if missing
spawn doctor --fix --license mit
```

### `spawn version`

```bash
spawn version
# → Spawn v1.4.0

spawn --version
# → Spawn v1.4.0
```

### `spawn onboard`

Run these commands from an unfamiliar repository to find likely starting points and developer commands.

```bash
spawn onboard
spawn onboard ./services/api --verbose
spawn onboard ./services/api --json
spawn onboard . --no-color
```

```text
SPAWN / ONBOARD
api-demo

PROJECT OVERVIEW
    Languages      Python
    Frameworks     FastAPI

START HERE
  ~ Run            python -m uvicorn app.main:app
  ~ Install        uv sync --locked
  ~ Test           python -m pytest
  ~ Lint           ruff check .
  ~ Format         ruff format .

ENTRY POINTS
  + ASGI           app.main:app
                   app/main.py:2

PROJECT STRUCTURE
    Directories    app/  tests/
    Configuration  README.md  pyproject.toml  uv.lock

NOTES
  ~ 5 candidate commands require verification.
  1 more result with --verbose.

  + Repository onboarding complete
```

The JSON report includes the same evidence with argument arrays, relative working directories, and all alternatives. The example shows an excerpt.

```json
{
  "schema_version": "1.0",
  "status": "complete",
  "repository": {"name": "api-demo", "file_count": 5, "directory_count": 2},
  "commands": [
    {
      "category": "start",
      "argv": ["python", "-m", "uvicorn", "app.main:app"],
      "cwd": ".",
      "status": "candidate",
      "evidence": [
        {"path": "app/main.py", "indicator": "Framework constructor in module assignment", "detail": "line 2"}
      ],
      "note": "ASGI target inferred from source; Uvicorn must be available in the environment."
    }
  ]
}
```

Startup discovery supports FastAPI and Starlette ASGI apps, Flask apps and factories, conventional Django projects, Python console scripts, and module entry points. In the terminal, `+` marks declarations and detected entry points, `~` marks candidates, and `?` marks unresolved results. Even declared commands may require tools, dependencies, or configuration. The footer distinguishes complete and partial analysis.

Onboarding is local and read-only. It never runs repository code or suggested commands, installs packages, writes to the target, or uses the network. Reports omit absolute root paths, raw recipe contents, and raw diagnostic messages. Diagnostic details and errors go to stderr. See the [onboarding JSON contract](docs/onboarding-report.md) and [command reference](docs/commands.md#spawn-onboard).

### `spawn diagnose`

```bash
spawn diagnose .
spawn diagnose . --json --fail-on warning
```

Diagnose checks five supported Python configuration patterns and shows evidence
for each issue it finds. Complete analysis exits 0 by default, even with findings.
With `--fail-on`, a matching finding in a complete report exits 8. Partial analysis
always exits 9, even without `--fail-on`. A partial report can contain confirmed
findings above the threshold or have zero findings while checks remain unresolved.
Review `status`, `coverage`, and `is_clean` before interpreting a zero finding count.

See the [command reference](docs/commands.md#spawn-diagnose) and the
[rule catalog](docs/diagnostics-report.md#python-checks). Installed wheels also
include the catalog at `spawn/diagnostics/report.md`, listed by
`python -m pip show -f spawnio` in the installation environment.

### `spawn inspect`

Give Spawn a repository and receive a deterministic, evidence-backed summary of what it contains.

```bash
spawn inspect .            # human-readable summary
spawn inspect . --json     # full report on stdout, schema_version "1.0"
spawn inspect . --verbose  # all dependencies, entries and evidence paths
```

```
⚡ SPAWN / INSPECT

demo
python project · 11 files · 3 directories

PROJECT OVERVIEW
  Primary language  python
  Framework         Not detected
  Package manager   Not detected
  Origin            spawn

✓ Inspection complete
```

**Scope.** 25 languages by extension and manifest; React, Next.js, Vue, Nuxt, Angular, Svelte, Express, FastAPI, Flask, Django, Starlette, Pydantic and Laravel; dependencies from `pyproject.toml`, `requirements*.txt` and `package.json`; package managers (uv, poetry, pipenv, pip, npm, yarn, pnpm, bun); tooling (ruff, black, flake8, mypy, pyright, pytest, eslint, prettier, jest, vitest, pre-commit, git), CI, containers and databases. Full matrix: [supported technologies](docs/inspection/supported-technologies.md).

**Limitations.** Detection is static and evidence-based: a finding means an indicator exists, not that the project builds or runs. Frameworks seen only in a dependency declaration are marked *inferred*; Python imports are read from the AST, so strings and comments never match, while JS/TS imports are matched by regex and can false-positive on import-like text in comments or template literals. CI, container and pre-commit detection is presence-only. Databases are inferred from driver packages. Manifests such as `Pipfile`, `setup.py`, `Cargo.toml`, `go.mod`, `Gemfile` and `pom.xml` give no dependency findings. Directories named `build`, `dist`, `env`, `target`, `vendor` and the like are skipped at any depth.

**Safety.** `spawn inspect` is read-only: it never runs repository code, installs anything, uses the network or writes to the repository, and it does not follow symbolic links. It exits 0 for complete and partial reports and 7 for an invalid path or failed inspection. See the [command reference](docs/commands.md#spawn-inspect).

### Publish to GitHub

After creation, if Git was enabled, Spawn asks:

```
Publish to GitHub? [y/N]: y
Repository URL: https://github.com/your-username/my-project
```

Spawn stages all files, creates the initial commit, renames the branch to `main`, adds the remote, and pushes.

> The repository must already exist on GitHub. Spawn connects to it — it does not create it.

---

## Python API

The upcoming Python API is available when installed from this checkout. It
provides typed, read-only reports for inspection, onboarding, and diagnostics.

```python
from spawn.api import inspect_repository, inspection_to_json

report = inspect_repository(".")
print(inspection_to_json(report), end="")
```

See the [Python API guide](docs/python-api.md) for installation, report status,
and error handling.

## MCP over stdio

The optional MCP extra adds `spawn-mcp --root PATH` for static, read-only
inspection, onboarding, and diagnostics of one approved repository.
See the [MCP setup guide](docs/mcp.md) for installation and host configuration.

See [consumer integrations](docs/consumer-integrations.md) for the runnable
Python and MCP examples and the GitHub Actions diagnostics gate.

## Running the Tests

```bash
uv run pytest
```

All tests should pass. If they don't, please [open an issue](https://github.com/Abhiix0/spawn/issues).

---

## Roadmap

### Release candidate

**v1.4.0** adds the typed Python analysis API, optional read-only MCP server,
and CI consumer integrations. See the [release notes](docs/release-notes/v1.4.0.md).
Publication is pending.

### Shipped

| Version | Highlight |
|---|---|
| **v1.3.0** | `spawn diagnose`: five static Python configuration checks with evidence, suggested next steps, explicit coverage, versioned JSON output and `--fail-on` thresholds for CI |
| **v1.2.0** | `spawn onboard`: repository entry points, development commands, key files and evidence-backed JSON reports; hardened file access for inspection and onboarding |
| **v1.1.2** | Security and release hardening: stricter config validation, safer dependency arguments and repair paths, generated-project fixes and non-zero doctor exit codes for unhealthy or invalid projects |
| **v1.1.1** | Framework detection fix: Python imports read from the AST, so framework code inside strings, docstrings and comments no longer produces findings |
| **v1.1.0** | `spawn inspect`: static, read-only repository inspection (languages, frameworks, dependencies, package managers, tooling, layout) with human and `--json` output; `spawn --version` |
| **v1.0.9** | Core hardening: documented exit-code contract (generation, toolchain and publish failures exit non-zero), `--no-uv` honored for templates (file-only extras still written), path-traversal protection for custom structures, `read_project_metadata` extension boundary |
| **v1.0.8** | `spawn doctor --fix` (`--dry-run`, `--yes`, `--license`), `--license` flag and prompt on `create`, `CHANGELOG.md` generated for every project, `pre-commit` and `mypy` extras across all templates, Custom Structure Mypy option |
| **v1.0.7** | Fixed UTF-8 console crash on Windows when stdout is redirected/piped, added Windows reserved device name validation (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`9`, `LPT1`–`9`), clarified Python 3.12 requirement |
| **v1.0.6** | Removed duplicate banner from `spawn create`; `spawn` alone now shows the banner and command overview |
| **v1.0.5** | Published to PyPI as `spawnio`; arrow-key selection menus, no-args banner, consistent Ctrl+C handling |
| **v1.0.4** | `AGENTS.md` / `CLAUDE.md` generation for every project, `--claude-md` opt-in |
| **v1.0.3** | MCP Server intent — official `mcp` SDK, one working tool + resource |
| **v1.0.2** | Non-interactive mode — `--name`/`--template` flags or `--config` JSON |
| **v1.0.1** | Custom Structure: dependency install, optional dev tooling setup, smart README/`.gitignore` generation |
| **v1.0.0** | Custom Structure workflow (paste any folder layout) + Doctor 2.0 (per-category scores, tiered recommendations) |
| **v0.9.0** | Data Project intent — analysis, dashboard, ETL, ML sub-types |
| **v0.8.0** | RAG System intent — LlamaIndex + ChromaDB |
| **v0.7.0** | AI Agent intent — tool-calling with PydanticAI / OpenAI Agents SDK |
| **v0.6.0** | AI Chatbot intent — 3 frameworks, 6 providers, runtime memory |
| **v0.5.0** | Automation Tool intent — workflows, logging, working example out of the box |
| **v0.4.0** | CLI Application intent — Typer/Click/Argparse, Utility/Interactive types |
| **v0.3.0** | Backend API intent — FastAPI/Flask/Django, extras system, `.spawn/meta.json` |
| **v0.2.0** | GitHub publishing from the CLI, `spawn doctor` health checker, CI workflow |
| **v0.1.0** | Initial release — `spawn create`, 4 templates, Git + uv integration |

---

## What's next

Nothing formally scheduled yet. Ideas under consideration live in [Issues](https://github.com/Abhiix0/spawn/issues); open one if there's something you'd want to see.

For the full version history, see [CHANGELOG.md](docs/changelog.md).

---

## Contributing

Contributions are welcome. Whether it's a bug fix, a new intent, or something from the roadmap — here's how to get started.

### Adding a new intent

**1. Create the intent directory**

```
src/spawn/templates/your_intent/
├── __init__.py    ← subclass BaseTemplate
└── content.py     ← all file content as string constants
```

**2. Register it**

In `src/spawn/core/registry.py`, add a `TemplateMetadata` entry to `TEMPLATES` with your slug, display name, description, template class, and any `available_frameworks` or `available_extras`.

**3. Write tests**

Add coverage in `tests/test_templates.py` and `tests/test_generator.py`. Mock `initialize_uv` and `install_packages` in generator tests.

### Before submitting a PR

```bash
uv run pytest        # must pass
uv run ruff check .  # must be clean
```

---

## License

This project is open source under the [MIT License](LICENSE).

---

<div align="center">

**[Website](https://spawnio.pages.dev/)** · **[Documentation](https://spawnio.pages.dev/docs)** · **[Report a Bug](https://github.com/Abhiix0/Spawn/issues)** · **[Request a Feature](https://github.com/Abhiix0/Spawn/issues)** · **[PyPI](https://pypi.org/project/spawnio/)**

</div>
