import importlib.util
import os
import platform
import shutil
import sys
from pathlib import Path

import typer

from reelstudio import __version__
from reelstudio.config import ConfigurationError, load_settings
from reelstudio.paths import ensure_project_directories, find_project_root

app = typer.Typer(add_completion=False, help="ReelStudio local content generation system")


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version_option: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Display the ReelStudio version.",
        is_eager=True,
    ),
) -> None:
    if version_option:
        typer.echo(f"ReelStudio {__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


@app.command()
def version() -> None:
    """Display the ReelStudio version."""
    typer.echo(f"ReelStudio {__version__}")


@app.command()
def doctor() -> None:
    """Inspect local prerequisites and Phase 1 readiness."""
    root = find_project_root()
    failures: list[str] = []
    optional_missing: list[str] = []

    typer.echo("ReelStudio Doctor")
    typer.echo(f"Python: {platform.python_version()} ({platform.architecture()[0]})")
    typer.echo(f"OS: {platform.system()} {platform.release()} ({platform.machine()})")
    typer.echo(f"Project environment: {sys.prefix}")
    typer.echo(f"FFmpeg: {_tool_status('ffmpeg')}")
    typer.echo(f"FFprobe: {_tool_status('ffprobe')}")

    if not shutil.which("ffmpeg"):
        failures.append("FFmpeg is required for rendering and later validation.")
    if not shutil.which("ffprobe"):
        failures.append("FFprobe is required for media metadata inspection.")

    typer.echo("Required directories:")
    for name in ("config", "docs", "src", "tests", "output", "cache", "logs"):
        present = (root / name).is_dir()
        typer.echo(f"- {name}: {'available' if present else 'missing'}")
        if not present:
            failures.append(f"Required directory missing: {name}")

    try:
        settings = load_settings(root)
        typer.echo("Configuration: valid")
        typer.echo(f"Development phase: {settings.project.development_phase}")
    except ConfigurationError as exc:
        typer.echo("Configuration: invalid")
        typer.echo(str(exc))
        failures.append("Configuration validation failed.")

    for label, directory_name in (("Output", "output"), ("Cache", "cache")):
        directory = root / directory_name
        accessible = _directory_accessible(directory)
        typer.echo(f"{label} directory: {'accessible' if accessible else 'not accessible'}")
        if not accessible:
            failures.append(f"{label} directory is not accessible: {directory}")

    if importlib.util.find_spec("yaml") is not None:
        typer.echo(f"PyYAML: {_package_version('yaml')} (installed)")
    else:
        failures.append("PyYAML is required for configuration loading.")
        typer.echo("PyYAML: missing")

    typer.echo("Optional future dependencies:")
    for module_name, display_name in (("playwright", "Playwright"), ("cv2", "OpenCV")):
        try:
            __import__(module_name)
            status = "installed"
        except ImportError:
            status = "missing"
            optional_missing.append(display_name)
        typer.echo(f"- {display_name}: {status}")

    if failures:
        typer.echo("Readiness: NOT READY")
        raise typer.Exit(code=1)

    typer.echo("Readiness: READY")
    typer.echo(
        "Optional future dependencies missing:"
        if optional_missing
        else "Optional future dependencies:"
    )
    if optional_missing:
        typer.echo(", ".join(optional_missing))


@app.command()
def status() -> None:
    """Display project status and configuration."""
    root = find_project_root()
    try:
        settings = load_settings(root)
    except ConfigurationError as exc:
        typer.echo(f"Configuration error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo("Project: ReelStudio")
    typer.echo(f"Version: {settings.project.version}")
    typer.echo(f"Current development phase: {settings.project.development_phase}")
    typer.echo("Completed phases: Phase 0 (verified environment inspection)")
    typer.echo("Initialization status: Phase 1 approved; Phase 2 not started")
    typer.echo(f"Daily Reel count: {settings.generation.daily_reel_count}")
    typer.echo(
        f"Resolution: {settings.generation.resolution_width}x"
        f"{settings.generation.resolution_height}"
    )
    typer.echo(f"Aspect ratio: {settings.generation.aspect_ratio}")
    typer.echo(f"Frame rate: {settings.generation.frame_rate} FPS")
    typer.echo(f"Languages: {', '.join(settings.generation.languages)}")
    typer.echo(f"Output directory: {root / settings.paths.output}")


def _tool_status(name: str) -> str:
    path = shutil.which(name)
    return f"available ({path})" if path else "missing"


def _package_version(module_name: str) -> str:
    import importlib.metadata

    distribution = {"yaml": "PyYAML"}.get(module_name, module_name)
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _directory_accessible(directory: Path) -> bool:
    try:
        ensure_project_directories(directory.parent)
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".reelstudio_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return os.access(directory, os.W_OK)
    except OSError:
        return False
