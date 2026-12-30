"""Focused regression tests for the creative text intelligence upgrade."""

from __future__ import annotations

from reelstudio.creativity.integrity import check_candidate
from reelstudio.creativity.prompts import PROMPT_VERSION, build_prompt
from reelstudio.creativity.quality import detect_cliche_signals, evaluate_writing_quality
from reelstudio.creativity.techniques import (
    TECHNIQUES,
    infer_technique_from_text,
    length_bucket_for,
    select_adaptive_assignments,
)
from reelstudio.originality.engine import compare_fingerprints
from reelstudio.originality.models import (
    BackgroundFingerprint,
    ContentFingerprint,
    CreativeFingerprint,
)
from reelstudio.ranking.engine import RankingEngine
from reelstudio.ranking.models import CandidateRecord


def _fp(
    cid: str, text: str, *, lang: str = "English", category: str = "heartbreak"
) -> CreativeFingerprint:
    return CreativeFingerprint(
        fingerprint_id=cid,
        content=ContentFingerprint(
            text=text,
            language=lang,
            script="Latin",
            category=category,
            emotional_tone="reflective",
            structure="short expression",
        ),
        background=BackgroundFingerprint(provider="pixabay", provider_asset_id=f"bg-{cid}"),
    )


def test_techniques_taxonomy_and_adaptive_automatic_diversity() -> None:
    assert len(TECHNIQUES) == 14
    assert abs(sum(t.target_share for t in TECHNIQUES) - 1.0) < 0.02

    # History heavily skewed toward POV & long medium-length lines
    skewed_history = [
        {
            "primary_category": "nostalgia" if i % 2 == 0 else "POV",
            "writing_technique": "pov_scenario",
            "display_text": (
                "POV: You found an old school notebook and remembered every "
                "small dream you wrote down years ago."
            ),
        }
        for i in range(18)
    ]
    slots = select_adaptive_assignments("English", skewed_history, "sess-div-1", count=3)
    assert len(slots) == 3
    assert len({s["category"] for s in slots}) == 3
    assert len({s["writing_technique"] for s in slots}) == 3
    # Should move away from POV-only dominance and include short/ultra-short lengths!
    assert any(s["writing_technique"] != "pov_scenario" for s in slots)
    assert any(s["length_target"] in {"ultra_short", "short"} for s in slots)


def test_custom_preferences_strictly_honored_over_diversity() -> None:
    slots_pov = select_adaptive_assignments(
        "Hinglish", [], "sess-c1", preferences={"category": "POV", "format": "pov"}, count=3
    )
    assert all(s["category"] == "POV" for s in slots_pov)
    assert all(s["writing_technique"] == "pov_scenario" for s in slots_pov)

    slots_sh = select_adaptive_assignments(
        "Hindi",
        [],
        "sess-c2",
        preferences={"category": "shayari", "format": "shayari", "tone": "tender"},
        count=3,
    )
    assert all(s["category"] == "shayari" for s in slots_sh)
    assert all(s["writing_technique"] == "micro_poetry" for s in slots_sh)
    assert all(s["emotional_tone"] == "tender" for s in slots_sh)


def test_short_confession_accepted_and_beats_generic_padded_quote() -> None:
    sharp = evaluate_writing_quality(
        "He stayed. I had already left.",
        language="English",
        category="heartbreak",
        technique="short_confession",
    )
    generic = evaluate_writing_quality(
        "Sometimes in life you need to realize that it is not about a broken heart, "
        "it is about protecting your peace at the end of the day.",
        language="English",
        category="heartbreak",
        technique="emotional_realization",
    )
    assert sharp.length_bucket == "ultra_short"
    assert sharp.score > generic.score + 18.0
    assert any(
        "familiar" in f.casefold() or "stock" in f.casefold() for f in generic.negative_flags
    )


def test_format_appropriate_evaluation_does_not_penalize_pov_or_poetry() -> None:
    pov = evaluate_writing_quality(
        "POV: your friend says 'on the way' before entering the shower.",
        language="English",
        category="humor",
        technique="pov_scenario",
    )
    poetry = evaluate_writing_quality(
        "Chai thandi hui.\nBaat abhi bhi wahin ruki thi.",
        language="Hindi",
        category="shayari",
        technique="micro_poetry",
    )
    wordplay = evaluate_writing_quality(
        "Waqt sabka aata hai — mera bas 'kal' pe atka hai.",
        language="Hindi",
        category="humor",
        technique="clever_wordplay",
    )
    assert pov.score >= 78.0
    assert poetry.score >= 76.0
    assert wordplay.score >= 76.0


def test_cliche_detection_flags_repetitive_openings_and_templates() -> None:
    w1, _ = detect_cliche_signals("Always remember that time heals all wounds.")
    w2, _ = detect_cliche_signals("It is not about waiting, it is about moving forward.")
    w3, _ = detect_cliche_signals("The more you care, the less you sleep.")
    w4, _ = detect_cliche_signals("Kuch log sirf yaad bankar reh jaate hain.")
    assert any("repetitive_opening" in w for w in w1)
    assert any("overused_structure" in w for w in w2)
    assert any("overused_structure" in w for w in w3)
    assert w4 == []


