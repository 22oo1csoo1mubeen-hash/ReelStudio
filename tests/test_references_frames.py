import math
import shutil
import subprocess
from pathlib import Path

import pytest

from reelstudio.references.discovery import sha256_file
from reelstudio.references.frames import extract_video_frames, sample_timestamps
from reelstudio.references.service import scan_references


def test_sample_timestamps_cover_early_middle_and_late() -> None:
    timestamps = sample_timestamps(10, max_frames=5)

    assert timestamps[0] == 0.5
    assert timestamps[2] == 5.0
    assert timestamps[-1] == 9.0
    assert tuple(sorted(set(timestamps))) == timestamps


@pytest.mark.parametrize("duration", [0, -1, math.inf, math.nan])
def test_sample_timestamps_reject_invalid_durations(duration: float) -> None:
    with pytest.raises(ValueError, match="duration"):
        sample_timestamps(duration)


def test_sample_timestamps_deduplicate_submillisecond_durations() -> None:
    timestamps = sample_timestamps(0.0005, max_frames=5)

    assert timestamps == (0.0,)


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg and FFprobe are required for video-frame tests",
)
def test_video_frames_are_extracted_cached_and_integrity_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = tmp_path / "references" / "videos" / "नाम with spaces.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    command = [
        shutil.which("ffmpeg") or "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        "color=c=navy:s=64x96:r=10:d=1",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-threads",
        "1",
        "-pix_fmt",
        "yuv420p",
        "-y",
        str(video),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=30)
    scan_references(tmp_path)
    reference_id = f"ref_{sha256_file(video)}"

    first = extract_video_frames(
        tmp_path, reference_id, video, sha256_file(video), 1.0, max_frames=3
    )

    assert len(first.frames) == 3
    assert all(not frame.cached for frame in first.frames)
    assert all(frame.width <= 320 and frame.height <= 320 for frame in first.frames)
    assert all((tmp_path / frame.relative_path).is_file() for frame in first.frames)

    def unexpected_process(*_args, **_kwargs):
        raise AssertionError("valid cached frames must not be re-extracted")

    monkeypatch.setattr("reelstudio.references.frames.subprocess.run", unexpected_process)
    cached = extract_video_frames(
        tmp_path, reference_id, video, sha256_file(video), 1.0, max_frames=3
    )

    assert all(frame.cached for frame in cached.frames)

    monkeypatch.undo()
    corrupted = tmp_path / cached.frames[0].relative_path
    corrupted.write_bytes(b"corrupted cache")
    repaired = extract_video_frames(
        tmp_path, reference_id, video, sha256_file(video), 1.0, max_frames=3
    )

    assert repaired.frames[0].cached is False
    assert repaired.frames[0].width > 0
