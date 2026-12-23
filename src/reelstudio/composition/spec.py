"""Validated JSON and Python contracts for adaptive composition."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from reelstudio.rendering.spec import ColorGradeSpec, CropSpec, EffectsSpec, MotionSpec
from reelstudio.typography.spec import SafeArea, TextSpan, TypographySpec

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_BACKGROUND_TYPES = {"photo", "video"}
_ALIGNMENTS = {"left", "center", "right"}
_ANCHORS = {
    "top-left",
    "top-center",
    "top-right",
    "center-left",
    "center",
    "center-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
    "custom",
}
_AESTHETICS = {"balanced", "minimal", "expressive", "serif", "sans", "handwritten"}


class CompositionSpecError(ValueError):
    """Raised for invalid, contradictory or unsafe composition inputs."""


@dataclass(frozen=True)
class CompositionSpec:
    source: Path
    output: Path
    background_type: str
    text: str = ""
    spans: tuple[TextSpan, ...] = ()
    typography: TypographySpec | None = None
    width: int = 1080
    height: int = 1920
    duration_seconds: float = 5.0
    cover_time_seconds: float | None = None
    frame_rate: int = 30
    crop: CropSpec = field(default_factory=CropSpec)
    grade: ColorGradeSpec = field(default_factory=ColorGradeSpec)
    effects: EffectsSpec = field(default_factory=EffectsSpec)
    motion: MotionSpec = field(default_factory=MotionSpec)
    trim_start_seconds: float = 0.0
    trim_end_seconds: float | None = None
    playback_speed: float = 1.0
    stream_index: int | None = None
    video_loop_mode: str = "none"
    source_provenance: str = ""
    safe_area: SafeArea = field(default_factory=SafeArea)
    protected_regions: tuple[tuple[float, float, float, float], ...] = ()
    focal_point: tuple[float, float] | None = None
    font_family: str | None = None
    preferred_font_families: tuple[str, ...] = ()
    font_size: int | None = None
    preferred_font_size: int | None = None
    minimum_font_size: int = 34
    maximum_font_size: int = 128
    font_weight: int = 500
    font_italic: bool = False
    line_height: float | None = None
    letter_spacing: float = 0.0
    alignment: str | None = None
    position: tuple[float, float] | None = None
    anchor: str | None = None
    color: str | None = None
    aesthetic: str = "balanced"
    max_candidates: int = 24
    temporal_samples: int = 5
    allow_shadow: bool = True
    allow_scrim: bool = True
    scrim_opacity: float = 0.6
    contrast_margin: float = 0.0
    diagnostics_dir: Path | None = None
    overwrite: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.source, Path) or not isinstance(self.output, Path):
            raise CompositionSpecError("source and output must be filesystem paths.")
        if self.background_type not in _BACKGROUND_TYPES:
            raise CompositionSpecError(
                f"background_type must be one of {sorted(_BACKGROUND_TYPES)}."
            )
        if self.typography is None:
            if bool(self.text) == bool(self.spans):
                raise CompositionSpecError(
                    "Provide exactly one of text, spans or a manual typography spec."
                )
        elif self.text or self.spans:
            raise CompositionSpecError("manual typography cannot be combined with text or spans.")
        if self.typography and (self.typography.width, self.typography.height) != (
            self.width,
            self.height,
        ):
            raise CompositionSpecError(
                "Manual typography canvas must match composition dimensions."
            )
        if self.typography and self.typography.safe_area != self.safe_area:
            raise CompositionSpecError(
                "Manual typography safe area must match composition.safe_area."
            )
        if self.width < 64 or self.height < 64 or self.width % 2 or self.height % 2:
            raise CompositionSpecError(
                "Output dimensions must be even integers of at least 64 pixels."
            )
        if self.width > 4320 or self.height > 7680 or self.width * self.height > 33_177_600:
            raise CompositionSpecError("Output canvas exceeds the supported 33 MP limit.")
        finite = {
            "duration_seconds": self.duration_seconds,
            "trim_start_seconds": self.trim_start_seconds,
            "playback_speed": self.playback_speed,
            "scrim_opacity": self.scrim_opacity,
            "contrast_margin": self.contrast_margin,
        }
        if self.cover_time_seconds is not None:
            finite["cover_time_seconds"] = self.cover_time_seconds
        if self.trim_end_seconds is not None:
            finite["trim_end_seconds"] = self.trim_end_seconds
        if any(
            not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v)
            for v in finite.values()
        ):
            raise CompositionSpecError("Timing and treatment values must be finite numbers.")
        if not 1 <= self.duration_seconds <= 60 or self.duration_seconds * self.frame_rate > 1800:
            raise CompositionSpecError(
                "Duration must be 1–60 seconds and at most 1800 output frames."
            )
        if not 1 <= self.frame_rate <= 60:
            raise CompositionSpecError("frame_rate must be between 1 and 60.")
        if self.cover_time_seconds is not None and not (
            0 <= self.cover_time_seconds < self.duration_seconds
        ):
            raise CompositionSpecError("cover_time_seconds must fall within the output duration.")
        if self.trim_start_seconds < 0 or (
            self.trim_end_seconds is not None and self.trim_end_seconds <= self.trim_start_seconds
        ):
            raise CompositionSpecError("Video trim end must follow a non-negative trim start.")
        if not 0.25 <= self.playback_speed <= 2:
            raise CompositionSpecError("playback_speed must be between 0.25x and 2x.")
        if self.video_loop_mode not in {"none", "repeat"}:
            raise CompositionSpecError("video_loop_mode must be 'none' or 'repeat'.")
        if (
            self.background_type == "video"
            and self.video_loop_mode == "repeat"
            and (self.trim_start_seconds != 0 or self.trim_end_seconds is not None)
        ):
            raise CompositionSpecError(
                "Repeated video backgrounds must use the full untrimmed source."
            )
        if self.background_type == "photo" and (
            self.trim_end_seconds is not None or self.playback_speed != 1
        ):
            raise CompositionSpecError("Video trim and playback speed do not apply to photographs.")
        if self.background_type == "video" and self.motion.mode != "static":
            raise CompositionSpecError(
                "Photo-only motion settings cannot be used with video backgrounds."
            )
        if self.background_type == "photo" and self.video_loop_mode != "none":
            raise CompositionSpecError("Video loop settings do not apply to photographs.")
        if self.stream_index is not None and (
            not isinstance(self.stream_index, int) or self.stream_index < 0
        ):
            raise CompositionSpecError("stream_index must be a non-negative integer.")
        for i, region in enumerate(self.protected_regions):
            if (
                len(region) != 4
                or any(not 0 <= v <= 1 for v in region)
                or region[2] <= region[0]
                or region[3] <= region[1]
            ):
                raise CompositionSpecError(
                    f"protected_regions[{i}] must be a valid normalized rectangle."
                )
        if self.focal_point is not None and (
            len(self.focal_point) != 2 or any(not 0 <= v <= 1 for v in self.focal_point)
        ):
            raise CompositionSpecError("focal_point must contain normalized x/y coordinates.")
        if self.font_size is not None and (
            not isinstance(self.font_size, int) or not 12 <= self.font_size <= 400
        ):
            raise CompositionSpecError("Explicit font_size must be an integer from 12 through 400.")
        if self.preferred_font_size is not None and (
            not isinstance(self.preferred_font_size, int)
            or not 12 <= self.preferred_font_size <= 400
        ):
            raise CompositionSpecError(
                "preferred_font_size must be an integer from 12 through 400."
            )
        if not 12 <= self.minimum_font_size <= self.maximum_font_size <= 400:
            raise CompositionSpecError(
                "Font-size bounds must satisfy 12 <= minimum <= maximum <= 400."
            )
        if not 100 <= self.font_weight <= 900:
            raise CompositionSpecError("font_weight must be from 100 through 900.")
        if self.line_height is not None and not 0.8 <= self.line_height <= 2.5:
            raise CompositionSpecError("line_height must be from 0.8 through 2.5.")
        if not math.isfinite(self.letter_spacing) or abs(self.letter_spacing) > 12:
            raise CompositionSpecError("letter_spacing must be finite and within ±12 pixels.")
        if self.alignment is not None and self.alignment not in _ALIGNMENTS:
            raise CompositionSpecError(f"alignment must be one of {sorted(_ALIGNMENTS)}.")
        if self.anchor is not None and self.anchor not in _ANCHORS:
            raise CompositionSpecError(f"anchor must be one of {sorted(_ANCHORS)}.")
        if self.position is not None and (
            len(self.position) != 2 or any(not 0 <= v <= 1 for v in self.position)
        ):
            raise CompositionSpecError("position must contain normalized x/y coordinates.")
        if self.position is not None and self.anchor is None and self.typography is None:
            raise CompositionSpecError(
                "An explicit position must identify its anchor (use 'custom' for literal x/y)."
            )
        if self.color is not None and not _COLOR.fullmatch(self.color):
            raise CompositionSpecError("Explicit color must use #RRGGBB.")
        if self.aesthetic not in _AESTHETICS:
            raise CompositionSpecError(f"aesthetic must be one of {sorted(_AESTHETICS)}.")
        if not 1 <= self.max_candidates <= 48:
            raise CompositionSpecError("max_candidates must be between 1 and 48.")
        if not 1 <= self.temporal_samples <= 9:
            raise CompositionSpecError("temporal_samples must be between 1 and 9.")
        if not 0 <= self.scrim_opacity <= 0.6:
            raise CompositionSpecError("scrim_opacity must be between 0 and 0.6.")
        if not 0 <= self.contrast_margin <= 1:
            raise CompositionSpecError("contrast_margin must be between 0 and 1.")
        if self.background_type == "video" and self.frame_rate not in {24, 25, 30, 50, 60}:
            raise CompositionSpecError("Video frame_rate must be one of 24, 25, 30, 50 or 60.")

    @classmethod
    def from_json(cls, source: str) -> CompositionSpec:
        try:
            data = json.loads(source)
            if not isinstance(data, dict):
                raise CompositionSpecError("Composition specification must be a JSON object.")
            allowed = {item.name for item in cls.__dataclass_fields__.values()}
            extra = set(data) - allowed
            if extra:
                raise CompositionSpecError(f"Unknown composition fields: {sorted(extra)}")
            raw = dict(data)
            raw["source"] = Path(raw["source"])
            raw["output"] = Path(raw["output"])
            if raw.get("diagnostics_dir") is not None:
                raw["diagnostics_dir"] = Path(raw["diagnostics_dir"])
            for key in ("spans", "preferred_font_families"):
                if key == "spans":
                    raw[key] = tuple(TextSpan(**value) for value in raw.get(key, ()))
                else:
                    raw[key] = tuple(raw.get(key, ()))
            for key in ("position", "focal_point"):
                if raw.get(key) is not None:
                    raw[key] = tuple(raw[key])
            raw["protected_regions"] = tuple(tuple(v) for v in raw.get("protected_regions", ()))
            for key, kind in (
                ("crop", CropSpec),
                ("grade", ColorGradeSpec),
                ("effects", EffectsSpec),
                ("motion", MotionSpec),
                ("safe_area", SafeArea),
            ):
                if key in raw and isinstance(raw[key], dict):
                    value = dict(raw[key])
                    if key == "crop":
                        for point in ("focal_point", "crop_box"):
                            if value.get(point) is not None:
                                value[point] = tuple(value[point])
                        value["protected_regions"] = tuple(
                            tuple(r) for r in value.get("protected_regions", ())
                        )
                    if key == "motion":
                        for point in ("start_focal", "end_focal"):
                            if point in value:
                                value[point] = tuple(value[point])
                    raw[key] = kind(**value)
            if raw.get("typography") is not None:
                raw["typography"] = TypographySpec.from_json(
                    json.dumps(raw["typography"], ensure_ascii=False)
                )
            return cls(**raw)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise CompositionSpecError(f"Invalid composition specification: {exc}") from exc

    def to_dict(self) -> dict[str, Any]:
        def convert(value: Any) -> Any:
            if isinstance(value, Path):
                return str(value)
            if hasattr(value, "__dataclass_fields__"):
                return {k: convert(v) for k, v in asdict(value).items()}
            if isinstance(value, tuple):
                return [convert(v) for v in value]
            if isinstance(value, list):
                return [convert(v) for v in value]
            if isinstance(value, dict):
                return {k: convert(v) for k, v in value.items()}
            return value

        return convert(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
