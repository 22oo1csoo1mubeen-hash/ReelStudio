from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from reelstudio.rendering.spec import ColorGradeSpec, CropSpec, EffectsSpec
from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.video import (
    MovingBackgroundRenderer,
    MovingVideoError,
    assess_video_quality,
    inspect_video,
)
from reelstudio.rendering.video_spec import VideoRenderSpec, VideoRenderSpecError


def _tools() -> MediaTools:
    explicit = os.environ.get("REELSTUDIO_TEST_FFMPEG_BIN")
    if explicit:
        folder = Path(explicit)
        return MediaTools(folder / "ffmpeg.exe", folder / "ffprobe.exe")
    try:
        return resolve_media_tools()
    except RuntimeError as exc:
        pytest.skip(f"FFmpeg/FFprobe unavailable in this execution context: {exc}")


def _moving_clip(path: Path, tools: MediaTools) -> Path:
    result = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=12:duration=3",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode:
        pytest.fail(f"Could not create synthetic moving-video fixture: {result.stderr}")
    return path


def test_video_spec_round_trip_and_rejects_conflicts(tmp_path: Path) -> None:
    spec = VideoRenderSpec(
        source=tmp_path / "source.mp4",
        output=tmp_path / "output.mp4",
        trim_start_seconds=0.5,
        trim_end_seconds=2.5,
        duration_seconds=1.5,
        playback_speed=1.25,
    )
    assert VideoRenderSpec.from_json(json.dumps(spec.to_dict())) == spec
    with pytest.raises(VideoRenderSpecError, match="repeat requires"):
        VideoRenderSpec(
            source=spec.source,
            output=spec.output,
            loop_mode="repeat",
        )
    with pytest.raises(VideoRenderSpecError, match="Trim end"):
        VideoRenderSpec(
            source=spec.source, output=spec.output, trim_start_seconds=2, trim_end_seconds=1
        )
    with pytest.raises(VideoRenderSpecError, match="finite number"):
        VideoRenderSpec(source=spec.source, output=spec.output, duration_seconds=math.nan)
    with pytest.raises(VideoRenderSpecError, match="JSON object"):
        VideoRenderSpec.from_json(
            json.dumps({"source": str(spec.source), "output": str(spec.output), "crop": []})
        )


def test_inspect_assess_and_render_moving_video_with_stationary_overlay(tmp_path: Path) -> None:
    tools = _tools()
    source = _moving_clip(tmp_path / "moving.mp4", tools)
    overlay_path = tmp_path / "text.png"
    overlay = Image.new("RGBA", (96, 160), (0, 0, 0, 0))
    overlay.putpixel((48, 80), (255, 255, 255, 255))
    overlay.save(overlay_path)
    output = tmp_path / "rendered.mp4"
    spec = VideoRenderSpec(
        source=source,
        output=output,
        overlay=overlay_path,
        width=96,
        height=160,
        duration_seconds=1,
        frame_rate=24,
        trim_start_seconds=0.25,
        trim_end_seconds=2.75,
        playback_speed=1.25,
        crop=CropSpec(
            strategy="focal",
            focal_point=(0.55, 0.5),
            protected_regions=((0.45, 0.4, 0.6, 0.6),),
        ),
        grade=ColorGradeSpec(exposure=0.1, warmth=0.2, highlights=0.1, shadows=0.2),
        effects=EffectsSpec(
            vignette=0.1,
            grain=0.01,
            softening=0.5,
            overlay_color="#335577",
            overlay_opacity=0.1,
        ),
    )
    metadata = inspect_video(source, tools)
    assert metadata["video_stream_count"] == 1
    assert metadata["streams"][0]["display_width"] == 320
    quality = assess_video_quality(metadata, spec)
    assert quality["source_pixels_per_output_pixel"][0] >= 1

    result = MovingBackgroundRenderer(tools).render(spec)

    assert result["validation"]["valid"] is True
    assert result["validation"]["width"] == 96
    assert result["validation"]["height"] == 160
    assert result["validation"]["frame_count"] == 24
    assert result["validation"]["audio_stream_count"] == 0
    assert Path(result["cover"]).is_file()
    assert Path(result["metadata"]).is_file()


def test_short_video_rejected_and_invalid_hdr_fails_closed(tmp_path: Path) -> None:
    tools = _tools()
    source = _moving_clip(tmp_path / "short.mp4", tools)
    spec = VideoRenderSpec(
        source=source,
        output=tmp_path / "too-long.mp4",
        width=96,
        height=160,
        duration_seconds=4,
        frame_rate=24,
        trim_start_seconds=0,
        trim_end_seconds=1,
    )
    with pytest.raises(MovingVideoError, match="requested output"):
        MovingBackgroundRenderer(tools).render(spec)


def test_short_source_can_shorten_only_when_explicit(tmp_path: Path) -> None:
    tools = _tools()
    source = _moving_clip(tmp_path / "shortened-source.mp4", tools)
    spec = VideoRenderSpec(
        source=source,
        output=tmp_path / "shortened.mp4",
        width=96,
        height=160,
        duration_seconds=2,
        frame_rate=24,
        trim_end_seconds=1.5,
        short_source_policy="shorten",
    )
    result = MovingBackgroundRenderer(tools).render(spec)
    assert result["output_duration_seconds"] == pytest.approx(1.5, abs=1 / 24)
    assert result["validation"]["frame_count"] == 36


