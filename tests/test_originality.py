from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from typer.testing import CliRunner

from reelstudio.cli import app
from reelstudio.originality.engine import OriginalityEngine, compare_fingerprints
from reelstudio.originality.fingerprinting import (
    find_saved_brief,
    fingerprint_background_file,
    fingerprint_from_record,
    fingerprint_from_saved_brief,
)
from reelstudio.originality.gallery import gallery_cases, write_phase16_gallery
from reelstudio.originality.models import (
    BackgroundFingerprint,
    ContentFingerprint,
    CreativeFingerprint,
    FingerprintError,
    MusicFingerprint,
    TypographyFingerprint,
)
from reelstudio.originality.store import CreativeMemory


def work(
    identifier: str,
    text: str,
    *,
    language: str = "English",
    category: str = "friendship",
    concept: str | None = None,
    concept_id: str | None = None,
    background: BackgroundFingerprint | None = None,
    typography: TypographyFingerprint | None = None,
    music: MusicFingerprint | None = None,
) -> CreativeFingerprint:
    return CreativeFingerprint(
        identifier,
        ContentFingerprint(
            text,
            language=language,
            script="Latin",
            category=category,
            concept=concept,
            concept_id=concept_id,
        ),
        background=background or BackgroundFingerprint(),
        typography=typography or TypographyFingerprint(),
        music=music or MusicFingerprint(),
    )


def test_normalization_detects_punctuation_quotes_case_and_linebreaks() -> None:
    left = work("a", "“We still talk about that day!”")
    right = work("b", "we still talk\nabout that day")
    result = compare_fingerprints(left, right)
    assert result.decision == "reject"
    assert result.signals[0].method.startswith("NFKC")


def test_near_duplicate_is_detected_without_word_for_word_identity() -> None:
    left = work("a", "I miss the quiet talks we shared after every long day.")
    right = work("b", "I miss those quiet talks we shared after each long day.")
    result = compare_fingerprints(left, right)
    assert result.decision in {"review_required", "warning"}
    assert any(signal.dimension == "content" for signal in result.signals)


def test_explicit_same_concept_gets_review_not_hard_reject() -> None:
    left = work("a", "We used to share everything.", concept_id="separation")
    right = work("b", "Now I do not know how your day went.", concept_id="separation")
    result = compare_fingerprints(left, right)
    assert result.decision == "warning"
    assert any(signal.dimension == "concept" for signal in result.signals)


def test_superficial_concept_paraphrase_gets_review_without_hard_rejection() -> None:
    left = work(
        "a",
        "She remembered the tiny detail I mentioned months ago.",
        concept="remembering a tiny detail someone mentioned months ago",
    )
    right = work(
        "b",
        "He still remembered that one little thing from months ago.",
        concept="remembering a small detail mentioned months ago",
    )
    result = compare_fingerprints(left, right)
    assert result.decision in {"warning", "review_required"}
    assert any(signal.dimension == "concept" for signal in result.signals)


def test_adulting_responsibility_concept_is_flagged_across_different_wording() -> None:
    previous = work(
        "a",
        "Adulting is mostly wondering who left all these responsibilities in my name.",
        concept="adulting responsibilities showing up without being asked",
    )
    current = work(
        "b",
        "Half of adult independence is quietly tolerating mild inconveniences.",
        concept="adult independence means learning to tolerate small inconveniences",
    )
    result = compare_fingerprints(previous, current)
    assert result.decision == "warning"
    assert any(signal.dimension == "concept" for signal in result.signals)


def test_english_and_roman_hindi_phrase_map_is_flagged_as_heuristic() -> None:
    left = work("a", "We used to talk every night; now we barely speak.", language="English")
    right = work("b", "Pehle roz baat hoti thi, ab mushkil se baat hoti hai.", language="Hindi")
    result = compare_fingerprints(left, right)
    assert result.decision == "warning"
    signal = next(item for item in result.signals if item.dimension == "concept")
    assert signal.confidence == "medium"
    assert "phrase map" in signal.method


def test_small_detail_remembered_concept_maps_across_languages() -> None:
    english = work(
        "a",
        "You remembered the tiny thing I mentioned months ago.",
        language="English",
        concept="someone remembers a tiny detail mentioned months ago",
    )
    hinglish = work(
        "b",
        "Tumhe woh chhoti si baat yaad thi jo maine mahino pehle kahi thi.",
        language="Hindi",
        concept="chhoti si baat yaad rakhna",
    )
    result = compare_fingerprints(english, hinglish)
    assert result.decision == "warning"
    assert any(signal.dimension == "concept" for signal in result.signals)


