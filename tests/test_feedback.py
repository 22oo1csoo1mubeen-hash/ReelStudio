from __future__ import annotations

from pathlib import Path

import pytest

from reelstudio.feedback import FeedbackMemory


def _memory(tmp_path: Path) -> FeedbackMemory:
    return FeedbackMemory(tmp_path / "data" / "intelligence.sqlite3")


def _record(memory: FeedbackMemory, candidate: str, **kwargs: object) -> dict[str, object]:
    return memory.record(
        candidate_id=candidate,
        revision_id=f"{candidate}:r1",
        session_id="session-a",
        traits={
            "language": "English",
            "category": "humor",
            "format": "one_liner",
            "tone": "playful",
            "content_length": "short",
            "music_track": "Example Song",
            "music_artist": "Local Artist",
        },
        **kwargs,
    )


def test_feedback_is_persistent_revision_specific_and_import_is_idempotent(tmp_path: Path) -> None:
    memory = _memory(tmp_path)
    export = {
        "candidate:revision": {
            "candidate_id": "candidate",
            "revision_id": "candidate:r1",
            "saved_at": "2026-12-26T10:00:00Z",
            "content": "5",
            "music": "2",
            "notes": "private owner note",
        }
    }

    def resolver(candidate: str, revision: str):
        if (candidate, revision) != ("candidate", "candidate:r1"):
            return None
        return (
            {
                "candidate_id": candidate,
                "revision_id": revision,
                "session_id": "session-a",
                "text": "sample",
                "language": "English",
                "category": "humor",
            },
            Path("unused"),
        )

    assert memory.import_gallery(export, resolver) == {"imported": 1, "duplicates": 0}
    assert memory.import_gallery(export, resolver) == {"imported": 0, "duplicates": 1}
    assert FeedbackMemory(memory.path).summary()["owner_feedback_count"] == 1
    with pytest.raises(ValueError, match="exact saved revision"):
        memory.import_gallery(
            {"x": {"candidate_id": "candidate", "revision_id": "candidate:r2"}}, resolver
        )


def test_simple_approval_creates_bounded_category_preference_after_two_examples(
    tmp_path: Path,
) -> None:
    memory = _memory(tmp_path)
    _record(memory, "one", decision="approved")
    assert memory.ranking_preference({"category": "humor"}) == {}
    _record(memory, "two", decision="approved")
    preference = memory.ranking_preference({"category": "humor"})
    assert preference["alignment_score"] == 1.0
    assert preference["confidence"] == pytest.approx(0.4)
    assert preference["evidence_count"] == 2


def test_supported_feedback_changes_rank_dimension_with_explanation(tmp_path: Path) -> None:
    from reelstudio.ranking.engine import RankingEngine
    from reelstudio.ranking.models import CandidateRecord

    memory = _memory(tmp_path)
    candidate = CandidateRecord(
        candidate_id="next",
        revision_id="next:r1",
        text="A fresh thought.",
        language="English",
        category="humor",
    )
    assert RankingEngine()._dimension(candidate, "owner_preference", [])[0] is None
    for candidate_id in ("one", "two"):
        _record(memory, candidate_id, decision="approved")
    candidate = CandidateRecord(
        candidate_id="next",
        revision_id="next:r1",
        text="A fresh thought.",
        language="English",
        category="humor",
        owner_preference=memory.ranking_preference({"category": "humor"}),
    )
    score, confidence, evidence, limitation = RankingEngine()._dimension(
        candidate, "owner_preference", []
    )
    assert score == 100.0
    assert confidence == pytest.approx(0.4)
    assert evidence["source"] == "local owner feedback"
    assert evidence["evidence_count"] == 2
    assert limitation is None


def test_component_rejection_does_not_create_unrelated_component_feedback(tmp_path: Path) -> None:
    memory = _memory(tmp_path)
    for candidate in ("one", "two"):
        _record(memory, candidate, decision="rejected", reason_codes=["unsuitable_song"])
    dimensions = {item["dimension"] for item in memory.summary()["learned_preferences"]}
    assert any(item.startswith("music:") for item in dimensions)
    assert all(not item.startswith("background:") for item in dimensions)
    assert all(not item.startswith("naturalness:") for item in dimensions)


def test_validation_synthetic_separation_and_reset_preserve_history(tmp_path: Path) -> None:
    memory = _memory(tmp_path)
    _record(memory, "synthetic", decision="approved", source="synthetic_test")
    assert memory.summary()["owner_feedback_count"] == 0
    assert memory.summary(include_synthetic=True)["owner_feedback_count"] == 1
    with pytest.raises(ValueError, match="one to five"):
        _record(memory, "invalid", ratings={"music": 6})
    with pytest.raises(ValueError, match="timezone"):
        _record(memory, "timestamp", created_at="2026-12-26T10:00:00")
    _record(memory, "real", ratings={"music": 5})
    assert memory.reset_learning() == 1
    assert memory.summary()["owner_feedback_count"] == 0
    assert memory.enabled() is True


def test_preference_guidance_is_conservative_and_can_be_disabled(tmp_path: Path) -> None:
    memory = _memory(tmp_path)
    for candidate in ("one", "two"):
        _record(memory, candidate, ratings={"content": 5})
    guidance = memory.guidance("English")
    assert guidance and "soft guidance" in guidance
    memory.set_enabled(False)
    assert memory.guidance("English") is None


def test_withdrawal_removes_one_revision_from_learning_and_preserves_other(tmp_path: Path) -> None:
    memory = _memory(tmp_path)
    _record(memory, "candidate-one", decision="approved")
    _record(memory, "candidate-two", decision="approved")
    assert memory.withdraw_revision("candidate-one", "candidate-one:r1") == 1
    assert memory.withdraw_revision("candidate-one", "candidate-one:r1") == 0
    assert memory.summary()["owner_feedback_count"] == 1


def test_a_new_feedback_version_supersedes_without_crossing_revision_boundary(
    tmp_path: Path,
) -> None:
    memory = _memory(tmp_path)
    first = _record(memory, "candidate", decision="approved")
    second = memory.record(
        candidate_id="candidate",
        revision_id="candidate:r1",
        session_id="session-a",
        traits={"category": "humor"},
        decision="rejected",
        reason_codes=["generic_content"],
    )
    assert first["event_id"] != second["event_id"]
    assert memory.summary()["owner_feedback_count"] == 1
    memory.record(
        candidate_id="candidate",
        revision_id="candidate:r2",
        session_id="session-a",
        traits={"category": "romance"},
        decision="approved",
    )
    assert memory.summary()["owner_feedback_count"] == 2
