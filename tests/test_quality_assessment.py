"""Quality checks must keep evidence gaps and production gates explicit."""

import json
import subprocess
from pathlib import Path

import pytest

from reelstudio.originality.engine import OriginalityEngine
from reelstudio.originality.models import ContentFingerprint, CreativeFingerprint
from reelstudio.quality.engine import QualityEngine
from reelstudio.quality.evidence import (
    EvidenceAssociationError,
    build_evidence,
    verify_evidence_manifest,
)
from reelstudio.quality.models import AssessmentInput
from reelstudio.quality.store import QualityStore
from reelstudio.rendering.tools import MediaTools, resolve_media_tools


def test_pre_render_rejects_non_latin_and_separates_production_gate() -> None:
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            candidate_id="fixture",
            text="अब तुम्हें याद करता हूँ",
            language="Hindi",
            background_eligible=True,
        )
    )
    script = next(check for check in assessment.checks if check.check_id == "content.script")
    assert script.status == "fail"
    assert assessment.creative_quality_status == "fail"
    assert assessment.production_eligibility_status == "review_required"
    assert assessment.technical_validity_status == "not_assessed"
    assert "background provenance" in assessment.missing_evidence


def test_pre_render_flags_reading_time_and_contrast() -> None:
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            candidate_id="fixture",
            text="A long enough line to exceed the very short suggested runtime.",
            duration_seconds=1.0,
            contrast_ratio=1.8,
            background_eligible=False,
        )
    )
    results = {check.check_id: check.status for check in assessment.checks}
    assert results["content.reading_time"] == "fail"
    assert results["visual.contrast"] == "warning"
    assert results["background.eligibility"] == "fail"
    assert assessment.decision == "fail"


def test_missing_visual_evidence_is_not_passed() -> None:
    result = QualityEngine().assess_pre_render(AssessmentInput("x", "A small thought."))
    contrast = next(check for check in result.checks if check.check_id == "visual.contrast")
    assert contrast.status == "not_assessed"
    assert result.scores["readability"] is not None
    assert result.scores["readability"] < 100
    assert result.decision == "review_required"


def test_assessment_persistence_and_owner_feedback(tmp_path: Path) -> None:
    store = QualityStore(tmp_path)
    result = QualityEngine().assess_pre_render(AssessmentInput("x", "A small thought."))
    store.save(result)
    assert store.count() == 1
    assert store.latest("x")["assessment_id"] == result.assessment_id
    store.record_feedback(result.assessment_id, "needs_changes", "Review the background fit.")


def test_very_small_font_requests_mobile_readability_review() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput("x", "A readable sentence.", typography={"font_size": 18})
    )
    size = next(check for check in result.checks if check.check_id == "visual.typography_size")
    assert size.status == "warning"
    assert size.recommendation


def test_latin_text_with_emoji_is_not_misclassified_as_non_latin() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput("x", "Meet me after work 🧋"),
    )
    script = next(check for check in result.checks if check.check_id == "content.script")
    assert script.status == "pass"


def test_english_only_text_is_not_accepted_as_hinglish() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput("candidate", "The evening feels quiet and clear.", language="Hinglish")
    )
    language = next(
        check for check in result.checks if check.check_id == "content.language_metadata"
    )
    assert language.status == "warning"
    assert language.applicability == "required"


def test_optional_unknowns_do_not_block_a_valid_pre_render_assessment() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput(
            "candidate",
            "Some memories still feel close.",
            language="English",
            duration_seconds=7,
            background_eligible=True,
            background_provenance="Private evaluation source record.",
        )
    )
    assert result.decision == "pass"
    assert result.production_eligibility_status == "pass"


def test_music_mood_without_named_recommendation_is_still_checked() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput(
            "funny-adulting",
            "My friends and I planning a trip with absolutely no money and no permission.",
            language="English",
            category="humor",
            tone="playful humor",
            music_mood="melancholic heartbreak",
        )
    )
    check = next(item for item in result.checks if item.check_id == "music.compatibility")
    assert check.status == "warning"
    assert "conflicts" in check.message


def test_missing_originality_history_remains_not_assessed() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput(
            "unpublished-candidate",
            "A small original thought for the evening.",
            language="English",
            originality={"decision": "not_assessed", "comparison_count": 0},
        )
    )
    check = next(item for item in result.checks if item.check_id == "originality.history")
    assert check.status == "not_assessed"
    assert result.originality_status == "not_assessed"
    assert result.coverage["optional_unassessed"] > 0
    assert result.overall_score is not None


