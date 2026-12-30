"""Final V9 regression tests covering Part 8 failures (8.1-8.7) & live app integration."""

from __future__ import annotations

from pathlib import Path

from reelstudio.creativity.categories import (
    assess_category_consistency,
    emotional_cluster,
    uses_discovery_frame,
)
from reelstudio.creativity.critic import CRITIC_VERSION, parse_critic_payload
from reelstudio.creativity.integrity import check_candidate
from reelstudio.creativity.profile import load_creative_profile
from reelstudio.creativity.prompts import V9_PROMPT_VERSION, build_v9_prompt
from reelstudio.creativity.quality import evaluate_writing_quality
from reelstudio.originality.engine import compare_fingerprints
from reelstudio.originality.models import ContentFingerprint, CreativeFingerprint, normalize_text
from reelstudio.ranking.engine import RankingEngine
from reelstudio.ranking.models import CandidateRecord


def _rec(
    cid: str, text: str, lang: str, cat: str, fmt: str = "short expression"
) -> CandidateRecord:
    rev = f"{cid}:r1"
    return CandidateRecord(
        candidate_id=cid,
        revision_id=rev,
        text=text,
        language=lang,
        script="Latin",
        category=cat,
        tone="reflective",
        writing_format=fmt,
        source_authorized=True,
        background={"production_eligible": True, "authorized": True, "provenance": "ok"},
        originality={"decision": "pass", "max_similarity": 0.1},
        quality_assessment={
            "candidate_id": cid,
            "revision_id": rev,
            "stage": "post_render",
            "technical_validity_status": "pass",
            "originality_status": "pass",
            "checks": [
                {"check_id": "content.script", "dimension": "content", "status": "pass"},
                {"check_id": "language.match", "dimension": "language", "status": "pass"},
            ],
        },
    )


def test_v9_is_reversible_and_v10_is_active_default() -> None:
    cfg = load_creative_profile(Path(__file__).resolve().parents[1])
    assert cfg.active_profile == "v10"
    assert V9_PROMPT_VERSION == "phase25-creative-intel-v9"
    p = build_v9_prompt(
        count=3,
        language="English",
        category="shayari",
        emotional_tone=None,
        format=None,
        minimum_words=None,
        maximum_words=None,
        guidance=None,
    )
    assert "English only" in p


def test_8_1_punctuation_only_cross_version_duplicate_blocked() -> None:
    v6 = "Missing who they were, avoiding who they became..."
    v8 = "Missing who they were, avoiding who they became."
    assert normalize_text(v6) == normalize_text(v8)
    dec = compare_fingerprints(
        CreativeFingerprint(
            fingerprint_id="v8",
            content=ContentFingerprint(
                text=v8, language="English", script="Latin", category="heartbreak"
            ),
        ),
        CreativeFingerprint(
            fingerprint_id="v6",
            content=ContentFingerprint(
                text=v6, language="English", script="Latin", category="heartbreak"
            ),
        ),
    )
    assert dec.decision == "reject"
    assert any(s.score == 1.0 for s in dec.signals)


def test_8_2_and_8_3_artificial_hinglish_and_generic_english_penalized() -> None:
    art_hgl = evaluate_writing_quality(
        "Social media par unka active status dekhna aur personal chat window mein zero reply "
        "milna, sabse bada silent contrast hai.",
        language="Hinglish",
        category="heartbreak",
    )
    forced_notif = evaluate_writing_quality(
        "Tumhari yaadon ka notification jab bhi phone screen par aata hai, "
        "mera poora weekend plan bina matlab badal jata hai.",
        language="Hinglish",
        category="shayari",
    )
    natural_hgl = evaluate_writing_quality(
        "Tumhare liye woh normal baat thi, maine uske screenshots aaj tak sambhal kar rakhe hain.",
        language="Hinglish",
        category="heartbreak",
    )
    assert natural_hgl.score > art_hgl.score + 8.0
    assert natural_hgl.score > forced_notif.score + 6.0

    gen_en = evaluate_writing_quality(
        "Waiting for the right mood to start working is a trap; discipline is just showing up "
        "while you still want to sleep.",
        language="English",
        category="motivation",
    )
    recycled_en = evaluate_writing_quality(
        "People do not leave because they ran out of love; they leave because they got tired.",
        language="English",
        category="heartbreak",
    )
    sharp_en = evaluate_writing_quality(
        "I almost called you today. Something funny happened.",
        language="English",
        category="heartbreak",
    )
    assert sharp_en.score > gen_en.score + 6.0
    assert sharp_en.score > recycled_en.score + 6.0


