"""Persistent semantic analysis workflow with cache, request budget, and private reports."""

from __future__ import annotations

import base64
import html
import json
import random
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from PIL import Image

from reelstudio.references.database import connect_database
from reelstudio.references.frames import extract_video_frames
from reelstudio.references.probe import probe_media
from reelstudio.references.semantic_providers import (
    LocalRequestBudgetError,
    SemanticProviderError,
    SemanticRateLimitError,
)
from reelstudio.references.semantics import (
    PROMPT_VERSION,
    SEMANTIC_SCHEMA_VERSION,
    SemanticAnalysisRequest,
    SemanticAnalyzer,
    SemanticImage,
)
from reelstudio.references.service import get_reference, list_references, scan_references

MAX_VIDEO_FRAMES = 5
MAX_REQUEST_ATTEMPTS = 3
REQUEST_PACING_SECONDS = 5.0
RETRY_BASE_SECONDS = 2.0
MAX_RATE_LIMIT_WAIT_SECONDS = 60.0


@dataclass(frozen=True)
class SemanticRunSummary:
    attempted_count: int
    completed_count: int
    partial_count: int
    cached_count: int
    failed_count: int
    quota_exhausted: bool
    request_budget_exhausted: bool
    reference_ids: tuple[str, ...]
    errors: tuple[str, ...]


def run_semantic_analysis(
    project_root: Path,
    analyzer: SemanticAnalyzer,
    *,
    reference_ids: tuple[str, ...] | None = None,
    limit: int | None = None,
    daily_request_budget: int = 10,
    resume: bool = True,
    allow_external_media: bool = False,
    pilot: bool = False,
) -> SemanticRunSummary:
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1")
    if daily_request_budget < 1:
        raise ValueError("daily_request_budget must be at least 1")
    if analyzer.external_services_used and not allow_external_media:
        raise SemanticProviderError(
            "External media transmission is disabled; explicitly approve it for this run"
        )
    scan_references(project_root)
    records = list_references(project_root)
    if reference_ids is not None:
        selected = set(reference_ids)
        known = {record["reference_id"] for record in records}
        if missing := selected - known:
            raise SemanticProviderError(f"Unknown reference ID(s): {', '.join(sorted(missing))}")
        records = [record for record in records if record["reference_id"] in selected]
    if pilot:
        records = _select_pilot(records)
    if limit is not None:
        records = records[:limit]

    attempted = completed = partial = cached = failed = 0
    quota_exhausted = False
    request_budget_exhausted = False
    analyzed_ids: list[str] = []
    errors: list[str] = []
    for record in records:
        reference_id = record["reference_id"]
        current = _get_semantic_record(project_root, reference_id)
        if (
            current is not None
            and current["source_sha256"] == record["sha256"]
            and current["schema_version"] == SEMANTIC_SCHEMA_VERSION
            and current["prompt_version"] == PROMPT_VERSION
            and current["provider"] == analyzer.provider_name
            and current["model"] == analyzer.model_name
            and current["status"] in {"complete", "partial"}
        ):
            cached += 1
            continue
        if current is not None and current["status"] == "failed" and not resume:
            continue

        try:
            request = _make_request(
                project_root,
                reference_id,
                max_images=getattr(analyzer, "max_images", MAX_VIDEO_FRAMES),
            )
            reference_reserved = False

            def reserve_attempt(current_reference_id: str = reference_id) -> bool:
                nonlocal attempted, reference_reserved
                if not _reserve_request(project_root, analyzer.provider_name, daily_request_budget):
                    return False
                attempted += 1
                if not reference_reserved:
                    analyzed_ids.append(current_reference_id)
                    reference_reserved = True
                return True

            if attempted:
                time.sleep(REQUEST_PACING_SECONDS)
            result = _call_with_bounded_retry(analyzer, request, reserve_attempt)
            annotations = get_reference(project_root, reference_id)
            corrections = _merge_corrections(
                current["corrections"] if current else {},
                annotations["annotations"] if annotations else {},
            )
            meaningful_dimensions = {
                observation["dimension"]
                for observation in result.observations
                if observation["value"] is not None
            }
            result_status: Literal["complete", "partial"] = (
                "complete" if len(meaningful_dimensions) >= 3 else "partial"
            )
            _save_semantic_record(
                project_root,
                reference_id=reference_id,
                source_sha256=record["sha256"],
                analyzer=analyzer,
                observations=result.observations,
                relationships=result.relationships,
                corrections=corrections,
                usage=result.usage,
                status=result_status,
                error_code=None,
            )
            _set_semantic_status(project_root, reference_id, result_status)
            if result_status == "complete":
                completed += 1
            else:
                partial += 1
        except LocalRequestBudgetError:
            request_budget_exhausted = True
            break
        except SemanticRateLimitError as exc:
            _save_failure(
                project_root, record, analyzer, current, "quota_exhausted", provider_error=exc
            )
            _set_semantic_status(project_root, reference_id, "failed")
            errors.append(f"{reference_id}: provider quota/rate limit reached")
            quota_exhausted = True
            break
        except (OSError, ValueError, sqlite3.Error, SemanticProviderError) as exc:
            error_code = "media_or_analysis_error"
            provider_error = None
            if isinstance(exc, SemanticProviderError):
                error_code = exc.error_code
                provider_error = exc
            _save_failure(
                project_root,
                record,
                analyzer,
                current,
                error_code,
                provider_error=provider_error,
            )
            _set_semantic_status(project_root, reference_id, "failed")
            failed += 1
            errors.append(f"{reference_id}: {error_code}")

    if pilot:
        write_semantic_pilot_report(
            project_root, tuple(record["reference_id"] for record in records)
        )
    return SemanticRunSummary(
        attempted_count=attempted,
        completed_count=completed,
        partial_count=partial,
        cached_count=cached,
        failed_count=failed,
        quota_exhausted=quota_exhausted,
        request_budget_exhausted=request_budget_exhausted,
        reference_ids=tuple(analyzed_ids),
        errors=tuple(errors),
    )


