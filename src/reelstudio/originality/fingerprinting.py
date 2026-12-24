"""Build fingerprints from saved Phase 10/12/15 records without changing their source data."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from reelstudio.originality.models import (
    BackgroundFingerprint,
    ContentFingerprint,
    CreativeFingerprint,
    MusicFingerprint,
    TypographyFingerprint,
    perceptual_hash_image,
)


def fingerprint_from_record(
    record: dict[str, Any],
    *,
    background: dict[str, Any] | None = None,
    typography: dict[str, Any] | None = None,
    music: dict[str, Any] | None = None,
    provenance: str = "candidate",
) -> CreativeFingerprint:
    """Map available saved fields; unobserved fingerprint dimensions remain unknown."""
    text = str(record.get("display_text", record.get("text", "")))
    content = ContentFingerprint(
        text=text,
        language=record.get("language"),
        script=record.get("script"),
        category=record.get("primary_category", record.get("category")),
        emotional_tone=record.get("emotional_tone", record.get("tone")),
        concept=record.get("concept", record.get("creative_intent")),
        concept_id=record.get("concept_id"),
        perspective=record.get("perspective"),
        structure=record.get("format", record.get("writing_format")),
        reading_seconds=record.get("reading_time_seconds"),
        thematic_labels=tuple(record.get("thematic_labels", ())),
    )
    bg = background or {}
    ty = typography or {}
    mu = music or {}
    background_fingerprint = BackgroundFingerprint(
        asset_id=bg.get("asset_id"),
        provider=bg.get("provider"),
        provider_asset_id=bg.get("provider_asset_id"),
        sha256=bg.get("sha256"),
        perceptual_hash=bg.get("perceptual_hash"),
        sampled_frame_hashes=tuple(bg.get("sampled_frame_hashes", ())),
        background_type=bg.get("background_type", bg.get("media_kind")),
        scene_category=bg.get("scene_category"),
        atmosphere=bg.get("atmosphere"),
        motion=bg.get("motion"),
        color_family=bg.get("color_family"),
        brightness_band=bg.get("brightness_band"),
        production_eligible=bg.get("production_eligible"),
    )
    typography_fingerprint = TypographyFingerprint(
        font_family=ty.get("font_family"),
        font_category=ty.get("font_category"),
        size_category=ty.get("size_category"),
        weight=ty.get("weight"),
        alignment=ty.get("alignment"),
        placement=ty.get("placement"),
        line_structure=ty.get("line_structure"),
        treatments=tuple(ty.get("treatments", ())),
    )
    music_fingerprint = MusicFingerprint(
        track_id=mu.get("track_id"),
        title=mu.get("title"),
        artist=mu.get("artist"),
        version=mu.get("version"),
        mood=mu.get("mood"),
        energy=mu.get("energy"),
        recommendation_position=mu.get("recommendation_position"),
        owner_selected=mu.get("owner_selected"),
        owner_confirmed_used=mu.get("owner_confirmed_used"),
    )
    return CreativeFingerprint(
        fingerprint_id=str(record.get("candidate_id", record.get("fingerprint_id", ""))),
        content=content,
        background=background_fingerprint,
        typography=typography_fingerprint,
        music=music_fingerprint,
        content_background_relationship=record.get("content_background_relationship"),
        visual_presentation=record.get("visual_presentation"),
        music_emotion_relationship=record.get("music_emotion_relationship"),
        created_at=str(record.get("generated_at", record.get("created_at", "")))
        or CreativeFingerprint.__dataclass_fields__["created_at"].default_factory(),
        provenance=provenance,
    )


def fingerprint_background_file(
    path: Path,
    *,
    asset_id: str | None = None,
    provider: str | None = None,
    provider_asset_id: str | None = None,
    background_type: str | None = None,
    scene_category: str | None = None,
    atmosphere: str | None = None,
    motion: str | None = None,
    production_eligible: bool | None = None,
) -> BackgroundFingerprint:
    """Hash one locally held file; optionally calculate image dHash without uploading it."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise ValueError("Background file could not be read for local fingerprinting.") from exc
    perceptual = None
    if path.suffix.casefold() in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
        perceptual = perceptual_hash_image(path)
    return BackgroundFingerprint(
        asset_id=asset_id or path.name,
        provider=provider,
        provider_asset_id=provider_asset_id,
        sha256=digest.hexdigest(),
        perceptual_hash=perceptual,
        background_type=background_type or ("photo" if perceptual else "video"),
        scene_category=scene_category,
        atmosphere=atmosphere,
        motion=motion,
        production_eligible=production_eligible,
    )


def fingerprint_from_saved_brief(path: Path) -> CreativeFingerprint:
    """Read a local Phase 12 creative brief and fingerprint its measured/declared fields."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Saved brief must be a JSON object.")
        content = dict(payload.get("content", {}))
        background = dict(payload.get("background", {}))
        typography = dict(payload.get("typography", {}))
        source_path = Path(str(background.get("source_path", "")))
        if source_path.is_file():
            background = fingerprint_background_file(
                source_path,
                asset_id=str(background.get("asset_id", source_path.name)),
                provider=str(background.get("provider", "unknown")),
                provider_asset_id=str(background.get("asset_id", "")) or None,
                background_type=str(background.get("mode", "unknown")),
                scene_category=str(background.get("desired_subject", "")) or None,
                atmosphere=str(background.get("atmosphere", "")) or None,
                motion=str(background.get("mode", "unknown")),
                production_eligible=bool(background.get("production_eligible", False)),
            ).__dict__
        record = {
            **content,
            "candidate_id": content.get("candidate_id", payload.get("brief_id", path.stem)),
            "format": content.get("writing_format", "unknown"),
            "creative_intent": payload.get("creative_intent"),
        }
        target_size = int(typography.get("target_size_px", 0) or 0)
        return fingerprint_from_record(
            record,
            background=background,
            typography={
                "font_family": typography.get("font_family"),
                "font_category": typography.get("style"),
                "size_category": (
                    "unknown"
                    if target_size <= 0
                    else "small"
                    if target_size < 54
                    else "medium"
                    if target_size < 84
                    else "large"
                ),
                "weight": (
                    str(typography["font_weight"])
                    if typography.get("font_weight") is not None
                    else None
                ),
                "alignment": typography.get("alignment"),
                "placement": typography.get("preferred_anchor"),
                "line_structure": content.get("writing_format"),
                "treatments": tuple(typography.get("effects", ())),
            },
            provenance="evaluation" if payload.get("evaluation_mode") else "candidate",
        )
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Saved Phase 12 brief could not be fingerprinted safely.") from exc


def find_saved_brief(project_root: Path, identifier: str) -> Path | None:
    """Find one local Phase 12 brief by brief or candidate ID, without exposing its source text."""
    brief_dir = project_root / "references" / "reports" / "creative-direction" / "phase12-review"
    for path in sorted(brief_dir.glob("brief-*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            content = payload.get("content", {}) if isinstance(payload, dict) else {}
            if identifier in {payload.get("brief_id"), content.get("candidate_id")}:
                return path
        except (OSError, TypeError, json.JSONDecodeError):
            continue
    return None
