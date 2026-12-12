import html
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from reelstudio.references.service import get_reference, list_references

ReportFormat = Literal["json", "html"]


class ReferenceReportError(RuntimeError):
    """Raised when a local reference report cannot be written safely."""


def build_reference_report(project_root: Path) -> dict[str, Any]:
    records = list_references(project_root, include_missing=True)
    references = []
    for record in records:
        detail = get_reference(project_root, record["reference_id"])
        if detail is not None:
            references.append(detail)

    return {
        "report_version": 1,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "summary": {
            "reference_count": len(references),
            "ready_count": sum(
                reference["asset"]["inventory_status"] == "ready" for reference in references
            ),
            "failed_count": sum(
                reference["asset"]["inventory_status"] == "failed" for reference in references
            ),
            "missing_location_count": sum(
                not any(location["present"] for location in reference["locations"])
                for reference in references
            ),
        },
        "references": references,
    }


def write_reference_report(
    project_root: Path,
    *,
    report_format: ReportFormat,
    output: Path | None = None,
) -> Path:
    report_root = (project_root / "references" / "reports").resolve()
    report_root.mkdir(parents=True, exist_ok=True)
    suffix = "json" if report_format == "json" else "html"
    destination = (report_root / f"references-report.{suffix}") if output is None else output
    if not destination.is_absolute():
        destination = report_root / destination
    destination = destination.resolve()
    if not destination.is_relative_to(report_root):
        raise ReferenceReportError("Report output must remain inside references/reports")
    if destination.suffix.lower() != f".{suffix}":
        raise ReferenceReportError(f"{report_format} reports must use the .{suffix} extension")

    report = build_reference_report(project_root)
    serialized = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    content = serialized if report_format == "json" else _render_html(serialized)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    return destination


def _render_html(serialized_report: str) -> str:
    escaped_report = html.escape(serialized_report)
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>ReelStudio reference report</title>\n"
        "</head>\n"
        "<body>\n"
        "<h1>ReelStudio reference report</h1>\n"
        "<p>Local-only inventory and measured observations. No semantic AI is inferred.</p>\n"
        f"<pre>{escaped_report}</pre>\n"
        "</body>\n"
        "</html>\n"
    )
