import shutil
import subprocess
from pathlib import Path

import pytest

from reelstudio.references.analysis import analyze_references
from reelstudio.references.annotations import (
    AnnotationValidationError,
    annotate_reference,
    validate_annotations,
)
from reelstudio.references.discovery import sha256_file
from reelstudio.references.service import get_reference, scan_references


def test_image_analysis_persists_results_and_skips_unchanged_sources(
    tmp_path: Path, synthetic_png
) -> None:
    image = tmp_path / "references" / "images" / "sample.png"
    synthetic_png(image)

    first = analyze_references(tmp_path)
    reference_id = f"ref_{sha256_file(image)}"
    record = get_reference(tmp_path, reference_id)
    second = analyze_references(tmp_path)

    assert first.attempted_count == 1
    assert first.completed_count == 1
    assert first.failed_count == 0
    assert record["analysis"]["visual_status"] == "complete"
    assert record["analysis"]["motion_status"] == "not_applicable"
    assert record["analysis"]["semantic_status"] == "pending"
    assert record["analysis"]["visual"]["width"] == 3
    assert record["analysis"]["provenance"]["external_services_used"] is False
    assert second.attempted_count == 0
    assert second.skipped_count == 1


def test_manual_annotations_survive_forced_analysis(tmp_path: Path, synthetic_png) -> None:
    image = tmp_path / "references" / "images" / "sample.png"
    synthetic_png(image)
    scan_references(tmp_path)
    reference_id = f"ref_{sha256_file(image)}"

    annotation = annotate_reference(
        tmp_path,
        reference_id,
        {"category": "poetry", "visible_text": "Sample text", "tags": ["test"]},
    )
    analyzed = analyze_references(tmp_path, force=True)
    record = get_reference(tmp_path, reference_id)

    assert analyzed.completed_count == 1
    assert annotation["values"]["category"] == "poetry"
    assert record["annotations"] == annotation["values"]
    assert record["annotation_provenance"]["category"]["source"] == "manual"
    assert record["analysis"]["semantic_status"] == "manual_partial"


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"unexpected": "value"}, "Unsupported annotation fields"),
        ({"emotional_intensity": float("nan")}, "number from 0 to 1"),
        ({"typography": {"weight": float("inf")}}, "not valid JSON"),
    ],
)
def test_annotation_validation_rejects_unknown_or_invalid_values(
    values: dict[str, object], message: str
) -> None:
    with pytest.raises(AnnotationValidationError, match=message):
        validate_annotations(values)


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg and FFprobe are required for video analysis tests",
)
def test_video_analysis_uses_cached_frames_and_low_confidence_motion(
    tmp_path: Path,
) -> None:
    video = tmp_path / "references" / "videos" / "sample.mp4"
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

    result = analyze_references(tmp_path, max_frames=3)
    record = get_reference(tmp_path, f"ref_{sha256_file(video)}")

    assert result.completed_count == 1
    assert result.failed_count == 0
    assert record["analysis"]["visual"]["frame_count"] == 3
    assert record["analysis"]["motion"]["classification"] == "near_static_visual_change"
    assert record["analysis"]["motion"]["confidence"] == "low"
    assert all(
        (tmp_path / frame["cache_path"]).is_file()
        for frame in record["analysis"]["visual"]["frames"]
    )
