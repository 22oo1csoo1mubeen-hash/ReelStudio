from __future__ import annotations

from pathlib import Path

import pytest

from reelstudio.ranking.corrections import apply_revision, plan_corrections
from reelstudio.ranking.engine import RankingEngine
from reelstudio.ranking.models import CandidateRecord, RankingPolicy
from reelstudio.ranking.store import RankingStore


def _candidate(
    name: str,
    *,
    contrast: float = 6.0,
    category: str = "life",
    text: str | None = None,
    production: bool = False,
    critical: bool = False,
    originality: str = "pass",
) -> CandidateRecord:
    return CandidateRecord(
        candidate_id=name,
        revision_id=f"{name}:r1",
        text=text or f"A distinct thought for candidate {name}.",
        language="English",
        script="Latin",
        category=category,
        tone="reflective",
        writing_format="one_liner",
        quality_assessment={
            "candidate_id": name,
            "stage": "post_render",
            "decision": "fail" if critical else "pass",
            "technical_validity_status": "fail" if critical else "pass",
            "originality_status": originality,
            "coverage": {"ratio": 0.75, "required_unassessed": 0},
            "checks": [
                {
                    "check_id": "technical.decode" if critical else "content.nonempty",
                    "dimension": "technical" if critical else "content",
                    "status": "fail" if critical else "pass",
                    "critical": critical,
                    "applicability": "required",
                }
            ],
        },
        originality={"decision": originality},
        background={
            "mode": "static_photo",
            "scene_category": category,
            "production_eligible": production,
            "authorized": production,
            "provenance": "local test fixture" if production else "evaluation fixture",
        },
        typography={"contrast_ratio": contrast, "actual_font_size": 72, "safe_area_ok": True},
        source_authorized=production,
    )


def test_policy_loads_configured_weights_and_rejects_bad_sum() -> None:
    policy = RankingPolicy.from_yaml(Path("config/ranking.yaml"))
    assert sum(policy.dimension_weights.values()) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="sum to 1.0"):
        RankingPolicy(content=0.5)


def test_policy_enforces_configured_candidate_and_selection_caps() -> None:
    policy = RankingPolicy(max_candidates=2, max_selected=1)
    with pytest.raises(ValueError, match="candidate limit"):
        RankingEngine(policy).rank(
            [_candidate("one"), _candidate("two"), _candidate("three")],
            target_count=1,
        )
    with pytest.raises(ValueError, match="selection count"):
        RankingEngine(policy).rank([_candidate("one")], target_count=2)


def test_evidence_score_differentiates_measured_contrast_without_random_noise() -> None:
    result = RankingEngine().rank(
        [_candidate("lower", contrast=4.6), _candidate("higher", contrast=12.0)],
        target_count=1,
    )
    rows = {item.candidate_id: item for item in result.ranked_candidates}
    assert rows["higher"].score > rows["lower"].score
    assert rows["higher"].dimensions[1].evidence["text_region_contrast_ratio"] == 12.0


def test_genuine_score_ties_remain_equal_and_use_stable_identity_order() -> None:
    result = RankingEngine().rank(
        [_candidate("beta", contrast=8), _candidate("alpha", contrast=8)], target_count=1
    )
    rows = {item.candidate_id: item for item in result.ranked_candidates}
    assert rows["alpha"].score == rows["beta"].score
    assert result.selected_revision_ids == ("alpha:r1",)


def test_unassessed_dimensions_receive_no_credit_and_are_visible() -> None:
    result = RankingEngine().rank([_candidate("uncertain")], target_count=1)
    row = result.ranked_candidates[0]
    assert row.evidence_coverage < 1.0
    assert row.score_upper_bound > row.score
    assert any("Unassessed dimensions receive no score" in reason for reason in row.rationale)