def get_semantic_status(project_root: Path) -> dict[str, object]:
    connection = connect_database(project_root)
    try:
        rows = connection.execute(
            """SELECT status, provider, count(*) AS count
               FROM semantic_analyses GROUP BY status, provider ORDER BY provider, status"""
        ).fetchall()
        usage = connection.execute(
            """SELECT provider, usage_date, request_count FROM semantic_provider_usage
               ORDER BY usage_date DESC, provider"""
        ).fetchall()
        return {
            "records": [dict(row) for row in rows],
            "usage": [dict(row) for row in usage],
        }
    finally:
        connection.close()


def write_semantic_report(project_root: Path) -> Path:
    connection = connect_database(project_root)
    try:
        ids = tuple(
            row["reference_id"]
            for row in connection.execute(
                "SELECT reference_id FROM semantic_analyses ORDER BY updated_at, reference_id"
            )
        )
    finally:
        connection.close()
    return write_semantic_pilot_report(project_root, ids)


def write_semantic_pilot_report(project_root: Path, reference_ids: tuple[str, ...]) -> Path:
    cards: list[str] = []
    for reference_id in reference_ids:
        record = get_reference(project_root, reference_id)
        semantic = _get_semantic_record(project_root, reference_id)
        if record is None or semantic is None:
            continue
        source = next(
            (
                project_root / location["relative_path"]
                for location in record["locations"]
                if location["present"]
            ),
            None,
        )
        if source and record["asset"]["media_type"] == "video":
            frames = (record["analysis"] or {}).get("visual", {}).get("frames", [])
            if frames:
                source = project_root / frames[0]["cache_path"]
        preview = _preview_data_uri(source) if source and source.is_file() else ""
        result = semantic["result"]
        cards.append(
            "<article><h2>"
            + html.escape(reference_id)
            + "</h2>"
            + (f'<img alt="Private local reference preview" src="{preview}">' if preview else "")
            + "<p>Provider: "
            + html.escape(semantic["provider"])
            + " / "
            + html.escape(semantic["model"])
            + "</p><pre>"
            + html.escape(json.dumps(result, ensure_ascii=False, indent=2))
            + "</pre></article>"
        )
    report = (
        "<!doctype html><html lang='en'><meta charset='utf-8'><title>Private semantic pilot</title>"
        "<style>body{font:16px system-ui;max-width:1000px;margin:2rem auto}"
        "article{border-top:1px solid #aaa;padding:1rem 0}"
        "img{max-width:min(70vw,500px);max-height:70vh;object-fit:contain}pre{white-space:pre-wrap}</style>"
        "<h1>Private local semantic analysis pilot</h1>"
        "<p>Contains private reference previews and model observations."
        " Do not share or commit.</p>" + "".join(cards) + "</html>"
    )
    destination = project_root / "references" / "reports" / "semantic-pilot.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(report, encoding="utf-8")
    return destination