def test_roman_hindi_variants_compare_but_original_text_is_unchanged() -> None:
    original = "Pyaar aur sukoon"
    left = work("a", original, language="Hindi")
    right = work("b", "Pyar aur sukun", language="Hindi")
    result = compare_fingerprints(left, right)
    assert result.decision == "review_required"
    assert left.content.text == original


def test_different_concepts_in_same_category_pass() -> None:
    left = work("a", "I remember your laugh on the train home.")
    right = work("b", "Real friends make silence comfortable.")
    assert compare_fingerprints(left, right).decision == "pass"


def test_broad_category_does_not_reject_distinct_love_lines() -> None:
    left = work("a", "Love is also being listened to.", category="love")
    right = work("b", "I choose the person who feels like peace.", category="love")
    assert compare_fingerprints(left, right).decision == "pass"


def test_identical_background_sha_is_detected_even_when_asset_ids_differ() -> None:
    first = BackgroundFingerprint(asset_id="one", sha256="a" * 64, production_eligible=False)
    second = BackgroundFingerprint(asset_id="renamed", sha256="a" * 64, production_eligible=False)
    result = compare_fingerprints(
        work("a", "new thought", background=first), work("b", "other thought", background=second)
    )
    assert any(
        signal.dimension == "background" and signal.method == "sha256" for signal in result.signals
    )
    assert second.production_eligible is False


def test_provider_identity_duplicate_detected() -> None:
    first = BackgroundFingerprint(provider="Pixabay", provider_asset_id="123")
    second = BackgroundFingerprint(provider="pixabay", provider_asset_id="123")
    assert any(
        signal.method == "provider ID"
        for signal in compare_fingerprints(
            work("a", "x", background=first), work("b", "y", background=second)
        ).signals
    )


def test_perceptual_hash_distance_flags_review_but_same_atmosphere_does_not() -> None:
    first = BackgroundFingerprint(perceptual_hash="0123456789abcdef", atmosphere="rain")
    near = BackgroundFingerprint(perceptual_hash="0123456789abcdee", atmosphere="rain")
    far = BackgroundFingerprint(perceptual_hash="fedcba9876543210", atmosphere="rain")
    assert any(
        signal.method == "dHash"
        for signal in compare_fingerprints(
            work("a", "x", background=first), work("b", "y", background=near)
        ).signals
    )
    assert not any(
        signal.dimension == "background"
        for signal in compare_fingerprints(
            work("a", "x", background=first), work("c", "z", background=far)
        ).signals
    )


def test_sampled_video_hash_comparison_labels_temporal_uncertainty() -> None:
    first = BackgroundFingerprint(sampled_frame_hashes=("0000000000000000", "0" * 16, "f" * 16))
    second = BackgroundFingerprint(sampled_frame_hashes=("0000000000000001", "0" * 16, "f" * 16))
    result = compare_fingerprints(
        work("a", "one", background=first), work("b", "two", background=second)
    )
    assert any("temporal coverage" in signal.reason for signal in result.signals)


def test_repeated_type_music_background_combination_is_explained() -> None:
    bg = BackgroundFingerprint(sha256="c" * 64)
    ty = TypographyFingerprint(font_family="Serif", placement="center", alignment="center")
    music = MusicFingerprint(track_id="track-1")
    result = compare_fingerprints(
        work("a", "Original line one", background=bg, typography=ty, music=music),
        work("b", "Original line two", background=bg, typography=ty, music=music),
    )
    assert any(signal.dimension == "combined" for signal in result.signals)
    assert any("font" in text for text in result.variation_guidance)


def test_recommendation_and_owner_selected_music_states_are_separate() -> None:
    recommended = MusicFingerprint(
        track_id="track-a",
        title="Song",
        artist="Singer",
        version="remaster",
        recommendation_position=1,
        owner_selected=False,
        owner_confirmed_used=None,
    )
    selected = MusicFingerprint(
        track_id="track-b",
        title="Song",
        artist="Singer",
        version="original",
        recommendation_position=2,
        owner_selected=True,
        owner_confirmed_used=False,
    )
    result = compare_fingerprints(
        work("a", "One idea", music=recommended), work("b", "Other idea", music=selected)
    )
    signal = next(item for item in result.signals if item.dimension == "music_catalog_duplicate")
    assert signal.confidence == "medium"
    assert recommended.owner_confirmed_used is None
    assert selected.owner_selected is True


def test_unknown_dimensions_remain_unknown_and_no_match_passes() -> None:
    candidate = work("a", "One fresh thought")
    result = OriginalityEngine().evaluate(candidate, [work("b", "Another distinct idea")])
    assert result.decision == "pass"
    assert candidate.background.sha256 is None
    assert result.diversity["comparison_scope"].startswith("bounded local")


