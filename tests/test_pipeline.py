from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from reelstudio.creativity.store import ContentStore
from reelstudio.direction.models import TypographyDirection
from reelstudio.pipeline.engine import (
    PipelineEngine,
    _diverse_generation_slots,
    _is_layout_planning_failure,
    _matches_preferences,
    _new_critical_failures,
    _validate_run_preferences,
)
from reelstudio.pipeline.models import PipelineConfig
from reelstudio.pipeline.store import PipelineStore
from reelstudio.ranking.corrections import adjust_brief_typography, apply_revision, plan_corrections
from reelstudio.ranking.models import CandidateRecord


def _project_root(tmp_path: Path) -> Path:
    config = tmp_path / "config"
    config.mkdir()
    (config / "pipeline.yaml").write_text(
        "schema_version: 1\ncandidates_per_language: 3\nshortlist_count: 3\n"
        "render_limit: 3\nfinal_count: 2\nmax_correction_attempts: 1\n"
        "max_rerenders_per_candidate: 1\nlanguages: [English, Hindi, Hinglish]\n",
        encoding="utf-8",
    )
    (config / "ranking.yaml").write_text("{}\n", encoding="utf-8")
    return tmp_path


def test_pipeline_config_enforces_small_bounded_run() -> None:
    config = PipelineConfig()
    assert config.generation_target == 9
    assert config.languages == ("English", "Hindi", "Hinglish")
    with pytest.raises(ValueError, match="1..6"):
        PipelineConfig(candidates_per_language=7)


def test_generation_slots_rotate_away_from_recently_repeated_categories() -> None:
    history = [
        {"primary_category": category}
        for category in ("humor", "humor", "friendship", "life", "humor")
    ]
    first = _diverse_generation_slots("English", history, "session-one")
    second = _diverse_generation_slots("English", history, "session-one")
    categories = [slot["category"] for slot in first]
    assert first == second
    assert len(set(categories)) == 3
    assert "humor" not in categories


def test_custom_run_preferences_validate_and_filter_saved_candidates() -> None:
    preferences = _validate_run_preferences(
        {"language": "Hinglish", "category": "friendship", "tone": "warm"}
    )
    candidate = {
        "language": "Hinglish",
        "primary_category": "friendship",
        "format": "one_liner",
        "emotional_tone": "warm",
    }
    assert _matches_preferences(candidate, preferences)
    assert not _matches_preferences({**candidate, "language": "English"}, preferences)
    assert _validate_run_preferences({"category": "Automatic"}) == {}
    with pytest.raises(ValueError, match="Custom language"):
        _validate_run_preferences({"language": "Urdu"})


def test_resume_preflight_budgets_only_unfinished_language_tasks(tmp_path: Path) -> None:
    engine = PipelineEngine(_project_root(tmp_path))

    class Events:
        def event(self, _session_id: str, key: str) -> dict[str, str] | None:
            return {"status": "complete"} if key == "generation:English" else None

    class Runs:
        def run_for_task(self, key: str) -> dict[str, str] | None:
            return {"status": "complete"} if key.endswith(":hindi") else None

        def candidates_for_task(self, key: str) -> list[dict[str, str]]:
            return (
                [{"candidate_id": str(index)} for index in range(3)]
                if key.endswith(":hindi")
                else []
            )

    engine.store = Events()  # type: ignore[assignment]
    engine.content = Runs()  # type: ignore[assignment]
    assert engine._languages_needing_generation("session-x") == ("Hinglish",)


def test_pipeline_store_upserts_resumable_operation(tmp_path: Path) -> None:
    store = PipelineStore(tmp_path)
    store.create("session-1", "evaluation", PipelineConfig().to_dict())
    store.record("session-1", "generation", "generation:English", "failed", {"code": "503"})
    store.record(
        "session-1", "generation", "generation:English", "complete", {"candidate_ids": ["c1"]}
    )
    events = store.events("session-1")
    assert len(events) == 1
    assert events[0]["status"] == "complete"
    assert events[0]["payload"] == {"candidate_ids": ["c1"]}
    history = store.history("session-1")
    assert [event["status"] for event in history] == ["failed", "complete"]