def test_language_integrity_accepts_natural_short_hindi_hinglish_and_blocks_devanagari() -> None:
    ok_en = check_candidate(
        "We grew quiet before we grew apart.",
        "English",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
        requested_language="English",
    )
    ok_hi = check_candidate(
        "Thak gaya hoon, par kisi se kehna nahi.",
        "Hindi",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
        requested_language="Hindi",
    )
    ok_hl = check_candidate(
        "Closure mil gaya, bas dil abhi bhi offline hai.",
        "Hinglish",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
        requested_language="Hinglish",
    )
    bad_dev = check_candidate(
        "दिल अब चुप रहता है।",
        "Hindi",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
        requested_language="Hindi",
    )
    assert ok_en.accepted
    assert ok_hi.accepted
    assert ok_hl.accepted
    assert not bad_dev.accepted
    assert "production_text_requires_latin_script" in bad_dev.rejection_reasons


def test_originality_catches_paraphrases_and_repeated_notebook_concepts() -> None:
    # Close paraphrase in same language
    a = _fp("c1", "I miss the person you used to be before everything changed.")
    b = _fp("c2", "I miss who you used to be before everything changed.")
    dec_ab = compare_fingerprints(a, b)
    assert dec_ab.decision in {"warning", "review_required", "fail"}
    assert any(s.dimension in {"content", "concept"} for s in dec_ab.signals)

    # Repeated school notebook concept across different wording/language
    n1 = _fp(
        "n1",
        "Woh school ki diary ke aakhri panne aaj bhi yaad hain.",
        lang="Hindi",
        category="nostalgia",
    )
    n2 = _fp(
        "n2",
        "POV: You find an old notebook where your younger self wrote dreams.",
        lang="English",
        category="nostalgia",
    )
    dec_n = compare_fingerprints(n1, n2)
    assert any(s.dimension == "concept" for s in dec_n.signals)

    # Distinct heartbreak thoughts stay separate!
    h1 = _fp("h1", "He stayed in the room. I had already left the relationship.")
    h2 = _fp("h2", "I stopped correcting people who mispronounced my silence as ego.")
    dec_h = compare_fingerprints(h1, h2)
    assert dec_h.decision == "pass"