def _select_pilot(records: list[dict[str, object]]) -> list[dict[str, object]]:
    images = [record for record in records if record["media_type"] == "image"]
    videos = [record for record in records if record["media_type"] == "video"]
    randomizer = random.Random(20261212)
    randomizer.shuffle(images)
    randomizer.shuffle(videos)
    selected: list[dict[str, object]] = []
    while (images or videos) and len(selected) < 10:
        if videos and (not images or len(selected) % 2 == 1):
            selected.append(videos.pop())
        elif images:
            selected.append(images.pop())
        elif videos:
            selected.append(videos.pop())
    return selected


def _make_request(
    project_root: Path, reference_id: str, *, max_images: int
) -> SemanticAnalysisRequest:
    record = get_reference(project_root, reference_id)
    if record is None:
        raise ValueError("Reference record disappeared")
    asset = record["asset"]
    analysis = record["analysis"] or {}
    paths = [item["relative_path"] for item in record["locations"] if item["present"]]
    if not paths:
        raise ValueError("Reference source file is missing")
    source_path = (project_root / paths[0]).resolve()
    if not source_path.is_relative_to(project_root.resolve()) or not source_path.is_file():
        raise ValueError("Reference path is invalid or missing")
    images: list[SemanticImage] = []
    if asset["media_type"] == "image":
        images.append(_prepare_image(source_path, label="static image"))
    else:
        technical = analysis.get("technical", {})
        duration = technical.get("duration_seconds")
        if not isinstance(duration, (int, float)) or duration <= 0:
            probe = probe_media(source_path)
            duration = probe.get("duration_seconds")
        if not isinstance(duration, (int, float)) or duration <= 0:
            raise ValueError("Video duration is unavailable for representative frame extraction")
        extracted = extract_video_frames(
            project_root,
            reference_id,
            source_path,
            asset["sha256"],
            float(duration),
            max_frames=max(1, min(MAX_VIDEO_FRAMES, max_images)),
        )
        for frame in extracted.frames:
            frame_path = (project_root / frame.relative_path).resolve()
            images.append(
                _prepare_image(
                    frame_path,
                    label="representative video frame",
                    timestamp_ms=frame.timestamp_ms,
                    video=True,
                )
            )
    annotations = record["annotations"]
    return SemanticAnalysisRequest(
        reference_id=reference_id,
        source_sha256=asset["sha256"],
        media_type=asset["media_type"],
        images=tuple(images),
        technical_observations=analysis.get("technical", {}),
        visual_observations=analysis.get("visual", {}),
        motion_observations=analysis.get("motion", {}),
        manual_annotations=annotations,
    )


def _prepare_image(
    path: Path,
    *,
    label: str,
    timestamp_ms: int | None = None,
    video: bool = False,
) -> SemanticImage:
    with Image.open(path) as image:
        image.load()
        image = image.convert("RGB")
        if video:
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        elif max(image.size) > 4096:
            image.thumbnail((4096, 4096), Image.Resampling.LANCZOS)
        from io import BytesIO

        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=90, optimize=True)
    return SemanticImage(buffer.getvalue(), "image/jpeg", timestamp_ms, label)


def _call_with_bounded_retry(
    analyzer: SemanticAnalyzer,
    request: SemanticAnalysisRequest,
    reserve_attempt,
):
    for attempt in range(MAX_REQUEST_ATTEMPTS):
        if not reserve_attempt():
            raise LocalRequestBudgetError("Configured local request budget reached")
        try:
            return analyzer.analyze(request)
        except SemanticRateLimitError as exc:
            wait_seconds = exc.retry_after_seconds
            if (
                attempt + 1 == MAX_REQUEST_ATTEMPTS
                or wait_seconds is None
                or wait_seconds < 0
                or wait_seconds > MAX_RATE_LIMIT_WAIT_SECONDS
            ):
                raise
            time.sleep(wait_seconds)
        except SemanticProviderError as exc:
            if attempt + 1 == MAX_REQUEST_ATTEMPTS or not exc.retryable:
                raise
            wait_seconds = exc.retry_after_seconds
            if wait_seconds is None:
                wait_seconds = RETRY_BASE_SECONDS * (2**attempt)
            if wait_seconds < 0 or wait_seconds > MAX_RATE_LIMIT_WAIT_SECONDS:
                raise
            time.sleep(wait_seconds)
    raise AssertionError("bounded retry loop ended unexpectedly")


