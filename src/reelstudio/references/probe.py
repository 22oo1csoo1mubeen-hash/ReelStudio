import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path
from typing import Any


class MediaProbeError(RuntimeError):
    """Raised when FFprobe cannot read or describe a media file."""


def probe_media(path: Path, timeout_seconds: int = 30) -> dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise MediaProbeError("FFprobe is required to validate reference media")

    command = [
        ffprobe,
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError(f"FFprobe timed out after {timeout_seconds} seconds") from exc
    except OSError as exc:
        raise MediaProbeError(f"Could not start FFprobe: {exc}") from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or "FFprobe returned an error"
        raise MediaProbeError(detail[-1000:])
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise MediaProbeError("FFprobe returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise MediaProbeError("FFprobe returned an unexpected JSON structure")

    streams = payload.get("streams")
    if not isinstance(streams, list) or not streams:
        raise MediaProbeError("Media contains no readable streams")
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    if not video_streams:
        raise MediaProbeError("Media contains no visual stream")
    if (
        _positive_int(video_streams[0].get("width")) is None
        or _positive_int(video_streams[0].get("height")) is None
    ):
        raise MediaProbeError("Media has no valid visual dimensions")
    _validate_first_frame(path, timeout_seconds)
    return normalize_probe(path, payload)


def _validate_first_frame(path: Path, timeout_seconds: int) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise MediaProbeError("FFmpeg is required to validate reference media readability")
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-frames:v",
        "1",
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError(
            f"FFmpeg decode validation timed out after {timeout_seconds} seconds"
        ) from exc
    except OSError as exc:
        raise MediaProbeError(f"Could not start FFmpeg: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or "FFmpeg could not decode a visual frame"
        raise MediaProbeError(detail[-1000:])


def normalize_probe(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    streams = payload.get("streams", [])
    format_data = payload.get("format", {})
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
    video = video_streams[0] if video_streams else {}
    width = _positive_int(video.get("width"))
    height = _positive_int(video.get("height"))
    rotation = _rotation(video)
    if rotation in (90, 270) and width is not None and height is not None:
        width, height = height, width

    duration = _positive_float(format_data.get("duration"))
    if duration is None:
        durations = [
            value
            for value in (_positive_float(stream.get("duration")) for stream in streams)
            if value is not None
        ]
        duration = max(durations, default=None)

    frame_rate = _rate(video.get("avg_frame_rate")) or _rate(video.get("r_frame_rate"))
    nominal_rate = _rate(video.get("r_frame_rate"))
    variable_frame_rate = (
        frame_rate is not None
        and nominal_rate is not None
        and abs(frame_rate - nominal_rate) > 0.001
    )
    aspect_ratio = (
        round(width / height, 6)
        if width is not None and height is not None and height > 0
        else None
    )
    orientation = (
        "portrait"
        if width is not None and height is not None and height > width
        else "landscape"
        if width is not None and height is not None and width > height
        else "square"
        if width is not None and height is not None
        else "unknown"
    )

    return {
        "container": format_data.get("format_name"),
        "duration_seconds": duration,
        "file_size_bytes": _positive_int(format_data.get("size")) or path.stat().st_size,
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio,
        "orientation": orientation,
        "video_codec": video.get("codec_name"),
        "pixel_format": video.get("pix_fmt"),
        "frame_rate": frame_rate,
        "nominal_frame_rate": nominal_rate,
        "variable_frame_rate_possible": variable_frame_rate,
        "rotation_degrees": rotation,
        "has_audio": bool(audio_streams),
        "audio_codecs": [
            stream.get("codec_name") for stream in audio_streams if stream.get("codec_name")
        ],
        "video_stream_count": len(video_streams),
        "audio_stream_count": len(audio_streams),
        "stream_summaries": [
            {
                "index": _positive_int(stream.get("index")),
                "type": stream.get("codec_type"),
                "codec": stream.get("codec_name"),
                "width": _positive_int(stream.get("width")),
                "height": _positive_int(stream.get("height")),
                "sample_rate": _positive_int(stream.get("sample_rate")),
                "channels": _positive_int(stream.get("channels")),
            }
            for stream in streams
        ],
    }


def _positive_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _positive_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _rate(value: Any) -> float | None:
    if not isinstance(value, str) or not value or value == "0/0":
        return None
    try:
        rate = float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None
    return rate if rate > 0 else None


def _rotation(stream: dict[str, Any]) -> int | None:
    tags = stream.get("tags", {})
    values = [tags.get("rotate")]
    values.extend(
        side_data.get("rotation")
        for side_data in stream.get("side_data_list", [])
        if isinstance(side_data, dict)
    )
    for value in values:
        try:
            rotation = int(float(value)) % 360
        except (TypeError, ValueError):
            continue
        if rotation in (0, 90, 180, 270):
            return rotation
    return None
