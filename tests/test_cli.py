import shutil
from pathlib import Path

import pytest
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


def test_phase14_research_commands_are_integrated() -> None:
    result = runner.invoke(app, ["research", "trends", "--help"])
    assert result.exit_code == 0
    assert "analyze" in result.output
    assert "memory" in result.output
    assert "recommend" in result.output
    assert "report" in result.output

    tavily = runner.invoke(app, ["research", "tavily-run", "--help"])
    assert tavily.exit_code == 0
    assert "max-queries" in tavily.output


def test_phase18_ranking_workflow_is_integrated() -> None:
    result = runner.invoke(app, ["rank", "--help"])
    assert result.exit_code == 0
    for command in (
        "evaluation",
        "pool",
        "candidate",
        "inspect",
        "plan",
        "revise",
        "reassess",
        "history",
        "gallery",
    ):
        assert command in result.output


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
    assert "Current development phase: 14" in result.output
    assert (
        "Completed phases: Phases 0-13 (Phase 13 conditional development approval)" in result.output
    )
    assert (
        "Phase 2 status: Reference collection and analysis completed and approved" in result.output
    )
    assert "Phase 3 status: Creative Knowledge Base completed and approved" in result.output
    assert "Phase 4-8 status: Rendering stages completed and approved" in result.output
    assert "Phase 9 status: AI intelligence layer completed and owner-approved" in result.output
    assert (
        "Phase 10 status: Multilingual content generation completed and owner-approved"
        in result.output
    )
    assert "Phase 11 status: Background discovery completed and owner-approved" in result.output
    assert "Phase 12 status: Creative direction completed and owner-approved" in result.output
    assert "Phase 13 status: Internet research in progress" in result.output
    assert "Daily Reel count: 2" in result.output
    assert "Resolution: 1080x1920" in result.output
    assert str(project_root / "output") in result.output


def test_references_help() -> None:
    result = runner.invoke(app, ["references", "--help"])

    assert result.exit_code == 0
    assert "scan" in result.output
    assert "list" in result.output
    assert "inspect" in result.output


def test_static_help_lists_quality_gallery_command() -> None:
    result = runner.invoke(app, ["static", "--help"])

    assert result.exit_code == 0
    assert "quality-gallery" in result.output


def test_references_scan_and_list_empty_library(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    scan = runner.invoke(app, ["references", "scan"])
    listed = runner.invoke(app, ["references", "list"])

    assert scan.exit_code == 0
    assert "No supported reference media found" in scan.output
    assert listed.exit_code == 0
    assert "No references are registered" in listed.output


def test_references_scan_and_inspect_synthetic_image(
    tmp_path: Path, monkeypatch, synthetic_png
) -> None:
    if shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None:
        pytest.skip("FFprobe and FFmpeg are required for media validation")
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    image = tmp_path / "references" / "images" / "Hindi कहानी.png"
    synthetic_png(image)
    monkeypatch.chdir(tmp_path)

    scan = runner.invoke(app, ["references", "scan"])
    listed = runner.invoke(app, ["references", "list"])
    reference_id = listed.output.split()[0]
    inspected = runner.invoke(app, ["references", "inspect", reference_id])

    assert scan.exit_code == 0
    assert "Unique references: 1" in scan.output
    assert listed.exit_code == 0
    assert reference_id.startswith("ref_")
    assert inspected.exit_code == 0
    assert '"width": 3' in inspected.output
    assert "Hindi कहानी.png" in inspected.output


def test_references_inspect_reports_unknown_identifier(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["references", "inspect", "unknown"])

    assert result.exit_code == 1
    assert "Reference not found: unknown" in result.output


def test_doctor_missing_ffmpeg(project_root: Path, monkeypatch) -> None:
    monkeypatch.chdir(project_root)
    monkeypatch.setattr("reelstudio.cli.shutil.which", lambda _name: None)

    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 1
    assert "FFmpeg: missing" in result.output
    assert "FFprobe: missing" in result.output
    assert "Readiness: NOT READY" in result.output
