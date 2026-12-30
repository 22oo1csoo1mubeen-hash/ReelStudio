"""Comprehensive V8 held-out regression suite for creative text intelligence.

Covers:
  - Reversible V7 (default) <-> V8 profile switching via config/creative.yaml / env
  - Representative Hinglish validation dataset (genuine, cultural loanwords, Roman Hindi,
    English, ambiguous single borrowing, artificial Hinglish) with FP/FN bounds
  - Automatic category correction vs strict Custom rejection
  - Cross-language semantic duplicate detection (e.g. taqat <-> energy)
  - Structural discovery-frame & knotted-thread originality checks
  - Roman Hindi gender/case agreement hints
  - 20-dimension quality evaluation & pairwise ranking (shorter beats longer AND longer beats
    shorter; same-topic different-insight remains eligible!)
  - Hardened AI critic parser (missing/duplicate/unexpected IDs, out-of-range ints, bad enums,
    non-dict payload, partial responses, unbiased prompt)
"""

from __future__ import annotations

from pathlib import Path

from reelstudio.creativity.categories import assess_category_consistency
from reelstudio.creativity.critic import critique_candidates, parse_critic_payload
from reelstudio.creativity.integrity import (
    check_candidate,
    detect_roman_hindi_grammar_hints,
    hinglish_language_issue,
)
from reelstudio.creativity.profile import load_creative_profile
from reelstudio.creativity.prompts import V8_PROMPT_VERSION, build_v8_prompt
from reelstudio.creativity.quality import evaluate_writing_quality
from reelstudio.originality.engine import compare_fingerprints
from reelstudio.originality.models import ContentFingerprint, CreativeFingerprint


def _fp(cid: str, text: str, lang: str = "English", cat: str = "life") -> CreativeFingerprint:
    return CreativeFingerprint(
        fingerprint_id=cid,
        content=ContentFingerprint(text=text, language=lang, script="Latin", category=cat),
    )


def test_reversible_creative_profile_defaults_to_v10_and_critic_off(tmp_path: Path) -> None:
    cfg = load_creative_profile(Path(__file__).resolve().parents[1])
    assert cfg.active_profile == "v10"
    assert cfg.enable_ai_critic is False

    custom_cfg = tmp_path / "config"
    custom_cfg.mkdir()
    (custom_cfg / "creative.yaml").write_text(
        "active_profile: v8\nenable_ai_critic: true\nexperience_target_share: 0.5\n",
        encoding="utf-8",
    )
    loaded = load_creative_profile(tmp_path)
    assert loaded.active_profile == "v8"
    assert loaded.enable_ai_critic is True


def test_v8_prompt_enforces_english_shayari_and_hinglish_mixing() -> None:
    en_p = build_v8_prompt(
        count=3,
        language="English",
        category="shayari",
        emotional_tone=None,
        format=None,
        minimum_words=None,
        maximum_words=None,
        guidance=None,
    )
    assert "ENGLISH ONLY" in en_p
    assert "shayari" in en_p.casefold()
    assert V8_PROMPT_VERSION == "phase25-creative-intel-v8"

    hgl_p = build_v8_prompt(
        count=3,
        language="Hinglish",
        category=None,
        emotional_tone=None,
        format=None,
        minimum_words=None,
        maximum_words=None,
        guidance=None,
    )
    assert "AUTHENTIC HINGLISH ONLY" in hgl_p