def test_correction_verification_allows_existing_unrelated_critical_failure() -> None:
    existing = [
        {
            "check_id": "production.background_eligibility",
            "dimension": "production",
            "status": "fail",
            "critical": True,
            "evidence": {"authorization_status": "evaluation_only"},
        }
    ]
    revised = [*existing, {"check_id": "visual.text_bounds", "status": "pass"}]
    assert not _new_critical_failures(existing, revised)
    introduced = [
        *revised,
        {
            "check_id": "render.full_decode",
            "dimension": "technical",
            "status": "fail",
            "critical": True,
            "evidence": {"decode": "failed"},
        },
    ]
    assert _new_critical_failures(existing, introduced)


def test_only_known_layout_planning_errors_trigger_preflight_correction() -> None:
    assert _is_layout_planning_failure(
        RuntimeError("No layout satisfied text-fit, safe-area and protected-region constraints.")
    )
    assert not _is_layout_planning_failure(RuntimeError("FFmpeg encoder failed."))


def test_typography_correction_lowers_renderer_minimum_as_well_as_target() -> None:
    candidate = CandidateRecord(
        candidate_id="candidate",
        revision_id="candidate:r0",
        text="A concise test thought.",
        language="English",
        quality_assessment={
            "checks": [
                {
                    "check_id": "visual.text_bounds",
                    "dimension": "visual",
                    "status": "fail",
                    "message": "Measured text overflow.",
                }
            ]
        },
    )
    action = plan_corrections(candidate, session_id="correction-test")[0]

    @dataclass(frozen=True)
    class Brief:
        brief_id: str
        typography: TypographyDirection
        visual_treatment: dict[str, object]

    brief = Brief(
        "brief-0",
        TypographyDirection(
            style="serif",
            font_family="Cormorant Garamond",
            target_size_px=155,
            minimum_size_px=155,
            maximum_size_px=160,
            alignment="center",
            font_weight=500,
            italic=False,
            line_height=1.2,
            preferred_anchor="center",
            line_breaking="natural",
            text_color_preference="white",
            contrast_treatment="subtle_shadow",
            composition_aesthetic="serif",
        ),
        {},
    )
    corrected = adjust_brief_typography(brief, action)
    assert corrected.typography.target_size_px == 85
    assert corrected.typography.maximum_size_px == 85
    assert corrected.typography.minimum_size_px == 62


def test_case1_local_length_correction_changes_only_content_and_links_revision() -> None:
    from reelstudio.quality.engine import QualityEngine
    from reelstudio.quality.models import AssessmentInput

    text = "A deliberately long controlled fixture " * 8
    assessment = QualityEngine().assess_pre_render(
        AssessmentInput(candidate_id="length-case", text=text, language="English")
    )
    assert (
        next(check for check in assessment.checks if check.check_id == "content.length").status
        == "warning"
    )
    candidate = CandidateRecord(
        candidate_id="length-case",
        revision_id="length-case:r0",
        text=text,
        language="English",
        background={"asset_id": "fixture-background"},
        typography={"font": "serif", "size": 58},
        music_recommendation={"track_title": "Fixture track"},
        quality_assessment=assessment.to_dict(),
    )
    action = plan_corrections(candidate, session_id="case1")[0]
    revised = apply_revision(
        candidate,
        action,
        revised_text="Some days, starting again is the whole win.",
    )
    reassessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            candidate_id=revised.candidate_id,
            text=revised.text,
            language=revised.language,
        )
    )
    assert revised.parent_revision_id == candidate.revision_id
    assert (
        next(check for check in reassessment.checks if check.check_id == "content.length").status
        == "pass"
    )
    assert len(revised.text) < len(candidate.text)
    assert revised.background == candidate.background
    assert revised.typography == candidate.typography
    assert revised.music_recommendation == candidate.music_recommendation


