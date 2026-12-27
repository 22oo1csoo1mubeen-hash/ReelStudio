from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from reelstudio.composition.spec import CompositionSpec, CompositionSpecError
from reelstudio.direction.engine import (
    CreativeDirectionEngine,
    _asset_relevance,
    _direction_from_asset,
    _target_typography_size,
)
from reelstudio.direction.models import (
    BackgroundDirection,
    ContentDirection,
    CreativeBrief,
    DirectionError,
    PlaybackDirection,
    ReferenceGuidance,
    TypographyDirection,
    _natural_lines,
    composition_request,
)


def _brief(mode: str = "static_photo") -> CreativeBrief:
    is_video = mode == "moving_footage"
    return CreativeBrief(
        brief_id="unit-brief",
        schema_version=1,
        created_at="2026-12-23T00:00:00+00:00",
        content=ContentDirection(
            candidate_id="synthetic-candidate",
            display_text="A line with exact punctuation.",
            language="English",
            script="Latin",
            category="friendship",
            emotional_tone="warm",
            writing_format="one-liner",
            creative_intent="Synthetic test of renderer handoff.",
            audience_context="test",
            reading_time_seconds=3,
            word_count=5,
        ),
        creative_intent="Keep the thought intact.",
        emotional_visual_direction="natural connection",
        reference_guidance=ReferenceGuidance("insufficient_evidence"),
        background=BackgroundDirection(
            mode=mode,
            desired_subject="synthetic scene",
            atmosphere="natural",
            search_concepts=("synthetic",),
            asset_id="synthetic-asset",
            provider="synthetic_test",
            source_path="synthetic.mp4" if is_video else "synthetic.jpg",
            source_page="https://example.invalid/synthetic",
            creator="Fixture",
            license_name="Synthetic test fixture",
            license_url="https://example.invalid/license",
            dimensions=(1080, 1920),
            source_duration_seconds=8 if is_video else None,
            relevance_score=0.5,
            selection_reason="Synthetic fixture.",
            evaluation_only=True,
            production_eligible=False,
        ),
        typography=TypographyDirection(
            style="serif",
            font_family="Cormorant Garamond",
            target_size_px=64,
            minimum_size_px=40,
            maximum_size_px=92,
            alignment="center",
            font_weight=600,
            italic=False,
            line_height=1.24,
            preferred_anchor="auto",
            line_breaking="Measured natural breaks.",
            text_color_preference="warm white",
            contrast_treatment="subtle as needed",
            composition_aesthetic="balanced",
        ),
        playback=PlaybackDirection(
            duration_seconds=5,
            trim_start_seconds=0,
            trim_end_seconds=5 if is_video else None,
            playback_speed=1,
            photo_motion="zoom_in" if mode == "animated_photo" else "static",
            motion_start_scale=1,
            motion_end_scale=1.05,
        ),
        visual_treatment={},
        validation={"synthetic": True},
        warnings=("Evaluation-only test fixture.",),
        overrides={},
        decision_method="synthetic test",
        model_used=None,
        evaluation_mode=True,
    )


def test_long_hindi_typography_target_stays_inside_minimum_bound() -> None:
    assert _target_typography_size("Hindi", "heartbreak", 140) == 48
    assert _target_typography_size("English", "heartbreak", 140) == 50
    assert _target_typography_size("Hindi", "shayari", 100) == 62


