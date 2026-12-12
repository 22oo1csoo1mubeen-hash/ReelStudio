from pathlib import Path

import pytest

from reelstudio.references.visual import (
    ImageAnalysisError,
    analyze_frame_sequence,
    analyze_image,
)


def test_image_analysis_reports_measured_visual_properties_only(
    tmp_path: Path, synthetic_png
) -> None:
    image = tmp_path / "synthetic.png"
    synthetic_png(image)

    analysis = analyze_image(image)

    assert analysis["width"] == 3
    assert analysis["height"] == 2
    assert analysis["orientation"] == "landscape"
    assert analysis["format"] == "PNG"
    assert analysis["sample_size"] == {"width": 3, "height": 2}
    assert len(analysis["measurements"]["regions"]) == 9
    assert analysis["measurements"]["dominant_colours"]
    assert analysis["measurement_method"]["region_grid"] == "3x3"
    assert "emotion" not in analysis
    assert analysis["interpretation_limits"]


def test_image_analysis_records_transparency(tmp_path: Path) -> None:
    from PIL import Image

    image = tmp_path / "transparent.png"
    Image.new("RGBA", (8, 8), (20, 40, 60, 120)).save(image)

    analysis = analyze_image(image)

    assert analysis["colour_mode"] == "RGBA"
    assert analysis["has_transparency"] is True


def test_corrupt_image_fails_with_explicit_error(tmp_path: Path) -> None:
    image = tmp_path / "broken.png"
    image.write_bytes(b"not an image")

    with pytest.raises(ImageAnalysisError, match="Could not decode image"):
        analyze_image(image)


def test_temporal_analysis_is_uncertain_and_does_not_infer_scenes(
    tmp_path: Path, synthetic_png
) -> None:
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    synthetic_png(first)
    synthetic_png(second)

    static = analyze_frame_sequence((first, second))
    one_frame = analyze_frame_sequence((first,))

    assert static["classification"] == "near_static_visual_change"
    assert static["confidence"] == "low"
    assert "scene cuts" in " ".join(static["limitations"])
    assert one_frame["classification"] == "unknown"
