import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.paths import ensure_project_directories
from reelstudio.references import ANALYZER_VERSION, SCHEMA_VERSION
from reelstudio.references.database import connect_database
from reelstudio.references.discovery import discover_media, sha256_file
from reelstudio.references.models import ScanIssue, ScanSummary
from reelstudio.references.probe import MediaProbeError, probe_media


def scan_references(project_root: Path) -> ScanSummary:
    ensure_project_directories(project_root)
    discovery = discover_media(project_root)
    connection = connect_database(project_root)
    issues: list[ScanIssue] = []
    seen_hashes: dict[str, tuple[dict[str, Any] | None, str | None]] = {}
    seen_ids: set[str] = set()
    existing_ids: set[str] = set()
    unchanged_ids: set[str] = set()
    current_paths: dict[str, str] = {}
    new_count = 0
    modified_count = 0
    failed_count = 0

    try:
        previous_paths = {
            row["relative_path"]: row["reference_id"]
            for row in connection.execute(
                "SELECT relative_path, reference_id FROM reference_locations WHERE present = 1"
            )
        }
        for media in discovery.media:
            try:
                file_stat = media.path.stat()
                digest = sha256_file(media.path)
                stable_stat = media.path.stat()
                if (file_stat.st_size, file_stat.st_mtime_ns) != (
                    stable_stat.st_size,
                    stable_stat.st_mtime_ns,
                ):
                    raise OSError("File changed while it was being scanned")
                file_stat = stable_stat
            except OSError as exc:
                previous_reference_id = previous_paths.get(media.relative_path)
                if previous_reference_id is not None:
                    current_paths[media.relative_path] = previous_reference_id
                failed_count += 1
                issues.append(ScanIssue(media.relative_path, str(exc)))
                continue

            reference_id = f"ref_{digest}"
            seen_ids.add(reference_id)
            current_paths[media.relative_path] = reference_id
            if previous_paths.get(media.relative_path) not in (None, reference_id):
                modified_count += 1
            if reference_id in existing_ids:
                _record_location(
                    connection,
                    reference_id,
                    media.relative_path,
                    file_stat.st_size,
                    file_stat.st_mtime_ns,
                )
                continue

            existing = connection.execute(
                "SELECT 1 FROM reference_assets WHERE reference_id = ?",
                (reference_id,),
            ).fetchone()
            if existing is None:
                new_count += 1
            else:
                existing_ids.add(reference_id)

            cached = seen_hashes.get(digest)
            if cached is None:
                cached = _existing_probe(connection, reference_id)
            if cached is None:
                try:
                    metadata = probe_media(media.path)
                    cached = (metadata, None)
                except MediaProbeError as exc:
                    cached = (None, str(exc))
                seen_hashes[digest] = cached

            metadata, error = cached
            _record_asset(
                connection,
                reference_id=reference_id,
                digest=digest,
                media_type=media.media_type,
                file_size=file_stat.st_size,
                mtime_ns=file_stat.st_mtime_ns,
                metadata=metadata,
                error=error,
            )
            _record_location(
                connection,
                reference_id,
                media.relative_path,
                file_stat.st_size,
                file_stat.st_mtime_ns,
            )
            if error is not None:
                failed_count += 1
                issues.append(ScanIssue(media.relative_path, error))
            elif reference_id in existing_ids:
                unchanged_ids.add(reference_id)
            existing_ids.add(reference_id)

        _mark_missing_locations(connection, current_paths)
    finally:
        connection.close()

    return ScanSummary(
        discovered_count=len(discovery.media),
        unique_count=len(seen_ids),
        duplicate_count=max(0, len(discovery.media) - len(seen_ids)),
        new_count=new_count,
        unchanged_count=len(unchanged_ids),
        modified_count=modified_count,
        failed_count=failed_count,
        unsupported=discovery.unsupported,
        issues=tuple(issues),
    )