def test_background_provenance_includes_hash_without_granting_authorization(
    tmp_path: Path,
) -> None:
    from hashlib import sha256

    source = tmp_path / "fixture.jpg"
    Image.new("RGB", (1080, 1920), "navy").save(source)
    asset = SimpleNamespace(
        asset_id="fixture-photo",
        file_path=str(source),
        media_kind="photo",
        width=1080,
        height=1920,
        creative_concept="synthetic test",
        title="synthetic test",
        query="synthetic test",
        emotional_tone="neutral",
        tags=("synthetic",),
        provider="fixture",
        listing_url="https://example.invalid/source",
        creator="Test creator",
        license_name="Test license",
        license_url="https://example.invalid/license",
        duration_seconds=None,
        review_status="downloaded",
        production_eligible=False,
        warnings=("test restriction",),
    )
    brief = _direction_from_asset(asset, "static_photo", 0.5)
    assert brief.asset_sha256 == sha256(source.read_bytes()).hexdigest()
    assert brief.authorization_status == "not_authorized_pending_owner_acceptance"
    assert brief.production_eligible is False
    assert brief.usage_restrictions == ("test restriction",)


def test_brief_round_trip_preserves_exact_multilingual_text() -> None:
    brief = _brief()
    decoded = CreativeBrief.from_json(brief.to_json())
    assert decoded.content.display_text == "A line with exact punctuation."
    assert decoded.evaluation_mode is True
    assert decoded.model_used is None


def test_evaluation_background_cannot_be_marked_production_eligible() -> None:
    with pytest.raises(DirectionError, match="cannot be production eligible"):
        BackgroundDirection(
            mode="static_photo",
            desired_subject="scene",
            atmosphere="natural",
            search_concepts=(),
            asset_id="private",
            provider="fixture",
            source_path="photo.jpg",
            source_page="https://example.invalid",
            creator="fixture",
            license_name="test",
            license_url="https://example.invalid/license",
            dimensions=(1080, 1920),
            source_duration_seconds=None,
            relevance_score=0.5,
            selection_reason="test",
            evaluation_only=True,
            production_eligible=True,
        )


@pytest.mark.parametrize(
    ("mode", "background_type", "motion"),
    [
        ("static_photo", "photo", "static"),
        ("animated_photo", "photo", "zoom_in"),
        ("moving_footage", "video", "static"),
    ],
)
def test_brief_handoff_maps_modes_without_altering_text(
    tmp_path: Path, mode: str, background_type: str, motion: str
) -> None:
    request = composition_request(_brief(mode), tmp_path / "out.mp4")
    assert request.background_type == background_type
    assert request.motion.mode == motion
    assert request.text == "A line with exact punctuation."
    assert request.width == 1080 and request.height == 1920


def test_human_overrides_are_validated_and_recorded(tmp_path: Path) -> None:
    engine = CreativeDirectionEngine(tmp_path)
    changed = engine.apply_overrides(
        _brief(), {"alignment": "left", "target_size_px": 70, "duration_seconds": 6}
    )
    assert changed.typography.alignment == "left"
    assert changed.typography.target_size_px == 70
    assert changed.playback.duration_seconds == 6
    assert changed.overrides["alignment"] == "left"
    with pytest.raises(DirectionError, match="Unsupported creative overrides"):
        engine.apply_overrides(_brief(), {"automatic_subject_detection": True})


def test_create_brief_records_only_supported_aggregate_knowledge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import reelstudio.direction.engine as direction_module

    engine = CreativeDirectionEngine(tmp_path)
    candidate = {
        "candidate_id": "synthetic-candidate",
        "record_status": "usable",
        "validation_status": "usable",
        "display_text": "A saved synthetic line.",
        "language": "English",
        "script": "Latin",
        "primary_category": "heartbreak",
        "emotional_tone": "melancholic",
        "format": "one-liner",
        "creative_intent": "Make a simple emotional point.",
        "audience_hint": "test readers",
        "reading_time_seconds": 3,
    }
    engine.content.get_candidate = lambda candidate_id: candidate
    background = _brief().background
    engine._select_background = lambda *args, **kwargs: (  # type: ignore[method-assign]
        "static_photo",
        background,
        0.5,
        "Synthetic tested choice.",
    )
    monkeypatch.setattr(
        direction_module,
        "query_knowledge",
        lambda *args, **kwargs: {
            "results": [
                {
                    "profile": {
                        "support_count": 12,
                        "signature": [
                            {
                                "dimension": "emotion",
                                "attribute": "mood",
                                "value": "melancholic",
                            }
                        ],
                        "shared_features": [
                            {
                                "dimension": "typography",
                                "attribute": "font_category",
                                "value": "serif",
                                "support_count": 8,
                            },
                            {
                                "dimension": "typography",
                                "attribute": "placement",
                                "value": "low-support",
                                "support_count": 2,
                            },
                        ],
                    }
                }
            ]
        },
    )
    brief = engine.create_brief("synthetic-candidate", evaluation_mode=True)
    assert brief.reference_guidance.status == "matched"
    assert brief.reference_guidance.support_count == 12
    assert len(brief.reference_guidance.traits) == 2
    assert all("reference" not in trait.casefold() for trait in brief.reference_guidance.traits)
    assert brief.content.display_text == candidate["display_text"]
    assert brief.reference_guidance.retrieval