def test_production_restriction_does_not_erase_creative_quality_result() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput(
            "evaluation-candidate",
            "Some memories still feel close.",
            language="English",
            duration_seconds=7,
            background_eligible=False,
            background_provenance="Evaluation-only asset with recorded provenance.",
        )
    )
    assert result.creative_quality_status == "pass"
    assert result.production_eligibility_status == "fail"
    assert result.decision == "pass"


def test_critical_safe_area_defect_cannot_be_hidden_by_other_scores() -> None:
    result = QualityEngine().assess_pre_render(
        AssessmentInput(
            "candidate",
            "We kept that old promise.",
            language="English",
            duration_seconds=6,
            background_eligible=True,
            background_provenance="Recorded evaluation asset provenance.",
            safe_area_ok=False,
        )
    )
    assert result.decision == "fail"
    assert result.scores["typography"] is not None
    assert next(check for check in result.checks if check.check_id == "visual.safe_area").critical


def test_evidence_association_rejects_stale_encoded_output(tmp_path: Path) -> None:
    background = tmp_path / "background.jpg"
    background.write_bytes(b"synthetic background")
    encoded = tmp_path / "reel.mp4"
    encoded.write_bytes(b"synthetic encoded bytes")
    brief = {
        "brief_id": "brief-1",
        "content": {"candidate_id": "candidate-1", "display_text": "A clear thought."},
        "background": {"asset_id": "asset-1", "source_path": str(background)},
        "playback": {"duration_seconds": 6},
    }
    composition = {
        "typography_spec": {
            "blocks": [{"text": "A clear thought."}],
            "safe_area": {"left": 0.08, "right": 0.08, "top": 0.08, "bottom": 0.14},
        },
        "render": {
            "video": str(encoded),
            "validation": {"file_size_bytes": encoded.stat().st_size},
            "frame_rate": 30,
        },
        "background": {"path": str(background), "mode": "static_photo"},
        "canvas": {"width": 1080, "height": 1920},
    }
    manifest = {
        "source_path": str(background),
        "validation": {"file_size_bytes": encoded.stat().st_size},
    }
    brief_path, composition_path, manifest_path = (
        tmp_path / "brief.json",
        tmp_path / "composition.json",
        tmp_path / "render.json",
    )
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    composition_path.write_text(json.dumps(composition), encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    evidence_path = tmp_path / "evidence.json"
    build_evidence(
        brief_path,
        composition_path,
        manifest_path,
        encoded,
        output_manifest=evidence_path,
    )
    verify_evidence_manifest(evidence_path)
    encoded.write_bytes(b"changed encoded bytes")
    try:
        verify_evidence_manifest(evidence_path)
    except EvidenceAssociationError:
        pass
    else:
        raise AssertionError("stale encoded evidence was accepted")


def test_post_render_detects_missing_asset_without_invoking_media_tools() -> None:
    result = QualityEngine().assess_post_render(
        Path("missing.mp4"),
        MediaTools(Path("missing-ffmpeg.exe"), Path("missing-ffprobe.exe")),
        candidate_id="missing",
    )
    assert result.stage == "post_render"
    assert result.technical_validity_status == "fail"
    assert result.production_eligibility_status == "not_assessed"


def test_actual_melancholic_named_track_mismatch_is_reported_for_humor() -> None:
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            "humor-mismatch",
            "We laughed until the last bus left.",
            language="English",
            category="humor",
            tone="lighthearted humor",
            duration_seconds=6,
            music_recommendation={
                "options": [
                    {
                        "track_title": "Controlled sad track",
                        "artist_name": "Synthetic fixture",
                        "mood": "melancholic heartbreak",
                        "energy": "low",
                    }
                ]
            },
        )
    )
    checks = {item.check_id: item for item in assessment.checks}
    assert checks["music.named_recommendation"].status == "warning"
    assert checks["music.compatibility"].status == "warning"
    assert checks["music.named_recommendation"].recommendation is not None


def test_named_track_recommendation_accepts_in_memory_tuple_options() -> None:
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            "tuple-track",
            "My friends planned a trip with no money.",
            language="English",
            category="humor",
            tone="playful humor",
            music_recommendation={
                "options": (
                    {
                        "track_title": "Playful track",
                        "artist_name": "Local fixture",
                        "mood": "playful, social",
                        "energy": "moderate",
                    },
                )
            },
        )
    )
    check = next(row for row in assessment.checks if row.check_id == "music.named_recommendation")
    assert check.status == "pass"
    assert check.evidence["title"] == "Playful track"


