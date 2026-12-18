"""Validated inputs for moving-footage Reel rendering."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from reelstudio.rendering.spec import ColorGradeSpec, CropSpec, EffectsSpec

_FRAME_RATES = {24, 25, 30, 50, 60}
_SHORT_POLICIES = {"reject", "shorten", "loop"}
_LOOP_MODES = {"none", "repeat"}
_ANCHOR_POINTS = {
    "center": (0.5, 0.5),
    "top": (0.5, 0.0),
    "bottom": (0.5, 1.0),
    "left": (0.0, 0.5),
    "right": (1.0, 0.5),
    "top_left": (0.0, 0.0),
    "top_right": (1.0, 0.0),
    "bottom_left": (0.0, 1.0),
    "bottom_right": (1.0, 1.0),
}


class VideoRenderSpecError(ValueError):
    """Raised for an invalid or conflicting moving-background specification."""


@dataclass(frozen=True)
class VideoRenderSpec:
    source: Path
    output: Path
    overlay: Path | None = None
    stream_index: int | None = None
    trim_start_seconds: float = 0.0
    trim_end_seconds: float | None = None
    duration_seconds: float = 5.0
    width: int = 1080
    height: int = 1920
    frame_rate: int = 30
    crop: CropSpec = field(default_factory=CropSpec)
    playback_speed: float = 1.0
    short_source_policy: str = "reject"
    loop_mode: str = "none"
    loop_transition_seconds: float = 0.0
    grade: ColorGradeSpec = field(default_factory=ColorGradeSpec)
    effects: EffectsSpec = field(default_factory=EffectsSpec)
    cover_time_seconds: float = 0.0
    crf: int = 19
    preset: str = "veryfast"
    overwrite: bool = False

    def __post_init__(self) -> None:
        for name, value in (
            ("duration_seconds", self.duration_seconds),
            ("trim_start_seconds", self.trim_start_seconds),
            ("playback_speed", self.playback_speed),
            ("loop_transition_seconds", self.loop_transition_seconds),
            ("cover_time_seconds", self.cover_time_seconds),
        ):
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
            ):
                raise VideoRenderSpecError(f"{name} must be a finite number.")
        if self.trim_end_seconds is not None and (
            not isinstance(self.trim_end_seconds, (int, float))
            or isinstance(self.trim_end_seconds, bool)
            or not math.isfinite(self.trim_end_seconds)
        ):
            raise VideoRenderSpecError("trim_end_seconds must be a finite number when supplied.")
        integer_fields = [
            ("width", self.width),
            ("height", self.height),
            ("frame_rate", self.frame_rate),
        ]
        if self.stream_index is not None:
            integer_fields.append(("stream_index", self.stream_index))
        for name, value in integer_fields:
            if not isinstance(value, int) or isinstance(value, bool):
                raise VideoRenderSpecError(f"{name} must be an integer.")
        if not isinstance(self.crf, int) or isinstance(self.crf, bool):
            raise VideoRenderSpecError("crf must be an integer.")
        if not isinstance(self.source, Path) or not isinstance(self.output, Path):
            raise VideoRenderSpecError("source and output must be filesystem paths.")
        if self.overlay is not None and not isinstance(self.overlay, Path):
            raise VideoRenderSpecError("overlay must be a filesystem path when supplied.")
        if (
            not isinstance(self.crop, CropSpec)
            or not isinstance(self.grade, ColorGradeSpec)
            or not isinstance(self.effects, EffectsSpec)
        ):
            raise VideoRenderSpecError(
                "crop, grade and effects must be valid specification objects."
            )
        if self.width < 64 or self.height < 64 or self.width % 2 or self.height % 2:
            raise VideoRenderSpecError(
                "Output dimensions must be even integers of at least 64 pixels."
            )
        if self.width > 4320 or self.height > 7680 or self.width * self.height > 33_177_600:
            raise VideoRenderSpecError("Output dimensions exceed the supported 33 MP limit.")
        if self.frame_rate not in _FRAME_RATES:
            raise VideoRenderSpecError(f"frame_rate must be one of {sorted(_FRAME_RATES)}.")
        if not 1 <= self.duration_seconds <= 60:
            raise VideoRenderSpecError("duration_seconds must be between 1 and 60 seconds.")
        if self.duration_seconds * self.frame_rate > 1800:
            raise VideoRenderSpecError("A render may contain at most 1800 frames.")
        if self.stream_index is not None and self.stream_index < 0:
            raise VideoRenderSpecError("stream_index must be zero or greater when specified.")
        if self.trim_start_seconds < 0 or (
            self.trim_end_seconds is not None and self.trim_end_seconds <= self.trim_start_seconds
        ):
            raise VideoRenderSpecError("Trim end must be greater than a non-negative trim start.")
        if not 0.25 <= self.playback_speed <= 2.0:
            raise VideoRenderSpecError("playback_speed must be between 0.25x and 2.0x.")
        if self.short_source_policy not in _SHORT_POLICIES:
            raise VideoRenderSpecError(
                f"short_source_policy must be one of {sorted(_SHORT_POLICIES)}."
            )
        if self.loop_mode not in _LOOP_MODES:
            raise VideoRenderSpecError(f"loop_mode must be one of {sorted(_LOOP_MODES)}.")
        if self.loop_transition_seconds != 0:
            raise VideoRenderSpecError(
                "Only hard-cut repeat loops are supported; loop_transition_seconds must be 0."
            )
        if self.loop_mode == "repeat" and self.short_source_policy != "loop":
            raise VideoRenderSpecError("loop_mode=repeat requires short_source_policy=loop.")
        if self.short_source_policy == "loop" and self.loop_mode != "repeat":
            raise VideoRenderSpecError("short_source_policy=loop requires loop_mode=repeat.")
        if self.cover_time_seconds < 0 or self.cover_time_seconds >= self.duration_seconds:
            raise VideoRenderSpecError(
                "cover_time_seconds must be within the requested output duration."
            )
        if not 0 <= self.crf <= 51:
            raise VideoRenderSpecError("crf must be between 0 and 51.")
        if self.preset not in {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"}:
            raise VideoRenderSpecError("Unsupported x264 preset.")
        if self.crop.strategy == "anchor" and self.crop.anchor not in _ANCHOR_POINTS:
            raise VideoRenderSpecError("Unsupported crop anchor.")
        if self.crop.strategy == "focal" and self.crop.focal_point is None:
            raise VideoRenderSpecError("Focal crop requires a normalized focal_point.")
        if self.crop.strategy == "explicit" and self.crop.crop_box is None:
            raise VideoRenderSpecError("Explicit crop requires a normalized crop_box.")

    @classmethod
    def from_json(cls, source: str) -> VideoRenderSpec:
        try:
            raw = json.loads(source)
            if not isinstance(raw, dict):
                raise VideoRenderSpecError("Video render specification must be a JSON object.")
            allowed = {field.name for field in cls.__dataclass_fields__.values()}
            extra = set(raw) - allowed
            if extra:
                raise VideoRenderSpecError(f"Unknown video render fields: {sorted(extra)}")
            values: dict[str, Any] = dict(raw)
            values["source"] = Path(values["source"])
            values["output"] = Path(values["output"])
            if values.get("overlay") is not None:
                values["overlay"] = Path(values["overlay"])
            for key, cls_type in (
                ("crop", CropSpec),
                ("grade", ColorGradeSpec),
                ("effects", EffectsSpec),
            ):
                if key in values and not isinstance(values[key], dict):
                    raise VideoRenderSpecError(f"{key} must be a JSON object.")
                if key in values:
                    item = dict(values[key])
                    if key == "crop":
                        for point in ("focal_point", "crop_box"):
                            if item.get(point) is not None:
                                item[point] = tuple(item[point])
                        item["protected_regions"] = tuple(
                            tuple(r) for r in item.get("protected_regions", ())
                        )
                    values[key] = cls_type(**item)
            return cls(**values)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise VideoRenderSpecError(f"Invalid video render specification: {exc}") from exc

    def to_dict(self) -> dict[str, Any]:
        return json.loads(
            json.dumps(
                asdict(self), default=lambda value: str(value) if isinstance(value, Path) else value
            )
        )