def test_rejected_candidate_is_blocked_before_direction(tmp_path: Path) -> None:
    engine = CreativeDirectionEngine(tmp_path)
    engine.content.get_candidate = lambda candidate_id: {
        "candidate_id": candidate_id,
        "record_status": "rejected",
        "validation_status": "rejected",
        "display_text": "Rejected sample",
    }
    with pytest.raises(DirectionError, match="Rejected or unvalidated"):
        engine.create_brief("rejected", evaluation_mode=True)


def test_no_suitable_local_background_returns_clear_failure(tmp_path: Path) -> None:
    engine = CreativeDirectionEngine(tmp_path)
    engine._local_assets = lambda: []  # type: ignore[method-assign]
    mode, asset, score, reason = engine._select_background(
        {"primary_category": "heartbreak", "language": "English"}, None, None
    )
    assert mode == "static_photo"
    assert asset is None and score == 0
    assert reason == "No local eligible match."


def test_composition_keeps_size_adaptive_and_uses_renderer_contrast_logic(tmp_path: Path) -> None:
    brief = replace(
        _brief(),
        visual_treatment={
            "grade": {"warmth": 0.1, "saturation": 0.94},
            "effects": {"vignette": 0.04},
        },
    )
    request = composition_request(brief, tmp_path / "out.mp4")
    assert request.font_size is None
    assert request.preferred_font_size == 64
    assert request.font_weight == 600
    assert request.color is None
    assert request.alignment == "center"
    assert request.contrast_margin == 0.05
    assert request.safe_area.top == 0.08
    assert request.safe_area.bottom == 0.14
    assert request.grade.warmth == 0.1
    assert request.grade.saturation == 0.94
    assert request.effects.vignette == 0.04
    automatic = replace(_brief(), typography=replace(_brief().typography, alignment="auto"))
    assert composition_request(automatic, tmp_path / "auto.mp4").alignment is None


def test_targeted_contrast_revision_reaches_renderer_without_changing_type_size(
    tmp_path: Path,
) -> None:
    brief = replace(_brief(), visual_treatment={"contrast_margin": 0.15})
    request = composition_request(brief, tmp_path / "contrast-revision.mp4")
    assert request.contrast_margin == 0.15
    assert request.preferred_font_size == brief.typography.target_size_px


def test_composition_spec_validates_adaptive_typography_and_contrast_margin(tmp_path: Path) -> None:
    request = composition_request(_brief(), tmp_path / "out.mp4")
    with pytest.raises(CompositionSpecError, match="font_weight"):
        CompositionSpec(**{**request.__dict__, "font_weight": 950})
    with pytest.raises(CompositionSpecError, match="contrast_margin"):
        CompositionSpec(**{**request.__dict__, "contrast_margin": 1.2})


def test_natural_line_breaks_preserve_every_word_and_existing_poetry_lines() -> None:
    source = " ".join(
        ["Words stay in their original order while a long caption gets shorter lines."] * 3
    )
    wrapped = _natural_lines(source)
    assert "\n" in wrapped
    assert wrapped.replace("\n", " ") == source
    assert _natural_lines("line one\nline two") == "line one\nline two"