def test_reference_match_warns_and_never_claims_copyright_clearance() -> None:
    candidate = work("a", "A completely separate idea")
    reference = CreativeFingerprint(
        "private-ref-trait",
        ContentFingerprint("A different source quote", category="love"),
        provenance="evaluation",
    )
    result = OriginalityEngine().evaluate(candidate, reference_fingerprints=(reference,))
    assert result.decision == "warning"
    assert any("not a copyright" in reason for match in result.matches for reason in match.reasons)


def test_exact_private_reference_hash_rejects_without_storing_reference_text() -> None:
    candidate = work("new", "Example reference wording, keep private.")
    digest = hashlib.sha256(
        unicodedata.normalize("NFKC", candidate.content.text.strip()).casefold().encode("utf-8")
    ).hexdigest()
    result = OriginalityEngine().evaluate(candidate, reference_text_hashes={digest})
    assert result.decision == "reject"
    assert result.matches[0].compared_id == "private-reference-text-hash-match"
    assert candidate.content.text not in json.dumps(result.to_dict())


def test_image_hash_is_local_and_survives_resizing(tmp_path: Path) -> None:
    first_path = tmp_path / "first.png"
    second_path = tmp_path / "resized.png"
    image = Image.new("RGB", (96, 96), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((15, 15, 70, 70), fill="black")
    image.save(first_path)
    image.resize((180, 180)).save(second_path)
    first = fingerprint_background_file(first_path)
    second = fingerprint_background_file(second_path)
    assert first.sha256 != second.sha256
    assert first.perceptual_hash == second.perceptual_hash


def test_fingerprint_round_trip_preserves_unknown_and_unicode() -> None:
    fingerprint = work("id", "Tumhe yaad karta hoon", language="Hindi")
    restored = type(fingerprint).from_dict(json.loads(fingerprint.to_json()))
    assert restored == fingerprint
    assert restored.background.provider is None


def test_malformed_fingerprint_rejected() -> None:
    with pytest.raises(FingerprintError):
        ContentFingerprint("  ")


def test_candidate_adapter_maps_available_properties_only() -> None:
    fingerprint = fingerprint_from_record(
        {
            "candidate_id": "content-1",
            "display_text": "I miss the train rides home.",
            "language": "English",
            "script": "Latin",
            "primary_category": "nostalgia",
            "creative_intent": "a familiar journey",
            "format": "one-line",
        }
    )
    assert fingerprint.fingerprint_id == "content-1"
    assert fingerprint.content.concept == "a familiar journey"
    assert fingerprint.music.track_id is None


def test_saved_brief_adapter_keeps_evaluation_background_ineligible(tmp_path: Path) -> None:
    asset = tmp_path / "evaluation.png"
    Image.new("RGB", (30, 20), "white").save(asset)
    brief_path = tmp_path / "brief.json"
    brief_path.write_text(
        json.dumps(
            {
                "brief_id": "brief-1",
                "evaluation_mode": True,
                "content": {
                    "candidate_id": "candidate-1",
                    "display_text": "A quiet original line.",
                    "language": "English",
                    "script": "Latin",
                    "category": "life",
                },
                "background": {
                    "source_path": str(asset),
                    "asset_id": "evaluation-asset",
                    "provider": "Openverse",
                    "production_eligible": False,
                },
                "typography": {
                    "font_family": "Inter",
                    "target_size_px": 60,
                    "font_weight": 550,
                },
            }
        ),
        encoding="utf-8",
    )
    fingerprint = fingerprint_from_saved_brief(brief_path)
    assert fingerprint.provenance == "evaluation"
    assert fingerprint.background.sha256
    assert fingerprint.background.production_eligible is False
    assert fingerprint.typography.font_family == "Inter"
    assert fingerprint.typography.weight == "550"


def test_saved_brief_lookup_matches_brief_or_candidate_id(tmp_path: Path) -> None:
    brief_dir = tmp_path / "references" / "reports" / "creative-direction" / "phase12-review"
    brief_dir.mkdir(parents=True)
    path = brief_dir / "brief-01.json"
    path.write_text(
        json.dumps({"brief_id": "brief-id", "content": {"candidate_id": "candidate-id"}}),
        encoding="utf-8",
    )
    assert find_saved_brief(tmp_path, "brief-id") == path
    assert find_saved_brief(tmp_path, "candidate-id") == path
    assert find_saved_brief(tmp_path, "unknown") is None


def test_memory_persists_events_separately_and_applies_lifecycle_history(tmp_path: Path) -> None:
    store = CreativeMemory(tmp_path)
    generated = work("generated", "An unassessed generated concept")
    evaluated = work("evaluated", "A locally evaluated concept")
    selected = work("selected", "A selected original idea")
    rejected = work("rejected", "A rejected candidate")
    exported = work("exported", "An exported idea")
    for item, state in (
        (generated, "generated"),
        (evaluated, "evaluated"),
        (selected, "generated"),
        (rejected, "generated"),
        (exported, "generated"),
    ):
        store.save_fingerprint(item, state=state)
    store.record_state("evaluated", "evaluated")
    store.record_state("selected", "selected")
    store.record_state("rejected", "rejected")
    store.record_state("exported", "exported")
    assert {item.fingerprint_id for item in store.history(limit=20)} == {"selected", "exported"}
    assert {item.fingerprint_id for item in store.history(limit=20, include_rejected=True)} == {
        "selected",
        "exported",
        "rejected",
    }
    all_prior = store.history(
        limit=20,
        states=("generated", "evaluated", "selected", "exported", "published"),
        include_rejected=True,
    )
    assert {item.fingerprint_id for item in all_prior} == {
        "generated",
        "evaluated",
        "selected",
        "rejected",
        "exported",
    }
    assert store.counts() == {
        "generated": 1,
        "evaluated": 1,
        "rejected": 1,
        "selected": 1,
        "exported": 1,
    }


def test_owner_override_is_audited_and_requires_reason(tmp_path: Path) -> None:
    store = CreativeMemory(tmp_path)
    store.save_fingerprint(work("id", "A candidate"))
    with pytest.raises(ValueError):
        store.override("id", "pass", "")
    store.override("id", "warning", "Human review found the concepts distinct.")
    assert store.get("id") is not None


def test_lifecycle_and_override_cannot_bypass_unknown_or_invalid_state(tmp_path: Path) -> None:
    store = CreativeMemory(tmp_path)
    with pytest.raises(ValueError):
        store.record_state("missing", "published")
    with pytest.raises(ValueError):
        store.override("missing", "pass", "reason")


def test_recent_warning_review_is_bounded_and_local(tmp_path: Path) -> None:
    store = CreativeMemory(tmp_path)
    item = work("id", "A candidate")
    store.save_fingerprint(item)
    result = OriginalityEngine().evaluate(item, [work("other", "The prior candidate")])
    store.save_evaluation(result)
    events = store.recent_evaluations(limit=2)
    assert len(events) == 1
    assert events[0]["fingerprint_id"] == "id"


def test_gallery_has_synthetic_cases_and_silent_output(tmp_path: Path) -> None:
    cases = gallery_cases()
    assert len(cases) == 12
    assert all(item["candidate"].provenance == "synthetic" for item in cases)
    path = write_phase16_gallery(tmp_path)
    body = path.read_text(encoding="utf-8")
    assert "synthetic fixtures" in body
    assert "<audio" not in body
    assert "no copyright" in body or "copyright" in body


def test_gallery_uses_existing_phase12_briefs_and_labels_evaluation_backgrounds(
    tmp_path: Path,
) -> None:
    from PIL import Image

    brief_dir = tmp_path / "references" / "reports" / "creative-direction" / "phase12-review"
    brief_dir.mkdir(parents=True)
    asset = tmp_path / "assets" / "example.png"
    asset.parent.mkdir(parents=True)
    Image.new("RGB", (12, 12), "gray").save(asset)
    for index in range(9):
        payload = {
            "brief_id": f"brief-{index}",
            "content": {
                "candidate_id": f"candidate-{index}",
                "display_text": f"A distinct synthetic review line number {index}.",
                "language": "English",
                "script": "Latin",
                "category": "life",
                "writing_format": "one line",
            },
            "creative_intent": "distinct test concept",
            "background": {
                "mode": "static_photo",
                "asset_id": f"asset-{index}",
                "provider": "local test fixture",
                "source_path": str(asset),
                "creator": "Test creator",
                "license_name": "evaluation-only fixture",
                "production_eligible": False,
            },
            "typography": {"font_family": "Inter", "target_size_px": 60},
        }
        (brief_dir / f"brief-{index:02}.json").write_text(json.dumps(payload), encoding="utf-8")
    cases = gallery_cases(tmp_path)
    actual = [item for item in cases if item["fixture_type"].startswith("actual Phase 12")]
    assert len(cases) == 20
    assert len(actual) == 8
    assert all(item["candidate"].background.production_eligible is False for item in actual)
    page = write_phase16_gallery(tmp_path).read_text(encoding="utf-8")
    assert "evaluation-only" in page
    assert "<img" in page


def test_originality_cli_exposes_phase16_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname='reelstudio-test'\n", encoding="utf-8"
    )
    runner = CliRunner()
    result = runner.invoke(app, ["originality", "--help"])
    assert result.exit_code == 0
    assert "candidate" in result.output
    assert "gallery" in result.output
    assert "brief-file" in result.output
    assert "warnings" in result.output