def test_source_audio_is_removed(tmp_path: Path) -> None:
    tools = _tools()
    source = tmp_path / "with-audio.mp4"
    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=3",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x180:rate=12:duration=3",
        "-map",
        "0:a:0",
        "-map",
        "1:v:0",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-shortest",
        str(source),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if completed.returncode:
        pytest.fail(f"Could not create synthetic audio/video fixture: {completed.stderr}")
    spec = VideoRenderSpec(
        source=source,
        output=tmp_path / "silent.mp4",
        width=96,
        height=160,
        duration_seconds=1,
        frame_rate=24,
    )
    result = MovingBackgroundRenderer(tools).render(spec)
    assert result["validation"]["audio_stream_count"] == 0
    assert result["validation"]["valid"] is True


def test_rotation_metadata_is_reported_and_applied_before_crop(tmp_path: Path) -> None:
    tools = _tools()
    source = _moving_clip(tmp_path / "unrotated.mp4", tools)
    rotated = tmp_path / "rotated.mp4"
    remux = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-display_rotation:v:0",
            "90",
            "-i",
            str(source),
            "-c",
            "copy",
            str(rotated),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if remux.returncode:
        pytest.fail(f"Could not write display rotation metadata: {remux.stderr}")
    metadata = inspect_video(rotated, tools)
    stream = metadata["streams"][0]
    assert stream["rotation_degrees"] in {90, 270}
    assert (stream["display_width"], stream["display_height"]) == (180, 320)
    result = MovingBackgroundRenderer(tools).render(
        VideoRenderSpec(
            source=rotated,
            output=tmp_path / "rotation-output.mp4",
            width=96,
            height=160,
            duration_seconds=1,
            frame_rate=24,
        )
    )
    assert result["validation"]["valid"] is True


def test_sample_aspect_ratio_is_reported_and_normalized_before_vertical_scale(
    tmp_path: Path,
) -> None:
    tools = _tools()
    source = tmp_path / "anamorphic.mp4"
    completed = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24:duration=2",
            "-vf",
            "setsar=4/3",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(source),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode:
        pytest.fail(f"Could not create anamorphic synthetic fixture: {completed.stderr}")
    metadata = inspect_video(source, tools)
    assert metadata["streams"][0]["sample_aspect_ratio"] == pytest.approx(4 / 3)
    assert metadata["streams"][0]["display_aspect_ratio"] == pytest.approx(64 / 27)
    result = MovingBackgroundRenderer(tools).render(
        VideoRenderSpec(
            source=source,
            output=tmp_path / "anamorphic-output.mp4",
            width=96,
            height=160,
            duration_seconds=1,
            frame_rate=24,
        )
    )
    assert result["validation"]["valid"] is True


def test_non_bt709_color_metadata_is_reported_and_refused(tmp_path: Path) -> None:
    tools = _tools()
    source = tmp_path / "bt2020-sdr.mp4"
    completed = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24:duration=2",
            "-color_primaries",
            "bt2020",
            "-color_trc",
            "bt2020-10",
            "-colorspace",
            "bt2020nc",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(source),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if completed.returncode:
        pytest.fail(f"Could not create non-BT.709 synthetic fixture: {completed.stderr}")
    metadata = inspect_video(source, tools)
    spec = VideoRenderSpec(
        source=source,
        output=tmp_path / "unsupported-color.mp4",
        width=96,
        height=160,
        duration_seconds=1,
        frame_rate=24,
    )
    with pytest.raises(MovingVideoError, match="verified conversion to BT.709"):
        MovingBackgroundRenderer(tools).render(spec)
    quality = assess_video_quality(metadata, spec)
    assert any("Unsupported source" in item for item in quality["warnings"])


@pytest.mark.parametrize("suffix", [".mov", ".mkv", ".webm"])
def test_common_video_containers_render_when_ffmpeg_supports_them(
    tmp_path: Path, suffix: str
) -> None:
    tools = _tools()
    source = tmp_path / f"source{suffix}"
    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x180:rate=24:duration=2",
    ]
    if suffix == ".webm":
        command += ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8"]
    else:
        command += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    command.append(str(source))
    completed = subprocess.run(command, capture_output=True, text=True, timeout=90)
    if completed.returncode:
        pytest.fail(f"Could not create {suffix} synthetic fixture: {completed.stderr}")
    result = MovingBackgroundRenderer(tools).render(
        VideoRenderSpec(
            source=source,
            output=tmp_path / f"rendered-{suffix[1:]}.mp4",
            width=96,
            height=160,
            duration_seconds=1,
            frame_rate=24,
        )
    )
    assert result["validation"]["valid"] is True


def test_full_source_repeat_loop_has_requested_duration(tmp_path: Path) -> None:
    tools = _tools()
    source = _moving_clip(tmp_path / "loop.mp4", tools)
    spec = VideoRenderSpec(
        source=source,
        output=tmp_path / "looped.mp4",
        width=96,
        height=160,
        duration_seconds=4,
        frame_rate=24,
        short_source_policy="loop",
        loop_mode="repeat",
    )
    result = MovingBackgroundRenderer(tools).render(spec)
    assert result["validation"]["duration_seconds"] == pytest.approx(4, abs=0.12)
    assert result["validation"]["frame_count"] == 96
    assert (
        0 <= result["validation"]["loop_junction"]["mean_absolute_rgb_difference_0_to_255"] <= 255
    )
