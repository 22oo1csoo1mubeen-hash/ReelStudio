import math
import re
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from reelstudio.references.database import connect_database
from reelstudio.references.discovery import sha256_file
from reelstudio.references.probe import MediaProbeError, probe_media

_REFERENCE_ID = re.compile(r"^ref_[0-9a-f]{64}$")
_MAX_FRAMES = 12


class FrameExtractionError(RuntimeError):
    """Raised when representative frames cannot be extracted safely."""


@dataclass(frozen=True)
class ExtractedFrame:
    timestamp_ms: int
    relative_path: str
    width: int
    height: int
    cached: bool


@dataclass(frozen=True)
class FrameExtractionResult:
    frames: tuple[ExtractedFrame, ...]
    warnings: tuple[str, ...]


def sample_timestamps(duration_seconds: float, max_frames: int = 5) -> tuple[float, ...]:
    if not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError("Video duration must be greater than zero")
    if max_frames < 1 or max_frames > _MAX_FRAMES:
        raise ValueError(f"max_frames must be between 1 and {_MAX_FRAMES}")
    if max_frames == 1:
        return (round(duration_seconds / 2, 3),)
    if max_frames == 2:
        fractions = (0.25, 0.75)
    elif max_frames == 3:
        fractions = (0.05, 0.5, 0.9)
    elif max_frames == 4:
        fractions = (0.05, 0.35, 0.65, 0.9)
    elif max_frames == 5:
        fractions = (0.05, 0.25, 0.5, 0.75, 0.9)
    else:
        fractions = tuple(0.05 + index * 0.85 / (max_frames - 1) for index in range(max_frames))
    duration_ms = round(duration_seconds * 1000)
    last_sample_ms = max(0, duration_ms - 1)
    timestamps_ms = sorted(
        {min(last_sample_ms, round(duration_seconds * fraction * 1000)) for fraction in fractions}
    )
    return tuple(timestamp_ms / 1000 for timestamp_ms in timestamps_ms)


def extract_video_frames(
    project_root: Path,
    reference_id: str,
    source_path: Path,
    source_sha256: str,
    duration_seconds: float,
    *,
    max_frames: int = 5,
    timeout_seconds: int = 60,
) -> FrameExtractionResult:
    if not _REFERENCE_ID.fullmatch(reference_id):
        raise ValueError("Invalid reference identifier")
    if reference_id != f"ref_{source_sha256}":
        raise ValueError("Reference identifier does not match the source content hash")
    if not source_path.is_file():
        raise FrameExtractionError("Reference video is missing")

    timestamps = sample_timestamps(duration_seconds, max_frames)
    cache_root = project_root / "cache" / "references" / "frames"
    reference_cache = cache_root / reference_id
    reference_cache.mkdir(parents=True, exist_ok=True)
    connection = connect_database(project_root)
    frames: list[ExtractedFrame] = []
    warnings: list[str] = []

    try:
        for timestamp in timestamps:
            timestamp_ms = round(timestamp * 1000)
            cached = _cached_frame(
                connection,
                project_root,
                cache_root,
                reference_id,
                source_sha256,
                timestamp_ms,
            )
            if cached is not None:
                frames.append(cached)
                continue

            destination = reference_cache / f"frame_{timestamp_ms:09d}.jpg"
            try:
                _extract_one(
                    source_path,
                    destination,
                    timestamp,
                    timeout_seconds,
                )
                metadata = probe_media(destination, timeout_seconds=timeout_seconds)
                width = metadata["width"]
                height = metadata["height"]
                if width is None or height is None:
                    raise FrameExtractionError("Extracted frame has no valid dimensions")
            except (FrameExtractionError, MediaProbeError, OSError) as exc:
                destination.unlink(missing_ok=True)
                warnings.append(f"{timestamp:.3f}s: {exc}")
                continue

            relative_path = destination.relative_to(project_root).as_posix()
            frame = ExtractedFrame(
                timestamp_ms=timestamp_ms,
                relative_path=relative_path,
                width=width,
                height=height,
                cached=False,
            )
            _save_frame(
                connection,
                project_root,
                reference_id,
                source_sha256,
                frame,
            )
            frames.append(frame)
    finally:
        connection.close()

    if not frames:
        detail = "; ".join(warnings) or "No frames were produced"
        raise FrameExtractionError(detail)
    return FrameExtractionResult(frames=tuple(frames), warnings=tuple(warnings))


def _extract_one(
    source_path: Path,
    destination: Path,
    timestamp: float,
    timeout_seconds: int,
) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise FrameExtractionError("FFmpeg is required to extract reference frames")
    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-ss",
        f"{timestamp:.3f}",
        "-i",
        str(source_path),
        "-map",
        "0:v:0",
        "-frames:v",
        "1",
        "-vf",
        "scale=320:320:force_original_aspect_ratio=decrease",
        "-q:v",
        "3",
        "-y",
        str(destination),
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
        raise FrameExtractionError(
            f"Frame extraction timed out after {timeout_seconds} seconds"
        ) from exc
    except OSError as exc:
        raise FrameExtractionError(f"Could not start FFmpeg: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or "FFmpeg could not extract the requested frame"
        raise FrameExtractionError(detail[-1000:])
    if not destination.is_file() or destination.stat().st_size == 0:
        raise FrameExtractionError("FFmpeg did not produce a non-empty frame")


def _cached_frame(
    connection: sqlite3.Connection,
    project_root: Path,
    cache_root: Path,
    reference_id: str,
    source_sha256: str,
    timestamp_ms: int,
) -> ExtractedFrame | None:
    row = connection.execute(
        """
        SELECT relative_path, frame_sha256, width, height FROM reference_frames
        WHERE reference_id = ? AND source_sha256 = ? AND timestamp_ms = ?
        """,
        (reference_id, source_sha256, timestamp_ms),
    ).fetchone()
    if row is None:
        return None

    cached_path = (project_root / Path(row["relative_path"])).resolve()
    resolved_cache_root = cache_root.resolve()
    if not cached_path.is_relative_to(resolved_cache_root):
        return None
    if not cached_path.is_file() or cached_path.stat().st_size == 0:
        return None
    try:
        if row["frame_sha256"] is None or sha256_file(cached_path) != row["frame_sha256"]:
            return None
    except OSError:
        return None
    return ExtractedFrame(
        timestamp_ms=timestamp_ms,
        relative_path=row["relative_path"],
        width=row["width"],
        height=row["height"],
        cached=True,
    )


def _save_frame(
    connection: sqlite3.Connection,
    project_root: Path,
    reference_id: str,
    source_sha256: str,
    frame: ExtractedFrame,
) -> None:
    frame_path = project_root / Path(frame.relative_path)
    frame_sha256 = sha256_file(frame_path)
    with connection:
        connection.execute(
            """
            INSERT INTO reference_frames (
                reference_id, source_sha256, timestamp_ms, relative_path, frame_sha256,
                width, height, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reference_id, source_sha256, timestamp_ms) DO UPDATE SET
                relative_path = excluded.relative_path,
                frame_sha256 = excluded.frame_sha256,
                width = excluded.width,
                height = excluded.height,
                created_at = excluded.created_at
            """,
            (
                reference_id,
                source_sha256,
                frame.timestamp_ms,
                frame.relative_path,
                frame_sha256,
                frame.width,
                frame.height,
                datetime.now(UTC).isoformat(timespec="seconds"),
            ),
        )
