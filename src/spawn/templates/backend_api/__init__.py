from pathlib import Path

from spawn.templates.base import BaseTemplate
from spawn.templates.backend_api.content import (
    # FastAPI
    MAIN_CONTENT,
    HEALTH_ROUTER_CONTENT,
    CONFIG_CONTENT,
    TEST_HEALTH_CONTENT,
    ENV_EXAMPLE_CONTENT,
    BACKEND_API_README_CONTENT,
    BACKEND_API_AGENTS_MD_CONTENT,
    INIT_CONTENT,
    # Flask
    FLASK_APP_INIT_CONTENT,
    FLASK_CONFIG_CONTENT,
    FLASK_HEALTH_CONTENT,
    FLASK_RUN_CONTENT,
    FLASK_TEST_HEALTH_CONTENT,
    FLASK_ENV_EXAMPLE_CONTENT,
    FLASK_README_CONTENT,
    FLASK_AGENTS_MD_CONTENT,
    # Django
    DJANGO_MANAGE_CONTENT,
    DJANGO_SETTINGS_CONTENT,
    DJANGO_URLS_CONTENT,
    DJANGO_ASGI_CONTENT,
    DJANGO_WSGI_CONTENT,
    DJANGO_HEALTH_VIEWS_CONTENT,
    DJANGO_HEALTH_URLS_CONTENT,
    DJANGO_HEALTH_TESTS_CONTENT,
    DJANGO_CONFTEST_CONTENT,
    DJANGO_README_CONTENT,
    DJANGO_AGENTS_MD_CONTENT,
    # Docker
    DOCKERFILE_FASTAPI_CONTENT,
    DOCKERFILE_FLASK_CONTENT,
    DOCKERFILE_DJANGO_CONTENT,
    DOCKERIGNORE_CONTENT,
    # GitHub Actions
    GITHUB_ACTIONS_CI_BASE,
    GITHUB_ACTIONS_CI_RUFF_STEP,
    GITHUB_ACTIONS_CI_PYTEST_STEP,
    GITHUB_ACTIONS_CI_DJANGO_TEST_STEP,
)
from spawn.templates.shared_content import dev_dependency_extras

# ---------------------------------------------------------------------------
# Framework definitions
# ---------------------------------------------------------------------------

FASTAPI_FOLDERS = [
    "app/api/routes",
    "app/core",
    "app/models",
    "app/schemas",
    "app/services",
    "tests",
]

FASTAPI_FILES = [
    ("app/__init__.py", INIT_CONTENT),
    ("app/api/__init__.py", INIT_CONTENT),
    ("app/api/routes/__init__.py", INIT_CONTENT),
    ("app/api/routes/health.py", HEALTH_ROUTER_CONTENT),
    ("app/main.py", MAIN_CONTENT),
    ("app/core/__init__.py", INIT_CONTENT),
    ("app/core/config.py", CONFIG_CONTENT),
    ("tests/__init__.py", INIT_CONTENT),
    ("tests/test_health.py", TEST_HEALTH_CONTENT),
    (".env.example", ENV_EXAMPLE_CONTENT),
]

FASTAPI_DEPS = [
    "fastapi",
    "uvicorn[standard]",
    "pydantic-settings",
]

FLASK_FOLDERS = [
    "app/routes",
    "app/models",
    "app/services",
    "tests",
]

FLASK_FILES = [
    ("app/__init__.py", FLASK_APP_INIT_CONTENT),
    ("app/routes/__init__.py", INIT_CONTENT),
    ("app/routes/health.py", FLASK_HEALTH_CONTENT),
    ("app/models/__init__.py", INIT_CONTENT),
    ("app/services/__init__.py", INIT_CONTENT),
    ("app/config.py", FLASK_CONFIG_CONTENT),
    ("run.py", FLASK_RUN_CONTENT),
    ("tests/__init__.py", INIT_CONTENT),
    ("tests/test_health.py", FLASK_TEST_HEALTH_CONTENT),
    (".env.example", FLASK_ENV_EXAMPLE_CONTENT),
]

FLASK_DEPS = [
    "flask",
    "python-dotenv",
]

DJANGO_FOLDERS = [
    "config",
    "apps/health",
]

DJANGO_FILES = [
    ("manage.py", DJANGO_MANAGE_CONTENT),
    ("config/__init__.py", INIT_CONTENT),
    ("config/settings.py", DJANGO_SETTINGS_CONTENT),
    ("config/urls.py", DJANGO_URLS_CONTENT),
    ("config/asgi.py", DJANGO_ASGI_CONTENT),
    ("config/wsgi.py", DJANGO_WSGI_CONTENT),
    ("apps/__init__.py", INIT_CONTENT),
    ("apps/health/__init__.py", INIT_CONTENT),
    ("apps/health/views.py", DJANGO_HEALTH_VIEWS_CONTENT),
    ("apps/health/urls.py", DJANGO_HEALTH_URLS_CONTENT),
    ("apps/health/tests.py", DJANGO_HEALTH_TESTS_CONTENT),
    ("conftest.py", DJANGO_CONFTEST_CONTENT),
]