def _reserve_request(project_root: Path, provider: str, budget: int) -> bool:
    day = datetime.now(UTC).date().isoformat()
    connection = connect_database(project_root)
    try:
        with connection:
            row = connection.execute(
                "SELECT request_count FROM semantic_provider_usage "
                "WHERE provider=? AND usage_date=?",
                (provider, day),
            ).fetchone()
            count = row["request_count"] if row else 0
            if count >= budget:
                return False
            connection.execute(
                """INSERT INTO semantic_provider_usage(provider, usage_date, request_count)
                   VALUES (?, ?, 1) ON CONFLICT(provider, usage_date)
                   DO UPDATE SET request_count=request_count+1""",
                (provider, day),
            )
        return True
    finally:
        connection.close()


def _get_semantic_record(project_root: Path, reference_id: str) -> dict[str, object] | None:
    connection = connect_database(project_root)
    try:
        row = connection.execute(
            "SELECT * FROM semantic_analyses WHERE reference_id = ?", (reference_id,)
        ).fetchone()
        if row is None:
            return None
        value = dict(row)
        for key, result_key in (
            ("result_json", "result"),
            ("corrections_json", "corrections"),
            ("usage_json", "usage"),
        ):
            value[result_key] = json.loads(value.pop(key))
        return value
    finally:
        connection.close()


def _save_semantic_record(
    project_root: Path,
    *,
    reference_id: str,
    source_sha256: str,
    analyzer: SemanticAnalyzer,
    observations: object,
    relationships: object,
    corrections: dict[str, object],
    usage: object,
    status: Literal["complete", "partial", "failed"],
    error_code: str | None,
) -> None:
    now = datetime.now(UTC).isoformat(timespec="seconds")
    result = {"observations": observations, "relationships": relationships}
    connection = connect_database(project_root)
    try:
        with connection:
            connection.execute(
                """INSERT INTO semantic_analyses
                   (reference_id, source_sha256, schema_version, prompt_version, provider, model,
                    status, result_json, corrections_json, usage_json, error_code, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(reference_id) DO UPDATE SET
                    source_sha256=excluded.source_sha256, schema_version=excluded.schema_version,
                    prompt_version=excluded.prompt_version, provider=excluded.provider,
                    model=excluded.model, status=excluded.status, result_json=excluded.result_json,
                    corrections_json=excluded.corrections_json, usage_json=excluded.usage_json,
                    error_code=excluded.error_code, updated_at=excluded.updated_at""",
                (
                    reference_id,
                    source_sha256,
                    SEMANTIC_SCHEMA_VERSION,
                    PROMPT_VERSION,
                    analyzer.provider_name,
                    analyzer.model_name,
                    status,
                    json.dumps(result, ensure_ascii=False, allow_nan=False),
                    json.dumps(corrections, ensure_ascii=False, allow_nan=False),
                    json.dumps(usage, ensure_ascii=False, allow_nan=False),
                    error_code,
                    now,
                ),
            )
    finally:
        connection.close()


def _save_failure(
    project_root: Path,
    record: dict[str, object],
    analyzer: SemanticAnalyzer,
    current: dict[str, object] | None,
    error_code: str,
    *,
    provider_error: SemanticProviderError | None = None,
) -> None:
    usage: dict[str, object] = {}
    if provider_error:
        if provider_error.diagnostics:
            usage["error_diagnostics"] = provider_error.diagnostics
        if provider_error.response_headers:
            usage["rate_limit_headers"] = provider_error.response_headers
        if provider_error.retry_after_seconds is not None:
            usage["retry_after_seconds"] = provider_error.retry_after_seconds
    _save_semantic_record(
        project_root,
        reference_id=record["reference_id"],
        source_sha256=record["sha256"],
        analyzer=analyzer,
        observations=[],
        relationships=[],
        corrections=current["corrections"] if current else {},
        usage=usage,
        status="failed",
        error_code=error_code,
    )


def _set_semantic_status(project_root: Path, reference_id: str, status: str) -> None:
    connection = connect_database(project_root)
    try:
        with connection:
            connection.execute(
                "UPDATE reference_analyses SET semantic_status=?, updated_at=? "
                "WHERE reference_id=?",
                (status, datetime.now(UTC).isoformat(timespec="seconds"), reference_id),
            )
    finally:
        connection.close()


def _merge_corrections(previous: object, annotations: dict[str, object]) -> dict[str, object]:
    merged = dict(previous) if isinstance(previous, dict) else {}
    if annotations:
        # Human values are kept separately from automated observations, never overwritten.
        merged.update(annotations)
    return merged


def _preview_data_uri(path: Path) -> str:
    preview = _prepare_image(path, label="local report preview")
    encoded = base64.b64encode(preview.data).decode("ascii")
    return f"data:{preview.mime_type};base64,{encoded}"
