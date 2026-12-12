from pathlib import Path

from typer.testing import CliRunner

from reelstudio.cli import app

runner = CliRunner()


def test_help() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "doctor" in result.output
    assert "status" in result.output
    assert "version" in result.output


def test_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert "ReelStudio 0.1.0" in result.output


def test_doctor(project_root: Path, monkeypatch) -> None:
    monkeypatch.chdir(project_root)
    result = runner.invoke(app, ["doctor"])

    assert "ReelStudio Doctor" in result.output
    assert "Configuration: valid" in result.output
    assert "Python:" in result.output
    assert "FFmpeg:" in result.output


def test_status(project_root: Path, monkeypatch) -> None:
    monkeypatch.chdir(project_root)
    result = runner.invoke(app, ["status"])

    assert result.exit_code == 0
    assert "Project: ReelStudio" in result.output
    assert "Current development phase: 2" in result.output
    assert "Completed phases: Phase 0 (approved), Phase 1 (approved)" in result.output
    assert "Phase 2 status: Reference-analysis engineering in progress" in result.output
    assert "Daily Reel count: 2" in result.output
    assert "Resolution: 1080x1920" in result.output
    assert str(project_root / "output") in result.output


def test_doctor_missing_ffmpeg(project_root: Path, monkeypatch) -> None:
    monkeypatch.chdir(project_root)
    monkeypatch.setattr("reelstudio.cli.shutil.which", lambda _name: None)

    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 1
    assert "FFmpeg: missing" in result.output
    assert "FFprobe: missing" in result.output
    assert "Readiness: NOT READY" in result.output
