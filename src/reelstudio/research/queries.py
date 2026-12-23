"""Configurable multilingual query construction using coarse local knowledge labels."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from reelstudio.knowledge.base import KnowledgeError, query_knowledge
from reelstudio.research.models import ResearchQuery

_CATEGORY_TERMS = {
    "love": ("love", "relationship", "long distance", "pyaar", "रिश्ता"),
    "heartbreak": ("heartbreak", "breakup", "moving on", "dil tootna", "जुदाई"),
    "friendship": ("friendship", "college friends", "dosti", "दोस्ती", "college life"),
    "nostalgia": ("nostalgia", "school memories", "bachpan", "बचपन", "old friends"),
    "motivation": ("student goals", "exam motivation", "mehnat", "मेहनत", "college life"),
    "life": ("young adult life", "life observations", "zindagi", "ज़िंदगी", "relatable"),
    "humor": ("relatable humor", "college humor", "exam jokes", "Hinglish comedy", "student life"),
    "shayari": ("Hindi shayari", "emotional poetry", "दिल की बात", "mohabbat", "Hinglish poetry"),
    "pov": ("relatable POV", "college POV", "relationship POV", "dosti POV", "young adult"),
}
_LANGUAGE_TERMS = {
    "English": ("English", "short-form video"),
    "Hindi": ("Hindi", "short video"),
    "Hinglish": ("Hinglish", "short-form video"),
}
_SAFE_KB_ATTRIBUTES = {
    ("content", "format"),
    ("emotion", "primary"),
    ("aesthetic", "primary"),
    ("background", "environment"),
    ("typography", "font_category"),
    ("composition", "style"),
}
_TERM_CLEAN = re.compile(r"[^\w\s-]+", re.UNICODE)


def build_queries(
    project_root: Path,
    *,
    categories: tuple[str, ...] = ("friendship", "humor", "love", "nostalgia", "pov", "shayari"),
    languages: tuple[str, ...] = ("English", "Hindi", "Hinglish"),
    region: str = "IN",
    window: str = "7d",
    limit: int = 6,
) -> tuple[ResearchQuery, ...]:
    """Build diverse query intents; KB inputs are supported coarse labels only."""
    if not 1 <= limit <= 20:
        raise ValueError("Query limit must be between 1 and 20.")
    unknown_languages = set(languages) - set(_LANGUAGE_TERMS)
    if unknown_languages:
        raise ValueError("Supported query languages are English, Hindi and Hinglish.")
    if not re.fullmatch(r"[A-Z]{2}", region):
        raise ValueError("Region must be an uppercase ISO country code.")
    output: list[ResearchQuery] = []
    for category in categories:
        normalized = category.strip().casefold()
        terms = _CATEGORY_TERMS.get(normalized)
        if not terms:
            continue
        for language in languages:
            kb_terms = _knowledge_terms(project_root, normalized, language)
            chosen = terms[0 if language == "English" else 2 if language == "Hindi" else 1]
            language_hint = _LANGUAGE_TERMS[language][0]
            query_terms = [
                chosen,
                language_hint,
                "India",
                "short-form creator formats",
                *kb_terms[:2],
            ]
            text = " ".join(dict.fromkeys(_clean_term(item) for item in query_terms if item))
            output.append(
                ResearchQuery(
                    category=normalized,
                    language=language,
                    region=region,
                    window=window,
                    text=text,
                    format_hint="short-form creator content",
                )
            )
            if len(output) >= limit:
                return tuple(output)
    return tuple(output)


def _knowledge_terms(project_root: Path, category: str, language: str) -> list[str]:
    try:
        response = query_knowledge(
            project_root,
            {"category": category, "language": language},
            limit=2,
        )
    except (KnowledgeError, OSError, ValueError):
        return []
    results = response.get("results", [])
    terms: list[str] = []
    for result in results:
        profile: Any = result.get("profile", {}) if isinstance(result, dict) else {}
        if not isinstance(profile, dict) or int(profile.get("support_count", 0)) < 3:
            continue
        for trait in (*profile.get("signature", []), *profile.get("shared_features", [])):
            if not isinstance(trait, dict):
                continue
            identity = (str(trait.get("dimension", "")), str(trait.get("attribute", "")))
            support = trait.get("support_count", profile.get("support_count", 0))
            value = str(trait.get("value", "")).strip()
            if identity not in _SAFE_KB_ATTRIBUTES or not isinstance(support, int) or support < 3:
                continue
            cleaned = _clean_term(value)
            if 2 <= len(cleaned) <= 36 and cleaned.casefold() not in {x.casefold() for x in terms}:
                terms.append(cleaned)
    return terms[:4]


def _clean_term(value: str) -> str:
    return " ".join(_TERM_CLEAN.sub(" ", value).split())[:36]
