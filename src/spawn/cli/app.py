import os
import sys
from enum import StrEnum
from pathlib import Path

import typer
from rich.markup import escape
from rich.prompt import Confirm, Prompt

from spawn import __version__
from spawn.cli.errors import UNEXPECTED_EXIT_CODE, fail, report_unexpected
from spawn.cli.noninteractive import build_config_from_args, build_config_from_file
from spawn.cli.prompts import get_project_config
from spawn.core.exceptions import InvalidInputError, SpawnError
from spawn.core.models import ProjectConfig
from spawn.core.registry import TEMPLATES, instantiate_template
from spawn.generators.pipeline import generate_project
from spawn.github.exceptions import GitHubPublishError
from spawn.github.publisher import GitHubPublisher
from spawn.utils.banner import show_banner
from spawn.utils.console import console
from spawn.utils.success import show_success

app = typer.Typer()


def _version_option(value: bool) -> None:
    if value:
        version()
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    _version: bool = typer.Option(
        False,
        "--version",
        callback=_version_option,
        is_eager=True,
        help="Show the installed version and exit.",
    ),
) -> None:
    if ctx.invoked_subcommand is not None:
        return

    show_banner()
    console.print(f"[dim]v{__version__}[/dim]\n")
    console.print("[bold]Commands[/bold]")
    console.print("  [cyan]create[/cyan]    Scaffold a new project")
    console.print("  [cyan]doctor[/cyan]    Check the health of a project directory")
    console.print("  [cyan]version[/cyan]   Show the installed version")
    console.print("  [cyan]inspect[/cyan]   Inspect a repository (read-only)")
    console.print("  [cyan]onboard[/cyan]   Find entry points and developer commands")
    console.print(
        "  [cyan]diagnose[/cyan]  Check for static repository configuration issues"
    )
    console.print(
        "\n[dim]Run [cyan]spawn COMMAND --help[/cyan] for details on a command.[/dim]\n"
    )


def _given_on_command_line(ctx: typer.Context, param: str) -> bool:
    source = ctx.get_parameter_source(param)
    return getattr(source, "name", None) == "COMMANDLINE"


def _select_create_config(
    ctx: typer.Context,
    *,
    config_file: str | None,
    name: str | None,
    template: str | None,
    framework: str | None,
    provider: str | None,
    cli_type: str | None,
    data_type: str | None,
    extras: str | None,
    git: bool,
    uv: bool,
    claude_md: bool,
    license_kind: str,
) -> tuple[ProjectConfig, bool]:
    if config_file is not None:
        config = build_config_from_file(
            Path(config_file), use_claude_md=claude_md, license_kind=license_kind
        )
        for param, value in (("git", git), ("uv", uv)):
            if not value and _given_on_command_line(ctx, param):
                console.print(
                    f"[yellow]--no-{param} ignored: --config takes precedence[/yellow]"
                )
        return config, True

    if name is not None:
        if template is None:
            raise InvalidInputError(
                "--template is required when using --name without --config."
            )
        extras_list = [
            item.strip() for item in (extras or "").split(",") if item.strip()
        ]
        config = build_config_from_args(
            name=name,
            template=template,
            framework=framework,
            provider=provider,
            cli_type=cli_type,
            data_type=data_type,
            extras=extras_list,
            use_git=git,
            use_uv=uv,
            use_claude_md=claude_md,
            license=license_kind,
        )
        return config, True

    if any(
        value is not None
        for value in (framework, provider, cli_type, data_type, extras)
    ):
        raise InvalidInputError(
            "Use --name with --template, or set template options in a JSON --config file."
        )
    if _given_on_command_line(ctx, "uv"):
        return get_project_config(use_uv=uv), False
    return get_project_config(), False


def _display_info(config) -> tuple[str, list[str]] | None:
    if config.template == "custom":
        return "Custom Structure", [f"cd {config.name}", "Start building your project"]
    template_obj = instantiate_template(config)
    if template_obj is None:
        return None
    steps = template_obj.next_steps
    if not config.use_uv:
        steps = [
            *steps[:1],
            "Set up the Python environment as described in README.md",
            *steps[1:],
        ]
    return template_obj.name, steps


