"""Stable rendering entry point for future creative-intelligence modules."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reelstudio.composition.engine import CompositionEngine
from reelstudio.composition.spec import CompositionSpec
from reelstudio.rendering.tools import MediaTools

STANDARD_REEL_PROFILE = {
    "width": 1080,
    "height": 1920,
    "frame_rate": 30,
    "container": "mp4",
    "video_codec": "H.264",
    "pixel_format": "yuv420p",
    "audio": "silent",
    "crf": 19,
    "encoder_preset": "veryfast",
}


class ReelRenderer:
    """Coordinate composition and existing photo/video renderers through one API."""

    def __init__(self, project_root: Path, tools: MediaTools | None = None) -> None:
        self._engine = CompositionEngine(project_root, tools)

    def __enter__(self) -> ReelRenderer:
        self._engine.__enter__()
        return self

    def __exit__(self, *_: object) -> None:
        self._engine.__exit__()

    def plan(self, request: CompositionSpec) -> dict[str, Any]:
        """Analyze a request and return measured layout diagnostics."""
        return self._engine.plan(_standardize_cover(request))

    def render(self, request: CompositionSpec) -> dict[str, Any]:
        """Render a validated silent Reel using the existing background pipeline."""
        result = self._engine.render(_standardize_cover(request))
        result["export_profile"] = STANDARD_REEL_PROFILE.copy()
        return result


def _standardize_cover(request: CompositionSpec) -> CompositionSpec:
    """Use a representative midpoint cover unless the caller supplied a timestamp."""
    if request.cover_time_seconds is not None:
        return request
    return CompositionSpec(
        **{**request.__dict__, "cover_time_seconds": request.duration_seconds / 2}
    )
