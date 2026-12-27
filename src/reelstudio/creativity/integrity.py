"""Deterministic, deliberately modest content integrity checks."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

from reelstudio.creativity.models import CandidateCheck, Language

_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_LATIN = re.compile(r"[A-Za-z]")
_WORD = re.compile(r"[\w\u0900-\u097f]+", re.UNICODE)
_ROMAN_HINDI_MARKERS = frozenset(
    "aaj ab agar aisa aise apna apne apni aate aaya baat bahut bas bekaar bhai "
    "bhi bol chahiye chhoti chhutti dard dil din dost dosti dono duniya ehsaas "
    "gaya gayi ghar hai hain ho hona hoga hota hoti hum humne intezaar isliye "
    "jaise jaldi jeena kab kabhi kahan kaise kaha kar kare karke karta karti "
    "karte karna karne karoge kaun ki kisi ko kuch kya kyun lekin log mai "
    "mera mere meri mein mujhe nahi nahin pyaar raat raha rahi raho roz sab "
    "saath sach se sukoon socha ta tha thi toh tum tumhara tumhari tumhe tera "
    "tere us usne waqt yaar zindagi zara zaroori par dekh lagta khud jab "
    "sikh leta alag bachane khareedari khol baith jaati jaata yaad achha hoon "
    "sach mein apna apni tumse hum dono".split()
)
_ROMAN_HINDI_ALIASES = {
    "acha": "achha",
    "accha": "achha",
    "achha": "achha",
    "bahot": "bahut",
    "bohot": "bahut",
    "bhot": "bahut",
    "he": "hai",
    "hain": "hai",
    "hai": "hai",
    "hun": "hoon",
    "hoon": "hoon",
    "krna": "karna",
    "karna": "karna",
    "krke": "karke",
    "karke": "karke",
    "kyu": "kyun",
    "kyun": "kyun",
    "main": "mein",
    "mein": "mein",
    "mai": "mai",
    "me": "mein",
    "muje": "mujhe",
    "mujhe": "mujhe",
    "mujhay": "mujhe",
    "nhi": "nahi",
    "nahin": "nahi",
    "nahi": "nahi",
    "pyar": "pyaar",
    "pyaar": "pyaar",
    "rha": "raha",
    "raha": "raha",
    "rhi": "rahi",
    "rahi": "rahi",
    "tho": "toh",
    "toh": "toh",
}
_ENGLISH_MIX_CUES = frozenset(
    "actually awkward balance bank but call class coffee confidence daily decide "
    "dinner ever feel friendship friendships full funny group home idea just "
    "best break fail friend friends message movie photo phone permission people plan "
    "planning pose reached reminder schedule remember save simple story text think time "
    "trip trust weekend work a after and are "
    "become because can child else exactly every how last likes more most old "
    "one person place someone start street than was who you speed zone relationship "
    "online sale free delivery shopping shipping charge nobel prize productive screen "
    "weekly report humility shipping charge returns money grocery package meeting "
    "coffee weekend playlist commute boring scary exam plan momos better old photo "
    "instantly wins rest silent phone college instagram reel shared waiting train "
    "some make ordinary afternoon city looked different rain laugh voice note midnight "
    "friend sent before movie started bus arrived office closed stayed early anyway "
    "favorite song change whole evening sunday kitchen quieter found route cab late "
    "least have scene slow reply went straight phase heartbreak convince silent mode".split()
)
_RECOGNIZABLE_CLICHE_PATTERNS = (
    re.compile(r"\bpeace\s+(?:was|is|means)\s+(?:an?\s+)?empty\s+room\b", re.I),
    re.compile(r"\bpeople\s+(?:are|were)\s+(?:just\s+)?paths?\s*,?\s+not\s+destinations?\b", re.I),
    re.compile(r"\b(?:kuch\s+)?log\s+raste\s+me\s+milte\s+hai(?:n)?\b.*\bmanzil\b", re.I),
)


def detect_script(text: str) -> str:
    scripts = {unicodedata.name(char, "").split(" ", 1)[0] for char in text if char.isalpha()}
    if not scripts:
        return "other"
    if len(scripts) > 1:
        return "mixed"
    return {"LATIN": "latin", "DEVANAGARI": "devanagari", "ARABIC": "arabic"}.get(
        next(iter(scripts)), "other"
    )


def classify_latin_language(text: str) -> str | None:
    """Classify only supported Latin-script samples; mixed/unsupported scripts stay unknown."""
    if detect_script(text) != "latin":
        return None
    hindi = roman_hindi_marker_count(text)
    english = english_mix_marker_count(text)
    if hindi >= 1 and english >= 1:
        return "Hinglish"
    if hindi >= 2 and english == 0:
        return "Hindi"
    if english >= 2 and hindi == 0:
        return "English"
    return None


def check_candidate(
    text: str,
    language: Language,
    *,
    minimum_words: int | None,
    maximum_words: int | None,
    reference_hashes: set[str],
    requested_language: Language | None = None,
) -> CandidateCheck:
    reasons: list[str] = []
    warnings: list[str] = []
    clean = text.strip()
    words = _WORD.findall(clean)
    script = detect_script(clean)
    if requested_language is not None and language != requested_language:
        reasons.append("requested_language_mismatch")
    if not clean or len(clean) < 2:
        reasons.append("empty_or_too_short")
    if len(clean) > 900:
        reasons.append("excessive_display_length")
    if script != "latin":
        reasons.append("production_text_requires_latin_script")
    hindi_count = roman_hindi_marker_count(clean)
    if language == "Hindi" and hindi_count < 2:
        reasons.append("hindi_expected_roman_hindi")
    if language == "English" and hindi_count:
        reasons.append("english_contains_roman_hindi_markers")
    if language == "Hinglish":
        mixture_issue = hinglish_language_issue(clean)
        if mixture_issue:
            reasons.append(mixture_issue)
            if mixture_issue == "hinglish_language_uncertain":
                warnings.append(
                    "Language evidence is too short or ambiguous for automatic approval."
                )
    if familiar_cliche_issue(clean):
        reasons.append("familiar_social_media_cliche")
    supported_scripts = {"LATIN"}
    if any(
        char.isalpha() and not any(name in unicodedata.name(char, "") for name in supported_scripts)
        for char in clean
    ):
        reasons.append("unsupported_script_character")
    if minimum_words is not None and len(words) < minimum_words:
        warnings.append("below_requested_minimum_words")
    if maximum_words is not None and len(words) > maximum_words:
        warnings.append("above_requested_maximum_words")
    if re.search(r"(?im)^\s*(rationale|explanation|analysis|response)\s*:", clean):
        reasons.append("embedded_explanation_or_schema_label")
    normalized = unicodedata.normalize("NFKC", clean).casefold()
    if hashlib.sha256(normalized.encode()).hexdigest() in reference_hashes:
        reasons.append("exact_local_reference_text_match")
    return CandidateCheck(not reasons, tuple(warnings), tuple(reasons))


def has_roman_hindi_marker(text: str) -> bool:
    """Return whether text contains recognizable Hindi vocabulary in Latin script."""
    return roman_hindi_marker_count(text) > 0


def roman_hindi_marker_count(text: str) -> int:
    tokens = _normalized_hindi_tokens(text)
    return len(tokens & _ROMAN_HINDI_MARKERS)


def english_mix_marker_count(text: str) -> int:
    tokens = {token.casefold() for token in _WORD.findall(text)}
    return len(tokens & _ENGLISH_MIX_CUES)


def hinglish_language_issue(text: str) -> str | None:
    """Return a specific mixed-language failure or uncertainty reason, if present."""
    tokens = _WORD.findall(text)
    hindi = roman_hindi_marker_count(text)
    english = english_mix_marker_count(text)
    if hindi and english:
        return None
    if len(tokens) <= 4 or not (hindi or english):
        return "hinglish_language_uncertain"
    return "hinglish_english_only" if not hindi else "hinglish_roman_hindi_only"


def familiar_cliche_issue(text: str) -> str | None:
    """Reject a small explicit set of repeated formulations, not creative quality in general."""
    return (
        "familiar_social_media_cliche"
        if any(pattern.search(text) for pattern in _RECOGNIZABLE_CLICHE_PATTERNS)
        else None
    )


def _normalized_hindi_tokens(text: str) -> set[str]:
    return {
        _ROMAN_HINDI_ALIASES.get(token.casefold(), token.casefold())
        for token in _WORD.findall(text)
    }


def batch_similarity(left: str, right: str) -> float:
    """Token-set Jaccard is a lightweight near-duplicate signal, not semantic similarity."""
    left_tokens = {token.casefold() for token in _WORD.findall(left)}
    right_tokens = {token.casefold() for token in _WORD.findall(right)}
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def load_reference_text_hashes(root: Path) -> set[str]:
    """Hash local visible-text fields for exact-match checks without returning text to callers."""
    path = root / "data" / "references.sqlite3"
    if not path.exists():
        return set()
    hashes: set[str] = set()
    try:
        with sqlite3.connect(path) as db:
            rows = db.execute("SELECT result_json FROM semantic_analyses WHERE status='complete'")
            for (payload,) in rows:
                try:
                    data = json.loads(payload)
                except (TypeError, json.JSONDecodeError):
                    continue
                for observation in data.get("observations", []):
                    if (
                        observation.get("dimension") != "content"
                        or observation.get("attribute") != "visible_text"
                    ):
                        continue
                    value = observation.get("value")
                    texts = value if isinstance(value, list) else [value]
                    for text in texts:
                        if isinstance(text, str) and text.strip():
                            normalized = unicodedata.normalize("NFKC", text.strip()).casefold()
                            hashes.add(hashlib.sha256(normalized.encode()).hexdigest())
    except sqlite3.Error:
        return set()
    return hashes
