"""Local, lightweight transformation of creative briefs into media-search concepts."""

from __future__ import annotations

import re

from reelstudio.media.background_models import BackgroundBrief

_WORD = re.compile(r"[\w'-]+", re.UNICODE)
_STOPWORDS = frozenset(
    "a an and are as at be been but by for from had has have he her his i if in is it its "
    "me my of on or our she so than that the their them there they this to too was we were "
    "what when where who with you your just only someone people today still after before".split()
)


def build_search_queries(brief: BackgroundBrief, *, limit: int = 4) -> tuple[str, ...]:
    """Build literal subject-led queries with preferences kept as optional modifiers."""
    if not 1 <= limit <= 8:
        raise ValueError("Query limit must be between 1 and 8.")
    anchors: list[str] = []
    for value in (*brief.essential_subjects, brief.subject, brief.concept):
        normalized = _clean_phrase(value)
        if normalized and normalized.casefold() not in {item.casefold() for item in anchors}:
            anchors.append(normalized)
    if not anchors:
        anchors.extend(_content_keywords(brief.text))
    if not anchors and brief.category:
        anchors.append(brief.category.strip())
    if not anchors:
        raise ValueError("Provide a visual subject, concept, text, or category.")

    modifiers = [
        _clean_phrase(value)
        for value in (*brief.aesthetic_preferences, brief.emotional_tone)
        if value.strip()
    ]
    queries = [_compact(" ".join((anchor, *modifiers[:1]))) for anchor in anchors[:limit]]
    if not brief.essential_subjects and len(anchors) == 1 and modifiers:
        queries.append(_compact(" ".join((anchors[0], *modifiers[:2]))))
    queries = [query for query in queries if 1 <= len(query) <= 100]
    deduplicated: list[str] = []
    seen: set[str] = set()
    for query in queries:
        key = query.casefold()
        if key not in seen:
            seen.add(key)
            deduplicated.append(query)
    return tuple(deduplicated[:limit])


def _content_keywords(text: str) -> list[str]:
    words = [item.casefold() for item in _WORD.findall(text) if item.isascii()]
    useful: list[str] = []
    for word in words:
        if len(word) < 4 or word in _STOPWORDS or word.isdigit() or word in useful:
            continue
        useful.append(word)
        if len(useful) == 3:
            break
    return useful


def _clean_phrase(value: str) -> str:
    return _compact(" ".join(_WORD.findall(value))[:100])


def _compact(value: str) -> str:
    return " ".join(value.split())[:100]
