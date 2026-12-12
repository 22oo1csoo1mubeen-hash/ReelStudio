import json
import math
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.references.database import connect_database

_STRING_FIELDS = {
    "visible_text",
    "language",
    "secondary_language",
    "script",
    "category",
    "emotional_tone",
    "writing_style",
    "narrative_structure",
    "background_subject",
    "environment",
    "time_of_day",
    "weather",
    "atmosphere",
    "camera_perspective",
    "motion_observation",
    "font_category",
    "font_weight",
    "text_position",
    "text_alignment",
    "text_colour",
    "text_hierarchy",
    "text_appearance_timing",
    "text_disappearance_timing",
    "creator_handle",
    "watermark_notes",
    "notes",
}
_LIST_FIELDS = {"tags", "highlighted_words", "learn", "avoid", "uncertain_fields"}
_BOOLEAN_FIELDS = {"watermark_present", "logo_present", "platform_ui_present"}
_MAPPING_FIELDS = {"typography", "branding", "creative_relationships", "text_effects"}
_ALLOWED_FIELDS = (
    _STRING_FIELDS | _LIST_FIELDS | _BOOLEAN_FIELDS | _MAPPING_FIELDS | {"emotional_intensity"}
)


class AnnotationValidationError(ValueError):
    """Raised when a manual annotation is outside the supported schema."""


def validate_annotations(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise AnnotationValidationError("Annotation data must be a JSON object")
    unknown = set(value) - _ALLOWED_FIELDS
    if unknown:
        raise AnnotationValidationError(
            f"Unsupported annotation fields: {', '.join(sorted(unknown))}"
        )

    clean: dict[str, Any] = {}
    for field, item in value.items():
        if field in _STRING_FIELDS:
            if not isinstance(item, str) or len(item) > 2000:
                raise AnnotationValidationError(
                    f"'{field}' must be a string no longer than 2000 characters"
                )
            clean[field] = item
        elif field in _LIST_FIELDS:
            if (
                not isinstance(item, list)
                or len(item) > 100
                or any(not isinstance(entry, str) or len(entry) > 256 for entry in item)
            ):
                raise AnnotationValidationError(
                    f"'{field}' must be a list of at most 100 short strings"
                )
            clean[field] = item
        elif field in _BOOLEAN_FIELDS:
            if not isinstance(item, bool):
                raise AnnotationValidationError(f"'{field}' must be true or false")
            clean[field] = item
        elif field in _MAPPING_FIELDS:
            if not isinstance(item, Mapping):
                raise AnnotationValidationError(f"'{field}' must be a JSON object")
            _validate_nested(item, field, depth=1)
            clean[field] = dict(item)
        elif field == "emotional_intensity":
            if (
                isinstance(item, bool)
                or not isinstance(item, (int, float))
                or not math.isfinite(item)
                or not 0 <= item <= 1
            ):
                raise AnnotationValidationError(
                    "'emotional_intensity' must be a number from 0 to 1"
                )
            clean[field] = float(item)
    try:
        clean = json.loads(json.dumps(clean, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise AnnotationValidationError(f"Annotation data is not valid JSON: {exc}") from exc
    return clean


def annotate_reference(
    project_root: Path,
    reference_id: str,
    values: Mapping[str, Any],
) -> dict[str, Any]:
    clean = validate_annotations(values)
    connection = connect_database(project_root)
    try:
        asset = connection.execute(
            "SELECT 1 FROM reference_assets WHERE reference_id = ?",
            (reference_id,),
        ).fetchone()
        if asset is None:
            raise AnnotationValidationError(f"Reference not found: {reference_id}")

        row = connection.execute(
            "SELECT annotations_json FROM reference_annotations WHERE reference_id = ?",
            (reference_id,),
        ).fetchone()
        previous = json.loads(row["annotations_json"]) if row else {"values": {}, "provenance": {}}
        merged_values = dict(previous.get("values", {}))
        merged_values.update(clean)
        provenance = dict(previous.get("provenance", {}))
        now = datetime.now(UTC).isoformat(timespec="seconds")
        for field in clean:
            provenance[field] = {"source": "manual", "updated_at": now}
        serialized = json.dumps(
            {"values": merged_values, "provenance": provenance},
            ensure_ascii=False,
            allow_nan=False,
        )
        with connection:
            connection.execute(
                """
                INSERT INTO reference_annotations(reference_id, annotations_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(reference_id) DO UPDATE SET
                    annotations_json = excluded.annotations_json,
                    updated_at = excluded.updated_at
                """,
                (reference_id, serialized, now),
            )
            connection.execute(
                """
                UPDATE reference_analyses
                SET semantic_status = 'manual_partial', updated_at = ?
                WHERE reference_id = ?
                """,
                (now, reference_id),
            )
        return {"values": merged_values, "provenance": provenance}
    finally:
        connection.close()


def _validate_nested(value: Mapping[str, Any], field: str, *, depth: int) -> None:
    if depth > 5 or len(value) > 100:
        raise AnnotationValidationError(f"'{field}' exceeds nested annotation limits")
    for key, item in value.items():
        if not isinstance(key, str) or len(key) > 64:
            raise AnnotationValidationError(f"'{field}' contains an invalid key")
        if isinstance(item, str):
            if len(item) > 2000:
                raise AnnotationValidationError(f"'{field}.{key}' is too long")
        elif isinstance(item, Mapping):
            _validate_nested(item, f"{field}.{key}", depth=depth + 1)
        elif isinstance(item, list):
            if len(item) > 100:
                raise AnnotationValidationError(f"'{field}.{key}' has too many values")
            for entry in item:
                if isinstance(entry, (Mapping, list)):
                    raise AnnotationValidationError(
                        f"'{field}.{key}' supports only simple list values"
                    )
                if not isinstance(entry, (str, int, float, bool, type(None))):
                    raise AnnotationValidationError(f"'{field}.{key}' has an unsupported value")
        elif not isinstance(item, (int, float, bool, type(None))):
            raise AnnotationValidationError(f"'{field}.{key}' has an unsupported value")