def test_case2_distinct_concept_revision_replaces_the_old_concept_identity() -> None:
    from reelstudio.originality.engine import compare_fingerprints
    from reelstudio.originality.models import ContentFingerprint, CreativeFingerprint

    candidate = CandidateRecord(
        candidate_id="concept-case",
        revision_id="concept-case:r0",
        text="We used to share every little part of the day.",
        language="English",
        concept_id="daily_separation",
        quality_assessment={
            "checks": [
                {
                    "check_id": "originality.history",
                    "dimension": "originality",
                    "status": "warning",
                }
            ]
        },
    )
    prior = CreativeFingerprint(
        "prior",
        ContentFingerprint(
            "We used to share everything each day.",
            language="English",
            concept_id="daily_separation",
        ),
    )
    action = plan_corrections(candidate, session_id="case2")[0]
    revised = apply_revision(
        candidate,
        action,
        revised_text="A stranger held the elevator while I carried too many groceries.",
        concept_id="small_kindness",
    )
    after = CreativeFingerprint(
        revised.candidate_id,
        ContentFingerprint(
            revised.text,
            language=revised.language,
            concept_id=revised.concept_id,
        ),
    )
    assert revised.parent_revision_id == candidate.revision_id
    assert revised.concept_id == "small_kindness"
    assert compare_fingerprints(after, prior).decision == "pass"


def test_case3_background_reselection_preserves_evaluation_rights_gate() -> None:
    candidate = CandidateRecord(
        candidate_id="background-case",
        revision_id="background-case:r0",
        text="A candid line.",
        language="English",
        background={
            "asset_id": "unrelated-fixture",
            "production_eligible": False,
            "authorization_status": "unknown",
        },
        quality_assessment={
            "checks": [
                {
                    "check_id": "background.relevance",
                    "dimension": "visual",
                    "status": "fail",
                }
            ]
        },
    )
    action = plan_corrections(candidate, session_id="case3")[0]
    replacement = {
        "asset_id": "matching-evaluation-fixture",
        "production_eligible": False,
        "authorization_status": "unknown",
        "evaluation_only": True,
    }
    revised = apply_revision(candidate, action, background=replacement)
    assert revised.parent_revision_id == candidate.revision_id
    assert revised.background == replacement
    assert revised.background["production_eligible"] is False
    assert revised.background["authorization_status"] == "unknown"


def test_case5_contrast_correction_raises_only_bounded_layout_margin() -> None:
    candidate = CandidateRecord(
        candidate_id="contrast-case",
        revision_id="contrast-case:r0",
        text="Keep the original line.",
        language="English",
        quality_assessment={
            "checks": [
                {
                    "check_id": "visual.contrast",
                    "dimension": "visual",
                    "status": "fail",
                }
            ]
        },
    )
    action = plan_corrections(candidate, session_id="case5")[0]

    @dataclass(frozen=True)
    class Brief:
        brief_id: str
        typography: TypographyDirection
        visual_treatment: dict[str, object]

    brief = Brief(
        "contrast-brief",
        TypographyDirection(
            style="serif",
            font_family="Cormorant Garamond",
            target_size_px=72,
            minimum_size_px=48,
            maximum_size_px=96,
            alignment="center",
            font_weight=500,
            italic=False,
            line_height=1.2,
            preferred_anchor="auto",
            line_breaking="natural",
            text_color_preference="warm white",
            contrast_treatment="subtle as needed",
            composition_aesthetic="serif",
        ),
        {"contrast_margin": 0.05},
    )
    revised = adjust_brief_typography(brief, action)
    assert revised.typography == brief.typography
    assert revised.visual_treatment["contrast_margin"] == 0.15
    assert revised.visual_treatment["contrast_correction"].startswith("reassess")


def test_lifecycle_history_preserves_failed_then_completed_operation(tmp_path: Path) -> None:
    store = PipelineStore(tmp_path)
    store.create("session-history", "evaluation", PipelineConfig().to_dict())
    store.record("session-history", "render_assess", "render:c1", "failed", {"reason": "first"})
    store.record("session-history", "render_assess", "render:c1", "complete", {"path": "ok"})
    current = store.events("session-history")
    history = store.history("session-history")
    assert len(current) == 1
    assert current[0]["status"] == "complete"
    assert [event["status"] for event in history] == ["failed", "complete"]


