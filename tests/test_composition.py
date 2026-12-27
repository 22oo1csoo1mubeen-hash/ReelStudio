from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageChops, ImageDraw

from reelstudio.composition import CompositionEngine, CompositionSpec, CompositionSpecError
from reelstudio.composition.analysis import (
    analyze_background_frames,
    contrast_for_color,
    inside_safe_area,
    region_metrics,
)
from reelstudio.composition.engine import _adaptive_scrim_opacity, _font_background_pairing
from reelstudio.rendering import STANDARD_REEL_PROFILE, ReelRenderer
from reelstudio.rendering.images import prepare_background_frame, prepare_photo
from reelstudio.rendering.spec import MotionSpec, ReelRenderSpec
from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.unified import _standardize_cover
from reelstudio.rendering.video import extract_analysis_frames
from reelstudio.rendering.video_spec import VideoRenderSpec
from reelstudio.typography.spec import SafeArea, TextBlock, TextSpan, TypographySpec


def _tools() -> MediaTools:
    folder = os.environ.get("REELSTUDIO_TEST_FFMPEG_BIN") or os.environ.get("REELSTUDIO_FFMPEG_BIN")
    if folder:
        root = Path(folder)
        return MediaTools(root / "ffmpeg.exe", root / "ffprobe.exe")
    try:
        return resolve_media_tools()
    except RuntimeError as exc:
        pytest.skip(f"FFmpeg/FFprobe unavailable in this execution context: {exc}")


def _source_photo(path: Path, *, size: tuple[int, int] = (320, 568)) -> Path:
    width, height = size
    image = Image.new("RGB", size)
    pixels = image.load()
    for y in range(height):
        for x in range(width):
            pixels[x, y] = (18 + round(75 * x / width), 35 + round(85 * y / height), 88)
    draw = ImageDraw.Draw(image)
    draw.ellipse((width * 0.38, height * 0.3, width * 0.63, height * 0.55), fill=(225, 178, 116))
    image.save(path)
    return path


def _source_video(path: Path, tools: MediaTools) -> Path:
    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x568:rate=30:duration=7",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    if result.returncode:
        pytest.fail(f"Could not create a synthetic moving background: {result.stderr}")
    return path


def test_composition_spec_round_trip_and_rejects_conflicting_controls(tmp_path: Path) -> None:
    spec = CompositionSpec(
        source=tmp_path / "source.jpg",
        output=tmp_path / "output.mp4",
        background_type="photo",
        text="Hello\nthere",
        width=540,
        height=960,
        font_family="Inter",
        font_size=72,
        alignment="left",
        anchor="top-left",
        position=(0.1, 0.12),
        color="#FFFFFF",
    )
    assert CompositionSpec.from_json(spec.to_json()) == spec
    with pytest.raises(CompositionSpecError, match="exactly one"):
        CompositionSpec(
            source=spec.source,
            output=spec.output,
            background_type="photo",
            text="x",
            spans=(TextSpan("y"),),
        )
    with pytest.raises(CompositionSpecError, match="identify its anchor"):
        CompositionSpec(
            source=spec.source,
            output=spec.output,
            background_type="photo",
            text="x",
            position=(0.5, 0.5),
        )
    with pytest.raises(CompositionSpecError, match="Unknown composition fields"):
        CompositionSpec.from_json(
            json.dumps(
                {
                    "source": "x.jpg",
                    "output": "y.mp4",
                    "background_type": "photo",
                    "text": "x",
                    "unrecognized": True,
                }
            )
        )
    with pytest.raises(CompositionSpecError, match="full untrimmed source"):
        CompositionSpec(
            source=spec.source,
            output=spec.output,
            background_type="video",
            text="repeat",
            trim_start_seconds=1.0,
            video_loop_mode="repeat",
        )


def test_unified_profile_and_midpoint_cover_defaults(tmp_path: Path) -> None:
    request = CompositionSpec(
        source=tmp_path / "background.jpg",
        output=tmp_path / "reel.mp4",
        background_type="photo",
        text="A quiet beginning",
        duration_seconds=8,
    )
    standardized = _standardize_cover(request)
    assert standardized.cover_time_seconds == 4
    assert request.cover_time_seconds is None
    assert STANDARD_REEL_PROFILE["width"] == 1080
    assert STANDARD_REEL_PROFILE["height"] == 1920
    assert STANDARD_REEL_PROFILE["frame_rate"] == 30
    assert ReelRenderer