def list_references(project_root: Path, *, include_missing: bool = False) -> list[dict[str, Any]]:
    connection = connect_database(project_root)
    try:
        location_filter = "" if include_missing else "WHERE l.present = 1"
        rows = connection.execute(
            f"""
            SELECT a.reference_id, a.sha256, a.media_type, a.file_size,
                   a.inventory_status, a.last_error,
                   group_concat(CASE WHEN l.present = 1 THEN l.relative_path END, char(10))
                       AS paths,
                   sum(CASE WHEN l.present = 1 THEN 1 ELSE 0 END) AS copies
            FROM reference_assets AS a
            LEFT JOIN reference_locations AS l ON l.reference_id = a.reference_id
            {location_filter}
            GROUP BY a.reference_id
            ORDER BY min(l.relative_path) COLLATE NOCASE, a.reference_id
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_reference(project_root: Path, reference_id: str) -> dict[str, Any] | None:
    connection = connect_database(project_root)
    try:
        asset = connection.execute(
            """
            SELECT reference_id, sha256, media_type, file_size, inventory_status, last_error
            FROM reference_assets WHERE reference_id = ?
            """,
            (reference_id,),
        ).fetchone()
        if asset is None:
            return None
        analysis = connection.execute(
            "SELECT * FROM reference_analyses WHERE reference_id = ?",
            (reference_id,),
        ).fetchone()
        annotations = connection.execute(
            "SELECT annotations_json, updated_at FROM reference_annotations WHERE reference_id = ?",
            (reference_id,),
        ).fetchone()
        paths = connection.execute(
            """
            SELECT relative_path, present, first_seen_at, last_seen_at
            FROM reference_locations
            WHERE reference_id = ?
            ORDER BY relative_path COLLATE NOCASE
            """,
            (reference_id,),
        ).fetchall()
        return {
            "asset": dict(asset),
            "analysis": _decode_analysis(analysis) if analysis else None,
            "annotations": (
                json.loads(annotations["annotations_json"]).get("values", {}) if annotations else {}
            ),
            "annotation_provenance": (
                json.loads(annotations["annotations_json"]).get("provenance", {})
                if annotations
                else {}
            ),
            "annotation_updated_at": annotations["updated_at"] if annotations else None,
            "locations": [dict(row) for row in paths],
        }
    finally:
        connection.close()


def _existing_probe(
    connection: sqlite3.Connection, reference_id: str
) -> tuple[dict[str, Any] | None, str | None] | None:
    row = connection.execute(
        """
        SELECT technical_status, schema_version, analyzer_version, technical_json, warnings_json
        FROM reference_analyses WHERE reference_id = ?
        """,
        (reference_id,),
    ).fetchone()
    if (
        row is not None
        and row["technical_status"] == "complete"
        and row["schema_version"] == SCHEMA_VERSION
        and row["analyzer_version"] == ANALYZER_VERSION
    ):
        return json.loads(row["technical_json"]), None
    return None


def _record_asset(
    connection: sqlite3.Connection,
    *,
    reference_id: str,
    digest: str,
    media_type: str,
    file_size: int,
    mtime_ns: int,
    metadata: dict[str, Any] | None,
    error: str | None,
) -> None:
    now = _now()
    with connection:
        connection.execute(
            """
            INSERT INTO reference_assets (
                reference_id, sha256, media_type, file_size, source_mtime_ns,
                inventory_status, last_error, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reference_id) DO UPDATE SET
                media_type = excluded.media_type,
                file_size = excluded.file_size,
                source_mtime_ns = excluded.source_mtime_ns,
                inventory_status = excluded.inventory_status,
                last_error = excluded.last_error,
                updated_at = excluded.updated_at
            """,
            (
                reference_id,
                digest,
                media_type,
                file_size,
                mtime_ns,
                "failed" if error is not None else "ready",
                error,
                now,
                now,
            ),
        )
        if error is None and metadata is not None:
            connection.execute(
                """
                INSERT INTO reference_analyses (
                    reference_id, schema_version, analyzer_version, technical_status,
                    semantic_status, technical_json, updated_at
                ) VALUES (?, ?, ?, 'complete', 'pending', ?, ?)
                ON CONFLICT(reference_id) DO UPDATE SET
                    schema_version = excluded.schema_version,
                    analyzer_version = excluded.analyzer_version,
                    technical_status = excluded.technical_status,
                    technical_json = excluded.technical_json,
                    updated_at = excluded.updated_at
                """,
                (
                    reference_id,
                    SCHEMA_VERSION,
                    ANALYZER_VERSION,
                    json.dumps(metadata, ensure_ascii=False, allow_nan=False),
                    now,
                ),
            )


def _record_location(
    connection: sqlite3.Connection,
    reference_id: str,
    relative_path: str,
    file_size: int,
    mtime_ns: int,
) -> None:
    now = _now()
    with connection:
        connection.execute(
            """
            INSERT INTO reference_locations (
                reference_id, relative_path, present, file_size,
                source_mtime_ns, first_seen_at, last_seen_at
            ) VALUES (?, ?, 1, ?, ?, ?, ?)
            ON CONFLICT(reference_id, relative_path) DO UPDATE SET
                present = 1,
                file_size = excluded.file_size,
                source_mtime_ns = excluded.source_mtime_ns,
                last_seen_at = excluded.last_seen_at
            """,
            (reference_id, relative_path, file_size, mtime_ns, now, now),
        )


def _mark_missing_locations(connection: sqlite3.Connection, current_paths: dict[str, str]) -> None:
    with connection:
        connection.execute(
            """
            UPDATE reference_locations SET present = 0
            WHERE relative_path LIKE 'references/images/%'
               OR relative_path LIKE 'references/videos/%'
            """
        )
        for relative_path, reference_id in current_paths.items():
            connection.execute(
                """
                UPDATE reference_locations SET present = 1
                WHERE relative_path = ? AND reference_id = ?
                """,
                (relative_path, reference_id),
            )


def _decode_analysis(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    for key in (
        "technical_json",
        "visual_json",
        "motion_json",
        "typography_json",
        "content_json",
        "provenance_json",
        "warnings_json",
    ):
        result[key.removesuffix("_json")] = json.loads(result.pop(key))
    return result


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
