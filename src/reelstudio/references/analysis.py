import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.paths import ensure_project_directories
from reelstudio.references import ANALYZER_VERSION, SCHEMA_VERSION
from reelstudio.references.database import connect_database
from reelstudio.references.frames import FrameExtractionError, extract_video_frames
from reelstudio.references.models import ScanIssue
from reelstudio.references.probe import MediaProbeError
from reelstudio.references.service import list_references, scan_references
from reelstudio.references.visual import (
    ImageAnalysisError,
    analyze_frame_sequence,
    analyze_image,
)


class ReferenceAnalysisError(RuntimeError):
    """Raised when a requested reference cannot be analyzed."""


@dataclass(frozen=True)
class AnalysisSummary:
    attempted_count: int
    completed_count: int
    skipped_count: int
    failed_count: int
    issues: tuple[ScanIssue, ...]


def analyze_references(
    project_root: Path,
    *,
    reference_ids: tuple[str, ...] | None = None,
    limit: int | None = None,
    force: bool = False,
    max_frames: int = 5,
) -> AnalysisSummary:
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")
    if max_frames < 1 or max_frames > 12:
        raise ValueError("max_frames must be between 1 and 12")
    ensure_project_directories(project_root)
    scan_summary = scan_references(project_root)
    issues = list(scan_summary.issues)
    issue_paths = {issue.relative_path for issue in issues}
    references = list_references(project_root)
    if reference_ids is not None:
        selected = set(reference_ids)
        known = {record["reference_id"] for record in references}
        missing = selected - known
        if missing:
            raise ReferenceAnalysisError(
                f"Reference not found or unavailable: {', '.join(sorted(missing))}"
            )
        references = [record for record in references if record["reference_id"] in selected]
    if limit is not None:
        references = references[:limit]

    connection = connect_database(project_root)
    attempted_count = 0
    completed_count = 0
    skipped_count = 0
    failed_count = scan_summary.failed_count
    try:
        for reference in references:
            reference_id = reference["reference_id"]
            if reference["inventory_status"] != "ready":
                relative_path = _primary_path(reference)
                if relative_path not in issue_paths:
                    failed_count += 1
                    issues.append(
                        ScanIssue(
                            relative_path,
                            reference["last_error"] or "Media failed technical validation",
                        )
                    )
                continue

            existing = connection.execute(
                """
                SELECT schema_version, analyzer_version, visual_status, motion_status
                FROM reference_analyses WHERE reference_id = ?
                """,
                (reference_id,),
            ).fetchone()
            if (
                not force
                and existing is not None
                and existing["schema_version"] == SCHEMA_VERSION
                and existing["analyzer_version"] == ANALYZER_VERSION
                and existing["visual_status"] == "complete"
                and existing["motion_status"] in {"complete", "not_applicable", "partial"}
            ):
                skipped_count += 1
                continue

            attempted_count += 1
            relative_path = _primary_path(reference)
            try:
                source_path = _safe_source_path(project_root, relative_path)
                visual, motion, warnings = _analyze_one(
                    project_root,
                    reference_id,
                    reference["sha256"],
                    reference["media_type"],
                    source_path,
                    connection,
                    max_frames,
                )
                _save_analysis(
                    connection,
                    reference_id,
                    visual,
                    motion,
                    warnings,
                    _provenance(reference["media_type"]),
                )
                completed_count += 1
                issues.extend(ScanIssue(relative_path, warning) for warning in warnings)
            except (
                FrameExtractionError,
                ImageAnalysisError,
                MediaProbeError,
                OSError,
                ReferenceAnalysisError,
            ) as exc:
                _mark_analysis_failed(connection, reference_id, str(exc))
                failed_count += 1
                issues.append(ScanIssue(relative_path, str(exc)))
    finally:
        connection.close()

    return AnalysisSummary(
        attempted_count=attempted_count,
        completed_count=completed_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        issues=tuple(issues),
    )


