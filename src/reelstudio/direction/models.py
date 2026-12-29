"""Validated creative-direction records and renderer-compatible contracts."""

from __future__ import annotations

import json
import math
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from reelstudio.composition.spec import CompositionSpec
from reelstudio.rendering.spec import ColorGradeSpec, EffectsSpec, MotionSpec
from reelstudio.typography.spec import SafeArea

BackgroundMode = Literal["static_photo", "animated_photo", "moving_footage"]
_BACKGROUND_MODES = {"static_photo", "animated_photo", "moving_footage"}
_FONT_STYLES = {"serif", "sans", "handwritten"}
_ALIGNMENTS = {"left", "center", "right"}
_AESTHETICS = {"balanced", "minimal", "expressive", "serif", "sans", "handwritten"}


class DirectionError(ValueError):
    """Raised when a creative brief cannot be generated or safely rendered."""


@dataclass(frozen=True)
class ContentDirection:
    candidate_id: str
    display_text: str
    language: str
    script: str
    category: str
    emotional_tone: str
    writing_format: str
    creative_intent: str
    audience_context: str
    reading_time_seconds: int
    word_count: int
    presentation: str = ""

    def __post_init__(self) -> None:
        if not self.candidate_id.strip() or not self.display_text.strip():
            raise DirectionError("Creative direction requires a saved candidate and exact text.")
        if self.language not in {"English", "Hindi", "Hinglish"}:
            raise DirectionError("Candidate language must be English, Hindi or Hinglish.")
        if self.script.casefold() != "latin" or any(
            character.isalpha() and "LATIN" not in unicodedata.name(character, "")
            for character in self.display_text
        ):
            raise DirectionError("Production Reel text must use Latin-script letters only.")
        if self.language == "Hindi" and self.presentation not in {"", "Roman Hindi"}:
            raise DirectionError("Hindi production text must use the Roman Hindi convention.")
        if not 1 <= self.reading_time_seconds <= 60 or self.word_count < 1:
            raise DirectionError("Reading-time metadata is outside supported bounds.")


@dataclass(frozen=True)
class ReferenceGuidance:
    status: Literal["matched", "insufficient_evidence", "unavailable"]
    filters: dict[str, str] = field(default_factory=dict)
    support_count: int = 0
    traits: tuple[str, ...] = ()
    note: str = ""
    retrieval: tuple[dict[str, object], ...] = ()

    def __post_init__(self) -> None:
        if self.status == "matched" and self.support_count < 3:
            raise DirectionError(
                "Reference guidance requires at least three supporting references."
            )
        if self.status != "matched" and (self.support_count or self.traits):
            raise DirectionError("Unsupported reference guidance cannot contain inferred traits.")
        if len(self.traits) > 16:
            raise DirectionError("Reference guidance exceeds the supported trait limit.")


@dataclass(frozen=True)
class BackgroundDirection:
    mode: BackgroundMode
    desired_subject: str
    atmosphere: str
    search_concepts: tuple[str, ...]
    asset_id: str
    provider: str
    source_path: str
    source_page: str
    creator: str
    license_name: str
    license_url: str
    dimensions: tuple[int, int]
    source_duration_seconds: float | None
    relevance_score: float
    selection_reason: str
    evaluation_only: bool
    production_eligible: bool
    asset_sha256: str | None = None
    review_status: str = "unknown"
    authorization_status: str = "unknown"
    usage_restrictions: tuple[str, ...] = ()
    fallback_used: bool = False

    def __post_init__(self) -> None:
        if self.mode not in _BACKGROUND_MODES:
            raise DirectionError("Unsupported background mode.")
        if not self.asset_id or not self.source_path or not self.source_page:
            raise DirectionError("Selected background must retain its asset and source provenance.")
        if not 0 <= self.relevance_score <= 1 or len(self.dimensions) != 2:
            raise DirectionError("Background score or dimensions are invalid.")
        if min(self.dimensions) <= 0:
            raise DirectionError("Background dimensions must be positive.")
        if self.evaluation_only and self.production_eligible:
            raise DirectionError("Evaluation-only media cannot be production eligible.")


@dataclass(frozen=True)
class TypographyDirection:
    style: Literal["serif", "sans", "handwritten"]
    font_family: str
    target_size_px: int
    minimum_size_px: int
    maximum_size_px: int
    alignment: Literal["left", "center", "right", "auto"]
    font_weight: int
    italic: bool
    line_height: float
    preferred_anchor: str
    line_breaking: str
    text_color_preference: str
    contrast_treatment: str
    composition_aesthetic: str

    def __post_init__(self) -> None:
        if self.style not in _FONT_STYLES:
            raise DirectionError("Unsupported typography style.")
        if not self.font_family.strip():
            raise DirectionError("A bundled font family is required.")
        if not 28 <= self.minimum_size_px <= self.target_size_px <= self.maximum_size_px <= 160:
            raise DirectionError("Typography size guidance must fit supported bounds.")
        if (
            self.alignment not in _ALIGNMENTS | {"auto"}
            or self.composition_aesthetic not in _AESTHETICS
        ):
            raise DirectionError("Typography alignment or aesthetic is unsupported.")
        if not 100 <= self.font_weight <= 900 or not 0.8 <= self.line_height <= 2.5:
            raise DirectionError("Typography weight or line-height is unsupported.")


