"""Deterministic, evidence-aware originality and diversity heuristics."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

from reelstudio.originality.models import (
    CreativeFingerprint,
    SimilarityDecision,
    SimilaritySignal,
    normalize_text,
)

_ROMAN_VARIANTS = {
    "pyaar": "pyar",
    "jindagi": "zindagi",
    "nahin": "nahi",
    "tumhein": "tumhe",
    "sukoon": "sukun",
    "mein": "me",
}
_CONCEPT_RULES: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "separation_after_daily_contact",
        frozenset(
            {
                "used to talk",
                "barely speak",
                "dont talk anymore",
                "baat karne ka mann",
                "ab baat nahi",
                "roz baat hoti thi",
                "mushkil se baat",
            }
        ),
    ),
    (
        "friendship_plans_become_rare",
        frozenset({"friends plan", "roz milne wale dost", "plan banana pade", "meet our friends"}),
    ),
    (
        "childhood_vacation_nostalgia",
        frozenset({"summer vacation", "school holidays", "chhutti ka intezar", "purane din"}),
    ),
    (
        "adult_responsibility_overload",
        frozenset(
            {
                "adulting responsibilities",
                "responsibilities in my name",
                "adult life responsibilities",
                "grown up responsibilities",
                "adult independence",
                "mild inconveniences",
                "adulting is mostly",
                "badi hone ki zimmedari",
                "zimmedari ka bojh",
            }
        ),
    ),
    (
        "small_detail_remembered",
        frozenset(
            {
                "remembers a tiny detail",
                "remembered a tiny detail",
                "small detail you mentioned",
                "choti si baat yaad",
                "chhoti si baat yaad",
            }
        ),
    ),
    (
        "peace_through_acceptance",
        frozenset(
            {
                "peace through acceptance",
                "found peace after accepting",
                "sukoon mil gaya",
                "maan lena seekha",
            }
        ),
    ),
    (
        "letting_go_after_heartbreak",
        frozenset(
            {
                "letting go after heartbreak",
                "learning to let go",
                "aage badhna mushkil",
                "aage badh jana",
                "some people meet in the road",
                "not meant to be a destination",
            }
        ),
    ),
    (
        "school_notebook_last_bench",
        frozenset(
            {
                "old notebook",
                "last bench",
                "aakhri bench",
                "aakhiri bench",
                "school ki diary",
                "school ki dairy",
                "aakhiri panne",
                "aakhri panne",
                "school notebook",
            }
        ),
    ),
    (
        "phone_notification_distance",
        frozenset(
            {
                "online hone par notification",
                "notification dekh",
                "check karne ki aadat",
                "screen par unka naam",
                "unread messages",
                "seen zone",
            }
        ),
    ),
    (
        "group_chat_cancel_joke",
        frozenset(
            {
                "group chat pe done",
                "cancel karne ka record",
                "aakhri moment pe cancel",
                "cancel the plan",
                "plans get cancelled",
            }
        ),
    ),
    (
        "missing_past_version_of_someone",
        frozenset(
            {
                "person you used to be",
                "who you were before",
                "pehle jaisa",
                "pehle wale tum",
                "version of you",
            }
        ),
    ),
    (
        "alone_vs_lonely_contrast",
        frozenset(
            {
                "being alone",
                "feeling lonely",
                "akele rehna",
                "tanha mehsoos",
                "room full of people",
            }
        ),
    ),
    (
        "wanted_vs_needed_contrast",
        frozenset(
            {
                "being wanted",
                "being needed",
                "zaroorat aur chahat",
                "need me not want me",
            }
        ),
    ),
    (
        "promises_vs_actions_contrast",
        frozenset(
            {
                "promises vs actions",
                "what they promise",
                "waade aur koshish",
                "actions spoke louder",
            }
        ),
    ),
    (
        "self_return_after_waiting",
        frozenset(
            {
                "laut aane ka intezaar",
                "khud ke paas laut",
                "waiting for them to come back",
                "stopped waiting for you",
            }
        ),
    ),
    (
        "quiet_vs_loud_inner_storm",
        frozenset(
            {
                "silent oceans",
                "loudest waves",
                "quiet rooms",
                "loud echoes",
                "bahar se shant",
                "andar se tufaan",
                "baahar se sakht",
                "andar se thaka",
                "still waters",
            }
        ),
    ),
    (
        "sand_slipping_through_fingers",
        frozenset(
            {
                "ret ki tarah",
                "mitti ki tarah",
                "haath kholo toh bikhar",
                "mutthi band karo",
                "sand in your hand",
                "slipping through fingers",
            }
        ),
    ),
    (
        "forgiven_not_forgotten",
        frozenset(
            {
                "forgiven not forgotten",
                "maaf kar diya par bhoola nahi",
                "maaf kiya bhoola nahi",
            }
        ),
    ),
    (
        "broken_trust_knotted_thread",
        frozenset(
            {
                "kachche dhaage",
                "kacche dhaage",
                "ek ganth",
                "gaantha",
                "ganth toh chhod",
                "broken trust leaves a knot",
                "knotted thread",
            }
        ),
    ),
    (
        "exhausted_from_convincing",
        frozenset(
            {
                "kisi ko manane ki taqat",
                "kisi ko manane ki energy",
                "manane ki taqat nahi bachi",
                "manane ki energy nahi bachi",
                "tired of convincing people",
                "energy left to convince",
            }
        ),
    ),
    (
        "discovery_old_object_frame",
        frozenset(
            {
                "find an old playlist",
                "find that one old notebook",
                "find an old notebook",
                "find an old diary",
                "find an old photo",
                "purani diary milne",
                "purana photo mil",
                "purane phone ki gallery",
            }
        ),
    ),
)

# Lightweight cross-language canonical synonym map (zero external models/APIs).
# Catches pairs like 'taqat nahi bachi' <-> 'energy nahi bachi' and EN<->HI concept mirrors.
_CROSS_LANG_SYNONYMS: dict[str, str] = {
    "taqat": "energy",
    "himmat": "courage",
    "energy": "energy",
    "waqt": "time",
    "samay": "time",
    "time": "time",
    "dost": "friend",
    "dosti": "friendship",
    "yaar": "friend",
    "friend": "friend",
    "friends": "friend",
    "ghar": "home",
    "home": "home",
    "bharosa": "trust",
    "trust": "trust",
    "yaad": "memory",
    "yaadein": "memory",
    "memory": "memory",
    "memories": "memory",
    "gussa": "anger",
    "anger": "anger",
    "khushi": "happiness",
    "sukoon": "peace",
    "peace": "peace",
    "neend": "sleep",
    "sleep": "sleep",
    "koshish": "effort",
    "effort": "effort",
    "aadat": "habit",
    "habit": "habit",
    "pyaar": "love",
    "pyar": "love",
    "mohabbat": "love",
    "love": "love",
    "dil": "heart",
    "heart": "heart",
    "dimaag": "mind",
    "mind": "mind",
    "zindagi": "life",
    "life": "life",
    "log": "people",
    "logon": "people",
    "people": "people",
    "maafi": "forgive",
    "forgive": "forgive",
    "forgiven": "forgive",
    "intezaar": "wait",
    "wait": "wait",
    "paisa": "money",
    "money": "money",
    "sapne": "dream",
    "bachpan": "childhood",
    "childhood": "childhood",
    "rishta": "relationship",
    "rishte": "relationship",
    "relationship": "relationship",
    "galti": "mistake",
    "mistake": "mistake",
    "aawaz": "voice",
    "awaaz": "voice",
    "voice": "voice",
    "naam": "name",
    "name": "name",
    "wajah": "reason",
    "reason": "reason",
    "dard": "pain",
    "pain": "pain",
    "khamoshi": "silence",
    "silence": "silence",
    "silent": "silence",
    "kahen": "say",
    "kahein": "say",
    "bachi": "left",
    "bacha": "left",
    "bache": "left",
    "manane": "convince",
    "convince": "convince",
    "safai": "explain",
    "explain": "explain",
    "explanations": "explain",
}

_QUIET_WORDS = frozenset({"silent", "quiet", "calm", "soft", "still", "shant", "shaant", "chup"})
_LOUD_WORDS = frozenset({"loud", "loudest", "noisy", "wild", "storm", "tufaan", "toofan", "shor"})
_SPELLING_NORM = {
    "wo": "woh",
    "nahin": "nahi",
    "mujhey": "mujhe",
    "mujhay": "mujhe",
    "jyada": "zyada",
    "kyu": "kyun",
    "sawal": "sawaal",
    "jawab": "jawaab",
    "bahot": "bahut",
    "bohot": "bahut",
    "choda": "chhoda",
}


def extract_sentence_skeleton(text: str) -> str | None:
    """Return a coarse abstract sentence skeleton to catch repeated patterns inside a batch."""
    clean = text.strip()
    low = clean.casefold()
    # "Silent oceans.\nLoudest waves." / "Quiet rooms. Loud echoes."
    m_pair = re.match(
        r"^\s*([A-Za-z]+)\s+[A-Za-z]+\s*[.\n!—-]+\s*([A-Za-z]+)\s+[A-Za-z]+\s*[.!?…]*\s*$",
        clean,
    )
    if m_pair:
        a1, a2 = m_pair.group(1).casefold(), m_pair.group(2).casefold()
        if (a1 in _QUIET_WORDS and a2 in _LOUD_WORDS) or (a1 in _LOUD_WORDS and a2 in _QUIET_WORDS):
            return "skel:quiet_loud_adj_noun_pair"
        return "skel:two_beat_adj_noun_pair"
    if re.match(r"^\s*[A-Za-z]{4,14}\s*[.,—-]+\s*not\s+[A-Za-z]{4,14}\s*[.!?]*\s*$", clean, re.I):
        return "skel:x_not_y_micro"
    if re.match(r"^\s*not\s+every\s+\w+(?:\s+\w+)?\s+is\b", low):
        return "skel:not_every_x_is_y"
    if re.match(r"^\s*pov:\s*you\s+(?:finally\s+)?find\s+an?\s+old\b", low):
        return "skel:pov_find_old_object"
    if re.match(r"^\s*some\s+people\s+are\s+(?:just\s+)?\w+\b", low):
        return "skel:some_people_are_x"
    if re.match(
        r"^\s*[A-Za-z]+\s+is\s+(?:just|only)\s+(?:[A-Za-z]+\s+)?[A-Za-z]+\s*[.!?]*\s*$", low
    ):
        return "skel:x_is_just_y"
    return None


def _normalize_spelling_tokens(tokens: list[str]) -> list[str]:
    return [_SPELLING_NORM.get(t, t) for t in tokens]


def _tokens(value: str, *, roman_normalize: bool = False) -> list[str]:
    words = normalize_text(value).split()
    if roman_normalize:
        words = [_ROMAN_VARIANTS.get(word, word) for word in words]
    return words


def _ngrams(value: str, size: int = 3) -> set[str]:
    compact = " ".join(_tokens(value, roman_normalize=True))
    if not compact:
        return set()
    if len(compact) < size:
        return {compact}
    return {compact[index : index + size] for index in range(len(compact) - size + 1)}


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _concept_key(fingerprint: CreativeFingerprint) -> tuple[str | None, str]:
    content = fingerprint.content
    if content.concept_id:
        return content.concept_id.casefold(), "explicit concept ID"
    candidate = normalize_text(
        " ".join(value for value in (content.concept, content.text) if value)
    )
    for key, phrases in _CONCEPT_RULES:
        if any(normalize_text(phrase) in candidate for phrase in phrases):
            return key, "small local multilingual phrase map"
    return None, "no recognized concept evidence"


_CONCEPT_STOP_WORDS = frozenset(
    "a an and are as at be been being but by for from has have how in into is it its of on or"
    " our that the their them they this to was were when where who with you your we".split()
)


def _concept_similarity(left: str, right: str) -> tuple[float, int]:
    """Compare supplied concept descriptions, ignoring connective words and broad labels."""
    left_tokens = {
        token
        for token in _tokens(left, roman_normalize=True)
        if len(token) > 2 and token not in _CONCEPT_STOP_WORDS
    }
    right_tokens = {
        token
        for token in _tokens(right, roman_normalize=True)
        if len(token) > 2 and token not in _CONCEPT_STOP_WORDS
    }
    shared = len(left_tokens & right_tokens)
    union = len(left_tokens | right_tokens)
    overlap = shared / union if union else 0.0
    sequence = SequenceMatcher(
        None,
        normalize_text(left),
        normalize_text(right),
        autojunk=False,
    ).ratio()
    return max(overlap, sequence), shared


def _asset_signals(
    candidate: CreativeFingerprint, prior: CreativeFingerprint
) -> list[SimilaritySignal]:
    left, right = candidate.background, prior.background
    signals: list[SimilaritySignal] = []
    if left.sha256 and right.sha256 and left.sha256.casefold() == right.sha256.casefold():
        signals.append(
            SimilaritySignal("background", 1.0, "high", "Identical background file hash.", "sha256")
        )
    elif (
        left.provider
        and right.provider
        and left.provider_asset_id
        and right.provider_asset_id
        and left.provider.casefold() == right.provider.casefold()
        and left.provider_asset_id.casefold() == right.provider_asset_id.casefold()
    ):
        signals.append(
            SimilaritySignal(
                "background", 1.0, "high", "Same provider asset identity.", "provider ID"
            )
        )
    elif left.perceptual_hash and right.perceptual_hash:
        try:
            distance = (int(left.perceptual_hash, 16) ^ int(right.perceptual_hash, 16)).bit_count()
        except ValueError:
            distance = 64
        if distance <= 6:
            signals.append(
                SimilaritySignal(
                    "background",
                    1.0 - distance / 64,
                    "medium",
                    f"Image perceptual hashes differ by {distance}/64 bits; review visually.",
                    "dHash",
                )
            )
    elif left.sampled_frame_hashes and right.sampled_frame_hashes:
        pairs = list(zip(left.sampled_frame_hashes, right.sampled_frame_hashes, strict=False))
        distances: list[int] = []
        for a, b in pairs[:16]:
            try:
                distances.append((int(a, 16) ^ int(b, 16)).bit_count())
            except ValueError:
                continue
        if distances and sum(distance <= 6 for distance in distances) >= max(
            2, len(distances) // 2
        ):
            signals.append(
                SimilaritySignal(
                    "background",
                    1 - sum(distances) / (64 * len(distances)),
                    "low",
                    "Several supplied sampled-frame hashes are close; "
                    "temporal coverage is limited.",
                    "sampled frame dHash",
                )
            )
    return signals


def compare_fingerprints(
    candidate: CreativeFingerprint,
    prior: CreativeFingerprint,
    *,
    reference_match: bool = False,
) -> SimilarityDecision:
    """Compare two creative works with separate text, concept and asset evidence."""
    signals: list[SimilaritySignal] = []
    reasons: list[str] = []
    guidance: list[str] = []
    left_text = candidate.content.normalized_text
    right_text = prior.content.normalized_text
    exact = bool(left_text and left_text == right_text)
    if exact:
        signals.append(
            SimilaritySignal(
                "content",
                1.0,
                "high",
                "Normalized text is identical.",
                "NFKC + punctuation/space normalization",
            )
        )
        reasons.append("Exact normalized text duplicate.")
        guidance.append(
            "Replace the complete idea with a different human experience; "
            "do not paraphrase this text."
        )
    elif left_text and right_text:
        left_tokens = _normalize_spelling_tokens(
            _tokens(candidate.content.text, roman_normalize=True)
        )
        right_tokens = _normalize_spelling_tokens(_tokens(prior.content.text, roman_normalize=True))
        left_skel = extract_sentence_skeleton(candidate.content.text)
        right_skel = extract_sentence_skeleton(prior.content.text)
        if left_skel and left_skel == right_skel:
            skel_label = left_skel.removeprefix("skel:")
            signals.append(
                SimilaritySignal(
                    "content",
                    0.82,
                    "medium",
                    f"Repeated sentence skeleton ({skel_label}); vary structure.",
                    "structural skeleton match",
                )
            )
            reasons.append(f"Both candidates reuse the same sentence skeleton ({skel_label}).")
            guidance.append("Choose a different grammatical structure and creative angle.")
        if len(left_tokens) >= 2 and left_tokens == right_tokens:
            signals.append(
                SimilaritySignal(
                    "content",
                    0.96,
                    "high",
                    "Roman-Hindi spelling variants normalize to the same token sequence.",
                    "conservative Roman-Hindi spelling map",
                )
            )
            reasons.append(
                "Content differs only by recognized Roman-Hindi transliteration variants."
            )
            guidance.append(
                "Keep the original spelling, but create a genuinely different thought "
                "rather than changing transliteration."
            )
        token_score = _jaccard(set(left_tokens), set(right_tokens))
        char_score = _jaccard(_ngrams(candidate.content.text), _ngrams(prior.content.text))
        sequence_score = SequenceMatcher(None, left_text, right_text, autojunk=False).ratio()
        # Content-word overlap with cross-language canonical synonyms catches
        # paraphrases like 'manane ki taqat nahi bachi' <-> 'manane ki energy nahi bachi'.
        left_cw = {
            _CROSS_LANG_SYNONYMS.get(t, t)
            for t in left_tokens
            if len(t) > 2 and t not in _CONCEPT_STOP_WORDS
        }
        right_cw = {
            _CROSS_LANG_SYNONYMS.get(t, t)
            for t in right_tokens
            if len(t) > 2 and t not in _CONCEPT_STOP_WORDS
        }
        cw_overlap = _jaccard(left_cw, right_cw) if left_cw and right_cw else 0.0
        if (
            len(left_tokens) >= 5
            and len(right_tokens) >= 5
            and (
                sequence_score >= 0.90
                or (char_score >= 0.84 and token_score >= 0.78)
                or (len(left_cw) >= 4 and len(right_cw) >= 4 and cw_overlap >= 0.68)
            )
        ):
            score = max(sequence_score, 0.55 * char_score + 0.45 * token_score, cw_overlap)
            signals.append(
                SimilaritySignal(
                    "content",
                    score,
                    "high" if sequence_score >= 0.95 else "medium",
                    "Strong lexical and phrase overlap; this is a heuristic duplicate warning.",
                    "sequence + character/token n-grams + content-word overlap",
                )
            )
            reasons.append("Text is a strong near-duplicate under calibrated lexical rules.")
            guidance.append(
                "Keep the broad theme only if useful; change the situation, realization, "
                "and narrative structure."
            )
    candidate_key, candidate_method = _concept_key(candidate)
    prior_key, prior_method = _concept_key(prior)
    same_explicit_concept = bool(
        candidate.content.concept_id
        and prior.content.concept_id
        and candidate.content.concept_id.casefold() == prior.content.concept_id.casefold()
    )
    same_mapped_concept = bool(candidate_key and candidate_key == prior_key)
    if same_explicit_concept or same_mapped_concept:
        confidence = "high" if same_explicit_concept else "medium"
        method = (
            "explicit concept ID"
            if same_explicit_concept
            else candidate_method + "; " + prior_method
        )
        signals.append(
            SimilaritySignal(
                "concept",
                1.0 if same_explicit_concept else 0.82,
                confidence,
                "Candidates share an explicit or locally mapped creative concept; "
                "human review is recommended.",
                method,
            )
        )
        reasons.append(
            "Possible concept-level repetition; the method does not establish semantic equivalence."
        )
        guidance.append(
            "Keep the category only if it fits; explore a different emotional realization "
            "or point of view."
        )
    elif candidate.content.concept and prior.content.concept:
        score, shared_terms = _concept_similarity(candidate.content.concept, prior.content.concept)
        left_pcw = {
            t
            for t in _normalize_spelling_tokens(
                _tokens(candidate.content.concept, roman_normalize=True)
            )
            if len(t) > 2 and t not in _CONCEPT_STOP_WORDS
        }
        right_pcw = {
            t
            for t in _normalize_spelling_tokens(
                _tokens(prior.content.concept, roman_normalize=True)
            )
            if len(t) > 2 and t not in _CONCEPT_STOP_WORDS
        }
        premise_overlap = _jaccard(left_pcw, right_pcw) if (left_pcw and right_pcw) else 0.0
        if (score >= 0.76 and shared_terms >= 3) or (
            len(left_pcw) >= 3 and len(right_pcw) >= 3 and premise_overlap >= 0.65
        ):
            signals.append(
                SimilaritySignal(
                    "concept",
                    max(score, premise_overlap if premise_overlap >= 0.65 else 0.0),
                    "medium",
                    "Supplied concept descriptions share a specific lexical core.",
                    "normalized concept token overlap and sequence ratio",
                )
            )
            reasons.append("Supplied concept labels are close; inspect before reusing the idea.")
            guidance.append(
                "Retain the emotional category while choosing a distinct underlying observation."
            )
    if (
        candidate.content.structure
        and prior.content.structure
        and candidate.content.structure.casefold() == prior.content.structure.casefold()
        and candidate.content.perspective
        and prior.content.perspective
        and candidate.content.perspective.casefold() == prior.content.perspective.casefold()
    ):
        signals.append(
            SimilaritySignal(
                "writing_structure",
                0.62,
                "medium",
                "The supplied writing-structure and perspective labels repeat.",
                "typed metadata equality",
            )
        )
        reasons.append("The writing format and perspective have recently repeated together.")
        guidance.append("Explore another narrative structure only if it suits the idea naturally.")
    signals.extend(_asset_signals(candidate, prior))
    if any(item.dimension == "background" for item in signals):
        reasons.append(
            "Background identity or perceptual similarity requires review; "
            "production eligibility is unchanged."
        )
        guidance.append(
            "Choose a different eligible scene if the match is accidental; "
            "preserve theme rather than the same asset."
        )

    typography_fields = (
        "font_family",
        "font_category",
        "size_category",
        "weight",
        "alignment",
        "placement",
        "line_structure",
    )
    shared_typography = sum(
        getattr(candidate.typography, name) is not None
        and getattr(candidate.typography, name) == getattr(prior.typography, name)
        for name in typography_fields
    )
    if shared_typography >= 3:
        signals.append(
            SimilaritySignal(
                "typography",
                min(0.90, 0.45 + 0.1 * shared_typography),
                "medium",
                f"{shared_typography} typography fingerprint properties repeat.",
                "typed field comparison",
            )
        )
        guidance.append(
            "Use font and placement changes only when the text and negative space support them."
        )
    music_same = bool(
        candidate.music.track_id
        and prior.music.track_id
        and candidate.music.track_id == prior.music.track_id
    )
    if music_same:
        signals.append(
            SimilaritySignal("music", 1.0, "high", "Verified track identity repeats.", "track ID")
        )
    elif (
        candidate.music.artist
        and prior.music.artist
        and candidate.music.artist.casefold() == prior.music.artist.casefold()
        and not (
            candidate.music.title
            and prior.music.title
            and normalize_text(candidate.music.title) == normalize_text(prior.music.title)
        )
    ):
        signals.append(
            SimilaritySignal(
                "music_artist",
                0.72,
                "medium",
                "The same artist is recommended; recommendation does not prove selection or use.",
                "artist identity",
            )
        )
    elif (
        candidate.music.title
        and prior.music.title
        and candidate.music.artist
        and prior.music.artist
        and normalize_text(candidate.music.title) == normalize_text(prior.music.title)
        and candidate.music.artist.casefold() == prior.music.artist.casefold()
    ):
        signals.append(
            SimilaritySignal(
                "music_catalog_duplicate",
                0.80,
                "medium",
                "Title and artist repeat under separate track IDs; version identity needs review.",
                "normalized title and artist",
            )
        )
    repeated_dimensions = {signal.dimension for signal in signals} & {
        "background",
        "typography",
        "music",
        "concept",
    }
    if len(repeated_dimensions) >= 3:
        signals.append(
            SimilaritySignal(
                "combined",
                0.78,
                "medium",
                "Several independent creative dimensions repeat together; "
                "review for a predictable combination.",
                "multi-dimension fingerprint",
            )
        )
        reasons.append("A repeated combination spans multiple creative dimensions.")
        guidance.append(
            "Keep the emotional through-line while changing coherent components, not only a font."
        )

    if exact:
        decision = "reject"
    elif any(signal.dimension == "content" and signal.confidence == "high" for signal in signals):
        decision = "review_required"
    elif signals:
        decision = "warning"
    else:
        decision = "pass"
    if reference_match:
        reasons.append(
            "Compared against an authorized local reference observation; "
            "this is not a copyright determination."
        )
        if decision == "pass":
            decision = "warning"
        guidance.append(
            "Use only generalized traits; do not reproduce reference wording, media "
            "or distinctive design."
        )
    penalty = min(
        0.25,
        sum(
            0.08 if signal.dimension in {"content", "concept"} else 0.04
            for signal in signals
            if signal.dimension in {"content", "concept", "background", "typography", "music"}
        ),
    )
    return SimilarityDecision(
        candidate.fingerprint_id,
        prior.fingerprint_id,
        decision,
        tuple(signals),
        tuple(dict.fromkeys(reasons)),
        tuple(dict.fromkeys(guidance)),
        penalty,
    )


@dataclass(frozen=True)
class OriginalityEvaluation:
    fingerprint_id: str
    decision: str
    matches: tuple[SimilarityDecision, ...]
    diversity: dict[str, object]
    guidance: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class OriginalityEngine:
    """Evaluate a candidate against bounded history; all decisions remain local and explainable."""

    def compare(
        self, candidate: CreativeFingerprint, prior: CreativeFingerprint
    ) -> SimilarityDecision:
        return compare_fingerprints(candidate, prior)

    def evaluate(
        self,
        candidate: CreativeFingerprint,
        history: tuple[CreativeFingerprint, ...] | list[CreativeFingerprint] = (),
        *,
        reference_fingerprints: tuple[CreativeFingerprint, ...] = (),
        reference_text_hashes: set[str] | None = None,
    ) -> OriginalityEvaluation:
        comparisons = [
            compare_fingerprints(candidate, prior)
            for prior in history
            if prior.fingerprint_id != candidate.fingerprint_id
        ]
        comparisons.extend(
            compare_fingerprints(candidate, prior, reference_match=True)
            for prior in reference_fingerprints
            if prior.fingerprint_id != candidate.fingerprint_id
        )
        comparisons.sort(
            key=lambda item: (
                item.decision == "reject",
                item.decision == "review_required",
                len(item.signals),
            ),
            reverse=True,
        )
        local_reference_match = bool(
            reference_text_hashes
            and hashlib.sha256(
                unicodedata.normalize("NFKC", candidate.content.text.strip())
                .casefold()
                .encode("utf-8")
            ).hexdigest()
            in reference_text_hashes
        )
        if local_reference_match:
            comparisons.insert(
                0,
                SimilarityDecision(
                    candidate.fingerprint_id,
                    "private-reference-text-hash-match",
                    "reject",
                    (
                        SimilaritySignal(
                            "reference_text",
                            1.0,
                            "high",
                            "Exact normalized text hash matched the local private "
                            "reference corpus.",
                            "local SHA-256 comparison",
                        ),
                    ),
                    (
                        "Exact local reference-text hash match; source text and reference "
                        "identity were not loaded into the report.",
                    ),
                    (
                        "Replace the wording and underlying observation; use generalized "
                        "traits only.",
                    ),
                ),
            )
        hard_reject = any(item.decision == "reject" for item in comparisons)
        review = any(item.decision == "review_required" for item in comparisons)
        warnings = any(item.decision == "warning" for item in comparisons)
        diversity = self.diversity_summary(candidate, history)
        decision = (
            "reject"
            if hard_reject
            else "review_required"
            if review
            else "warning"
            if warnings
            else "pass"
        )
        return OriginalityEvaluation(
            candidate.fingerprint_id,
            decision,
            tuple(comparisons[:12]),
            diversity,
            tuple(
                dict.fromkeys(
                    guidance for match in comparisons[:4] for guidance in match.variation_guidance
                )
            ),
        )

    def diversity_summary(
        self,
        candidate: CreativeFingerprint,
        history: tuple[CreativeFingerprint, ...] | list[CreativeFingerprint],
    ) -> dict[str, object]:
        active = list(history)
        dimensions = {
            "language": (candidate.content.language, "content", "language"),
            "category": (candidate.content.category, "content", "category"),
            "tone": (candidate.content.emotional_tone, "content", "emotional_tone"),
            "structure": (candidate.content.structure, "content", "structure"),
            "scene": (candidate.background.scene_category, "background", "scene_category"),
            "background_type": (
                candidate.background.background_type,
                "background",
                "background_type",
            ),
            "atmosphere": (candidate.background.atmosphere, "background", "atmosphere"),
            "font_family": (candidate.typography.font_family, "typography", "font_family"),
            "font_category": (candidate.typography.font_category, "typography", "font_category"),
            "placement": (candidate.typography.placement, "typography", "placement"),
            "music_track": (candidate.music.track_id, "music", "track_id"),
            "music_artist": (candidate.music.artist, "music", "artist"),
            "music_mood": (candidate.music.mood, "music", "mood"),
        }
        counts: dict[str, int] = {}
        repeated: list[str] = []
        for name, (value, section, attribute) in dimensions.items():
            if value is None or not str(value).strip():
                continue
            count = sum(
                str(getattr(getattr(item, section), attribute, None) or "").casefold()
                == str(value).casefold()
                for item in active
            )
            counts[name] = count
            if count >= 2 and name not in {"language", "category"}:
                repeated.append(name)
        # A broad category is context, not a rejection criterion.
        penalty = min(0.25, 0.04 * len(repeated))
        guidance: list[str] = []
        if "scene" in repeated or "background_type" in repeated:
            guidance.append(
                "Consider a different scene or background mode if it still supports the idea."
            )
        if "font_family" in repeated or "placement" in repeated:
            guidance.append(
                "Let negative space and readability choose typography; vary only where "
                "composition allows."
            )
        if "music_artist" in repeated or "music_track" in repeated:
            guidance.append("Choose another equally suitable artist or track when available.")
        return {
            "history_count": len(active),
            "dimension_counts": counts,
            "repeated_dimensions": repeated,
            "soft_penalty": penalty,
            "guidance": guidance,
            "comparison_scope": "bounded local history; no global uniqueness claim",
        }
