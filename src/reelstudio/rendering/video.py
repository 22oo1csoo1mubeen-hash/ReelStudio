"""Local video inspection, quality assessment and moving-background rendering."""

from __future__ import annotations

import colorsys
import io
import json
import os
import subprocess
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.validation import VideoValidationError
from reelstudio.rendering.video_spec import VideoRenderSpec

SUPPORTED_VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv"}
MAX_VIDEO_BYTES = 2 * 1024 * 1024 * 1024


class MovingVideoError(RuntimeError):
    """Raised for unsupported, unsuitable or failed moving-footage renders."""


def inspect_video(path: Path, tools: MediaTools | None = None) -> dict[str, Any]:
    """Inspect container and stream metadata using local FFprobe only."""
    media_tools = tools or resolve_media_tools()
    if not path.is_file():
        raise MovingVideoError(f"Source video does not exist: {path}")
    if path.suffix.lower() not in SUPPORTED_VIDEO_SUFFIXES:
        raise MovingVideoError(
            f"Unsupported video container {path.suffix!r}; use MP4, MOV, WebM or MKV."
        )
    size = path.stat().st_size
    if not 0 < size <= MAX_VIDEO_BYTES:
        raise MovingVideoError("Source video must be non-empty and no larger than 2 GiB.")
    command = [
        str(media_tools.ffprobe),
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
            command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise MovingVideoError(f"FFprobe could not inspect source video: {exc}") from exc
    if result.returncode:
        raise MovingVideoError("FFprobe rejected the source video: " + result.stderr.strip()[-800:])
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise MovingVideoError("FFprobe returned malformed JSON for source video.") from exc
    all_streams = payload.get("streams", [])
    video_streams = [stream for stream in all_streams if stream.get("codec_type") == "video"]
    if not video_streams:
        raise MovingVideoError("Source has no video stream.")
    streams = []
    for index, stream in enumerate(video_streams):
        width, height = int(stream.get("width", 0)), int(stream.get("height", 0))
        rotation = _rotation(stream)
        display_width, display_height = (
            (height, width) if rotation in {90, 270} else (width, height)
        )
        frame_rate = _fraction(stream.get("r_frame_rate"))
        average_rate = _fraction(stream.get("avg_frame_rate"))
        sar = _fraction(stream.get("sample_aspect_ratio")) or 1.0
        streams.append(
            {
                "ordinal": index,
                "stream_index": int(stream.get("index", index)),
                "width": width,
                "height": height,
                "display_width": display_width,
                "display_height": display_height,
                "rotation_degrees": rotation,
                "duration_seconds": _float(stream.get("duration"))
                or _float(payload.get("format", {}).get("duration")),
                "frame_rate": frame_rate,
                "average_frame_rate": average_rate,
                "codec": stream.get("codec_name"),
                "pixel_format": stream.get("pix_fmt"),
                "sample_aspect_ratio": sar,
                "display_aspect_ratio": _fraction(stream.get("display_aspect_ratio")),
                "color_primaries": stream.get("color_primaries"),
                "color_transfer": stream.get("color_transfer"),
                "color_space": stream.get("color_space"),
                "color_range": stream.get("color_range"),
                "is_hdr": stream.get("color_transfer") in {"smpte2084", "arib-std-b67"},
            }
        )
    fmt = payload.get("format", {})
    return {
        "path": str(path),
        "container": fmt.get("format_name"),
        "duration_seconds": _float(fmt.get("duration"))
        or max((s["duration_seconds"] or 0 for s in streams), default=0),
        "file_size_bytes": size,
        "video_stream_count": len(streams),
        "audio_stream_count": sum(stream.get("codec_type") == "audio" for stream in all_streams),
        "streams": streams,
    }


def extract_analysis_frames(
    spec: VideoRenderSpec,
    output_times: list[float],
    tools: MediaTools | None = None,
) -> tuple[list[Image.Image], list[float]]:
    """Extract frames in the same crop, grade and output coordinates as a render."""
    media_tools = tools or resolve_media_tools()
    metadata = inspect_video(spec.source, media_tools)
    stream = (
        metadata["streams"][0]
        if spec.stream_index is None
        else next((s for s in metadata["streams"] if s["stream_index"] == spec.stream_index), None)
    )
    if stream is None:
        raise MovingVideoError(f"Video stream index {spec.stream_index} is unavailable.")
    if stream["is_hdr"]:
        raise MovingVideoError(
            "HDR source refused because verified tone mapping is not implemented."
        )
    color_issue = _unsupported_color_metadata(stream)
    if color_issue:
        raise MovingVideoError(color_issue)
    source_duration = stream["duration_seconds"] or metadata["duration_seconds"]
    trim_end = spec.trim_end_seconds if spec.trim_end_seconds is not None else source_duration
    if spec.trim_start_seconds >= source_duration or trim_end > source_duration + 0.05:
        raise MovingVideoError(
            "Requested analysis trim lies outside the selected video stream duration."
        )
    segment_duration = trim_end - spec.trim_start_seconds
    crop = _crop_geometry(stream, spec)
    filters = ",".join([*crop["filters"], *_color_filters(spec)])
    images: list[Image.Image] = []
    source_times: list[float] = []
    for output_time in output_times:
        if not 0 <= output_time < spec.duration_seconds:
            raise MovingVideoError("Analysis times must fall inside the requested output duration.")
        offset = output_time * spec.playback_speed
        if spec.loop_mode == "repeat":
            offset %= segment_duration
        elif offset >= segment_duration:
            raise MovingVideoError(
                "Analysis sample falls beyond the selected playable source segment."
            )
        source_time = spec.trim_start_seconds + offset
        command = [str(media_tools.ffmpeg), "-hide_banner", "-nostdin", "-loglevel", "error"]
        if spec.trim_start_seconds:
            command += ["-ss", _num(spec.trim_start_seconds)]
        command += [
            "-i",
            str(spec.source),
            "-ss",
            _num(offset),
            "-map",
            f"0:{stream['stream_index']}",
            "-vf",
            filters,
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "pipe:1",
        ]
        try:
            result = subprocess.run(command, capture_output=True, timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MovingVideoError(
                f"Could not extract a transformed analysis frame: {exc}"
            ) from exc
        if result.returncode or not result.stdout:
            raise MovingVideoError(
                "FFmpeg could not decode a transformed analysis frame: "
                + result.stderr.decode(errors="replace")[-800:]
            )
        try:
            with Image.open(io.BytesIO(result.stdout)) as image:
                frame = image.convert("RGB")
                if frame.size != (spec.width, spec.height):
                    raise MovingVideoError(
                        "Transformed analysis frame dimensions do not match the render canvas."
                    )
                images.append(frame.copy())
        except OSError as exc:
            raise MovingVideoError(f"FFmpeg returned an invalid analysis frame: {exc}") from exc
        source_times.append(round(source_time, 4))
    return images, source_times


def assess_video_quality(metadata: dict[str, Any], spec: VideoRenderSpec) -> dict[str, Any]:
    """Estimate retained source detail after vertical crop; this cannot score artistic blur."""
    stream = (
        metadata["streams"][0]
        if spec.stream_index is None
        else next(
            (item for item in metadata["streams"] if item["stream_index"] == spec.stream_index),
            None,
        )
    )
    if stream is None:
        raise MovingVideoError(f"Video stream index {spec.stream_index} is unavailable.")
    width, height = stream["display_width"], stream["display_height"]
    if not width or not height:
        raise MovingVideoError("Video stream has missing or invalid display dimensions.")
    sar = stream["sample_aspect_ratio"] or 1.0
    if stream["rotation_degrees"] in {90, 270}:
        sar = 1 / sar
    crop = _crop_geometry(stream, spec)
    left, top, right, bottom = crop["normalized_crop_bounds"]
    retained_width = width * (right - left)
    retained_height = height * (bottom - top)
    ratio_x = retained_width * sar / spec.width
    ratio_y = retained_height / spec.height
    warnings: list[str] = []
    if min(ratio_x, ratio_y) < 1:
        warnings.append(
            "Vertical crop needs upscaling; higher output dimensions cannot restore source detail."
        )
    if (
        stream["frame_rate"] or stream["average_frame_rate"] or 0
    ) < spec.frame_rate * spec.playback_speed:
        warnings.append(
            "Output cadence may duplicate frames at the requested speed and frame rate."
        )
    if stream["is_hdr"]:
        warnings.append(
            "HDR transfer metadata detected; rendering is refused without verified tone mapping."
        )
    color_issue = _unsupported_color_metadata(stream)
    if color_issue:
        warnings.append(color_issue)
    if stream["color_primaries"] is None or stream["color_transfer"] is None:
        warnings.append("Source color metadata is incomplete; SDR output assumes BT.709.")
    return {
        "source_display_pixels": [width, height],
        "estimated_crop_pixels": [round(retained_width), round(retained_height)],
        "source_pixels_per_output_pixel": [round(ratio_x, 4), round(ratio_y, 4)],
        "upscale_factor": round(max(1 / ratio_x, 1 / ratio_y), 4),
        "source_frame_rate": stream["average_frame_rate"] or stream["frame_rate"],
        "source_pixel_format": stream["pixel_format"],
        "source_color_metadata": {
            key: stream[key]
            for key in (
                "color_primaries",
                "color_transfer",
                "color_space",
                "color_range",
            )
        },
        "warnings": warnings,
        "limitations": [
            "Compression and focus blur are not reliably measured by this lightweight assessment."
        ],
    }


class MovingBackgroundRenderer:
    """Render natural video motion with an independent, stationary Phase 4 text layer."""

    def __init__(self, tools: MediaTools | None = None) -> None:
        self.tools = tools or resolve_media_tools()

    def render(self, spec: VideoRenderSpec) -> dict[str, Any]:
        started = time.perf_counter()
        _validate_paths(spec)
        inspection_started = time.perf_counter()
        metadata = inspect_video(spec.source, self.tools)
        inspection_seconds = time.perf_counter() - inspection_started
        stream = (
            metadata["streams"][0]
            if spec.stream_index is None
            else next(
                (s for s in metadata["streams"] if s["stream_index"] == spec.stream_index),
                None,
            )
        )
        if stream is None:
            raise MovingVideoError(f"Video stream index {spec.stream_index} is unavailable.")
        spec = replace(spec, stream_index=stream["stream_index"])
        quality = assess_video_quality(metadata, spec)
        if stream["is_hdr"]:
            raise MovingVideoError(
                "HDR source refused because verified tone mapping is not implemented."
            )
        color_issue = _unsupported_color_metadata(stream)
        if color_issue:
            raise MovingVideoError(color_issue)
        source_duration = stream["duration_seconds"] or metadata["duration_seconds"]
        trim_start = spec.trim_start_seconds
        trim_end = spec.trim_end_seconds if spec.trim_end_seconds is not None else source_duration
        if trim_start >= source_duration or trim_end > source_duration + 0.05:
            raise MovingVideoError(
                "Requested trim range lies outside the selected video stream duration."
            )
        segment_duration = trim_end - trim_start
        if spec.loop_mode == "repeat" and (trim_start != 0 or spec.trim_end_seconds is not None):
            raise MovingVideoError(
                "Repeat loops currently require the complete source from 0 seconds; "
                "trimmed-segment looping is not supported."
            )
        playable_output_duration = segment_duration / spec.playback_speed
        output_duration = spec.duration_seconds
        if (
            spec.loop_mode == "none"
            and playable_output_duration + 1 / spec.frame_rate < output_duration
        ):
            if spec.short_source_policy == "reject":
                raise MovingVideoError(
                    f"Selected segment provides {playable_output_duration:.3f}s at this speed; "
                    f"the requested output is {output_duration:.3f}s."
                )
            if spec.short_source_policy == "shorten":
                output_duration = playable_output_duration
        if output_duration < 1:
            raise MovingVideoError(
                "Available segment is shorter than the one-second minimum output duration."
            )
        if spec.cover_time_seconds >= output_duration:
            raise MovingVideoError(
                "cover_time_seconds lies beyond the actual shortened output duration."
            )
        if spec.overlay is not None:
            try:
                with Image.open(spec.overlay) as image:
                    if image.size != (spec.width, spec.height) or image.mode != "RGBA":
                        raise MovingVideoError(
                            "Typography overlay must be an RGBA PNG matching output dimensions."
                        )
            except OSError as exc:
                raise MovingVideoError(f"Cannot read typography overlay: {exc}") from exc
        crop_meta = _crop_geometry(stream, spec)
        cover_path = spec.output.with_name(spec.output.stem + "-cover.jpg")
        metadata_path = spec.output.with_name(spec.output.stem + ".render.json")
        outputs = (spec.output, cover_path, metadata_path)
        if not spec.overwrite and any(path.exists() for path in outputs):
            raise MovingVideoError(
                "Output video, cover or metadata already exists; set overwrite=true to replace it."
            )
        if any(
            path.resolve()
            in {spec.source.resolve(), *([spec.overlay.resolve()] if spec.overlay else [])}
            for path in outputs
        ):
            raise MovingVideoError(
                "Output paths must not overwrite the source video or typography overlay."
            )
        spec.output.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{spec.output.stem}-", suffix=".tmp.mp4", dir=spec.output.parent
        )
        os.close(fd)
        temp_video = Path(temp_name)
        temp_cover = temp_video.with_name(temp_video.stem + "-cover.jpg")
        try:
            encode_started = time.perf_counter()
            self._encode(spec, output_duration, crop_meta, temp_video)
            encode_seconds = time.perf_counter() - encode_started
            validation_started = time.perf_counter()
            validation = _validate_output(temp_video, spec, output_duration, self.tools)
            if spec.loop_mode == "repeat":
                validation["loop_junction"] = _measure_loop_junction(
                    temp_video, output_duration, spec.frame_rate, self.tools
                )
            validation_seconds = time.perf_counter() - validation_started
            cover_started = time.perf_counter()
            _extract_cover(temp_video, temp_cover, spec.cover_time_seconds, self.tools)
            cover_seconds = time.perf_counter() - cover_started
            record = {
                "renderer": "reelstudio-moving-background-renderer-v1",
                "source_path": str(spec.source),
                "source_metadata": metadata,
                "source_quality": quality,
                "trim": {
                    "start_seconds": trim_start,
                    "end_seconds": trim_end,
                    "segment_seconds": segment_duration,
                },
                "output_duration_seconds": output_duration,
                "playback_speed": spec.playback_speed,
                "short_source_policy": spec.short_source_policy,
                "loop_mode": spec.loop_mode,
                "loop_warning": (
                    "Hard-cut loop junction; visually review the final-to-first motion transition."
                    if spec.loop_mode == "repeat"
                    else None
                ),
                "crop": crop_meta,
                "grade": spec.grade.__dict__,
                "effects": spec.effects.__dict__,
                "overlay": str(spec.overlay) if spec.overlay else None,
                "audio_policy": "all source audio streams removed",
                "encoding": {
                    "encoder": self.tools.encoder,
                    "preset": spec.preset,
                    "crf": spec.crf,
                    "pixel_format": "yuv420p",
                    "frame_rate": spec.frame_rate,
                },
                "validation": validation,
                "measurements": {
                    "ffprobe_inspection_seconds": round(inspection_seconds, 4),
                    "encoding_seconds": round(encode_seconds, 4),
                    "output_validation_seconds": round(validation_seconds, 4),
                    "cover_extraction_seconds": round(cover_seconds, 4),
                    "total_seconds": round(time.perf_counter() - started, 4),
                    "output_file_bytes": validation["file_size_bytes"],
                    "temporary_files": "temporary output-local file, removed after promotion",
                },
                "financial_expenditure": 0,
            }
            _write_json_atomic(metadata_path, record, spec.overwrite)
            _replace(temp_cover, cover_path, spec.overwrite)
            _replace(temp_video, spec.output, spec.overwrite)
            return {
                "video": str(spec.output),
                "cover": str(cover_path),
                "metadata": str(metadata_path),
                "validation": validation,
                "source_quality": quality,
                "output_duration_seconds": output_duration,
            }
        except Exception:
            temp_video.unlink(missing_ok=True)
            temp_cover.unlink(missing_ok=True)
            raise

    def _encode(
        self, spec: VideoRenderSpec, output_duration: float, crop: dict[str, Any], target: Path
    ) -> None:
        filters = ["setpts=PTS/" + _num(spec.playback_speed)]
        filters.extend(crop["filters"])
        filters.append(f"fps={spec.frame_rate}")
        filters.extend(_color_filters(spec))
        vf = ",".join(filters)
        command = [
            str(self.tools.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
        ]
        if spec.loop_mode == "repeat":
            command += ["-stream_loop", "-1"]
        if spec.trim_start_seconds:
            command += ["-ss", _num(spec.trim_start_seconds)]
        command += ["-i", str(spec.source)]
        if spec.overlay is not None:
            command += [
                "-i",
                str(spec.overlay),
                "-filter_complex",
                f"[0:{spec.stream_index}]{vf}[bg];[1:v]format=rgba[text];[bg][text]overlay=0:0:eof_action=repeat[v]",
                "-map",
                "[v]",
            ]
        else:
            command += ["-map", f"0:{spec.stream_index}", "-vf", vf]
        command += ["-t", _num(output_duration), "-an"]
        command += [
            "-frames:v",
            str(round(output_duration * spec.frame_rate)),
            "-c:v",
            self.tools.encoder,
            "-preset",
            spec.preset,
            "-crf",
            str(spec.crf),
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(spec.frame_rate),
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-movflags",
            "+faststart",
            str(target),
        ]
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(90, output_duration * 45),
        )
        if result.returncode:
            raise MovingVideoError("FFmpeg render failed: " + result.stderr.strip()[-1200:])


def _crop_geometry(stream: dict[str, Any], spec: VideoRenderSpec) -> dict[str, Any]:
    width, height = stream["display_width"], stream["display_height"]
    sar = stream["sample_aspect_ratio"] or 1.0
    if stream["rotation_degrees"] in {90, 270}:
        sar = 1 / sar
    aspect = width * sar / height
    target = spec.width / spec.height
    fw, fh = (target / aspect, 1.0) if aspect > target else (1.0, aspect / target)
    box = spec.crop.crop_box if spec.crop.strategy == "explicit" else (0.0, 0.0, 1.0, 1.0)
    rw, rh = box[2] - box[0], box[3] - box[1]
    if box != (0.0, 0.0, 1.0, 1.0):
        roi_aspect = aspect * rw / rh
        fw, fh = (target / roi_aspect, 1.0) if roi_aspect > target else (1.0, roi_aspect / target)
    fx = fy = 0.5
    if spec.crop.strategy == "focal" and spec.crop.focal_point:
        fx, fy = spec.crop.focal_point
    elif spec.crop.strategy == "anchor":
        anchors = {
            "center": (0.5, 0.5),
            "top": (0.5, 0),
            "bottom": (0.5, 1),
            "left": (0, 0.5),
            "right": (1, 0.5),
            "top_left": (0, 0),
            "top_right": (1, 0),
            "bottom_left": (0, 1),
            "bottom_right": (1, 1),
        }
        fx, fy = anchors[spec.crop.anchor]
    protected_local = []
    for index, (pl, pt, pr, pb) in enumerate(spec.crop.protected_regions):
        local = ((pl - box[0]) / rw, (pt - box[1]) / rh, (pr - box[0]) / rw, (pb - box[1]) / rh)
        if min(local) < -1e-6 or local[2] > 1 + 1e-6 or local[3] > 1 + 1e-6:
            raise MovingVideoError(
                f"Protected region {index} lies outside the selected crop region."
            )
        protected_local.append(local)
    min_x, min_y, max_x, max_y = 0.0, 0.0, 1.0 - fw, 1.0 - fh
    for pl, pt, pr, pb in protected_local:
        min_x, max_x = max(min_x, pr - fw), min(max_x, pl)
        min_y, max_y = max(min_y, pb - fh), min(max_y, pt)
    if min_x > max_x or min_y > max_y:
        raise MovingVideoError("Protected regions cannot all fit in the selected vertical crop.")
    local_left = max(min_x, min(max_x, fx - fw / 2))
    local_top = max(min_y, min(max_y, fy - fh / 2))
    left = box[0] + local_left * rw
    top = box[1] + local_top * rh
    global_fw, global_fh = fw * rw, fh * rh
    warnings: list[str] = []
    if stream["rotation_degrees"] in {90, 270}:
        warnings.append("FFmpeg display-matrix autorotation is relied on before cropping.")
    if stream["average_frame_rate"] != stream["frame_rate"]:
        warnings.append(
            "Variable or differing average/nominal frame rate will be normalized to configured CFR."
        )
    if spec.crop.strategy == "explicit":
        x_origin = _num(local_left / (1 - fw) if fw < 1 else 0.5)
        y_origin = _num(local_top / (1 - fh) if fh < 1 else 0.5)
        crop_filter = (
            f"crop=iw*{_num(box[2] - box[0])}:ih*{_num(box[3] - box[1])}:"
            f"iw*{_num(box[0])}:ih*{_num(box[1])},"
            "scale=w=trunc(iw*sar/2)*2:h=ih,setsar=1,"
            f"scale={spec.width}:{spec.height}:force_original_aspect_ratio=increase:"
            f"force_divisible_by=2,crop={spec.width}:{spec.height}:"
            f"x=(iw-ow)*{x_origin}:y=(ih-oh)*{y_origin}"
        )
    else:
        x_origin = _num(left / (1 - fw) if fw < 1 else 0.5)
        y_origin = _num(top / (1 - fh) if fh < 1 else 0.5)
        crop_filter = (
            "scale=w=trunc(iw*sar/2)*2:h=ih,setsar=1,"
            f"scale={spec.width}:{spec.height}:"
            f"force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"crop={spec.width}:{spec.height}:x=(iw-ow)*{x_origin}:y=(ih-oh)*{y_origin}"
        )
    return {
        "strategy": spec.crop.strategy,
        "normalized_crop_bounds": [
            round(left, 5),
            round(top, 5),
            round(left + global_fw, 5),
            round(top + global_fh, 5),
        ],
        "protected_region_count": len(spec.crop.protected_regions),
        "warnings": warnings,
        "filters": [crop_filter],
    }


def _color_filters(spec: VideoRenderSpec) -> list[str]:
    grade, effects = spec.grade, spec.effects
    filters = []
    if grade != type(grade)() or effects != type(effects)():
        filters.append(
            "eq=brightness="
            f"{_num(grade.brightness - 1)}:"
            f"contrast={_num(grade.contrast)}:saturation={_num(grade.saturation)}:"
            f"gamma={_num(grade.gamma)}"
        )
        if grade.exposure:
            filters.append(f"exposure=exposure={_num(grade.exposure)}")
        if grade.warmth or grade.highlights or grade.shadows:
            shadow = grade.shadows * 0.12
            highlight = grade.highlights * 0.12
            filters.append(
                "colorbalance="
                f"rs={_num(shadow + grade.warmth * 0.12)}:"
                f"gs={_num(shadow * 0.4)}:bs={_num(shadow * 0.2 - grade.warmth * 0.12)}:"
                f"rh={_num(highlight + grade.warmth * 0.08)}:"
                f"gh={_num(highlight * 0.4)}:bh={_num(highlight * 0.2 - grade.warmth * 0.08)}"
            )
        if effects.vignette:
            filters.append(f"vignette=PI/{_num(max(2, 4 / effects.vignette))}")
        if effects.grain:
            filters.append(f"noise=alls={round(effects.grain * 100)}:allf=t+u")
        if effects.softening:
            filters.append(f"gblur=sigma={_num(effects.softening)}")
        if effects.overlay_color and effects.overlay_opacity:
            color = tuple(
                int(effects.overlay_color[index : index + 2], 16) / 255 for index in (1, 3, 5)
            )
            hue, saturation, lightness = colorsys.rgb_to_hls(*color)
            filters.append(
                f"colorize=hue={_num(hue * 360)}:saturation={_num(saturation)}:"
                f"lightness={_num(lightness)}:mix={_num(effects.overlay_opacity)}"
            )
    return filters


def _validate_output(
    path: Path, spec: VideoRenderSpec, duration: float, tools: MediaTools
) -> dict[str, Any]:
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
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45
    )
    if result.returncode:
        raise VideoValidationError(
            "FFprobe rejected rendered video: " + result.stderr.strip()[-800:]
        )
    payload = json.loads(result.stdout)
    videos = [s for s in payload.get("streams", []) if s.get("codec_type") == "video"]
    audios = [s for s in payload.get("streams", []) if s.get("codec_type") == "audio"]
    if len(videos) != 1 or audios:
        raise VideoValidationError(
            "Output must contain exactly one video stream and no audio streams."
        )
    stream = videos[0]
    rate = _fraction(stream.get("avg_frame_rate"))
    actual_duration = _float(payload.get("format", {}).get("duration")) or 0
    frames = int(stream.get("nb_read_frames", stream.get("nb_frames", 0)) or 0)
    if (int(stream.get("width", 0)), int(stream.get("height", 0))) != (spec.width, spec.height):
        raise VideoValidationError("Rendered video dimensions do not match the specification.")
    if (
        abs(actual_duration - duration) > max(0.12, 2 / spec.frame_rate)
        or rate != spec.frame_rate
        or frames != round(duration * spec.frame_rate)
    ):
        raise VideoValidationError(
            "Output timing validation failed: "
            f"duration={actual_duration}, fps={rate}, frames={frames}."
        )
    decode = subprocess.run(
        [str(tools.ffmpeg), "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=max(60, duration * 30),
    )
    if decode.returncode:
        raise VideoValidationError(
            "Rendered video failed a full decode check: " + decode.stderr.strip()[-600:]
        )
    return {
        "valid": True,
        "width": spec.width,
        "height": spec.height,
        "duration_seconds": actual_duration,
        "frame_rate": rate,
        "frame_count": frames,
        "audio_stream_count": 0,
        "file_size_bytes": path.stat().st_size,
        "full_decode": True,
    }


def _extract_cover(video: Path, cover: Path, timestamp: float, tools: MediaTools) -> None:
    result = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            _num(timestamp),
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(cover),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode or not cover.is_file():
        raise MovingVideoError("Cover extraction failed: " + result.stderr.strip()[-500:])
    with Image.open(cover) as image:
        image.verify()


def _measure_loop_junction(
    video: Path, duration: float, frame_rate: int, tools: MediaTools
) -> dict[str, Any]:
    """Report endpoint thumbnail RGB difference; this cannot establish seamless motion."""
    with tempfile.TemporaryDirectory(prefix="reelstudio-loop-") as folder:
        first, last = Path(folder) / "first.png", Path(folder) / "last.png"
        for timestamp, target in ((0.0, first), (max(0, duration - 1 / frame_rate), last)):
            command = [
                str(tools.ffmpeg),
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(video),
                "-ss",
                _num(timestamp),
                "-frames:v",
                "1",
                "-vf",
                "scale=64:-2",
                str(target),
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            if result.returncode or not target.is_file():
                raise VideoValidationError("Could not decode loop endpoint frames for comparison.")
        with Image.open(first) as first_image, Image.open(last) as last_image:
            sample_size = list(first_image.size)
            difference = ImageStat.Stat(
                ImageChops.difference(first_image.convert("RGB"), last_image.convert("RGB"))
            )
        return {
            "mean_absolute_rgb_difference_0_to_255": round(sum(difference.mean) / 3, 3),
            "sample_size": sample_size,
            "interpretation": "numerical endpoint difference only; not a visual seamlessness score",
        }


def _validate_paths(spec: VideoRenderSpec) -> None:
    if not spec.source.is_file():
        raise MovingVideoError(f"Source video does not exist: {spec.source}")
    if spec.overlay is not None and not spec.overlay.is_file():
        raise MovingVideoError(f"Typography overlay does not exist: {spec.overlay}")
    if spec.output.suffix.lower() != ".mp4":
        raise MovingVideoError("Output path must use the .mp4 extension.")


def _rotation(stream: dict[str, Any]) -> int:
    value: Any = stream.get("tags", {}).get("rotate", 0)
    for side in stream.get("side_data_list", []):
        value = side.get("rotation", value)
    try:
        return int(round(float(value))) % 360
    except (TypeError, ValueError):
        return 0


def _unsupported_color_metadata(stream: dict[str, Any]) -> str | None:
    """Refuse known non-BT.709 color spaces until an explicit verified conversion exists."""
    supported = {None, "", "unknown", "bt709"}
    for key in ("color_primaries", "color_transfer", "color_space"):
        value = stream.get(key)
        if value not in supported:
            return (
                f"Unsupported source {key}={value!r}; "
                "verified conversion to BT.709 is not implemented."
            )
    color_range = stream.get("color_range")
    if color_range not in {None, "", "unknown", "tv", "mpeg"}:
        return (
            f"Unsupported source color_range={color_range!r}; "
            "verified conversion to limited BT.709 is not implemented."
        )
    return None


def _fraction(value: Any) -> float | None:
    try:
        if value is None or value in {"0/0", "N/A"}:
            return None
        ratio = str(value)
        if "/" not in ratio and ":" not in ratio:
            return float(ratio)
        separator = "/" if "/" in ratio else ":"
        numerator, denominator = ratio.split(separator, 1)
        divisor = float(denominator)
        return float(numerator) / divisor if divisor else None
    except (ValueError, TypeError, ZeroDivisionError):
        return None


def _float(value: Any) -> float | None:
    try:
        return float(value) if value is not None and value != "N/A" else None
    except (TypeError, ValueError):
        return None


def _num(value: float) -> str:
    return f"{value:.8f}".rstrip("0").rstrip(".") or "0"


def _write_json_atomic(path: Path, value: dict[str, Any], overwrite: bool) -> None:
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    _replace(temporary, path, overwrite)


def _replace(source: Path, target: Path, overwrite: bool) -> None:
    if target.exists() and not overwrite:
        raise MovingVideoError(f"Refusing to overwrite existing output: {target}")
    os.replace(source, target)
