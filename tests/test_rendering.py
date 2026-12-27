from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from reelstudio.rendering.engine import PhotoReelRenderer
from reelstudio.rendering.images import (
    ImagePreparationError,
    apply_photo_processing,
    prepare_background_frame,
    prepare_photo,
)
from reelstudio.rendering.spec import (
    ColorGradeSpec,
    CropSpec,
    EffectsSpec,
    MotionSpec,
    ReelRenderSpec,
    RenderingSpecError,
)
from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.validation import decode_frame, validate_video


def _photo(path: Path, size: tuple[int, int] = (240, 160)) -> Path:
    width, height = size
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    pixels[:, :, 0] = np.arange(width, dtype=np.uint8)[None, :]
    pixels[:, :, 1] = np.arange(height, dtype=np.uint8)[:, None]
    pixels[:, :, 2] = 120
    Image.fromarray(pixels).save(path)
    return path


def _spec(source: Path, output: Path, **kwargs: object) -> ReelRenderSpec:
    return ReelRenderSpec(
        source=source,
        output=output,
        width=96,
        height=128,
        duration_seconds=1,
        frame_rate=4,
        source_use="synthetic_test",
        **kwargs,
    )


def _media_tools() -> MediaTools:
    configured = os.environ.get("REELSTUDIO_TEST_FFMPEG_BIN")
    if configured:
        directory = Path(configured)
        return MediaTools(directory / "ffmpeg.exe", directory / "ffprobe.exe")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        return MediaTools(Path(ffmpeg), Path(ffprobe))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates = Path(local_app_data, "Microsoft", "WinGet", "Packages").glob(
            "Gyan.FFmpeg*/*full_build/bin"
        )
        for directory in candidates:
            ffmpeg_path, ffprobe_path = directory / "ffmpeg.exe", directory / "ffprobe.exe"
            if ffmpeg_path.is_file() and ffprobe_path.is_file():
                return MediaTools(ffmpeg_path, ffprobe_path)
    try:
        return resolve_media_tools()
    except RuntimeError as exc:
        pytest.skip(f"FFmpeg/FFprobe unavailable in this execution context: {exc}")