def test_critical_failure_precedes_any_candidate_score() -> None:
    result = RankingEngine().rank(
        [
            _candidate("high-but-failed", contrast=21, critical=True),
            _candidate("valid", contrast=6),
        ],
        target_count=1,
    )
    assert result.selected_revision_ids == ("valid:r1",)
    failed = next(row for row in result.ranked_candidates if row.candidate_id == "high-but-failed")
    assert failed.gate.status == "fail"
    assert failed.selected is False


def test_production_mode_never_selects_evaluation_background() -> None:
    result = RankingEngine().rank(
        [_candidate("evaluation-only")], mode="production", target_count=1
    )
    assert result.selected_revision_ids == ()
    assert result.shortage_reason is not None
    assert result.ranked_candidates[0].gate.production_eligible is False


def test_assessment_without_exact_revision_binding_cannot_be_production_eligible() -> None:
    result = RankingEngine().rank(
        [_candidate("unbound", production=True)], mode="production", target_count=1
    )
    row = result.ranked_candidates[0]
    assert row.gate.production_eligible is False
    assert any("explicitly bound" in reason for reason in row.gate.uncertain)


def test_evaluation_mode_can_label_ineligible_asset_without_calling_it_production_ready() -> None:
    result = RankingEngine().rank(
        [_candidate("evaluation-only")], mode="evaluation", target_count=1
    )
    chosen = result.ranked_candidates[0]
    assert chosen.selected
    assert chosen.selection_mode == "evaluation"
    assert chosen.gate.production_eligible is False
    assert any("not production-ready" in item for item in chosen.rationale)


def test_pair_selection_blocks_exact_duplicate_and_prefers_diverse_candidate() -> None:
    result = RankingEngine().rank(
        [
            _candidate("one", category="heartbreak", text="I miss the old days."),
            _candidate("duplicate", category="heartbreak", text="I miss the old days."),
            _candidate(
                "friendship", category="friendship", text="My friends still make home feel close."
            ),
        ],
        target_count=2,
    )
    selected = {item.candidate_id for item in result.ranked_candidates if item.selected}
    assert len(selected) == 2
    assert not {"one", "duplicate"}.issubset(selected)
    assert "friendship" in selected


def test_near_text_across_languages_is_uncertain_not_automatically_duplicate() -> None:
    from dataclasses import replace

    first = _candidate("english", text="Some old days are easy to remember.")
    second = replace(
        _candidate("hinglish", text="Some old days are easy to remember."),
        language="Hinglish",
    )
    pair = RankingEngine()._pair(first, second)
    assert pair.duplicate_blocked is True  # literal same text remains an exact duplication
    translated = replace(second, text="Some old days are easy to remembe.")
    pair = RankingEngine()._pair(first, translated)
    assert pair.duplicate_blocked is False


def test_shortage_is_reported_without_selecting_failed_candidate() -> None:
    result = RankingEngine().rank(
        [_candidate("bad", critical=True), _candidate("good")], target_count=2
    )
    assert result.selected_revision_ids == ("good:r1",)
    assert "only 1 candidate" in str(result.shortage_reason)


def test_correction_planner_maps_real_feedback_to_one_component() -> None:
    candidate = _candidate("needs-type-fix")
    from dataclasses import replace

    candidate = replace(
        candidate,
        quality_assessment={
            **candidate.quality_assessment,
            "checks": [
                {
                    "check_id": "visual.text_bounds",
                    "dimension": "typography",
                    "status": "fail",
                    "critical": True,
                    "evidence": {"bounds": [0.01, 0.1, 1.2, 0.9]},
                }
            ],
        },
    )
    actions = plan_corrections(candidate, session_id="session")
    assert len(actions) == 1
    assert actions[0].component == "typography"
    assert actions[0].rerender_required is True
    assert actions[0].preserved_components == ("content", "background", "music")


