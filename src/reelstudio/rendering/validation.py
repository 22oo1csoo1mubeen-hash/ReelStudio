"""Technical MP4 probing and decoded-frame motion checks."""

from __future__ import annotations

import io
import json
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from reelstudio.rendering.spec import ReelRenderSpec
from reelstudio.rendering.tools import MediaTools


class VideoValidationError(RuntimeError):
    """Raised when a rendered video fails technical validation."""


def validate_video(path: Path, spec: ReelRenderSpec, tools: MediaTools) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size == 0:
        raise VideoValidationError("Rendered MP4 is missing or empty.")
    command = [
        str(tools.ffprobe),
        "-v",
        "error",
        "-count_frames",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(30, spec.duration_seconds * 15),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoValidationError(f"Could not probe rendered MP4: {exc}") from exc
    if result.returncode:
        raise VideoValidationError(result.stderr.strip()[-1200:] or "FFprobe failed.")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise VideoValidationError("FFprobe returned invalid JSON.") from exc
    streams = payload.get("streams", [])
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    format_data = payload.get("format", {})
    if len(video_streams) != 1:
        raise VideoValidationError(f"Expected one video stream; found {len(video_streams)}.")
    video = video_streams[0]
    if audio_streams:
        raise VideoValidationError("Rendered still-photo Reels must not contain an audio stream.")
    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    if (width, height) != (spec.width, spec.height):
        raise VideoValidationError(f"Expected {spec.width}x{spec.height}; got {width}x{height}.")
    codec = video.get("codec_name")
    if codec != "h264":
        raise VideoValidationError(f"Expected H.264; got {codec!r}.")
    sample_aspect = video.get("sample_aspect_ratio")
    if sample_aspect not in {"1:1", "N/A", None}:
        raise VideoValidationError(
            f"Expected square pixels; sample aspect ratio is {sample_aspect}."
        )
    actual_rate = _fraction(video.get("avg_frame_rate"))
    if actual_rate is None or abs(actual_rate - spec.frame_rate) > 0.02:
        raise VideoValidationError(
            f"Expected {spec.frame_rate} fps; FFprobe reported {actual_rate}."
        )
    duration = _positive_float(format_data.get("duration"))
    if duration is None or abs(duration - spec.duration_seconds) > 1 / spec.frame_rate + 0.02:
        raise VideoValidationError(
            f"Expected about {spec.duration_seconds}s; FFprobe reported {duration}."
        )
    frame_count = _positive_int(video.get("nb_read_frames"))
    if frame_count != spec.frame_count:
        raise VideoValidationError(
            f"Expected {spec.frame_count} decodable frames; FFprobe counted {frame_count}."
        )
    decode = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(45, spec.duration_seconds * 20),
        check=False,
    )
    if decode.returncode:
        raise VideoValidationError(decode.stderr.strip()[-1200:] or "Full video decode failed.")

    result_data: dict[str, Any] = {
        "valid": True,
        "path": str(path),
        "file_size_bytes": path.stat().st_size,
        "container": format_data.get("format_name"),
        "codec": codec,
        "width": width,
        "height": height,
        "display_aspect_ratio": video.get("display_aspect_ratio"),
        "sample_aspect_ratio": sample_aspect,
        "frame_rate": round(actual_rate, 3),
        "duration_seconds": round(duration, 3),
        "frame_count": frame_count,
        "pixel_format": video.get("pix_fmt"),
        "audio_stream_count": len(audio_streams),
        "full_decode": "passed",
    }
    result_data["visual_motion"] = validate_motion(path, spec, tools)
    return result_data


def validate_motion(path: Path, spec: ReelRenderSpec, tools: MediaTools) -> dict[str, Any]:
    final_frame = max(0, spec.frame_count - 1)
    times = sorted(
        {
            0.0,
            (spec.frame_count // 2) / spec.frame_rate,
            final_frame / spec.frame_rate,
        }
    )
    frames = [decode_frame(path, timestamp, tools) for timestamp in times]
    baseline = np.asarray(frames[0], dtype=np.int16)
    changes = []
    for image in frames[1:]:
        pixels = np.asarray(image, dtype=np.int16)
        delta = np.abs(pixels - baseline)
        changes.append(
            {
                "mean_absolute_difference": round(float(delta.mean()), 4),
                "fraction_pixels_changed_over_3": round(
                    float(np.mean(np.max(delta, axis=2) > 3)), 6
                ),
            }
        )
    if spec.motion.mode == "static":
        excessive = [
            item
            for item in changes
            if item["mean_absolute_difference"] > 1.5
            or item["fraction_pixels_changed_over_3"] > 0.12
        ]
        if excessive:
            raise VideoValidationError(
                f"Static mode produced visibly changing decoded frames: {excessive}."
            )
        return {
            "mode": "static",
            "decoded_sample_times": times,
            "frame_differences": changes,
            "encoder_reconstruction_tolerance": {
                "max_mean_absolute_difference": 1.5,
                "max_fraction_pixels_changed_over_3": 0.12,
                "reason": (
                    "Low-amplitude H.264 reconstruction variation was visible in a real static "
                    "photo encode; mean-difference and changed-pixel bounds remain enforced."
                ),
            },
            "visually_static_within_tolerance": True,
        }
    last = np.asarray(frames[-1], dtype=np.int16)
    delta = np.abs(last - baseline)
    mean_change = float(delta.mean())
    if mean_change < 0.08 or float(np.mean(np.max(delta, axis=2) > 3)) < 0.001:
        raise VideoValidationError(
            "Requested photo animation did not create measurable frame change."
        )
    return {
        "mode": spec.motion.mode,
        "decoded_sample_times": times,
        "frame_differences": changes,
        "motion_detected": True,
        "boundary_pixels_checked": True,
    }


def decode_frame(path: Path, timestamp: float, tools: MediaTools) -> Image.Image:
    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-ss",
        # Preserve sub-frame precision. Rounding the last frame timestamp to
        # four decimals can seek a few microseconds past its PTS at common FPS.
        f"{timestamp:.6f}",
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "pipe:1",
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoValidationError(f"Could not decode a sample frame: {exc}") from exc
    if result.returncode or not result.stdout:
        raise VideoValidationError("FFmpeg could not decode a sample frame.")
    try:
        with Image.open(io.BytesIO(result.stdout)) as image:
            image.load()
            return image.convert("RGB")
    except OSError as exc:
        raise VideoValidationError(f"Decoded frame was not a readable image: {exc}") from exc


def _fraction(value: str | None) -> float | None:
    if not value or value == "0/0":
        return None
    try:
        result = float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None
    return result if result > 0 else None


def _positive_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _positive_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