def test_8_4_category_guard_catches_diet_joke_in_motivation() -> None:
    auto = assess_category_consistency(
        "Jab khud ko diet par rakhne ki koshish karo, tabhi ghar mein sabse zyada "
        "pasand ka khana banta hai.",
        "motivation",
        is_custom=False,
    )
    assert auto.auto_corrected is True
    assert auto.resolved_category == "humor"


def test_8_5_pair_selection_avoids_two_breakup_reels_together() -> None:
    breakup_a = _rec(
        "en01",
        "POV: you finally stop checking if they viewed your story and your evening feels calm.",
        "English",
        "romance",
        "POV",
    )
    breakup_b = _rec(
        "en04",
        "The quiet ache of getting over someone is realizing the future you planned is just gone.",
        "English",
        "heartbreak",
        "emotional realization",
    )
    humor_c = _rec(
        "en05",
        "Deciding dinner with four friends in four cities on a video call takes longer "
        "than watching a movie.",
        "English",
        "humor",
        "modern relatable",
    )
    assert emotional_cluster(breakup_a.text, breakup_a.category) == "loss_breakup"
    assert emotional_cluster(breakup_b.text, breakup_b.category) == "loss_breakup"
    assert uses_discovery_frame("POV: you find an old playlist from three years ago.")
    session = RankingEngine().rank(
        [breakup_a, breakup_b, humor_c], mode="evaluation", target_count=2
    )
    chosen = set(session.selected_revision_ids)
    # Must NOT select both breakup Reels together when a strong humor Reel is available!
    assert not ({"en01:r1", "en04:r1"} == chosen)
    assert "en05:r1" in chosen


def test_8_6_english_sentence_with_chai_is_accepted() -> None:
    chk = check_candidate(
        "Remember sitting on the hostel balcony drinking terrible chai at 3 AM while discussing "
        "career plans we definitely weren't qualified to make?",
        "English",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
        requested_language="English",
    )
    assert chk.accepted is True
    assert "english_contains_roman_hindi_markers" not in chk.rejection_reasons


def test_8_7_critic_v3_supports_six_discriminating_verdicts() -> None:
    assert CRITIC_VERSION == "phase25-critic-v3"
    reviews, issues = parse_critic_payload(
        {
            "reviews": [
                {
                    "id": "c1",
                    "semantic_clarity": 9,
                    "logical_coherence": 9,
                    "emotional_authenticity": 9,
                    "natural_language": 10,
                    "originality": 9,
                    "relatability": 9,
                    "category_accuracy": 9,
                    "meaningful_insight": 9,
                    "pseudo_depth_risk": False,
                    "verdict": "exceptional",
                    "reason": "Crisp, honest, effortless.",
                },
                {
                    "id": "c2",
                    "semantic_clarity": 6,
                    "logical_coherence": 6,
                    "emotional_authenticity": 5,
                    "natural_language": 6,
                    "originality": 4,
                    "relatability": 5,
                    "category_accuracy": 7,
                    "meaningful_insight": 5,
                    "pseudo_depth_risk": False,
                    "verdict": "mediocre",
                    "reason": "Safe and forgettable.",
                },
            ]
        },
        {"c1", "c2"},
    )
    assert not issues
    assert reviews["c1"].verdict == "exceptional"
    assert reviews["c2"].verdict == "mediocre"
