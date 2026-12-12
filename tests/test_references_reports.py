import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from reelstudio.cli import app
from reelstudio.references.discovery import sha256_file
from reelstudio.references.reports import ReferenceReportError, write_reference_report

runner = CliRunner()


def test_reference_cli_analyzes_and_saves_manual_annotations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synthetic_png
) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    image = tmp_path / "references" / "images" / "sample.png"
    synthetic_png(image)
    monkeypatch.chdir(tmp_path)
    reference_id = f"ref_{sha256_file(image)}"

    analyzed = runner.invoke(app, ["references", "analyze", "--id", reference_id])
    annotated = runner.invoke(
        app,
        [
            "references",
            "annotate",
            reference_id,
            "--data",
            '{"category":"poetry","visible_text":"Example"}',
        ],
    )
    inspected = runner.invoke(app, ["references", "inspect", reference_id])

    assert analyzed.exit_code == 0, analyzed.output
    assert "Completed: 1" in analyzed.output
    assert annotated.exit_code == 0, annotated.output
    assert '"category": "poetry"' in annotated.output
    assert inspected.exit_code == 0
    assert '"semantic_status": "manual_partial"' in inspected.output


def test_report_cli_writes_html_and_json_inside_local_reports_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synthetic_png
) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    synthetic_png(tmp_path / "references" / "images" / "sample.png")
    monkeypatch.chdir(tmp_path)
    analyzed = runner.invoke(app, ["references", "analyze"])

    html_result = runner.invoke(app, ["references", "report", "--format", "html"])
    html_report = tmp_path / "references" / "reports" / "references-report.html"
    json_result = runner.invoke(app, ["references", "report", "--format", "json"])
    json_report = tmp_path / "references" / "reports" / "references-report.json"

    assert analyzed.exit_code == 0, analyzed.output
    assert html_result.exit_code == 0, html_result.output
    assert html_report.is_file()
    assert "Local-only inventory" in html_report.read_text(encoding="utf-8")
    assert json_result.exit_code == 0, json_result.output
    data = json.loads(json_report.read_text(encoding="utf-8"))
    assert data["summary"]["reference_count"] == 1
    assert len(data["references"]) == 1


def test_report_writer_rejects_output_outside_local_report_directory(tmp_path: Path) -> None:
    with pytest.raises(ReferenceReportError, match="inside references/reports"):
        write_reference_report(
            tmp_path,
            report_format="json",
            output=Path("..") / "private-report.json",
        )


def test_references_help_includes_phase_two_commands() -> None:
    result = runner.invoke(app, ["references", "--help"])

    assert result.exit_code == 0
    assert "analyze" in result.output
    assert "annotate" in result.output
    assert "report" in result.output