@dataclass(frozen=True)
class PlaybackDirection:
    duration_seconds: float
    trim_start_seconds: float
    trim_end_seconds: float | None
    playback_speed: float
    photo_motion: str
    motion_start_scale: float
    motion_end_scale: float
    crop_strategy: str = "center"
    motion_start_focal: tuple[float, float] = (0.5, 0.5)
    motion_end_focal: tuple[float, float] = (0.5, 0.5)

    def __post_init__(self) -> None:
        if not math.isfinite(self.duration_seconds) or not 1 <= self.duration_seconds <= 60:
            raise DirectionError("Playback duration must be 1â€“60 seconds.")
        if not math.isfinite(self.trim_start_seconds) or self.trim_start_seconds < 0:
            raise DirectionError("Trim start must be a finite non-negative value.")
        if self.trim_end_seconds is not None and (
            not math.isfinite(self.trim_end_seconds)
            or self.trim_end_seconds <= self.trim_start_seconds
        ):
            raise DirectionError("Trim end must follow trim start.")
        if not 0.25 <= self.playback_speed <= 2:
            raise DirectionError("Playback speed is outside the moving renderer's supported range.")
        if self.photo_motion not in {
            "static",
            "zoom_in",
            "zoom_out",
            "pan_horizontal",
            "pan_vertical",
            "zoom_pan",
        }:
            raise DirectionError("Photo motion is unsupported.")
        if not 1 <= self.motion_start_scale <= 1.16 or not 1 <= self.motion_end_scale <= 1.16:
            raise DirectionError("Photo motion scale is outside the supported range.")