def test_background_metrics_identify_synthetic_open_space_and_safe_area() -> None:
    image = Image.new("RGB", (540, 960), (226, 225, 219))
    array = np.asarray(image).copy()
    rng = np.random.default_rng(7)
    array[120:830, 25:235] = rng.integers(0, 255, (710, 210, 3), dtype=np.uint8)
    image = Image.fromarray(array)
    analyses, report = analyze_background_frames([image], 540, 960)
    complex_region = region_metrics(analyses, (0.03, 0.15, 0.43, 0.86))
    calm_region = region_metrics(analyses, (0.56, 0.15, 0.96, 0.86))
    assert calm_region["negative_space"] > complex_region["negative_space"]
    assert report["canvas"]["coordinates"] == "normalized output-canvas coordinates"
    assert report["confidence"] < 0.5
    assert inside_safe_area((0.1, 0.1, 0.9, 0.8), SafeArea())
    assert not inside_safe_area((0.1, 0.9, 0.9, 0.96), SafeArea())


def test_position_ranking_preserves_horizontal_asymmetric_candidates(
    tmp_path: Path, project_root: Path
) -> None:
    image = Image.new("RGB", (1080, 1920), (128, 128, 128))
    analyses, _ = analyze_background_frames([image], 1080, 1920)
    spec = CompositionSpec(
        source=tmp_path / "background.jpg",
        output=tmp_path / "out.mp4",
        background_type="photo",
        text="A quiet moment.",
        max_candidates=12,
    )
    engine = CompositionEngine(project_root, _tools())
    positions = engine._rank_positions(spec, analyses, {})
    assert any(item[1].endswith("left") for item in positions)
    assert any(item[1].endswith("right") for item in positions)


def test_photo_analysis_uses_prepared_crop_and_animation_frames(tmp_path: Path) -> None:
    source = _source_photo(tmp_path / "crop-source.jpg", size=(640, 360))
    spec = ReelRenderSpec(
        source=source,
        output=tmp_path / "unused.mp4",
        width=540,
        height=960,
        motion=MotionSpec(mode="zoom_in", start_scale=1.0, end_scale=1.08),
    )
    prepared = prepare_photo(spec)
    start = prepare_background_frame(prepared, spec.motion, 0, 150)
    end = prepare_background_frame(prepared, spec.motion, 149, 150)
    assert prepared.image.size == start.size == end.size == (540, 960)
    assert prepared.crop_rectangle[2] - prepared.crop_rectangle[0] < 640
    assert ImageChops.difference(start, end).getbbox() is not None


def test_video_analysis_samples_apply_trim_speed_crop_and_canvas(tmp_path: Path) -> None:
    tools = _tools()
    source = _source_video(tmp_path / "moving.mp4", tools)
    spec = VideoRenderSpec(
        source=source,
        output=tmp_path / "unused.mp4",
        trim_start_seconds=0.4,
        duration_seconds=3,
        width=540,
        height=960,
        frame_rate=30,
        playback_speed=1.25,
    )
    frames, source_times = extract_analysis_frames(spec, [0.5, 1.5, 2.5], tools)
    assert [frame.size for frame in frames] == [(540, 960)] * 3
    assert source_times == [1.025, 2.275, 3.525]
    assert ImageChops.difference(frames[0], frames[-1]).getbbox() is not None


@pytest.mark.parametrize(
    ("background_type", "motion", "text"),
    [
        ("photo", MotionSpec(), "A little room to breathe."),
        (
            "photo",
            MotionSpec(mode="zoom_in", start_scale=1.0, end_scale=1.06),
            "धीरे धीरे, सुबह आती है।",
        ),
        ("video", MotionSpec(), "Thoda sa sukoon."),
    ],
)
def test_composition_renders_static_animated_and_moving_backgrounds(
    tmp_path: Path,
    project_root: Path,
    background_type: str,
    motion: MotionSpec,
    text: str,
) -> None:
    tools = _tools()
    source = (
        _source_video(tmp_path / "motion.mp4", tools)
        if background_type == "video"
        else _source_photo(tmp_path / "background.jpg")
    )
    spec = CompositionSpec(
        source=source,
        output=tmp_path / "composition.mp4",
        background_type=background_type,
        text=text,
        width=1080,
        height=1920,
        duration_seconds=5,
        frame_rate=30,
        motion=motion,
        protected_regions=((0.37, 0.3, 0.63, 0.58),),
        max_candidates=8,
        temporal_samples=5,
        diagnostics_dir=tmp_path / "diagnostics",
    )
    with CompositionEngine(project_root, tools) as engine:
        result = engine.render(spec)

    assert result["validation"]["valid"]
    assert result["validation"]["width"] == 1080
    assert result["validation"]["height"] == 1920
    assert result["validation"]["frame_count"] == 150
    assert result["validation"]["full_decode"] in {True, "passed"}
    report = result["composition"]
    assert report["feasible_candidate_count"] > 0
    selected = report["selected"]["normalized_bounds"]
    assert not any(
        selected[0] < region[2]
        and selected[2] > region[0]
        and selected[1] < region[3]
        and selected[3] > region[1]
        for region in spec.protected_regions
    )
    assert (tmp_path / "diagnostics" / "background-analysis-map.jpg").is_file()
    assert list((tmp_path / "diagnostics").glob("candidate-*.jpg"))
    assert not (tmp_path / "diagnostics" / "background-analysis-map.jpg").samefile(
        Path(result["video"])
    )


