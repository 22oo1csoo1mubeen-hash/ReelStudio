"""Validated, serializable typography composition contracts."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Any

_COLOR = re.compile(r"^#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?$")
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
_FIT_MODES = {"fixed", "shrink", "grow"}


class TypographyValidationError(ValueError):
    """Raised when an unsafe or unsupported typography spec is provided."""


@dataclass(frozen=True)
class SafeArea:
    left: float = 0.08
    top: float = 0.08
    right: float = 0.08
    bottom: float = 0.14

    def __post_init__(self) -> None:
        if any(not 0 <= value < 0.5 for value in (self.left, self.top, self.right, self.bottom)):
            raise TypographyValidationError("Safe-area insets must be fractions from 0 to <0.5.")
        if self.left + self.right >= 0.8 or self.top + self.bottom >= 0.8:
            raise TypographyValidationError("Safe-area insets leave too little canvas space.")


@dataclass(frozen=True)
class TextSpan:
    text: str
    emphasis: bool = False
    color: str | None = None
    weight: int | None = None
    italic: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text:
            raise TypographyValidationError("Text spans must contain non-empty text.")
        if self.color is not None and not _COLOR.fullmatch(self.color):
            raise TypographyValidationError("Span colors must use #RRGGBB or #RRGGBBAA.")
        if self.weight is not None and not 100 <= self.weight <= 900:
            raise TypographyValidationError("Font weight must be from 100 through 900.")


@dataclass(frozen=True)
class TextBlock:
    text: str = ""
    spans: tuple[TextSpan, ...] = ()
    font_family: str = "Cormorant Garamond"
    font_size: int = 96
    min_font_size: int = 28
    max_font_size: int = 160
    fit_mode: str = "shrink"
    weight: int = 500
    italic: bool = False
    line_height: float = 1.16
    align: str = "center"
    anchor: str = "center"
    x: float = 0.5
    y: float = 0.5
    width: float = 0.82
    height: float = 0.3
    color: str = "#FFFFFF"
    letter_spacing: float = 0.0
    shadow: bool = True
    stroke: str | None = None
    stroke_width: float = 0.0

    def __post_init__(self) -> None:
        if bool(self.text) == bool(self.spans):
            raise TypographyValidationError("Provide exactly one of block text or rich-text spans.")
        if self.align not in {"left", "center", "right"}:
            raise TypographyValidationError("Alignment must be left, center, or right.")
        if self.anchor not in _ANCHORS:
            raise TypographyValidationError(f"Anchor must be one of {sorted(_ANCHORS)}.")
        if not 12 <= self.min_font_size <= self.font_size <= self.max_font_size <= 400:
            raise TypographyValidationError(
                "Font sizes must satisfy 12 <= min <= base <= max <= 400."
            )
        if self.fit_mode not in _FIT_MODES:
            raise TypographyValidationError(f"Fit mode must be one of {sorted(_FIT_MODES)}.")
        if not 100 <= self.weight <= 900 or not 0.8 <= self.line_height <= 2.5:
            raise TypographyValidationError("Weight or line-height is outside supported bounds.")
        if (
            any(not 0 <= v <= 1 for v in (self.x, self.y))
            or not 0.05 <= self.width <= 1
            or not 0.05 <= self.height <= 1
        ):
            raise TypographyValidationError(
                "Block position and dimensions must be normalized fractions."
            )
        if not _COLOR.fullmatch(self.color) or (self.stroke and not _COLOR.fullmatch(self.stroke)):
            raise TypographyValidationError("Colors must use #RRGGBB or #RRGGBBAA.")
        if abs(self.letter_spacing) > 12 or not 0 <= self.stroke_width <= 12:
            raise TypographyValidationError(
                "Letter spacing or stroke width exceeds supported bounds."
            )
        content = self.content
        if self.spans:
            for left, right in zip(self.spans, self.spans[1:], strict=False):
                first_right = right.text[0]
                if (
                    unicodedata.category(first_right).startswith("M")
                    or left.text.endswith("\u200d")
                    or ord(first_right) in range(0xFE00, 0xFE10)
                ):
                    raise TypographyValidationError(
                        "Rich-text spans must not split a Unicode grapheme cluster."
                    )
        for char in content:
            cp = ord(char)
            if 0x0900 <= cp <= 0x097F and self.letter_spacing:
                raise TypographyValidationError(
                    "Letter spacing is disabled for Devanagari shaping."
                )

    @property
    def content(self) -> str:
        return self.text if self.text else "".join(span.text for span in self.spans)


@dataclass(frozen=True)
class TypographySpec:
    blocks: tuple[TextBlock, ...]
    width: int = 1080
    height: int = 1920
    safe_area: SafeArea = field(default_factory=SafeArea)
    background: str = "transparent"
    version: int = 1

    def __post_init__(self) -> None:
        if not 64 <= self.width <= 4320 or not 64 <= self.height <= 7680:
            raise TypographyValidationError("Canvas dimensions must be between 64 and 4320x7680.")
        if not self.blocks or len(self.blocks) > 12:
            raise TypographyValidationError("A spec must include between 1 and 12 text blocks.")
        if self.background != "transparent" and not _COLOR.fullmatch(self.background):
            raise TypographyValidationError("Background must be transparent or a hex color.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, source: str) -> TypographySpec:
        try:
            data = json.loads(source)
            if set(data) - {"blocks", "width", "height", "safe_area", "background", "version"}:
                raise TypographyValidationError("Unknown typography spec field.")
            area = SafeArea(**data.get("safe_area", {}))
            blocks = []
            for raw in data["blocks"]:
                item = dict(raw)
                item["spans"] = tuple(TextSpan(**span) for span in item.get("spans", ()))
                blocks.append(TextBlock(**item))
            return cls(
                tuple(blocks),
                width=data.get("width", 1080),
                height=data.get("height", 1920),
                safe_area=area,
                background=data.get("background", "transparent"),
                version=data.get("version", 1),
            )
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise TypographyValidationError(f"Invalid typography JSON: {exc}") from exc


def script_for(text: str) -> str:
    scripts = {"devanagari": 0, "latin": 0, "other": 0}
    for char in text:
        if char.isspace() or unicodedata.category(char).startswith("M"):
            continue
        cp = ord(char)
        scripts[
            "devanagari" if 0x0900 <= cp <= 0x097F else "latin" if cp < 0x0250 else "other"
        ] += 1
    if scripts["devanagari"] and scripts["latin"]:
        return "mixed"
    return max(scripts, key=scripts.get)