DJANGO_DEPS = [
    "django",
]


class BackendAPITemplate(BaseTemplate):
    def __init__(
        self,
        framework: str | None = None,
        extras: list[str] | None = None,
    ):
        self.framework = framework
        self.extras = extras or []

        if framework == "flask":
            folders = FLASK_FOLDERS
            files = FLASK_FILES
        elif framework == "django":
            folders = DJANGO_FOLDERS
            files = DJANGO_FILES
        else:
            # Default to fastapi for None or "fastapi"
            folders = FASTAPI_FOLDERS
            files = FASTAPI_FILES

        super().__init__(
            name="Backend API",
            folders=folders,
            starter_files=files,
        )

        if framework == "flask":
            self.next_steps = [
                "cd {project_name}",
                "uv run python run.py",
            ]
        elif framework == "django":
            self.next_steps = [
                "cd {project_name}",
                "uv run python manage.py runserver",
            ]
        else:
            self.next_steps = [
                "cd {project_name}",
                "uv run uvicorn app.main:app --reload",
            ]

    def get_readme_content(self, context: dict) -> str | None:
        if self.framework == "flask":
            return FLASK_README_CONTENT.format_map(context)
        if self.framework == "django":
            return DJANGO_README_CONTENT.format_map(context)
        return BACKEND_API_README_CONTENT.format_map(context)

    def get_agents_md_content(self, context: dict) -> str | None:
        if self.framework == "flask":
            return FLASK_AGENTS_MD_CONTENT.format_map(context)
        if self.framework == "django":
            return DJANGO_AGENTS_MD_CONTENT.format_map(context)
        return BACKEND_API_AGENTS_MD_CONTENT.format_map(context)

    def get_dependencies(self) -> list[str]:
        if self.framework == "flask":
            return list(FLASK_DEPS)
        if self.framework == "django":
            return list(DJANGO_DEPS)
        return list(FASTAPI_DEPS)

    def get_dev_dependencies(self) -> list[str]:
        if self.framework == "django":
            dev = ["pytest", "pytest-django"] if "pytest" in self.extras else []
        else:
            dev = ["pytest"]
            if self.framework != "flask" or "pytest" in self.extras:
                dev.append("httpx")
        dev.extend(dev_dependency_extras(self.extras))
        return dev

    def post_install(self, project_path: Path) -> None:
        pyproject = project_path / "pyproject.toml"
        current = pyproject.read_text(encoding="utf-8")
        additions = ""

        if "pytest" in self.extras:
            if self.framework == "django":
                additions += (
                    "\n[tool.pytest.ini_options]\n"
                    'DJANGO_SETTINGS_MODULE = "config.settings"\n'
                    'python_files = ["tests.py", "test_*.py", "*_test.py"]\n'
                )
            else:
                additions += (
                    "\n[tool.pytest.ini_options]\n"
                    "filterwarnings = [\n"
                    '    "ignore::DeprecationWarning:starlette",\n'
                    '    "ignore::DeprecationWarning:httpx",\n'
                    "]\n"
                )

        if "ruff" in self.extras:
            additions += "\n[tool.ruff]\nline-length = 88\n"

        if additions:
            pyproject.write_text(current + additions, encoding="utf-8")

        # Make manage.py executable on Unix-like systems so users can run
        # ./manage.py directly in addition to `python manage.py`.
        if self.framework == "django":
            manage_py = project_path / "manage.py"
            if manage_py.exists():
                try:
                    import stat

                    current_mode = manage_py.stat().st_mode
                    manage_py.chmod(
                        current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
                    )
                except OSError:
                    pass  # Windows does not support chmod; silently skip

        if "docker" in self.extras:
            if self.framework == "flask":
                dockerfile_content = DOCKERFILE_FLASK_CONTENT
            elif self.framework == "django":
                dockerfile_content = DOCKERFILE_DJANGO_CONTENT
            else:
                dockerfile_content = DOCKERFILE_FASTAPI_CONTENT

            (project_path / "Dockerfile").write_text(
                dockerfile_content, encoding="utf-8"
            )
            (project_path / ".dockerignore").write_text(
                DOCKERIGNORE_CONTENT, encoding="utf-8"
            )

        if "github-actions" in self.extras:
            workflows_path = project_path / ".github" / "workflows"
            workflows_path.mkdir(parents=True, exist_ok=True)
            ci_content = GITHUB_ACTIONS_CI_BASE
            if "ruff" in self.extras:
                ci_content += GITHUB_ACTIONS_CI_RUFF_STEP
            if "pytest" in self.extras:
                if self.framework == "django":
                    ci_content += GITHUB_ACTIONS_CI_DJANGO_TEST_STEP
                else:
                    ci_content += GITHUB_ACTIONS_CI_PYTEST_STEP
            (workflows_path / "ci.yml").write_text(ci_content, encoding="utf-8")
