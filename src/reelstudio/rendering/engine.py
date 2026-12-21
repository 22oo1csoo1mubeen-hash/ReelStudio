"""Local photograph-to-Reel pipeline with independent static typography overlays."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image

from reelstudio.rendering.images import (
    ImagePreparationError,
    PreparedPhoto,
    prepare_background_frame,
    prepare_photo,
)
from reelstudio.rendering.spec import ReelRenderSpec
from reelstudio.rendering.tools import MediaToolError, MediaTools, resolve_media_tools
from reelstudio.rendering.validation import VideoValidationError, validate_video


class ReelRenderError(RuntimeError):
    """Raised when photo preparation, video encoding or validation fails."""


class PhotoReelRenderer:
    """Produce local MP4 Reels by composing text after the photo background frame."""

    def __init__(
        self,
        tools: MediaTools | None = None,
        *,
        encoder_preset: str = "veryfast",
        crf: int = 19,
    ) -> None:
        self.tools = tools or resolve_media_tools()
        if encoder_preset not in {"ultrafast", "superfast", "veryfast", "faster", "fast"}:
            raise ValueError("encoder_preset is outside the supported low-resource choices.")
        self.encoder_preset = encoder_preset
        if not 0 <= crf <= 51:
            raise ValueError("crf must be between 0 and 51.")
        self.crf = crf

    def render(self, spec: ReelRenderSpec) -> dict[str, Any]:
        started = time.perf_counter()
        if spec.output.suffix.lower() != ".mp4":
            raise ReelRenderError("Output path must use the .mp4 extension.")
        cover_path = spec.output.with_name(f"{spec.output.stem}-cover.jpg")
        metadata_path = spec.output.with_name(f"{spec.output.stem}.render.json")
        outputs = (spec.output, cover_path, metadata_path)
        if not spec.overwrite and any(path.exists() for path in outputs):
            existing = next(path for path in outputs if path.exists())
            raise ReelRenderError(
                f"Output already exists; pass overwrite=true to replace it: {existing}"
            )
        inputs = {spec.source.resolve()}
        if spec.overlay is not None:
            inputs.add(spec.overlay.resolve())
        collisions = [path for path in outputs if path.resolve() in inputs]
        if collisions:
            raise ReelRenderError(
                "Generated video, cover and metadata paths must not overwrite "
                "the source photo or overlay: " + ", ".join(map(str, collisions))
            )
        spec.output.parent.mkdir(parents=True, exist_ok=True)
        try:
            prepared = prepare_photo(spec)
            overlay = _load_overlay(spec.overlay, spec.width, spec.height)
            descriptor, temp_name = tempfile.mkstemp(
                prefix=f".{spec.output.stem}-", suffix=".tmp.mp4", dir=spec.output.parent
            )
            os.close(descriptor)
            temp_video = Path(temp_name)
            temp_cover = temp_video.with_suffix(".cover.jpg")
            frame_started = time.perf_counter()
            self._encode(spec, prepared, overlay, temp_video, temp_cover)
            encode_seconds = time.perf_counter() - frame_started
            validation = validate_video(temp_video, spec, self.tools)
            if not validation["valid"]:
                raise ReelRenderError("FFprobe validation did not return a valid video.")
            validation["path"] = str(spec.output)
            meta = {
                "renderer": "reelstudio-local-photo-renderer-v1",
                "source_use": spec.source_use,
                "source_provenance": spec.source_provenance,
                "source_path": str(spec.source),
                "source_metadata": _metadata_dict(prepared),
                "crop_rectangle_pixels": list(prepared.crop_rectangle),
                "crop_resolution_pixels": list(prepared.crop_resolution),
                "source_pixels_per_output_pixel": list(prepared.source_pixels_per_output_pixel),
                "effective_motion_resolution_ratio": round(
                    prepared.effective_motion_resolution_ratio, 4
                ),
                "crop_strategy": spec.crop.strategy,
                "protected_region_count": len(spec.crop.protected_regions),
                "canvas": {"width": spec.width, "height": spec.height},
                "duration_seconds": spec.duration_seconds,
                "cover_time_seconds": spec.cover_time_seconds,
                "frame_rate": spec.frame_rate,
                "frame_count": spec.frame_count,
                "motion": spec.motion.__dict__,
                "grade": spec.grade.__dict__,
                "effects": spec.effects.__dict__,
                "overlay": str(spec.overlay) if spec.overlay else None,
                "validation": validation,
                "warnings": list(prepared.metadata.warnings),
                "measurements": {
                    "encode_seconds": round(encode_seconds, 4),
                    "total_seconds": round(time.perf_counter() - started, 4),
                    "input_file_bytes": prepared.metadata.source_file_size,
                    "output_file_bytes": validation["file_size_bytes"],
                    "cover_file_bytes": temp_cover.stat().st_size,
                    "raw_frame_bytes": spec.width * spec.height * 3,
                    "frame_buffer_strategy": "one frame at a time through an FFmpeg pipe",
                    "encoder_preset": self.encoder_preset,
                    "encoder_crf": self.crf,
                },
                "financial_expenditure": 0,
            }
            _atomic_write_json(metadata_path, meta, overwrite=spec.overwrite)
            _move_atomic(temp_cover, cover_path, overwrite=spec.overwrite)
            _move_atomic(temp_video, spec.output, overwrite=spec.overwrite)
            return {
                "video": str(spec.output),
                "cover": str(cover_path),
                "metadata": str(metadata_path),
                "validation": validation,
                "measurements": meta["measurements"],
                "warnings": meta["warnings"],
                "source_use": spec.source_use,
            }
        except (ImagePreparationError, MediaToolError, VideoValidationError) as exc:
            _remove_temp(temp_video if "temp_video" in locals() else None)
            _remove_temp(temp_cover if "temp_cover" in locals() else None)
            raise ReelRenderError(str(exc)) from exc
        except Exception:
            _remove_temp(temp_video if "temp_video" in locals() else None)
            _remove_temp(temp_cover if "temp_cover" in locals() else None)
            raise

    def _encode(
        self,
        spec: ReelRenderSpec,
        prepared: PreparedPhoto,
        overlay: Image.Image | None,
        temp_video: Path,
        temp_cover: Path,
    ) -> None:
        command = [
            str(self.tools.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-video_size",
            f"{spec.width}x{spec.height}",
            "-framerate",
            str(spec.frame_rate),
            "-i",
            "pipe:0",
            "-frames:v",
            str(spec.frame_count),
            "-an",
            "-c:v",
            self.tools.encoder,
            "-preset",
            self.encoder_preset,
            "-crf",
            str(self.crf),
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
            "-movflags",
            "+faststart",
            str(temp_video),
        ]
        cover_frame: Image.Image | None = None
        cover_index = min(spec.frame_count - 1, round(spec.cover_time_seconds * spec.frame_rate))
        process: subprocess.Popen[bytes] | None = None
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert process.stdin is not None
            for frame_index in range(spec.frame_count):
                background = prepare_background_frame(
                    prepared, spec.motion, frame_index, spec.frame_count
                )
                composed = _compose(background, overlay)
                if frame_index == cover_index:
                    cover_frame = composed.copy()
                process.stdin.write(composed.tobytes())
            process.stdin.close()
            stderr = process.stderr.read() if process.stderr else b""
            return_code = process.wait(timeout=max(90, spec.duration_seconds * 30))
            if return_code:
                raise ReelRenderError(
                    "FFmpeg encoding failed: " + stderr.decode("utf-8", errors="replace")[-1500:]
                )
            if not temp_video.is_file() or temp_video.stat().st_size == 0 or cover_frame is None:
                raise ReelRenderError("FFmpeg did not create a non-empty MP4 output.")
            cover_frame.save(temp_cover, format="JPEG", quality=94, optimize=True)
        except (BrokenPipeError, OSError, subprocess.TimeoutExpired) as exc:
            if process is not None:
                process.kill()
                process.wait()
            detail = b""
            if process is not None and process.stderr:
                try:
                    detail = process.stderr.read()
                except OSError:
                    pass
            raise ReelRenderError(
                f"FFmpeg frame streaming failed: {exc}; "
                f"{detail.decode('utf-8', errors='replace')[-1000:]}"
            ) from exc
        finally:
            if process is not None:
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
                if process.poll() is None:
                    process.kill()
                    process.wait()


def _load_overlay(path: Path | None, width: int, height: int) -> Image.Image | None:
    if path is None:
        return None
    if not path.is_file():
        raise ReelRenderError(f"Typography overlay does not exist: {path}")
    try:
        with Image.open(path) as source:
            source.load()
            if source.format != "PNG" or source.mode != "RGBA":
                raise ReelRenderError("Typography overlay must be a transparent RGBA PNG.")
            if source.size != (width, height):
                raise ReelRenderError(
                    f"Typography overlay must be {width}x{height}; "
                    f"got {source.width}x{source.height}."
                )
            return source.copy()
    except OSError as exc:
        raise ReelRenderError(f"Could not read typography overlay: {exc}") from exc


def _compose(background: Image.Image, overlay: Image.Image | None) -> Image.Image:
    if overlay is None:
        return background.convert("RGB")
    return Image.alpha_composite(background.convert("RGBA"), overlay).convert("RGB")


def _metadata_dict(prepared: PreparedPhoto) -> dict[str, Any]:
    metadata = prepared.metadata
    return {
        "format": metadata.format,
        "source_width": metadata.source_width,
        "source_height": metadata.source_height,
        "oriented_width": metadata.oriented_width,
        "oriented_height": metadata.oriented_height,
        "source_file_size": metadata.source_file_size,
        "source_mode": metadata.source_mode,
        "had_transparency": metadata.had_transparency,
        "had_icc_profile": metadata.had_icc_profile,
        "exif_orientation": metadata.exif_orientation,
        "mean_luminance_after_processing": metadata.mean_luminance,
        "mean_rgb_after_processing": metadata.mean_rgb,
    }


def _move_atomic(source: Path, destination: Path, *, overwrite: bool) -> None:
    if destination.exists() and not overwrite:
        raise ReelRenderError(f"Refusing to overwrite existing file: {destination}")
    os.replace(source, destination)


def _atomic_write_json(path: Path, value: dict[str, Any], *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise ReelRenderError(f"Refusing to overwrite existing file: {path}")
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", delete=False, dir=path.parent, suffix=".tmp"
    ) as handle:
        temp_path = Path(handle.name)
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    _move_atomic(temp_path, path, overwrite=overwrite)


def _remove_temp(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