def test_manual_typography_preserves_explicit_size_position_color_and_hindi(
    tmp_path: Path, project_root: Path
) -> None:
    source = _source_photo(tmp_path / "dark.png")
    typography = TypographySpec(
        (
            TextBlock(
                text="छोटी खुशियाँ।",
                font_family="Noto Serif Devanagari",
                font_size=72,
                min_font_size=72,
                max_font_size=72,
                fit_mode="fixed",
                align="left",
                anchor="top-left",
                x=0.12,
                y=0.12,
                width=0.75,
                color="#FFFFFF",
            ),
        ),
        width=1080,
        height=1920,
    )
    spec = CompositionSpec(
        source=source,
        output=tmp_path / "manual.mp4",
        background_type="photo",
        typography=typography,
        safe_area=typography.safe_area,
        max_candidates=4,
    )
    with CompositionEngine(project_root, _tools()) as engine:
        plan = engine.plan(spec)
    selected = plan["selected"]
    assert plan["typography_spec"] == typography.to_dict()
    assert selected["font_sizes"] == [72]
    assert selected["colors"] == ["#FFFFFF"]
    assert selected["position"] == "manual"


def test_adaptive_scrim_uses_minimum_opacity_to_meet_mobile_contrast(tmp_path: Path) -> None:
    background = Image.new("RGB", (270, 480), (180, 180, 180))
    frames, _ = analyze_background_frames([background], 270, 480)
    rect = (0.2, 0.25, 0.8, 0.35)

    opacity, treated_contrast = _adaptive_scrim_opacity(
        frames, rect, "#FFFFFF", "#101010", 0.6, 4.5
    )

    assert 0 < opacity < 0.6
    assert treated_contrast >= 4.5
    assert (
        contrast_for_color(
            frames, rect, "#FFFFFF", scrim_color="#101010", scrim_opacity=opacity - 0.01
        )
        < 4.5
    )


def test_controlled_low_contrast_fixture_renders_with_local_readability_treatment(
    tmp_path: Path, project_root: Path
) -> None:
    source = tmp_path / "low-contrast-fixture.jpg"
    Image.new("RGB", (270, 480), (180, 180, 180)).save(source)
    spec = CompositionSpec(
        source=source,
        output=tmp_path / "contrast-correction-fixture.mp4",
        background_type="photo",
        text="One small thought, held clearly.",
        width=540,
        height=960,
        duration_seconds=1,
        frame_rate=24,
        color="#FFFFFF",
        aesthetic="minimal",
        temporal_samples=1,
        max_candidates=6,
        allow_scrim=True,
        scrim_opacity=0.6,
        contrast_margin=0.05,
    )
    with CompositionEngine(project_root, _tools()) as engine:
        result = engine.render(spec)

    selected = result["composition"]["selected"]
    assert result["validation"]["valid"]
    assert result["validation"]["full_decode"] in {True, "passed"}
    assert result["composition"]["readability_treatment"]["scrim"] is True
    assert selected["readability"]["contrast_ratio_10th_percentile"] >= 4.5


def test_automatic_font_pairing_is_soft_and_respects_explicit_font(tmp_path: Path) -> None:
    spec = CompositionSpec(
        source=tmp_path / "unused.jpg",
        output=tmp_path / "unused.mp4",
        background_type="photo",
        text="A quiet moment",
    )

    assert _font_background_pairing(spec, "Cormorant Garamond", 0.8, 0.1) == 1.0
    assert _font_background_pairing(spec, "Inter", 0.8, 0.1) == 0.0
    explicit = CompositionSpec(
        source=tmp_path / "unused.jpg",
        output=tmp_path / "unused.mp4",
        background_type="photo",
        text="A quiet moment",
        font_family="Inter",
    )
    assert _font_background_pairing(explicit, "Cormorant Garamond", 0.8, 0.1) == 0.5
