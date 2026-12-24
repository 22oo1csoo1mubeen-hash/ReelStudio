"""Typed, serializable creative fingerprints and decision records."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

Lifecycle = Literal["generated", "evaluated", "rejected", "selected", "exported", "published"]
Decision = Literal["pass", "warning", "review_required", "reject"]


class FingerprintError(ValueError):
    """Raised when an originality fingerprint is malformed."""


def normalize_text(value: str) -> str:
    """Normalize punctuation, casing and whitespace for comparison only."""
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(char if char.isalnum() else " " for char in value).split())


def _optional(value: str | None, maximum: int = 160) -> str | None:
    if value is None:
        return None
    clean = " ".join(value.strip().split())
    if len(clean) > maximum:
        raise FingerprintError(f"Fingerprint value exceeds {maximum} characters.")
    return clean or None


@dataclass(frozen=True)
class ContentFingerprint:
    text: str
    language: str | None = None
    script: str | None = None
    category: str | None = None
    emotional_tone: str | None = None
    concept: str | None = None
    concept_id: str | None = None
    perspective: str | None = None
    structure: str | None = None
    reading_seconds: int | None = None
    thematic_labels: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.text.strip() or len(self.text) > 4000:
            raise FingerprintError("Content text must contain 1–4000 characters.")
        for name in ("language", "script", "category", "emotional_tone", "concept_id"):
            object.__setattr__(self, name, _optional(getattr(self, name), 96))
        for name in ("concept", "perspective", "structure"):
            object.__setattr__(self, name, _optional(getattr(self, name), 240))
        if self.reading_seconds is not None and not 1 <= self.reading_seconds <= 600:
            raise FingerprintError("Reading duration must be between 1 and 600 seconds.")
        if len(self.thematic_labels) > 16 or any(
            not _optional(item, 64) for item in self.thematic_labels
        ):
            raise FingerprintError("At most 16 non-empty thematic labels are supported.")
        object.__setattr__(self, "thematic_labels", tuple(self.thematic_labels))

    @property
    def normalized_text(self) -> str:
        return normalize_text(self.text)

    @property
    def character_sha256(self) -> str:
        return hashlib.sha256(self.normalized_text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class BackgroundFingerprint:
    asset_id: str | None = None
    provider: str | None = None
    provider_asset_id: str | None = None
    sha256: str | None = None
    perceptual_hash: str | None = None
    sampled_frame_hashes: tuple[str, ...] = ()
    background_type: str | None = None
    scene_category: str | None = None
    atmosphere: str | None = None
    motion: str | None = None
    color_family: str | None = None
    brightness_band: str | None = None
    production_eligible: bool | None = None

    def __post_init__(self) -> None:
        for name in (
            "asset_id",
            "provider",
            "provider_asset_id",
            "sha256",
            "perceptual_hash",
            "background_type",
            "scene_category",
            "atmosphere",
            "motion",
            "color_family",
            "brightness_band",
        ):
            object.__setattr__(self, name, _optional(getattr(self, name), 128))
        if len(self.sampled_frame_hashes) > 16:
            raise FingerprintError("At most 16 sampled-frame hashes are supported.")
        object.__setattr__(self, "sampled_frame_hashes", tuple(self.sampled_frame_hashes))


@dataclass(frozen=True)
class TypographyFingerprint:
    font_family: str | None = None
    font_category: str | None = None
    size_category: str | None = None
    weight: str | None = None
    alignment: str | None = None
    placement: str | None = None
    line_structure: str | None = None
    treatments: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "font_family",
            "font_category",
            "size_category",
            "weight",
            "alignment",
            "placement",
            "line_structure",
        ):
            object.__setattr__(self, name, _optional(getattr(self, name), 100))
        if len(self.treatments) > 12:
            raise FingerprintError("At most 12 typography treatments are supported.")
        object.__setattr__(self, "treatments", tuple(self.treatments))


@dataclass(frozen=True)
class MusicFingerprint:
    track_id: str | None = None
    title: str | None = None
    artist: str | None = None
    version: str | None = None
    mood: str | None = None
    energy: str | None = None
    recommendation_position: int | None = None
    owner_selected: bool | None = None
    owner_confirmed_used: bool | None = None

    def __post_init__(self) -> None:
        for name in ("track_id", "title", "artist", "version", "mood", "energy"):
            object.__setattr__(self, name, _optional(getattr(self, name), 240))
        if self.recommendation_position is not None and not 1 <= self.recommendation_position <= 50:
            raise FingerprintError("Music recommendation position must be between 1 and 50.")


@dataclass(frozen=True)
class CreativeFingerprint:
    fingerprint_id: str
    content: ContentFingerprint
    background: BackgroundFingerprint = field(default_factory=BackgroundFingerprint)
    typography: TypographyFingerprint = field(default_factory=TypographyFingerprint)
    music: MusicFingerprint = field(default_factory=MusicFingerprint)
    content_background_relationship: str | None = None
    visual_presentation: str | None = None
    music_emotion_relationship: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    provenance: str = "candidate"

    def __post_init__(self) -> None:
        if not self.fingerprint_id.strip() or len(self.fingerprint_id) > 160:
            raise FingerprintError("Fingerprint ID must contain 1–160 characters.")
        for name in (
            "content_background_relationship",
            "visual_presentation",
            "music_emotion_relationship",
        ):
            object.__setattr__(self, name, _optional(getattr(self, name), 240))
        if self.provenance not in {"candidate", "brief", "synthetic", "evaluation"}:
            raise FingerprintError("Unsupported fingerprint provenance.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> CreativeFingerprint:
        try:
            return cls(
                fingerprint_id=str(raw["fingerprint_id"]),
                content=ContentFingerprint(**raw["content"]),
                background=BackgroundFingerprint(**raw.get("background", {})),
                typography=TypographyFingerprint(**raw.get("typography", {})),
                music=MusicFingerprint(**raw.get("music", {})),
                content_background_relationship=raw.get("content_background_relationship"),
                visual_presentation=raw.get("visual_presentation"),
                music_emotion_relationship=raw.get("music_emotion_relationship"),
                created_at=str(raw.get("created_at", datetime.now(UTC).isoformat())),
                provenance=str(raw.get("provenance", "candidate")),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise FingerprintError("Stored creative fingerprint is malformed.") from exc

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True)
class SimilaritySignal:
    dimension: str
    score: float
    confidence: Literal["high", "medium", "low"]
    reason: str
    method: str


@dataclass(frozen=True)
class SimilarityDecision:
    candidate_id: str
    compared_id: str
    decision: Decision
    signals: tuple[SimilaritySignal, ...]
    reasons: tuple[str, ...]
    variation_guidance: tuple[str, ...] = ()
    diversity_penalty: float = 0.0
    override_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def perceptual_hash_image(path: Path) -> str:
    """Compute a deterministic 64-bit dHash using the already-installed Pillow dependency."""
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as image:
            gray = ImageOps.grayscale(image).resize((9, 8))
            pixels = [gray.getpixel((x, y)) for y in range(8) for x in range(9)]
    except (OSError, ValueError) as exc:
        raise FingerprintError("Image could not be opened for local perceptual hashing.") from exc
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | int(pixels[y * 9 + x] > pixels[y * 9 + x + 1])
    return f"{bits:016x}"