def _analyze_one(
    project_root: Path,
    reference_id: str,
    source_sha256: str,
    media_type: str,
    source_path: Path,
    connection: sqlite3.Connection,
    max_frames: int,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    if media_type == "image":
        visual = analyze_image(source_path)
        motion = {
            "classification": "not_applicable_single_image",
            "confidence": "high",
            "interpretation": "A still reference does not establish motion in its original source.",
        }
        return visual, motion, []

    analysis_row = connection.execute(
        "SELECT technical_json FROM reference_analyses WHERE reference_id = ?",
        (reference_id,),
    ).fetchone()
    if analysis_row is None:
        raise ReferenceAnalysisError("Technical metadata is missing; rescan the reference")
    technical = json.loads(analysis_row["technical_json"])
    duration = technical.get("duration_seconds")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise ReferenceAnalysisError("Video duration is unavailable for frame sampling")

    extraction = extract_video_frames(
        project_root,
        reference_id,
        source_path,
        source_sha256,
        float(duration),
        max_frames=max_frames,
    )
    visual_frames = [
        {
            "timestamp_ms": frame.timestamp_ms,
            "cache_path": frame.relative_path,
            "width": frame.width,
            "height": frame.height,
            "visual_observations": analyze_image(project_root / frame.relative_path),
        }
        for frame in extraction.frames
    ]
    motion = analyze_frame_sequence(
        tuple(project_root / frame.relative_path for frame in extraction.frames)
    )
    motion["sample_timestamps_ms"] = [frame.timestamp_ms for frame in extraction.frames]
    warnings = list(extraction.warnings)
    visual = {
        "frames": visual_frames,
        "frame_count": len(visual_frames),
        "measurement_method": "Pillow and NumPy analysis of cached representative frames.",
        "interpretation_limits": [
            "Frame measurements do not identify subjects, emotion or narrative meaning.",
            "Sparse samples do not prove continuous background motion.",
        ],
    }
    return visual, motion, warnings


def _save_analysis(
    connection: sqlite3.Connection,
    reference_id: str,
    visual: dict[str, Any],
    motion: dict[str, Any],
    warnings: list[str],
    provenance: dict[str, Any],
) -> None:
    motion_status = (
        "not_applicable"
        if motion.get("classification") == "not_applicable_single_image"
        else "complete"
        if motion.get("classification") != "unknown"
        else "partial"
    )
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with connection:
        connection.execute(
            """
            UPDATE reference_analyses
            SET schema_version = ?, analyzer_version = ?,
                visual_status = 'complete', motion_status = ?,
                semantic_status = CASE
                    WHEN EXISTS (
                        SELECT 1 FROM reference_annotations
                        WHERE reference_id = ?
                    ) THEN 'manual_partial'
                    ELSE 'pending'
                END,
                visual_json = ?, motion_json = ?, provenance_json = ?,
                warnings_json = ?, updated_at = ?
            WHERE reference_id = ?
            """,
            (
                SCHEMA_VERSION,
                ANALYZER_VERSION,
                motion_status,
                reference_id,
                json.dumps(visual, ensure_ascii=False, allow_nan=False),
                json.dumps(motion, ensure_ascii=False, allow_nan=False),
                json.dumps(provenance, ensure_ascii=False, allow_nan=False),
                json.dumps(warnings, ensure_ascii=False, allow_nan=False),
                now,
                reference_id,
            ),
        )


def _mark_analysis_failed(connection: sqlite3.Connection, reference_id: str, error: str) -> None:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with connection:
        connection.execute(
            """
            UPDATE reference_assets
            SET last_error = ?, updated_at = ?
            WHERE reference_id = ?
            """,
            (error, now, reference_id),
        )
        connection.execute(
            """
            UPDATE reference_analyses
            SET visual_status = 'failed', motion_status = 'failed',
                warnings_json = ?, updated_at = ?
            WHERE reference_id = ?
            """,
            (
                json.dumps([error], ensure_ascii=False),
                now,
                reference_id,
            ),
        )


def _provenance(media_type: str) -> dict[str, Any]:
    return {
        "source": "local reference file",
        "measurement_method": (
            "Pillow and NumPy; FFmpeg/FFprobe validation and video frame extraction"
            if media_type == "video"
            else "Pillow and NumPy measurements; FFmpeg/FFprobe readability validation"
        ),
        "media_type": media_type,
        "external_services_used": False,
        "analyzer_version": ANALYZER_VERSION,
        "analysis_timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def _primary_path(reference: dict[str, Any]) -> str:
    paths = (reference["paths"] or "").splitlines()
    if not paths:
        raise ReferenceAnalysisError("Reference has no currently available file path")
    return paths[0]


def _safe_source_path(project_root: Path, relative_path: str) -> Path:
    root = project_root.resolve()
    source_path = (root / Path(relative_path)).resolve()
    if not source_path.is_relative_to(root):
        raise ReferenceAnalysisError("Reference path resolves outside the project root")
    if not source_path.is_file():
        raise ReferenceAnalysisError("Reference file is missing; scan the library again")
    return source_path
