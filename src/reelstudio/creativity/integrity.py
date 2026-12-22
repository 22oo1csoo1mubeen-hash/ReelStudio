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
    "aaj abhi achha achchi apna apne apni baat bas bhai bol chahiye dost dosti "
    "ghar hai hain ho hona hoga hota hoti hum humne jaise kabhi kaise kaha kar "
    "kare karke karta karti karte karna karne karoge ki ko kya kyun lekin "
    "mera mere meri mann mein mujhe nahi nahin pyaar raat raha rahi raho sab "
    "se tum tumhara tumhari tumhe tera tere tha thi toh usne yaar zindagi khud bhi".split()
)


def detect_script(text: str) -> str:
    devanagari, latin = bool(_DEVANAGARI.search(text)), bool(_LATIN.search(text))
    if devanagari and latin:
        return "mixed"
    if devanagari:
        return "devanagari"
    if latin:
        return "latin"
    return "other"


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
    if language == "Hindi" and script != "devanagari":
        reasons.append("hindi_expected_devanagari")
    if language == "English" and script != "latin":
        reasons.append("english_expected_latin")
    if language == "Hinglish" and script not in {"latin", "mixed"}:
        reasons.append("hinglish_expected_roman_or_mixed_script")
    if language == "Hinglish" and script == "latin" and not has_roman_hindi_marker(clean):
        reasons.append("hinglish_english_only_or_no_hindi_marker")
    supported_scripts = (
        {"LATIN", "DEVANAGARI"}
        if language == "Hinglish"
        else {"DEVANAGARI" if language == "Hindi" else "LATIN"}
    )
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
    """Require a recognizable Roman-script Hindi token for Latin-only Hinglish labels."""
    tokens = {token.casefold() for token in _WORD.findall(text)}
    return bool(tokens & _ROMAN_HINDI_MARKERS)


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