def test_render_spec_json_round_trip_and_rejects_invalid_motion(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    output = tmp_path / "output.mp4"
    spec = _spec(
        source,
        output,
        crop=CropSpec(strategy="focal", focal_point=(0.7, 0.4)),
        motion=MotionSpec(mode="zoom_in", end_scale=1.08),
    )

    loaded = ReelRenderSpec.from_json(json.dumps(spec.to_dict()))

    assert loaded == spec
    with pytest.raises(RenderingSpecError, match="different start/end x"):
        MotionSpec(mode="pan_horizontal")


def test_focal_and_explicit_crop_preserve_protected_region(tmp_path: Path) -> None:
    source = _photo(tmp_path / "landscape.png")
    focal = _spec(
        source,
        tmp_path / "focal.mp4",
        crop=CropSpec(strategy="focal", focal_point=(0.82, 0.5)),
    )
    prepared = prepare_photo(focal)
    assert prepared.crop_rectangle[0] > 0

    explicit = _spec(
        source,
        tmp_path / "explicit.mp4",
        crop=CropSpec(
            strategy="explicit",
            crop_box=(0.2, 0.1, 0.9, 0.9),
            protected_regions=((0.5, 0.35, 0.65, 0.6),),
        ),
    )
    protected = prepare_photo(explicit)
    left, top, right, bottom = protected.protected_regions_in_crop[0]
    assert 0 <= left < right <= 1
    assert 0 <= top < bottom <= 1


@pytest.mark.parametrize("size", [(160, 240), (240, 160), (180, 180)])
def test_portrait_landscape_and_square_sources_fit_without_distortion(
    tmp_path: Path, size: tuple[int, int]
) -> None:
    source = _photo(tmp_path / f"source-{size[0]}x{size[1]}.png", size)
    prepared = prepare_photo(_spec(source, tmp_path / "output.mp4"))
    assert prepared.image.size == (96, 128)
    assert prepared.crop_rectangle[2] - prepared.crop_rectangle[0] > 0
    assert prepared.crop_rectangle[3] - prepared.crop_rectangle[1] > 0


def test_crop_resolution_reports_motion_effective_ratio_and_optional_rejection(
    tmp_path: Path,
) -> None:
    low_resolution = _photo(tmp_path / "low-resolution.png", (32, 32))
    spec = _spec(
        low_resolution,
        tmp_path / "upscaled.mp4",
        motion=MotionSpec(mode="zoom_in", end_scale=1.08),
    )
    prepared = prepare_photo(spec)
    assert prepared.crop_resolution == (24, 32)
    assert prepared.source_pixels_per_output_pixel == (0.25, 0.25)
    assert prepared.effective_motion_resolution_ratio < 0.24
    assert prepared.metadata.warnings

    rejected = _spec(
        low_resolution,
        tmp_path / "rejected.mp4",
        minimum_crop_resolution_ratio=0.5,
    )
    with pytest.raises(ImagePreparationError, match="below the configured minimum"):
        prepare_photo(rejected)


def test_renderer_crf_is_configurable_with_x264_bounds() -> None:
    tools = MediaTools(Path("ffmpeg"), Path("ffprobe"))
    assert PhotoReelRenderer(tools, crf=16).crf == 16
    with pytest.raises(ValueError, match="between 0 and 51"):
        PhotoReelRenderer(tools, crf=52)


def test_exif_orientation_and_transparent_source_handling(tmp_path: Path) -> None:
    jpeg = tmp_path / "oriented.jpg"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (120, 60), "#d04050").save(jpeg, exif=exif)
    oriented = prepare_photo(_spec(jpeg, tmp_path / "oriented.mp4"))
    assert oriented.metadata.exif_orientation == 6
    assert (oriented.metadata.oriented_width, oriented.metadata.oriented_height) == (60, 120)

    alpha = tmp_path / "transparent.png"
    Image.new("RGBA", (120, 160), (255, 0, 0, 0)).save(alpha)
    transparent = prepare_photo(_spec(alpha, tmp_path / "alpha.mp4", background_color="#123456"))
    assert transparent.metadata.had_transparency is True
    assert np.array_equal(np.asarray(transparent.image)[64, 48], np.array([18, 52, 86]))


def test_optional_photo_processing_is_noop_when_disabled_and_repeatable(tmp_path: Path) -> None:
    image = Image.new("RGB", (64, 64), "#8090a0")
    unchanged = apply_photo_processing(image, ColorGradeSpec(), EffectsSpec())
    assert np.array_equal(np.asarray(image), np.asarray(unchanged))

    effects = EffectsSpec(vignette=0.2, grain=0.04, overlay_color="#221122", overlay_opacity=0.1)
    first = np.asarray(apply_photo_processing(image, ColorGradeSpec(warmth=0.15), effects))
    second = np.asarray(apply_photo_processing(image, ColorGradeSpec(warmth=0.15), effects))
    assert np.array_equal(first, second)
    assert not np.array_equal(first, np.asarray(image))


def test_protected_region_outside_explicit_roi_is_rejected(tmp_path: Path) -> None:
    source = _photo(tmp_path / "landscape.png")
    spec = _spec(
        source,
        tmp_path / "bad.mp4",
        crop=CropSpec(
            strategy="explicit",
            crop_box=(0.25, 0.25, 0.75, 0.75),
            protected_regions=((0.05, 0.05, 0.2, 0.2),),
        ),
    )
    with pytest.raises(ImagePreparationError, match="outside the explicit crop"):
        prepare_photo(spec)


def test_animated_background_changes_while_static_frame_is_identical(tmp_path: Path) -> None:
    source = _photo(tmp_path / "landscape.png")
    static = prepare_photo(_spec(source, tmp_path / "static.mp4"))
    original = np.asarray(static.image)
    unchanged = np.asarray(prepare_background_frame(static, MotionSpec(), 3, 5))
    assert np.array_equal(original, unchanged)

    animated = prepare_photo(
        _spec(
            source,
            tmp_path / "animated.mp4",
            motion=MotionSpec(mode="zoom_in", end_scale=1.12),
        )
    )
    first = np.asarray(
        prepare_background_frame(
            animated, animated_motion := MotionSpec(mode="zoom_in", end_scale=1.12), 0, 5
        )
    )
    last = np.asarray(prepare_background_frame(animated, animated_motion, 4, 5))
    assert np.mean(np.abs(first.astype(np.int16) - last.astype(np.int16))) > 0.1