def test_real_exact_duplicate_history_flows_into_quality_assessment() -> None:
    current = CreativeFingerprint(
        "candidate-current",
        ContentFingerprint(
            text="We still save each other a seat.",
            language="English",
            script="Latin",
            category="friendship",
        ),
    )
    prior = CreativeFingerprint(
        "candidate-prior",
        ContentFingerprint(
            text="We still save each other a seat.",
            language="English",
            script="Latin",
            category="friendship",
        ),
    )
    result = OriginalityEngine().evaluate(current, (prior,))
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            "candidate-current",
            current.content.text,
            language="English",
            category="friendship",
            originality={
                "decision": result.decision,
                "comparison_count": len(result.matches),
                "signal_count": sum(len(match.signals) for match in result.matches),
            },
        )
    )
    check = next(row for row in assessment.checks if row.check_id == "originality.history")
    assert result.decision == "reject"
    assert check.status == "fail"
    assert check.critical is True


def _encode_color_video(tmp_path: Path, color: str = "blue") -> tuple[Path, MediaTools]:
    try:
        tools = resolve_media_tools()
    except (OSError, RuntimeError) as exc:
        pytest.skip(f"FFmpeg/FFprobe unavailable: {exc}")
    output = tmp_path / f"{color}.mp4"
    result = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=96x96:r=30:d=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-y",
            str(output),
        ],
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        pytest.skip("FFmpeg test encoder unavailable.")
    return output, tools


def test_actual_wrong_resolution_render_is_a_critical_failure(tmp_path: Path) -> None:
    path, tools = _encode_color_video(tmp_path)
    result = QualityEngine().assess_post_render(
        path, tools, candidate_id="wrong-size", expected_size=(1080, 1920), expected_duration=2
    )
    dimensions = next(check for check in result.checks if check.check_id == "render.dimensions")
    assert dimensions.status == "fail"
    assert result.technical_validity_status == "fail"


def test_actual_all_black_render_is_detected_across_distributed_samples(tmp_path: Path) -> None:
    path, tools = _encode_color_video(tmp_path, "black")
    result = QualityEngine().assess_post_render(
        path, tools, candidate_id="black", expected_size=(96, 96), expected_duration=2
    )
    black = next(check for check in result.checks if check.check_id == "render.sampled_frames")
    assert black.status == "fail"
    assert black.critical


def test_deliberate_static_photo_mode_does_not_trigger_video_freeze_check(
    tmp_path: Path,
) -> None:
    path, tools = _encode_color_video(tmp_path)
    result = QualityEngine().assess_post_render(
        path,
        tools,
        candidate_id="static-mode",
        expected_size=(96, 96),
        expected_duration=2,
        background_mode="static_photo",
    )
    checks = {check.check_id: check for check in result.checks}
    assert checks["motion.mode_policy"].status == "pass"
    assert "motion.sampled_change" not in checks


def test_linked_render_measurements_replace_generic_missing_evidence(tmp_path: Path) -> None:
    path, tools = _encode_color_video(tmp_path)
    evidence = {
        "typography": {
            "actual_font_size": 50,
            "font_family": "Inter",
            "bounds_normalized": [0.1, 0.4, 0.9, 0.5],
        },
        "safe_area": {
            "inside": True,
            "insets": {"left": 0.08, "right": 0.08, "top": 0.08, "bottom": 0.14},
        },
        "contrast": {"post_treatment_p10_ratio": 5.2, "frame_count": 5},
        "background": {
            "mode": "static_photo",
            "frame_analysis": [{"mean_luminance": 70}],
            "production_eligible": False,
        },
        "music_recommendation": {
            "options": [{"track_title": "Example", "artist_name": "Local catalog"}]
        },
    }
    result = QualityEngine().assess_post_render(
        path,
        tools,
        candidate_id="linked",
        expected_size=(96, 96),
        expected_duration=2,
        evidence=evidence,
        background_mode="static_photo",
    )
    check_ids = {check.check_id for check in result.checks}
    assert "visual.text_bounds" in check_ids
    assert "visual.contrast" in check_ids
    assert "visual.safe_area" in check_ids
    assert not any(
        check_id in check_ids
        for check_id in (
            "render.missing.text_bounds_/_clipping",
            "render.missing.contrast",
            "render.missing.safe_area",
            "render.missing.music-content_match",
        )
    )