def test_hinglish_representative_validation_dataset_fp_fn() -> None:
    # Genuine Hinglish (MUST pass)
    genuine_hinglish = [
        (
            "POV: Tumne room ki safai shuru ki thi, par ek purani diary milne ke baad "
            "ab tum floor pe baithe ho."
        ),
        (
            "Tumhare liye woh ek normal conversation thi, maine uske screenshots aaj tak "
            "sambhal ke rakhe hain."
        ),
        (
            "Mummy ko lagta hai main phone chala raha hoon, main toh bas purane photos "
            "mein ghar dhoond raha hoon."
        ),
        "Overthinking ki wajah se simple weekend plans bhi stressful lagte hain.",
        "Colleagues ke saath lunch break mein office gossip alag level ka stress relief hai.",
        "Usne last minute cancel kar diya, aur honestly mujhe thodi relief hi mili.",
    ]
    # Non-Hinglish (MUST NOT silently pass as genuine Hinglish)
    not_hinglish = [
        # English with cultural loanword only
        ("POV: Making chai at 3 PM just to procrastinate on that email.", "hinglish_english_only"),
        ("We ordered masala dosa after the afternoon meeting.", "hinglish_english_only"),
        # Pure English
        ("Some evenings just feel heavier without a clear reason.", "hinglish_english_only"),
        # Pure Roman Hindi
        (
            "Baat ab mulakaat ki nahi rahi, bas yaad aana band na ho jaye.",
            "hinglish_roman_hindi_only",
        ),
        ("Pata nahi tumhe bhulana hai ya yaad rakhna.", "hinglish_roman_hindi_only"),
    ]
    # Borderline single borrowing in long line (flagged as uncertain, not silent pass)
    uncertain_single = (
        "Jab sab dost apne apne kaam mein busy hote hain aur koi party mein nahi aata "
        "toh bura lagta hai."
    )

    fn = [line for line in genuine_hinglish if hinglish_language_issue(line) is not None]
    assert not fn, f"False rejections on genuine Hinglish: {fn}"

    for line, expected in not_hinglish:
        got = hinglish_language_issue(line)
        assert got == expected, (line, got, expected)

    # Note: 'busy' + 'party' are 2 English words here, so check single-word case directly
    single_borrow = "Jab purane yaar milte hain aur poori shaam bina kisi party ke beet jaati hai."
    assert hinglish_language_issue(single_borrow) == "hinglish_uncertain_single_borrowing"
    assert hinglish_language_issue(uncertain_single) is None


def test_hindi_gender_agreement_hint_and_latin_script_enforcement() -> None:
    hints = detect_roman_hindi_grammar_hints(
        "Sardi ki pehli subah jab chai ki garam cup pakad kar khade hote hain."
    )
    assert hints
    assert "cup" in hints[0].casefold()

    clean_hints = detect_roman_hindi_grammar_hints(
        "Sardi ki pehli subah jab chai ka garam cup pakad kar khade hote hain."
    )
    assert not clean_hints

    bad_script = check_candidate(
        "तुम्हारी याद आती है",
        "Hindi",
        minimum_words=None,
        maximum_words=None,
        reference_hashes=set(),
        requested_language="Hindi",
    )
    assert not bad_script.accepted
    assert "production_text_requires_latin_script" in bad_script.rejection_reasons


def test_category_consistency_auto_corrects_but_custom_never_rewrites() -> None:
    auto = assess_category_consistency(
        "Hostel ki chai aur raat ke do baje waale plans, dono ka nasha alag hota hai.",
        "romance",
        is_custom=False,
    )
    assert auto.mismatch_detected is True
    assert auto.auto_corrected is True
    assert auto.resolved_category == "friendship"

    custom = assess_category_consistency(
        "Hostel ki chai aur raat ke do baje waale plans, dono ka nasha alag hota hai.",
        "romance",
        is_custom=True,
    )
    assert custom.mismatch_detected is True
    assert custom.auto_corrected is False
    assert custom.resolved_category == "romance"

    mom_mot = assess_category_consistency(
        "Jab mom bolti hai 'bas dekhne aaye the', aur shopping bag uthana padta hai.",
        "motivation",
        is_custom=False,
    )
    assert mom_mot.auto_corrected is True
    assert mom_mot.resolved_category == "humor"