@dataclass(frozen=True)
class CreativeBrief:
    brief_id: str
    schema_version: int
    created_at: str
    content: ContentDirection
    creative_intent: str
    emotional_visual_direction: str
    reference_guidance: ReferenceGuidance
    background: BackgroundDirection
    typography: TypographyDirection
    playback: PlaybackDirection
    visual_treatment: dict[str, object]
    validation: dict[str, object]
    warnings: tuple[str, ...]
    overrides: dict[str, object]
    decision_method: str
    model_used: str | None
    evaluation_mode: bool

    def __post_init__(self) -> None:
        if not self.brief_id.strip() or self.schema_version != 1:
            raise DirectionError("Creative brief ID or schema version is invalid.")
        if not self.creative_intent.strip() or not self.emotional_visual_direction.strip():
            raise DirectionError("Creative intent and visual direction are required.")
        if self.background.evaluation_only and not self.evaluation_mode:
            raise DirectionError("Evaluation-only media requires evaluation_mode=true.")
        if not self.evaluation_mode and not self.background.production_eligible:
            raise DirectionError("Production briefs require a production-eligible background.")
        if len(self.warnings) > 32:
            raise DirectionError("Creative brief warning count exceeds the supported limit.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, source: str) -> CreativeBrief:
        try:
            raw = json.loads(source)
            if not isinstance(raw, dict) or set(raw) - {
                "brief_id",
                "schema_version",
                "created_at",
                "content",
                "creative_intent",
                "emotional_visual_direction",
                "reference_guidance",
                "background",
                "typography",
                "playback",
                "visual_treatment",
                "validation",
                "warnings",
                "overrides",
                "decision_method",
                "model_used",
                "evaluation_mode",
            }:
                raise DirectionError("Creative brief has an invalid object shape or unknown keys.")
            data = dict(raw)
            data["content"] = ContentDirection(**data["content"])
            knowledge = dict(data["reference_guidance"])
            knowledge["traits"] = tuple(knowledge.get("traits", ()))
            knowledge["retrieval"] = tuple(knowledge.get("retrieval", ()))
            data["reference_guidance"] = ReferenceGuidance(**knowledge)
            background = dict(data["background"])
            background["search_concepts"] = tuple(background.get("search_concepts", ()))
            data["background"] = BackgroundDirection(**background)
            data["typography"] = TypographyDirection(**data["typography"])
            pb_raw = dict(data["playback"])
            for fk in ("motion_start_focal", "motion_end_focal"):
                if fk in pb_raw and pb_raw[fk] is not None:
                    pb_raw[fk] = tuple(pb_raw[fk])
            data["playback"] = PlaybackDirection(**pb_raw)
            data["warnings"] = tuple(data.get("warnings", ()))
            return cls(**data)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise DirectionError("Creative brief could not be decoded or validated.") from exc


def composition_request(
    brief: CreativeBrief,
    output: Path,
    *,
    diagnostics_dir: Path | None = None,
    overwrite: bool = False,
) -> CompositionSpec:
    """Convert preferences to exact supported renderer arguments without mutating source text."""
    if brief.background.mode == "moving_footage":
        background_type = "video"
        motion = MotionSpec()
    else:
        background_type = "photo"
        if brief.background.mode == "static_photo":
            motion = MotionSpec()
        else:
            playback = brief.playback
            start_focal = tuple(playback.motion_start_focal)
            end_focal = tuple(playback.motion_end_focal)
            if playback.photo_motion == "pan_horizontal" and start_focal[0] == end_focal[0]:
                start_focal, end_focal = (0.30, 0.50), (0.70, 0.50)
            elif playback.photo_motion == "pan_vertical" and start_focal[1] == end_focal[1]:
                start_focal, end_focal = (0.50, 0.30), (0.50, 0.70)
            motion = MotionSpec(
                mode=playback.photo_motion,
                start_scale=playback.motion_start_scale,
                end_scale=playback.motion_end_scale,
                start_focal=start_focal,
                end_focal=end_focal,
            )
    playback = brief.playback
    treatment = brief.visual_treatment
    grade_values = treatment.get("grade", {})
    effects_values = treatment.get("effects", {})
    grade = ColorGradeSpec(**grade_values) if isinstance(grade_values, dict) else ColorGradeSpec()
    effects = EffectsSpec(**effects_values) if isinstance(effects_values, dict) else EffectsSpec()
    anchor, position = _resolve_composition_placement(brief.typography.preferred_anchor)
    return CompositionSpec(
        source=Path(brief.background.source_path),
        output=output,
        background_type=background_type,
        text=_natural_lines(brief.content.display_text),
        duration_seconds=playback.duration_seconds,
        cover_time_seconds=playback.duration_seconds / 2,
        frame_rate=30,
        motion=motion,
        grade=grade,
        effects=effects,
        trim_start_seconds=playback.trim_start_seconds,
        trim_end_seconds=playback.trim_end_seconds,
        playback_speed=playback.playback_speed,
        source_provenance=(
            f"asset_id={brief.background.asset_id}; "
            f"sha256={brief.background.asset_sha256 or 'unknown'}; "
            f"provider={brief.background.provider}; creator={brief.background.creator}; "
            f"license={brief.background.license_name}; "
            f"license_url={brief.background.license_url}; "
            f"source_url={brief.background.source_page}; "
            f"review_status={brief.background.review_status}; "
            f"authorization_status={brief.background.authorization_status}; "
            f"evaluation_only={brief.background.evaluation_only}"
        ),
        preferred_font_families=(brief.typography.font_family,),
        preferred_font_size=brief.typography.target_size_px,
        minimum_font_size=brief.typography.minimum_size_px,
        maximum_font_size=brief.typography.maximum_size_px,
        font_weight=brief.typography.font_weight,
        font_italic=brief.typography.italic,
        line_height=brief.typography.line_height,
        alignment=brief.typography.alignment if brief.typography.alignment != "auto" else None,
        position=position,
        anchor=anchor,
        color=None,
        aesthetic=brief.typography.composition_aesthetic,
        safe_area=SafeArea(),
        protected_regions=((0.84, 0.68, 1.0, 1.0),),
        allow_shadow=True,
        allow_scrim=True,
        scrim_opacity=0.42,
        contrast_margin=float(treatment.get("contrast_margin", 0.05)),
        diagnostics_dir=diagnostics_dir,
        overwrite=overwrite,
    )


def _resolve_composition_placement(preferred: str) -> tuple[str | None, tuple[float, float] | None]:
    value = (preferred or "").strip().casefold()
    if not value or value == "auto":
        return None, None
    valid = {
        "top-left",
        "top-center",
        "top-right",
        "center-left",
        "center",
        "center-right",
        "bottom-left",
        "bottom-center",
        "bottom-right",
    }
    if value in valid:
        return value, None
    if value == "top":
        # Keep the text box horizontally centered inside SafeArea; alignment styles lines inside it.
        return "top-center", (0.5, 0.14)
    if value == "middle":
        return "center", (0.5, 0.48)
    if value == "bottom":
        # Anchor cleanly above the Instagram Reels right-edge icon column (y >= 0.68).
        return "bottom-center", (0.5, 0.66)
    return None, None


def _natural_lines(text: str, *, maximum: int = 32) -> str:
    """Add only word-boundary breaks for readable poster lines; preserve every source word."""
    # Let the measured renderer choose line breaks for ordinary Reel copy. Add explicit
    # poster-style breaks only for genuinely long passages so short emotional text keeps
    # its natural sentence rhythm and does not turn into subtitle-like blocks.
    if "\n" in text or len(text) <= 140:
        return text
    output: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if line and len(candidate) > maximum:
            output.append(line)
            line = word
        else:
            line = candidate
    if line:
        output.append(line)
    return "\n".join(output)