def test_revision_keeps_parent_and_invalidates_stale_assessment() -> None:
    candidate = _candidate("revision")
    from dataclasses import replace

    candidate = replace(
        candidate,
        quality_assessment={
            **candidate.quality_assessment,
            "checks": [
                {
                    "check_id": "music.compatibility",
                    "dimension": "music",
                    "status": "warning",
                    "critical": False,
                    "evidence": {"music_mood": "melancholic"},
                }
            ],
        },
    )
    action = plan_corrections(candidate, session_id="session")[0]
    revised = apply_revision(
        candidate, action, music_recommendation={"options": [{"track_title": "Better fit"}]}
    )
    assert revised.parent_revision_id == candidate.revision_id
    assert revised.revision_id != candidate.revision_id
    assert revised.quality_assessment["reassessment_required"] is True
    assert revised.quality_assessment["stale_dimensions"] == ["music"]
    assert revised.quality_assessment["checks"] == []
    assert revised.render == candidate.render
    assert revised.text == candidate.text


def test_correction_attempt_budget_rejects_excess_attempt() -> None:
    candidate = _candidate("bounded")
    assert plan_corrections(candidate, session_id="session", attempt=4, max_attempts=3) == ()


def test_ranking_session_persists_and_recovers_without_lifecycle_mutation(tmp_path: Path) -> None:
    session = RankingEngine().rank([_candidate("one"), _candidate("two", category="humor")])
    store = RankingStore(tmp_path)
    store.save_session(session)
    saved = store.get_session(session.session_id)
    assert saved is not None
    assert saved["selected_revision_ids"] == list(session.selected_revision_ids)
    assert len(store.revision_history("one")) == 1
    assert store.correction_history(session.session_id, "one") == []
    refreshed = RankingEngine().rank(
        [_candidate("one", contrast=12), _candidate("two", category="humor")],
        session_id=session.session_id,
    )
    store.save_session(refreshed)
    assert len(store.session_history(session.session_id)) == 2


def test_store_allows_multiple_issue_actions_in_one_bounded_attempt(tmp_path: Path) -> None:
    candidate = _candidate("multi-issue")
    from dataclasses import replace

    candidate = replace(
        candidate,
        quality_assessment={
            **candidate.quality_assessment,
            "checks": [
                {
                    "check_id": "music.compatibility",
                    "dimension": "music",
                    "status": "warning",
                },
                {
                    "check_id": "content.length",
                    "dimension": "content",
                    "status": "warning",
                },
            ],
        },
    )
    session = RankingEngine().rank([candidate])
    store = RankingStore(tmp_path)
    store.save_session(session)
    actions = plan_corrections(candidate, session_id=session.session_id)
    for action in actions:
        store.record_action(action.to_dict())
    assert len(store.correction_history(session.session_id, candidate.candidate_id)) == 2
    store.record_action({**actions[0].to_dict(), "status": "verified"})
    assert [event["status"] for event in store.action_events(actions[0].action_id)] == [
        "planned",
        "verified",
    ]
    assert len(store.session_history(session.session_id)) == 1


def test_latin_script_gate_rejects_devanagari_even_with_high_score() -> None:
    from dataclasses import replace

    candidate = replace(_candidate("bad-script", contrast=18), text="अब सब ठीक है")
    result = RankingEngine().rank([candidate], target_count=1)
    assert result.selected_revision_ids == ()
    assert result.ranked_candidates[0].gate.status == "fail"


def test_required_clipping_failure_is_a_hard_gate_even_if_not_flagged_critical() -> None:
    from dataclasses import replace

    candidate = _candidate("clip")
    candidate = replace(
        candidate,
        quality_assessment={
            **candidate.quality_assessment,
            "checks": [
                {
                    "check_id": "visual.text_bounds",
                    "dimension": "typography",
                    "status": "fail",
                    "critical": False,
                    "applicability": "required",
                }
            ],
        },
    )
    result = RankingEngine().rank([candidate], target_count=1)
    assert result.selected_revision_ids == ()
    assert result.ranked_candidates[0].gate.status == "fail"


def test_confidence_is_weighted_as_a_fraction() -> None:
    result = RankingEngine().rank([_candidate("conf")], target_count=1)
    assert 0 < result.ranked_candidates[0].confidence <= 1