@app.command(
    help="Scaffold a new project.",
    epilog="Supported options: https://github.com/Abhiix0/Spawn/blob/main/docs/commands.md#per-template-prompt-flows",
)
def create(
    ctx: typer.Context,
    name: str = typer.Option(
        None, "--name", help="Project name (enables non-interactive mode)"
    ),
    template: str = typer.Option(
        None,
        "--template",
        help="Template slug: backend-api, cli, automation, chatbot, agent, rag, data, mcp",
    ),
    framework: str = typer.Option(
        None,
        "--framework",
        help="Available frameworks depend on the selected template.",
    ),
    provider: str = typer.Option(
        None,
        "--provider",
        help="Available AI providers depend on the selected template and framework.",
    ),
    cli_type: str = typer.Option(
        None, "--cli-type", help="CLI type for the cli template: utility or interactive"
    ),
    data_type: str = typer.Option(
        None,
        "--data-type",
        help=f"Data template variant ({', '.join(TEMPLATES['data'].available_data_types)}). Display labels are also accepted.",
    ),
    extras: str = typer.Option(
        None, "--extras", help="Comma-separated list of extras, e.g. ruff,pytest"
    ),
    git: bool = typer.Option(
        True, "--git/--no-git", help="Initialize a Git repository"
    ),
    uv: bool = typer.Option(
        True,
        "--uv/--no-uv",
        help="Use uv to install dependencies, or write a pip-installable manifest without installing packages",
    ),
    claude_md: bool = typer.Option(
        False,
        "--claude-md/--no-claude-md",
        help="Also generate CLAUDE.md alongside AGENTS.md",
    ),
    license_kind: str = typer.Option(
        "mit",
        "--license",
        help="License for the new project: mit or none",
    ),
    config_file: str = typer.Option(
        None, "--config", help="Path to a JSON config file (overrides other flags)"
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Skip the GitHub publish prompt"
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Validate and print the resolved config without creating a project",
    ),
) -> None:
    try:
        try:
            config, non_interactive = _select_create_config(
                ctx,
                config_file=config_file,
                name=name,
                template=template,
                framework=framework,
                provider=provider,
                cli_type=cli_type,
                data_type=data_type,
                extras=extras,
                git=git,
                uv=uv,
                claude_md=claude_md,
                license_kind=license_kind,
            )
        except SpawnError as e:
            fail(e)

        if dry_run:
            console.print("[green]✓ Config valid[/green]")
            console.print(config)
            return

        try:
            project_path = generate_project(config)
            info = _display_info(config)
            if info is not None:
                template_name, next_steps = info
                show_success(
                    project_name=config.name,
                    template_name=template_name,
                    use_git=config.use_git,
                    next_steps=next_steps,
                    use_uv=config.use_uv,
                )

        except SpawnError as e:
            fail(e)

        if not config.use_git:
            console.print(
                "\n[yellow]ℹ GitHub publishing requires Git. Skipping.[/yellow]"
            )
            return

        if non_interactive or yes:
            return

        publish_to_github = Confirm.ask(
            "\nPublish to GitHub?",
            default=False,
        )

        if not publish_to_github:
            return

        repo_url = Prompt.ask("Repository URL")

        publisher = GitHubPublisher()

        try:
            publisher.publish(project_path, repo_url)
            console.print("[green]🚀 Published successfully![/green]")

        except GitHubPublishError as e:
            fail(e)
    except (KeyboardInterrupt, EOFError, typer.Abort):
        console.print("\n[yellow]Cancelled.[/yellow]")
        raise typer.Exit(130)
    except typer.Exit:
        raise
    except Exception as e:
        report_unexpected(e)


@app.command()
def version():
    """Show application version."""
    typer.echo(f"Spawn v{__version__}")


