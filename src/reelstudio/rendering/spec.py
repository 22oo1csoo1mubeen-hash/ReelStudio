"""Validated specifications for local photograph-based Reel rendering."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_MOTIONS = {"static", "zoom_in", "zoom_out", "pan_horizontal", "pan_vertical", "zoom_pan"}
_CROP_STRATEGIES = {"center", "anchor", "focal", "explicit"}
_ANCHORS = {
    "center",
    "top",
    "bottom",
    "left",
    "right",
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
}
_SOURCE_USES = {"user_asset", "internal_reference_evaluation", "synthetic_test"}


class RenderingSpecError(ValueError):
    """Raised for invalid or unsafe photo rendering specifications."""


def _point(value: tuple[float, float], name: str) -> None:
    if len(value) != 2 or any(not 0 <= part <= 1 for part in value):
        raise RenderingSpecError(f"{name} must contain normalized x/y values from 0 to 1.")


def _rectangle(value: tuple[float, float, float, float], name: str) -> None:
    if len(value) != 4 or any(not 0 <= part <= 1 for part in value):
        raise RenderingSpecError(f"{name} must contain four normalized coordinates.")
    left, top, right, bottom = value
    if right <= left or bottom <= top:
        raise RenderingSpecError(f"{name} must have positive width and height.")


@dataclass(frozen=True)
class CropSpec:
    strategy: str = "center"
    anchor: str = "center"
    focal_point: tuple[float, float] | None = None
    crop_box: tuple[float, float, float, float] | None = None
    protected_regions: tuple[tuple[float, float, float, float], ...] = ()

    def __post_init__(self) -> None:
        if self.strategy not in _CROP_STRATEGIES:
            raise RenderingSpecError(f"Crop strategy must be one of {sorted(_CROP_STRATEGIES)}.")
        if self.anchor not in _ANCHORS:
            raise RenderingSpecError(f"Crop anchor must be one of {sorted(_ANCHORS)}.")
        if self.focal_point is not None:
            _point(self.focal_point, "focal_point")
        if self.strategy == "focal" and self.focal_point is None:
            raise RenderingSpecError("Focal crop strategy requires a focal_point.")
        if self.crop_box is not None:
            _rectangle(self.crop_box, "crop_box")
        if self.strategy == "explicit" and self.crop_box is None:
            raise RenderingSpecError("Explicit crop strategy requires a crop_box.")
        for index, region in enumerate(self.protected_regions):
            _rectangle(region, f"protected_regions[{index}]")


@dataclass(frozen=True)
class ColorGradeSpec:
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    exposure: float = 0.0
    warmth: float = 0.0
    highlights: float = 0.0
    shadows: float = 0.0
    gamma: float = 1.0

    def __post_init__(self) -> None:
        if not 0.5 <= self.brightness <= 1.5:
            raise RenderingSpecError("brightness must be between 0.5 and 1.5.")
        if not 0.5 <= self.contrast <= 1.5:
            raise RenderingSpecError("contrast must be between 0.5 and 1.5.")
        if not 0.0 <= self.saturation <= 1.5:
            raise RenderingSpecError("saturation must be between 0 and 1.5.")
        if not -2.0 <= self.exposure <= 2.0:
            raise RenderingSpecError("exposure must be between -2 and 2 stops.")
        if not -1.0 <= self.warmth <= 1.0:
            raise RenderingSpecError("warmth must be between -1 and 1.")
        if not -1.0 <= self.highlights <= 1.0 or not -1.0 <= self.shadows <= 1.0:
            raise RenderingSpecError("highlights and shadows must be between -1 and 1.")
        if not 0.5 <= self.gamma <= 2.0:
            raise RenderingSpecError("gamma must be between 0.5 and 2.")


@dataclass(frozen=True)
class EffectsSpec:
    vignette: float = 0.0
    grain: float = 0.0
    softening: float = 0.0
    overlay_color: str | None = None
    overlay_opacity: float = 0.0

    def __post_init__(self) -> None:
        if not 0 <= self.vignette <= 0.5:
            raise RenderingSpecError("vignette must be between 0 and 0.5.")
        if not 0 <= self.grain <= 0.12:
            raise RenderingSpecError("grain must be between 0 and 0.12.")
        if not 0 <= self.softening <= 2.0:
            raise RenderingSpecError("softening radius must be between 0 and 2 pixels.")
        if self.overlay_color is not None and not _COLOR.fullmatch(self.overlay_color):
            raise RenderingSpecError("overlay_color must use #RRGGBB.")
        if not 0 <= self.overlay_opacity <= 0.5:
            raise RenderingSpecError("overlay_opacity must be between 0 and 0.5.")
        if self.overlay_color is None and self.overlay_opacity:
            raise RenderingSpecError("overlay_opacity requires overlay_color.")


@dataclass(frozen=True)
class MotionSpec:
    mode: str = "static"
    start_scale: float = 1.0
    end_scale: float = 1.0
    start_focal: tuple[float, float] = (0.5, 0.5)
    end_focal: tuple[float, float] = (0.5, 0.5)
    easing: str = "ease_in_out"

    def __post_init__(self) -> None:
        if self.mode not in _MOTIONS:
            raise RenderingSpecError(f"Motion mode must be one of {sorted(_MOTIONS)}.")
        if not 1.0 <= self.start_scale <= 1.16 or not 1.0 <= self.end_scale <= 1.16:
            raise RenderingSpecError("Motion scale must be between 1.0 and 1.16.")
        _point(self.start_focal, "start_focal")
        _point(self.end_focal, "end_focal")
        if self.easing not in {"linear", "ease_in_out"}:
            raise RenderingSpecError("easing must be linear or ease_in_out.")
        if self.mode == "static" and (
            self.start_scale != 1.0 or self.end_scale != 1.0 or self.start_focal != self.end_focal
        ):
            raise RenderingSpecError("Static mode cannot specify photo movement.")
        if self.mode == "zoom_in" and self.end_scale < self.start_scale:
            raise RenderingSpecError("zoom_in requires end_scale >= start_scale.")
        if self.mode == "zoom_out" and self.end_scale > self.start_scale:
            raise RenderingSpecError("zoom_out requires end_scale <= start_scale.")
        if self.mode == "pan_horizontal" and self.start_focal[0] == self.end_focal[0]:
            raise RenderingSpecError("pan_horizontal requires different start/end x focal points.")
        if self.mode == "pan_vertical" and self.start_focal[1] == self.end_focal[1]:
            raise RenderingSpecError("pan_vertical requires different start/end y focal points.")


@dataclass(frozen=True)
class ReelRenderSpec:
    source: Path
    output: Path
    overlay: Path | None = None
    width: int = 1080
    height: int = 1920
    duration_seconds: float = 5.0
    cover_time_seconds: float = 0.0
    frame_rate: int = 30
    background_color: str = "#101820"
    source_use: str = "user_asset"
    source_provenance: str = ""
    crop: CropSpec = field(default_factory=CropSpec)
    grade: ColorGradeSpec = field(default_factory=ColorGradeSpec)
    effects: EffectsSpec = field(default_factory=EffectsSpec)
    motion: MotionSpec = field(default_factory=MotionSpec)
    minimum_crop_resolution_ratio: float | None = None
    overwrite: bool = False

    def __post_init__(self) -> None:
        if (
            self.width < 64
            or self.height < 64
            or self.width > 4320
            or self.height > 7680
            or self.width % 2
            or self.height % 2
            or self.width * self.height > 33_177_600
        ):
            raise RenderingSpecError(
                "Canvas dimensions must be even and within 4320x7680/33MP limits."
            )
        if not 1 <= self.duration_seconds <= 60:
            raise RenderingSpecError("duration_seconds must be between 1 and 60.")
        if not 0 <= self.cover_time_seconds < self.duration_seconds:
            raise RenderingSpecError("cover_time_seconds must fall within the output duration.")
        if not 1 <= self.frame_rate <= 60:
            raise RenderingSpecError("frame_rate must be between 1 and 60.")
        if self.frame_count > 1800:
            raise RenderingSpecError("A render may contain at most 1800 frames.")
        if not _COLOR.fullmatch(self.background_color):
            raise RenderingSpecError("background_color must use #RRGGBB.")
        if self.minimum_crop_resolution_ratio is not None and not (
            0.1 <= self.minimum_crop_resolution_ratio <= 4.0
        ):
            raise RenderingSpecError("minimum_crop_resolution_ratio must be between 0.1 and 4.0.")
        if self.source_use not in _SOURCE_USES:
            raise RenderingSpecError(f"source_use must be one of {sorted(_SOURCE_USES)}.")
        if self.motion.mode == "static" and self.motion.start_focal != self.motion.end_focal:
            raise RenderingSpecError("Static mode cannot specify focal movement.")

    @property
    def frame_count(self) -> int:
        return round(self.duration_seconds * self.frame_rate)

    def to_dict(self) -> dict[str, Any]:
        return json.loads(json.dumps(asdict(self), default=_json_default))

    @classmethod
    def from_json(cls, source: str) -> ReelRenderSpec:
        try:
            raw = json.loads(source)
            if not isinstance(raw, dict):
                raise RenderingSpecError("Rendering specification must be a JSON object.")
            allowed = {
                "source",
                "output",
                "overlay",
                "width",
                "height",
                "duration_seconds",
                "cover_time_seconds",
                "frame_rate",
                "background_color",
                "source_use",
                "source_provenance",
                "crop",
                "grade",
                "effects",
                "motion",
                "minimum_crop_resolution_ratio",
                "overwrite",
            }
            extra = set(raw) - allowed
            if extra:
                raise RenderingSpecError(f"Unknown rendering specification fields: {sorted(extra)}")
            values = dict(raw)
            values["source"] = Path(values["source"])
            values["output"] = Path(values["output"])
            if values.get("overlay") is not None:
                values["overlay"] = Path(values["overlay"])
            if "crop" in values:
                crop = dict(values["crop"])
                for key in ("focal_point", "crop_box"):
                    if crop.get(key) is not None:
                        crop[key] = tuple(crop[key])
                crop["protected_regions"] = tuple(
                    tuple(item) for item in crop.get("protected_regions", ())
                )
                values["crop"] = CropSpec(**crop)
            if "grade" in values:
                values["grade"] = ColorGradeSpec(**values["grade"])
            if "effects" in values:
                values["effects"] = EffectsSpec(**values["effects"])
            if "motion" in values:
                motion = dict(values["motion"])
                for key in ("start_focal", "end_focal"):
                    if key in motion:
                        motion[key] = tuple(motion[key])
                values["motion"] = MotionSpec(**motion)
            return cls(**values)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise RenderingSpecError(f"Invalid rendering specification: {exc}") from exc


def _json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}.")