def test_ordinary_reel_copy_is_left_for_measured_renderer_line_breaking() -> None:
    source = (
        "A natural sentence stays together until the renderer measures its actual font and width."
    )
    assert _natural_lines(source) == source


def test_metadata_match_does_not_treat_search_query_as_visual_subject_evidence() -> None:
    candidate = {
        "primary_category": "friendship",
        "emotional_tone": "affectionate",
        "creative_intent": "A close friend supports you.",
        "display_text": "A friend you can count on.",
    }
    misleading = SimpleNamespace(
        category="",
        emotional_tone="",
        title="",
        tags=("dog", "pet", "friend", "river"),
        query="friends laughing together",
        creative_concept="friendship search request",
        suitability_score=0.99,
    )
    score, matched = _asset_relevance(candidate, misleading)
    assert not matched
    assert score < 0.2


def test_provider_friend_tags_support_friendship_match() -> None:
    candidate = {
        "primary_category": "friendship",
        "emotional_tone": "warm",
        "creative_intent": "Friends share a candid moment.",
        "display_text": "Friendship stays close.",
    }
    asset = SimpleNamespace(
        category="",
        emotional_tone="",
        title="",
        tags=("friends", "school", "laughing", "friendship"),
        query="friends laughing together",
        creative_concept="friendship",
        suitability_score=0.6,
    )
    score, matched = _asset_relevance(candidate, asset)
    assert matched
    assert score >= 0.6


def test_reused_asset_is_excluded_from_sequential_gallery_selection() -> None:
    engine = CreativeDirectionEngine(Path("."))
    candidate = {"primary_category": "heartbreak"}
    repeated = SimpleNamespace(asset_id="new-id-same-file", sha256="a" * 64)
    engine._local_assets = lambda: [repeated]  # type: ignore[method-assign]
    mode, asset, score, reason = engine._select_background(
        candidate,
        None,
        None,
        exclude_asset_ids={"already-used"},
        exclude_asset_hashes={"a" * 64},
    )
    assert mode == "static_photo"
    assert asset is None and score == 0
    assert reason == "No local eligible match."


def test_static_video_validation_tolerates_low_amplitude_h264_reconstruction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import reelstudio.rendering.validation as validation

    base = np.zeros((64, 64, 3), dtype=np.uint8) + 100
    encoded_variation = base.copy()
    encoded_variation[:7, :, :] += 5
    frames = [Image.fromarray(base), Image.fromarray(base), Image.fromarray(encoded_variation)]
    monkeypatch.setattr(validation, "decode_frame", lambda *args: frames.pop(0))
    spec = SimpleNamespace(frame_count=30, frame_rate=30, motion=SimpleNamespace(mode="static"))
    result = validation.validate_motion(Path("synthetic.mp4"), spec, SimpleNamespace())
    assert result["visually_static_within_tolerance"] is True
    assert result["frame_differences"][1]["mean_absolute_difference"] < 1.5
    assert result["frame_differences"][1]["fraction_pixels_changed_over_3"] > 0.01


def test_static_video_validation_still_rejects_visible_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import reelstudio.rendering.validation as validation
    from reelstudio.rendering.validation import VideoValidationError

    base = np.zeros((64, 64, 3), dtype=np.uint8) + 100
    changed = np.zeros((64, 64, 3), dtype=np.uint8) + 130
    frames = [Image.fromarray(base), Image.fromarray(base), Image.fromarray(changed)]
    monkeypatch.setattr(validation, "decode_frame", lambda *args: frames.pop(0))
    spec = SimpleNamespace(frame_count=30, frame_rate=30, motion=SimpleNamespace(mode="static"))
    with pytest.raises(VideoValidationError, match="Static mode"):
        validation.validate_motion(Path("synthetic.mp4"), spec, SimpleNamespace())