@app.command()
def doctor(
    path: str = typer.Argument(
        default=".",
        metavar="PATH",
        help="Path to the project directory to check. Defaults to current directory.",
    ),
    fix: bool = typer.Option(
        False,
        "--fix",
        help="Create missing files and config. Never overwrites, never installs packages",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="With --fix: show what would change without writing",
    ),
    yes: bool = typer.Option(
        False,
        "--yes",
        "-y",
        help="With --fix: skip the confirmation prompt",
    ),
    license_kind: str = typer.Option(
        None,
        "--license",
        help="With --fix: also add a LICENSE (mit)",
    ),
) -> None:
    """Check the health of a project directory."""
    try:
        if not fix:
            if dry_run:
                console.print("[red]❌ --dry-run requires --fix.[/red]")
                raise typer.Exit(1)
            if yes:
                console.print("[red]❌ --yes requires --fix.[/red]")
                raise typer.Exit(1)
            if license_kind is not None:
                console.print("[red]❌ --license requires --fix.[/red]")
                raise typer.Exit(1)

        if license_kind is not None and license_kind != "mit":
            console.print(
                f"[red]❌ Unsupported license: '{license_kind}'. Valid options: mit[/red]"
            )
            raise typer.Exit(1)

        project_path = Path(path).resolve()
        if not project_path.exists():
            console.print(
                f"[red]❌ Path does not exist: {escape(str(project_path))}[/red]"
            )
            raise typer.Exit(1)
        if not project_path.is_dir():
            console.print(
                f"[red]❌ Path is not a directory: {escape(str(project_path))}[/red]"
            )
            raise typer.Exit(1)

        from spawn.utils.doctor import ProjectHealthChecker, run_health_check

        if not fix:
            exit_code = run_health_check(project_path)
            if exit_code != 0:
                raise typer.Exit(exit_code)
            return

        from spawn.utils.doctor_fix import apply_fixes, plan_fixes, tool_hints

        checker = ProjectHealthChecker(project_path)
        checks = checker.run_all_checks()
        checker.format_report(checks)

        actions, manual = plan_fixes(project_path, checks, license_kind=license_kind)

        if not actions and not manual:
            console.print("[green]✓ Nothing to fix.[/green]")
            return

        if actions:
            console.print("[bold]Planned fixes:[/bold]")
            for a in actions:
                console.print(f"  • {a.description}")

        if manual:
            if actions:
                console.print()
            console.print("[bold]Needs manual action:[/bold]")
            for check_name, reason in manual:
                console.print(f"  • {check_name}: {reason}")

        if dry_run:
            return

        if not actions:
            return

        if not yes and not typer.confirm(f"Apply {len(actions)} fixes?", default=True):
            console.print("[yellow]Cancelled.[/yellow]")
            return

        score_before, max_before = checker.calculate_score(checks)
        pct_before = int((score_before / max_before * 100) if max_before > 0 else 0)

        results = apply_fixes(actions)
        console.print()
        for r in results:
            if r.status == "applied":
                console.print(f"[green]✓[/green] {r.action.description}")
            elif r.status == "skipped":
                detail_msg = f" ({r.detail})" if r.detail else ""
                console.print(f"[yellow]○[/yellow] {r.action.description}{detail_msg}")
            else:
                console.print(f"[red]✗[/red] {r.action.description}: {r.detail}")

        hints = tool_hints(results)
        if hints:
            console.print()
            for hint in hints:
                console.print(hint)

        new_checks = checker.run_all_checks()
        score_after, max_after = checker.calculate_score(new_checks)
        pct_after = int((score_after / max_after * 100) if max_after > 0 else 0)
        console.print(f"\n[bold]Score: {pct_before}% → {pct_after}%[/bold]")

    except (KeyboardInterrupt, EOFError, typer.Abort):
        console.print("\n[yellow]Cancelled.[/yellow]")
        raise typer.Exit(130)
    except typer.Exit:
        raise
    except Exception as e:
        report_unexpected(e)


@app.command(name="inspect")
def inspect_command(
    path: str = typer.Argument(
        ".",
        metavar="PATH",
        help="Path to the repository to inspect. Defaults to current directory.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Print the full report as JSON on stdout (errors go to stderr)",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Show all dependencies, top-level entries and evidence paths",
    ),
) -> None:
    """Inspect a repository (read-only)."""
    try:
        from spawn.cli.inspect_render import render_report
        from spawn.inspection import AnalysisStatus, InspectionError, run_inspection
        from spawn.inspection import to_json

        try:
            report = run_inspection(path)
        except InspectionError as e:
            if json_output:
                typer.echo(str(e), err=True)
                raise typer.Exit(e.exit_code)
            fail(e)

        if json_output:
            sys.stdout.write(to_json(report))
        else:
            render_report(report, path, verbose)
        if report.status == AnalysisStatus.FAILED:
            raise typer.Exit(InspectionError.exit_code)
    except (KeyboardInterrupt, EOFError, typer.Abort):
        console.print("\n[yellow]Cancelled.[/yellow]")
        raise typer.Exit(130)
    except typer.Exit:
        raise
    except Exception as e:
        if not json_output:
            report_unexpected(e)
        if os.environ.get("SPAWN_DEBUG", "").strip().lower() not in (
            "",
            "0",
            "false",
            "no",
        ):
            raise
        typer.echo(f"Unexpected error ({type(e).__name__}): {e}", err=True)
        raise typer.Exit(UNEXPECTED_EXIT_CODE)