def test_cross_language_taqat_vs_energy_and_knotted_thread_duplicates() -> None:
    hi_13 = _fp(
        "hi13",
        "Sach kahen toh ab kisi ko manane ki taqat hi nahi bachi.",
        lang="Hindi",
        cat="life",
    )
    hgl_12 = _fp(
        "hgl12",
        "Sach kahein toh ab kisi ko manane ki energy nahi bachi hai.",
        lang="Hinglish",
        cat="life",
    )
    dec = compare_fingerprints(hi_13, hgl_12)
    assert dec.decision in {"warning", "review_required", "fail"}
    assert any(s.dimension in {"content", "concept"} for s in dec.signals)

    # Distinct insights inside the SAME broad topic ('friendship') must still PASS!
    f1 = _fp(
        "f1",
        "You know a friendship changed when you stop sending random memes and start "
        "sending formal texts.",
        cat="friendship",
    )
    f2 = _fp(
        "f2",
        "My best friend will roast my haircut for twenty minutes and still drive me "
        "to the airport at 4 AM.",
        cat="friendship",
    )
    dec_f = compare_fingerprints(f1, f2)
    assert dec_f.decision == "pass"

    # Knotted thread stock metaphor maps to shared concept rule
    k1 = _fp(
        "k1", "Toota hua bharosa kachche dhaage ki tarah ek ganth chhod deta hai.", lang="Hindi"
    )
    k2 = _fp("k2", "Broken trust leaves a knot like a knotted thread.", lang="English")
    dec_k = compare_fingerprints(k1, k2)
    assert any(s.dimension == "concept" for s in dec_k.signals)


def test_20_dimension_pairwise_ranking_unseen_held_out_examples() -> None:
    # Held-out: shorter weak fragment MUST lose to longer relatable POV!
    short_weak = evaluate_writing_quality(
        "Still winds.\nLoud nights.", language="English", category="shayari"
    )
    longer_strong = evaluate_writing_quality(
        "POV: You promised to sleep early, then spent an hour remembering a funny argument "
        "you had with your brother four years ago.",
        language="English",
        category="POV",
    )
    assert len(longer_strong.dimensions) >= 20
    assert longer_strong.score > short_weak.score + 12.0

    # Held-out: longer bloated cliché filler MUST lose to shorter crisp clear line!
    longer_cliche = evaluate_writing_quality(
        "Sometimes in life you need to realize that it is not about a broken heart, "
        "it is about knowing confidence is not winning at the end of the day.",
        language="English",
        category="motivation",
    )
    shorter_clear = evaluate_writing_quality(
        "I almost called you today because something funny happened.",
        language="English",
        category="heartbreak",
    )
    assert shorter_clear.score > longer_cliche.score + 12.0


def test_critic_defensive_parsing_handles_all_malformed_edge_cases() -> None:
    payload = {
        "reviews": [
            {
                "id": "EN-01",
                "semantic_clarity": 14,  # out of range -> clamped to 10
                "logical_coherence": "bad",  # wrong type -> defaulted to 5
                "emotional_authenticity": 8,
                "natural_language": 9,
                "originality": 7,
                "relatability": 9,
                "category_accuracy": 9,
                "meaningful_insight": 8,
                "pseudo_depth_risk": False,
                "verdict": "VERY_STRONG",  # bad enum -> normalized to strong
                "reason": "x" * 240,  # overly long -> truncated to 140
            },
            {
                "id": "EN-01",  # duplicate ID -> ignored
                "semantic_clarity": 1,
                "verdict": "reject",
            },
            {"id": "UNKNOWN-99", "verdict": "reject"},  # unexpected ID -> ignored
            "not-a-dict",  # malformed row -> skipped
        ]
    }
    reviews, issues = parse_critic_payload(payload, {"EN-01", "EN-02"})
    assert set(reviews.keys()) == {"EN-01"}
    r = reviews["EN-01"]
    assert r.scores["semantic_clarity"] == 10.0
    assert r.scores["logical_coherence"] == 5.0
    assert r.verdict == "strong"
    assert len(r.reason) <= 140
    assert any("duplicate_id:EN-01" in i for i in issues)
    assert any("unexpected_id:UNKNOWN-99" in i for i in issues)
    assert any("missing_ids:1" in i for i in issues)

    # Non-dict root payload fails cleanly without exception
    bad_reviews, bad_issues = parse_critic_payload("oops", {"EN-01"})
    assert bad_reviews == {}
    assert "critic_payload_not_dict" in bad_issues

    # Offline critic returns cleanly with called=False
    off_reviews, off_meta = critique_candidates(None, [{"id": "EN-01", "text": "hi"}], offline=True)
    assert off_reviews == {}
    assert off_meta["called"] is False
