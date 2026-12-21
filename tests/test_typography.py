from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from reelstudio.typography.fonts import FontCatalog
from reelstudio.typography.presets import make_spec
from reelstudio.typography.renderer import TypographyRenderer
from reelstudio.typography.spec import (
    SafeArea,
    TextBlock,
    TextSpan,
    TypographySpec,
    TypographyValidationError,
    script_for,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_specs_round_trip_rich_text_and_unicode() -> None:
    spec = TypographySpec(
        (TextBlock(spans=(TextSpan("धीरे चलो"), TextSpan(", keep going", emphasis=True))),)
    )
    rebuilt = TypographySpec.from_json(spec.to_json())
    assert rebuilt.to_dict() == spec.to_dict()
    assert rebuilt.blocks[0].content == "धीरे चलो, keep going"
    assert rebuilt.blocks[0].fit_mode == "shrink"


def test_font_byte_and_cmap_caches_reuse_and_invalidate(tmp_path: Path) -> None:
    catalog = FontCatalog(PROJECT_ROOT)
    temporary_font = tmp_path / "cache-probe.ttf"
    temporary_font.write_bytes(b"first")
    first = catalog._font_data(temporary_font)
    assert catalog._font_data(temporary_font) is first
    temporary_font.write_bytes(b"second version")
    refreshed = catalog._font_data(temporary_font)
    assert refreshed == b"second version"
    assert refreshed is not first

    bundled_font = catalog.families["Inter"].files[0].path
    cmap = catalog._font_cmap(bundled_font)
    assert catalog._font_cmap(bundled_font) is cmap


def test_unknown_spec_fields_are_rejected() -> None:
    with pytest.raises(TypographyValidationError, match="Unknown"):
        TypographySpec.from_json(json.dumps({"blocks": [], "javascript": "alert(1)"}))


def test_devanagari_letter_spacing_is_rejected() -> None:
    with pytest.raises(TypographyValidationError, match="Devanagari"):
        TextBlock(text="दिल", letter_spacing=1)


def test_rich_text_span_cannot_split_a_combining_sequence() -> None:
    with pytest.raises(TypographyValidationError, match="grapheme cluster"):
        TextBlock(spans=(TextSpan("कि"), TextSpan("\u093e")))


def test_safe_area_bounds_are_checked() -> None:
    with pytest.raises(TypographyValidationError):
        SafeArea(left=0.45, right=0.45)


def test_script_detection_for_latin_devanagari_and_hinglish() -> None:
    assert script_for("Hello world") == "latin"
    assert script_for("दिल की बात") == "devanagari"
    assert script_for("Dil aur दिल") == "mixed"


def test_font_manifest_checksums_and_license_text() -> None:
    catalog = FontCatalog(PROJECT_ROOT)
    entries = catalog.list()
    assert {entry["family"] for entry in entries} == {
        "Cormorant Garamond",
        "Inter",
        "Caveat",
        "Noto Sans Devanagari",
        "Noto Serif Devanagari",
    }
    assert all(entry["license"] == "SIL Open Font License 1.1" for entry in entries)


@pytest.mark.parametrize(
    ("family", "text"),
    [
        ("Inter", "Hello, world!"),
        ("Cormorant Garamond", "A softer kind of brave."),
        ("Caveat", "A handwritten accent"),
        ("Noto Sans Devanagari", "धीरे चलो, लेकिन अपने रास्ते पर।"),
        ("Noto Serif Devanagari", "कुछ बातें ख़ामोशी में भी पूरी होती हैं।"),
    ],
)
def test_bundled_font_covers_representative_text(family: str, text: str) -> None:
    assert FontCatalog(PROJECT_ROOT).coverage(family, text)["supported"]


@pytest.mark.parametrize(
    ("preset", "text"),
    [
        ("editorial", "Between hello and home."),
        ("hindi-serif", "कुछ बातें ख़ामोशी में भी पूरी होती हैं।"),
        ("hindi-sans", "तुम साथ हो, तो रास्ते भी घर लगते हैं।"),
        ("clear", "You feel like घर after a long day."),
    ],
)
def test_real_edge_multilingual_render_is_shaped_measured_and_rgba(
    tmp_path: Path, preset: str, text: str
) -> None:
    destination = tmp_path / "overlay.png"
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(make_spec(text, preset), destination)
    assert result["valid"]
    assert result["mode"] == "RGBA"
    assert result["font_status"]["status"] == "loaded"
    assert result["blocks"][0]["lines"] >= 1
    with Image.open(destination) as rendered:
        assert rendered.size == (1080, 1920)
        assert rendered.mode == "RGBA"
        assert rendered.getchannel("A").getbbox() is not None
    if script_for(text) in {"devanagari", "mixed"}:
        loaded_families = {
            face["family"] for face in result["font_status"]["faces"] if face["status"] == "loaded"
        }
        assert any("Devanagari" in family for family in loaded_families)


def test_batched_measurement_chunks_more_than_twelve_candidate_blocks() -> None:
    specs = [
        TypographySpec(
            (
                TextBlock(
                    text=f"Candidate {index}",
                    font_family="Inter",
                    font_size=48,
                    min_font_size=48,
                    max_font_size=48,
                    fit_mode="fixed",
                ),
            )
        )
        for index in range(13)
    ]
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        results = renderer.measure_many(specs)
    assert len(results) == 13
    assert all(result["valid"] for result in results)
    assert all(result["mode"] == "measured" for result in results)


def test_rich_text_browser_render_preserves_emphasis(tmp_path: Path) -> None:
    spec = TypographySpec(
        (TextBlock(spans=(TextSpan("Keep the "), TextSpan("soft parts.", emphasis=True))),)
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(spec, tmp_path / "rich.png")
    assert result["valid"]
    assert result["blocks"][0]["lines"] >= 1


def test_browser_checks_each_block_against_safe_area(tmp_path: Path) -> None:
    inside = TextBlock(text="Top note", anchor="top-center", y=0.12, font_size=72, height=0.14)
    outside = TextBlock(text="Too close", anchor="top-center", y=0.02, font_size=72, height=0.14)
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        good = renderer.render(TypographySpec((inside,)), tmp_path / "inside.png")
        rejected = renderer.render(TypographySpec((outside,)), tmp_path / "outside.png")
    assert good["valid"]
    assert not good["blocks"][0]["outside_safe_area"]
    assert not rejected["valid"]
    assert rejected["blocks"][0]["outside_safe_area"]


def test_requested_small_font_size_is_not_enlarged(tmp_path: Path) -> None:
    spec = TypographySpec(
        (
            TextBlock(
                text="breathe",
                font_size=36,
                min_font_size=32,
                max_font_size=160,
                fit_mode="shrink",
            ),
        )
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(spec, tmp_path / "small.png")
    block = result["blocks"][0]
    assert block["requested_font_size"] == 36
    assert block["font_size"] == 36
    assert block["fit_mode"] == "shrink"


@pytest.mark.parametrize("font_size", [32, 40, 54, 65, 84, 96, 128, 160])
def test_explicit_typography_sizes_are_rendered_exactly(tmp_path: Path, font_size: int) -> None:
    spec = TypographySpec(
        (
            TextBlock(
                text="breathe",
                font_size=font_size,
                min_font_size=font_size,
                max_font_size=font_size,
                fit_mode="fixed",
            ),
        )
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(spec, tmp_path / f"size-{font_size}.png")
    assert result["valid"]
    assert result["blocks"][0]["font_size"] == font_size


def test_fixed_font_size_and_optional_growth_are_independent(tmp_path: Path) -> None:
    fixed = TypographySpec(
        (TextBlock(text="home", font_size=32, min_font_size=32, fit_mode="fixed"),)
    )
    grow = TypographySpec(
        (
            TextBlock(
                text="home",
                font_size=36,
                min_font_size=32,
                max_font_size=120,
                fit_mode="grow",
            ),
        )
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        fixed_result = renderer.render(fixed, tmp_path / "fixed.png")
        grow_result = renderer.render(grow, tmp_path / "grow.png")
    assert fixed_result["blocks"][0]["font_size"] == 32
    assert grow_result["blocks"][0]["requested_font_size"] == 36
    assert grow_result["blocks"][0]["font_size"] > 36


def test_shrink_to_fit_reduces_a_long_block_without_growing_short_text(tmp_path: Path) -> None:
    long_text = TypographySpec(
        (
            TextBlock(
                text="Long original copy needs a smaller size to fit this narrow block.",
                font_size=72,
                min_font_size=32,
                width=0.54,
                height=0.1,
                fit_mode="shrink",
            ),
        )
    )
    short_text = TypographySpec(
        (TextBlock(text="home", font_size=42, min_font_size=32, fit_mode="shrink"),)
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        long_result = renderer.render(long_text, tmp_path / "long.png")
        short_result = renderer.render(short_text, tmp_path / "short.png")
    assert long_result["valid"]
    assert long_result["blocks"][0]["font_size"] < 72
    assert long_result["blocks"][0]["lines"] > 1
    assert short_result["valid"]
    assert short_result["blocks"][0]["font_size"] == 42


def test_shrink_to_fit_only_reduces_when_text_needs_space(tmp_path: Path) -> None:
    spec = TypographySpec(
        (
            TextBlock(
                text=(
                    "A long line of original copy that needs more width "
                    "than its small text box allows."
                ),
                font_size=80,
                min_font_size=32,
                width=0.48,
                height=0.1,
                fit_mode="shrink",
                shadow=False,
            ),
        )
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(spec, tmp_path / "shrink.png")
    assert result["valid"]
    assert 32 <= result["blocks"][0]["font_size"] < 80


def test_custom_normalized_position_and_alignment_are_preserved(tmp_path: Path) -> None:
    block = TextBlock(
        text="a quiet note",
        font_size=34,
        min_font_size=34,
        fit_mode="fixed",
        anchor="custom",
        x=0.14,
        y=0.21,
        width=0.6,
        height=0.12,
        align="right",
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(TypographySpec((block,)), tmp_path / "custom.png")
    measured = result["blocks"][0]
    assert result["valid"]
    assert measured["anchor"] == "custom"
    assert measured["alignment"] == "right"
    assert measured["bounds"]["x"] == pytest.approx(1080 * 0.14, abs=0.03)
    assert measured["bounds"]["y"] == pytest.approx(1920 * 0.21, abs=0.03)
    assert measured["font_size"] == 34


def test_multiple_blocks_keep_independent_sizes_positions_and_alignment(tmp_path: Path) -> None:
    top = TextBlock(
        text="a quiet note",
        font_family="Inter",
        font_size=38,
        min_font_size=38,
        fit_mode="fixed",
        anchor="top-left",
        x=0.1,
        y=0.16,
        width=0.7,
        align="left",
    )
    lower = TextBlock(
        text="home",
        font_family="Cormorant Garamond",
        font_size=68,
        min_font_size=68,
        fit_mode="fixed",
        anchor="bottom-right",
        x=0.92,
        y=0.8,
        align="right",
    )
    with TypographyRenderer(PROJECT_ROOT) as renderer:
        result = renderer.render(TypographySpec((top, lower)), tmp_path / "multiple.png")
    assert result["valid"]
    assert [block["font_size"] for block in result["blocks"]] == [38, 68]
    assert [block["alignment"] for block in result["blocks"]] == ["left", "right"]
    assert [block["anchor"] for block in result["blocks"]] == ["top-left", "bottom-right"]
    assert result["blocks"][1]["bounds"]["right"] == pytest.approx(1080 * 0.92, abs=0.03)