def test_post_render_quality_keeps_pre_render_originality_status() -> None:
    candidate = CandidateRecord(
        candidate_id="candidate-1",
        revision_id="candidate-1:r1",
        text="A distinct local test sentence.",
        language="English",
        quality_assessment={
            "decision": "pass",
            "originality_status": "pass",
            "checks": [
                {
                    "check_id": "originality.history",
                    "dimension": "originality",
                    "status": "pass",
                    "applicability": "required",
                    "critical": False,
                    "evidence": {"comparison_count": 12, "signal_count": 0},
                }
            ],
        },
    )
    revised = PipelineEngine._candidate_from_render(
        candidate,
        {
            "revision_id": "candidate-1:r1",
            "quality_assessment": {
                "decision": "pass",
                "originality_status": "not_assessed",
                "checks": [],
            },
            "composition": {},
        },
    )
    assert revised.quality_assessment["originality_status"] == "pass"
    check = next(
        item
        for item in revised.quality_assessment["checks"]
        if item["check_id"] == "originality.history"
    )
    assert check["evidence"] == {"comparison_count": 12, "signal_count": 0}


def test_originality_aggregate_fails_when_a_critical_duplicate_is_found() -> None:
    from reelstudio.pipeline.engine import _aggregate_check_status

    checks = [
        {
            "dimension": "originality",
            "status": "fail",
            "applicability": "required",
            "critical": True,
        }
    ]
    assert _aggregate_check_status(checks, "originality") == "fail"


def test_completed_content_run_metadata_is_recoverable(tmp_path: Path) -> None:
    store = ContentStore(tmp_path)
    store.start("run-1", "2026-12-25T00:00:00+00:00", "stable-task", {"private": "local"})
    store.finish(
        "run-1",
        status="complete",
        provider="gemini",
        model="verified-model",
        input_tokens=120,
        output_tokens=30,
    )
    recovered = store.run_for_task("stable-task")
    assert recovered is not None
    assert recovered["status"] == "complete"
    assert recovered["reported_input_tokens"] == 120
    assert recovered["reported_output_tokens"] == 30
    assert "private" not in recovered


def test_saved_only_pipeline_stops_without_fabricating_candidates(tmp_path: Path) -> None:
    root = _project_root(tmp_path)
    result = PipelineEngine(root).run(mode="evaluation", saved_only=True)
    assert result.status == "insufficient_candidates"
    assert result.generated == 0
    assert result.provider_requests == 0
    assert result.gallery_path.is_file()
    session = PipelineStore(root).session(result.session_id)
    assert session is not None
    assert session["status"] == "insufficient_candidates"
    assert session["state"]["generated"] == 0
    assert "No usable candidates" in session["state"]["warnings"][0]


def test_resumed_pipeline_elapsed_is_current_attempt_not_session_age() -> None:
    from datetime import UTC, datetime, timedelta

    from reelstudio.pipeline.engine import _elapsed_metrics

    now = datetime.now(UTC)
    created = (now - timedelta(hours=12)).isoformat()
    elapsed, age = _elapsed_metrics(created, 100.0, now, 104.25)
    assert elapsed == 4.25
    assert age is not None and 43_199 < age < 43_201


def test_controlled_interrupted_session_resumes_offline_without_duplicate_session(
    tmp_path: Path,
) -> None:
    root = _project_root(tmp_path)
    store = PipelineStore(root)
    store.create("interrupted-offline-fixture", "evaluation", PipelineConfig().to_dict())
    store.record("interrupted-offline-fixture", "preflight", "preflight", "complete", {})
    store.finish("interrupted-offline-fixture", "interrupted", {})

    result = PipelineEngine(root).run(
        mode="evaluation",
        saved_only=True,
        resume_session_id="interrupted-offline-fixture",
    )

    assert result.session_id == "interrupted-offline-fixture"
    assert result.status == "insufficient_candidates"
    assert result.provider_requests == 0
    sessions = store.recent_sessions()
    assert len(sessions) == 1
    assert sessions[0]["session_id"] == "interrupted-offline-fixture"


def test_production_plan_fails_closed_without_accepted_asset(tmp_path: Path) -> None:
    plan = PipelineEngine(_project_root(tmp_path)).plan(mode="production")
    assert plan.blockers
    assert any("owner-accepted" in item for item in plan.blockers)