@app.command(name="onboard")
def onboard_command(
    path: str = typer.Argument(
        ".", metavar="PATH", help="Repository directory. Defaults to current directory."
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Print a versioned JSON report on stdout."
    ),
    verbose: bool = typer.Option(
        False, "--verbose", help="Show evidence, alternatives, and diagnostic details."
    ),
    no_color: bool = typer.Option(
        False, "--no-color", help="Use plain terminal text without ANSI styling."
    ),
) -> None:
    """Find entry points and developer commands in a repository (read-only)."""
    from spawn.inspection import InspectionError
    from spawn.onboarding import build_onboarding_report, onboarding_to_json

    try:
        report = build_onboarding_report(path)
        if json_output:
            sys.stdout.write(onboarding_to_json(report))
        else:
            from spawn.cli.onboard_render import onboard_console, render_onboarding

            render_onboarding(report, onboard_console(no_color), verbose=verbose)
        if report.diagnostics:
            if verbose:
                for item in report.diagnostics:
                    location = f" ({item.path})" if item.path else ""
                    typer.echo(
                        f"onboard: {item.severity}: {item.code}{location}", err=True
                    )
            else:
                summary = ", ".join(
                    f"{count} {level}{'s' if count > 1 and level != 'info' else ''}"
                    for level, count in report.diagnostic_counts().items()
                    if count
                )
                typer.echo(
                    f"onboard: {summary}. Use --verbose for diagnostics.", err=True
                )
    except InspectionError as exc:
        typer.echo(
            "Cannot onboard repository. Check that the path names a readable directory.",
            err=True,
        )
        raise typer.Exit(exc.exit_code) from None
    except (KeyboardInterrupt, EOFError, typer.Abort):
        typer.echo("Cancelled.", err=True)
        raise typer.Exit(130) from None
    except Exception:
        typer.echo("Unexpected error while onboarding the repository.", err=True)
        raise typer.Exit(UNEXPECTED_EXIT_CODE) from None


class DiagnoseThreshold(StrEnum):
    WARNING = "warning"
    ERROR = "error"


DIAGNOSE_FINDINGS_EXIT_CODE = 8
DIAGNOSE_PARTIAL_EXIT_CODE = 9


@app.command(
    name="diagnose",
    epilog=(
        "Exit 9 on partial analysis, even without --fail-on. "
        "The installed rule catalog is spawn/diagnostics/report.md "
        "(listed by python -m pip show -f spawnio)."
    ),
)
def diagnose_command(
    path: str = typer.Argument(
        ".", metavar="PATH", help="Repository directory. Defaults to current directory."
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Print the versioned JSON report."
    ),
    verbose: bool = typer.Option(
        False, "--verbose", help="Show rule IDs and coverage reasons."
    ),
    no_color: bool = typer.Option(False, "--no-color", help="Disable ANSI styling."),
    fail_on: DiagnoseThreshold | None = typer.Option(
        None,
        "--fail-on",
        help="Exit 8 on complete analysis with a finding at or above this severity.",
    ),
) -> None:
    """Check for static repository configuration issues (read-only)."""
    from spawn.inspection import InspectionError

    try:
        from spawn.diagnostics.models import ReportStatus, Severity
        from spawn.diagnostics.service import run_diagnostics

        report = run_diagnostics(path)
        if report.status is ReportStatus.FAILED:
            raise InspectionError("Diagnostic discovery failed")

        if json_output:
            from spawn.diagnostics.serialization import to_json

            sys.stdout.buffer.write(to_json(report).encode("utf-8"))
        else:
            from spawn.cli.diagnose_render import diagnose_console, render_diagnose

            render_diagnose(report, path, diagnose_console(no_color), verbose=verbose)
    except InspectionError:
        typer.echo(
            "Cannot diagnose repository. Check that it is a readable directory.",
            err=True,
        )
        raise typer.Exit(7) from None
    except (KeyboardInterrupt, EOFError, typer.Abort):
        typer.echo("Cancelled.", err=True)
        raise typer.Exit(130) from None
    except Exception:
        typer.echo("Unexpected error while diagnosing the repository.", err=True)
        raise typer.Exit(UNEXPECTED_EXIT_CODE) from None

    if report.status is ReportStatus.PARTIAL:
        raise typer.Exit(DIAGNOSE_PARTIAL_EXIT_CODE)
    if fail_on is not None:
        severities = report.severity_counts
        if severities[Severity.ERROR] or (
            fail_on is DiagnoseThreshold.WARNING and severities[Severity.WARNING]
        ):
            raise typer.Exit(DIAGNOSE_FINDINGS_EXIT_CODE)


def main():
    try:
        app()
    except (KeyboardInterrupt, EOFError, typer.Abort):
        console.print("\n[yellow]Cancelled.[/yellow]")
        raise typer.Exit(130)


if __name__ == "__main__":
    main()
