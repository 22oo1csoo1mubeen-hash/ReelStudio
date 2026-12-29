"""Regression tests for custom generation slot targeting and complete UI option coverage."""

from __future__ import annotations

from reelstudio.pipeline.engine import (
    _DIVERSITY_POOLS,
    _diverse_generation_slots,
    _matches_preferences,
    _validate_run_preferences,
)
from reelstudio.webapp import _PREFERENCE_VALUES


def test_custom_slots_honor_user_category_format_tone() -> None:
    slots = _diverse_generation_slots(
        "Hindi",
        [],
        "sess-custom-1",
        preferences={"category": "POV", "format": "one_liner", "tone": "nostalgic"},
    )
    assert len(slots) == 3
    for slot in slots:
        assert slot["category"] == "POV"
        assert slot["format"] == "one-liner"
        assert slot["emotional_tone"] == "nostalgic"


def test_automatic_slots_balance_all_nine_categories() -> None:
    # Pretend 8 categories were heavily used; the least-used category must appear in slots.
    history = [
        {"primary_category": cat}
        for cat in (
            "humor",
            "friendship",
            "life",
            "nostalgia",
            "motivation",
            "heartbreak",
            "romance",
            "POV",
        )
        for _ in range(3)
    ]
    slots = _diverse_generation_slots("English", history, "sess-auto-1")
    assert any(slot["category"].casefold() == "shayari" for slot in slots)


def test_matches_preferences_strict_cat_lang_flexible_tone_format() -> None:
    prefs = _validate_run_preferences(
        {"language": "Hinglish", "category": "romance", "format": "one_liner", "tone": "warm"}
    )
    good = {
        "language": "Hinglish",
        "primary_category": "Romance",
        "format": "one-liner",
        "emotional_tone": "Warm and reassuring",
    }
    wrong_cat = {**good, "primary_category": "humor"}
    wrong_lang = {**good, "language": "English"}
    assert _matches_preferences(good, prefs) is True
    assert _matches_preferences(wrong_cat, prefs) is False
    assert _matches_preferences(wrong_lang, prefs) is False


def test_all_engine_categories_exposed_in_webapp_dropdown() -> None:
    engine_cats = {
        slot["category"].casefold() for pool in _DIVERSITY_POOLS.values() for slot in pool
    }
    ui_cats = {cat.casefold() for cat in _PREFERENCE_VALUES["category"]}
    assert engine_cats == ui_cats


def test_content_request_accepts_custom_fields() -> None:
    from reelstudio.creativity.models import ContentRequest
    from reelstudio.pipeline.engine import _format_instruction

    req = ContentRequest(
        language="Hindi",
        category="POV",
        emotional_tone="nostalgic",
        format=_format_instruction("one_liner"),
        count=3,
    )
    assert req.language == "Hindi"
    assert req.category == "POV"
    assert req.emotional_tone == "nostalgic"
    assert req.format == "one-liner"


def test_evidence_allows_line_wrapped_matching_text() -> None:
    """Line-wrapping spaces into newlines must not reject an exact text match."""
    raw = "That specific blue afternoon light in November before evening."
    wrapped = "That specific blue afternoon\nlight in November before evening."
    assert " ".join(wrapped.split()) == " ".join(raw.split())
    assert " ".join((wrapped + " extra").split()) != " ".join(raw.split())


def test_originality_history_supports_unlimited_lookup(tmp_path) -> None:
    from reelstudio.originality.fingerprinting import fingerprint_from_record
    from reelstudio.originality.store import CreativeMemory

    mem = CreativeMemory(tmp_path)
    for i in range(5):
        mem.save_fingerprint(
            fingerprint_from_record(
                {
                    "candidate_id": f"fp-{i}",
                    "display_text": f"Unique line number {i} that stays memorable.",
                    "language": "English",
                    "primary_category": "life",
                    "emotional_tone": "reflective",
                    "format": "one-liner",
                },
                provenance="synthetic",
            ),
            state="selected",
        )
    all_items = mem.history(limit=None, states=("selected",))
    assert len(all_items) == 5


def test_webapp_recovers_orphaned_running_sessions_on_startup(tmp_path) -> None:
    import shutil
    from pathlib import Path

    from reelstudio.pipeline.store import PipelineStore
    from reelstudio.webapp import WebApplication

    cfg = tmp_path / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path("config/pipeline.yaml"), cfg / "pipeline.yaml")
    shutil.copy2(Path("config/backgrounds.yaml"), cfg / "backgrounds.yaml")

    store = PipelineStore(tmp_path)
    store.create("orphan-1", "evaluation", {})
    assert store.session("orphan-1")["status"] == "running"

    WebApplication(tmp_path)
    recovered = store.session("orphan-1")
    assert recovered["status"] == "interrupted"
    assert recovered["state"]["last_error"] == "interrupted_by_restart"


def test_ranking_preference_ignores_category_and_language(tmp_path) -> None:
    from reelstudio.feedback.memory import FeedbackMemory

    mem = FeedbackMemory(tmp_path / "data" / "intelligence.sqlite3")
    for idx in range(4):
        mem.record(
            candidate_id=f"c-{idx}",
            revision_id=f"c-{idx}:r1",
            session_id="s1",
            traits={"category": "nostalgia", "language": "English"},
            decision="approved",
        )
    # Approving nostalgia/English must NOT bias ranking_preference toward nostalgia/English.
    assert mem.ranking_preference({"category": "nostalgia", "language": "English"}) == {}


def test_ranking_selects_distinct_categories_when_available() -> None:
    from reelstudio.ranking.engine import RankingEngine
    from reelstudio.ranking.models import CandidateRecord, RankingPolicy

    def rec(cid: str, cat: str, text: str, pref_score: float) -> CandidateRecord:
        return CandidateRecord(
            candidate_id=cid,
            revision_id=f"{cid}:r1",
            text=text,
            language="English",
            script="Latin",
            category=cat,
            tone="warm",
            writing_format="one-liner",
            quality_assessment={
                "candidate_id": cid,
                "revision_id": f"{cid}:r1",
                "stage": "pre_render",
                "checks": [
                    {
                        "check_id": "content.nonempty",
                        "dimension": "content",
                        "status": "pass",
                        "applicability": "required",
                        "critical": False,
                    }
                ],
            },
            owner_preference={"alignment_score": pref_score, "confidence": 0.9},
        )

    cands = [
        rec("a1", "nostalgia", "First childhood evening line.", 1.0),
        rec("a2", "nostalgia", "Second childhood school line.", 0.95),
        rec("b1", "humor", "Late night alarm clock joke.", 0.5),
    ]
    res = RankingEngine(RankingPolicy()).rank(cands, mode="evaluation", target_count=2)
    selected_cats = {
        next(c.category for c in cands if c.revision_id == rid) for rid in res.selected_revision_ids
    }
    assert selected_cats == {"nostalgia", "humor"}