def test_real_synthetic_mp4_render_and_full_validation(tmp_path: Path) -> None:
    source = _photo(tmp_path / "landscape.png")
    spec = _spec(source, tmp_path / "render.mp4")

    tools = _media_tools()
    result = PhotoReelRenderer(tools).render(spec)
    validation = validate_video(spec.output, spec, tools)

    assert result["validation"]["valid"] is True
    assert validation["width"] == 96
    assert validation["height"] == 128
    assert validation["frame_count"] == 4
    assert validation["path"] == str(spec.output)
    assert validation["audio_stream_count"] == 0
    assert validation["visual_motion"]["mode"] == "static"
    assert Path(result["cover"]).is_file()
    assert Path(result["metadata"]).is_file()

    overlay_path = tmp_path / "stationary-overlay.png"
    overlay = Image.new("RGBA", (96, 128), (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rectangle((24, 54, 44, 64), fill=(255, 255, 255, 255))
    overlay.save(overlay_path)
    animated_spec = _spec(
        source,
        tmp_path / "animated.mp4",
        overlay=overlay_path,
        motion=MotionSpec(mode="zoom_in", end_scale=1.12),
    )
    animated_result = PhotoReelRenderer(tools).render(animated_spec)
    animated_validation = animated_result["validation"]
    assert animated_validation["visual_motion"]["mode"] == "zoom_in"
    assert animated_validation["visual_motion"]["motion_detected"] is True
    samples = [decode_frame(animated_spec.output, time, tools) for time in (0, 0.5, 0.75)]
    patch_values = [np.asarray(frame)[54:65, 24:45].astype(np.int16) for frame in samples]
    assert all(np.mean(np.abs(patch - patch_values[0])) < 2 for patch in patch_values[1:])


def test_renderer_refuses_existing_outputs_and_non_mp4_extension(tmp_path: Path) -> None:
    source = _photo(tmp_path / "landscape.png")
    renderer = PhotoReelRenderer(MediaTools(Path("ffmpeg"), Path("ffprobe")))
    spec = _spec(source, tmp_path / "render.mp4")
    spec.output.write_bytes(b"existing")
    with pytest.raises(RuntimeError, match="already exists"):
        renderer.render(spec)
    with pytest.raises(RuntimeError, match=".mp4"):
        renderer.render(_spec(source, tmp_path / "render.mov"))


def test_interrupted_render_removes_partial_media_and_preserves_completed_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _photo(tmp_path / "source.png")
    output = tmp_path / "kept.mp4"
    output.write_bytes(b"previous-complete-revision")
    renderer = PhotoReelRenderer(MediaTools(Path("ffmpeg"), Path("ffprobe")))

    def interrupted(_spec, _prepared, _overlay, temporary, _cover):
        temporary.write_bytes(b"incomplete encoded prefix")
        raise RuntimeError("controlled interrupted FFmpeg fixture")

    monkeypatch.setattr(renderer, "_encode", interrupted)
    with pytest.raises(RuntimeError, match="controlled interrupted"):
        renderer.render(_spec(source, output, overwrite=True))
    assert output.read_bytes() == b"previous-complete-revision"
    assert not list(tmp_path.glob(".*.tmp.mp4"))


def test_renderer_cover_cannot_overwrite_an_input_even_with_overwrite_enabled(
    tmp_path: Path,
) -> None:
    source = _photo(tmp_path / "render-cover.jpg")
    renderer = PhotoReelRenderer(MediaTools(Path("ffmpeg"), Path("ffprobe")))
    spec = _spec(source, tmp_path / "render.mp4", overwrite=True)

    with pytest.raises(RuntimeError, match="must not overwrite the source photo or overlay"):
        renderer.render(spec)