def test_ranking_differentiates_writing_craft_not_flat_85() -> None:
    def _rec(cid: str, text: str) -> CandidateRecord:
        rev = f"{cid}:r1"
        return CandidateRecord(
            candidate_id=cid,
            revision_id=rev,
            text=text,
            language="English",
            script="Latin",
            category="heartbreak",
            tone="reflective",
            writing_format="short expression",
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

    sharp = _rec("sharp", "I forgave the mistake. I never forgot the pause before it.")
    generic = _rec(
        "generic",
        "Sometimes in life it is not about a broken heart, it is about realizing "
        "you need to protect your peace at the end of the day.",
    )
    session = RankingEngine().rank([generic, sharp], mode="evaluation", target_count=1)
    scores = {r.candidate_id: r.score for r in session.ranked_candidates}
    assert scores["sharp"] > scores["generic"]
    assert session.selected_revision_ids == ("sharp:r1",)


def test_english_homographs_not_rejected_as_hindi() -> None:
    for line in (
        "I need space—NASA, call me.",
        "He stayed. I had already left.",
        "The main thing nobody tells you: silence answers too.",
    ):
        chk = check_candidate(
            line,
            "English",
            minimum_words=None,
            maximum_words=None,
            reference_hashes=set(),
            requested_language="English",
        )
        assert "english_contains_roman_hindi_markers" not in chk.rejection_reasons
        assert chk.accepted is True


def test_balanced_two_direction_strategy_preserves_experience_and_insight() -> None:
    from reelstudio.creativity.techniques import direction_group_for

    # Empty/balanced history should yield BOTH experience and insight in a multi-Reel batch.
    slots = select_adaptive_assignments("English", [], "bal-s1", count=10, recent_window=0)
    groups = [s["direction_group"] for s in slots]
    assert groups.count("experience") >= 4
    assert groups.count("insight") >= 4

    # History heavily skewed toward abstract insights must swing back toward experiences.
    insight_heavy = [
        {
            "primary_category": "heartbreak",
            "writing_technique": "emotional_realization",
            "direction_group": "insight",
            "display_text": f"Quiet realization number {i} about trust.",
        }
        for i in range(18)
    ]
    recovery = select_adaptive_assignments("English", insight_heavy, "rec-s1", count=6)
    rec_groups = [direction_group_for(s["writing_technique"]) for s in recovery]
    assert rec_groups.count("experience") >= 4

    # Longer relatable POV scenarios stay fully supported and unpenalized.
    long_pov = (
        "POV: You spend twenty minutes picking a movie with your friends, argue over two "
        "trailers, and end up laughing at old photos instead."
    )
    rep = evaluate_writing_quality(
        long_pov, language="English", category="POV", technique="pov_scenario"
    )
    assert rep.score >= 70.0
    assert rep.direction_group == "experience"
    assert not rep.pseudo_depth_flags


def test_hinglish_borrowed_cultural_words_rejected_and_real_hinglish_accepted() -> None:
    from reelstudio.creativity.integrity import hinglish_language_issue

    # English sentence containing only a cultural loanword ('chai' / 'momos') is NOT Hinglish.
    assert (
        hinglish_language_issue(
            "POV: Making chai at 3 PM just to procrastinate on that one official email."
        )
        == "hinglish_english_only"
    )
    assert (
        hinglish_language_issue("We went straight to eat momos after our tiring afternoon meeting.")
        == "hinglish_english_only"
    )
    # Authentic code-switching using Hindi grammar + everyday English passes cleanly.
    assert hinglish_language_issue("Ab kisi ko safai dene ki energy hi nahi bachi.") is None
    assert (
        hinglish_language_issue("Overthinking ki wajah se simple plans bhi stressful lagte hain.")
        is None
    )
    # Spelling variants recognized consistently.
    assert (
        hinglish_language_issue("Wo mujhey reply nahi karta, bas expectations badha deta hai.")
        is None
    )


def test_quality_evaluator_separates_pseudo_depth_from_clear_human_writing() -> None:
    strong_lines = [
        ("English", "heartbreak", "Missing who they were, avoiding who they became..."),
        (
            "Hindi",
            "friendship",
            "Dosti mein sabse badi doori:\n"
            "Jab do dost ladna band kar dete hain aur sirf polite hone lagte hain.",
        ),
        (
            "Hinglish",
            "heartbreak",
            "Ab kisi ko safai dene ki energy hi nahi bachi.",
        ),
    ]
    weak_lines = [
        ("English", "shayari", "Silent oceans.\nLoudest waves."),
        ("English", "heartbreak", "Forgiven. Not forgotten."),
        ("English", "life", "Clarity is just expensive grief."),
        ("English", "friendship", "I am exhausting to love."),
        (
            "Hinglish",
            "motivation",
            "Sabar ka fal meetha tabhi hota hai jab wait karte waqt diabetes na ho jaaye.",
        ),
    ]
    strong_scores = [
        evaluate_writing_quality(t, language=lang, category=c).score
        for lang, c, t in strong_lines
    ]
    weak_scores = [
        evaluate_writing_quality(t, language=lang, category=c).score
        for lang, c, t in weak_lines
    ]
    assert min(strong_scores) > max(weak_scores) + 8.0
    assert max(weak_scores) < 70.0


def test_structural_skeleton_and_cross_language_premise_duplicates() -> None:
    from reelstudio.originality.engine import extract_sentence_skeleton

    assert extract_sentence_skeleton("Silent oceans.\nLoudest waves.") == extract_sentence_skeleton(
        "Quiet rooms.\nLoud echoes."
    )
    d = compare_fingerprints(
        _fp("s1", "Silent oceans.\nLoudest waves."),
        _fp("s2", "Quiet rooms.\nLoud echoes."),
    )
    assert d.decision in {"warning", "review_required", "fail"}
    assert any("skeleton" in s.reason.casefold() for s in d.signals)

    # Cross-language premise similarity via structured concept metadata.
    en_fp = CreativeFingerprint(
        fingerprint_id="xl1",
        content=ContentFingerprint(
            text="Politeness replaces teasing when old friends drift apart.",
            language="English",
            script="Latin",
            category="friendship",
            concept="friends become overly polite instead of teasing when drifting apart",
        ),
    )
    hi_fp = CreativeFingerprint(
        fingerprint_id="xl2",
        content=ContentFingerprint(
            text="Jab purane dost ladna chhod kar sirf polite ban jaate hain.",
            language="Hindi",
            script="Latin",
            category="friendship",
            concept="old friends becoming overly polite when drifting apart",
        ),
    )
    d_xl = compare_fingerprints(en_fp, hi_fp)
    assert any(s.dimension == "concept" for s in d_xl.signals)


def test_critic_offline_degrades_gracefully() -> None:
    from reelstudio.creativity.critic import critique_candidates

    reviews, meta = critique_candidates(None, [{"id": "c1", "text": "Hello world."}], offline=True)
    assert reviews == {}
    assert meta["called"] is False


def test_prompt_includes_recent_concepts_and_version_bumped() -> None:
    assert PROMPT_VERSION == "phase25-creative-intel-v7"
    p = build_prompt(
        count=3,
        language="English",
        category=None,
        emotional_tone=None,
        format=None,
        minimum_words=None,
        maximum_words=None,
        guidance=None,
        recent_concepts=("old school notebook nostalgia", "group chat cancel plan joke"),
    )
    assert "old school notebook nostalgia" in p
    assert "central_concept" in p
    assert "writing_technique" in p


def test_length_bucket_and_technique_inference_helpers() -> None:
    assert length_bucket_for("Some silences keep a promise.") == "ultra_short"
    assert (
        length_bucket_for("He remembered my coffee order long after forgetting my birthday.")
        == "short"
    )
    assert infer_technique_from_text("POV: everyone leaves the call at once.") == "pov_scenario"
    assert infer_technique_from_text("Line one.\nLine two.", category="shayari") == "micro_poetry"
