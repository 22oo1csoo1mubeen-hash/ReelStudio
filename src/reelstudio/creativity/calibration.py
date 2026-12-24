"""Configurable owner-approved illustrative examples for relevant few-shot guidance."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_ALIASES = {
    "romance": {"love", "romance", "romantic"},
    "heartbreak": {"heartbreak", "separation", "sadness", "emotion"},
    "humor": {"humor", "funny", "comedy", "playful"},
    "friendship": {"friendship", "friends"},
    "nostalgia": {"nostalgia", "memory", "memories"},
    "life": {"life", "reflection", "reflective"},
    "motivation": {"motivation", "inspiration", "inspiring"},
    "shayari": {"shayari", "poetry", "poetic"},
    "pov": {"pov"},
}
_ALIASES["love"] = {"love", "romance", "romantic"}


def load_examples(root: Path) -> tuple[dict[str, Any], ...]:
    path = root / "config" / "creative-calibration.json"
    if not path.exists():
        return ()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        values = payload["examples"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError("Creative calibration configuration is invalid") from exc
    if not isinstance(values, list):
        raise ValueError("Creative calibration examples must be a list")
    return tuple(item for item in values if isinstance(item, dict))


def select_examples(
    examples: tuple[dict[str, Any], ...],
    *,
    language: str | None,
    category: str | None,
    format: str | None,
    limit: int = 2,
) -> tuple[dict[str, str], ...]:
    """Select relevant examples and prefer a stored Latin variant for Hindi output."""
    category_terms = _terms(category)
    format_terms = _terms(format)
    ranked: list[tuple[int, int, dict[str, Any]]] = []
    for index, item in enumerate(examples):
        if language and item.get("language") != language:
            continue
        themes = set().union(*(_ALIASES.get(term, {term}) for term in item.get("themes", [])))
        formats = {_normal(value) for value in item.get("formats", [])}
        theme_score = 2 if category_terms & themes else 0
        format_score = (
            1
            if any(term in format_terms or term in " ".join(format_terms) for term in formats)
            else 0
        )
        if not theme_score and not format_score:
            continue
        ranked.append((theme_score + format_score, -index, item))
    ranked.sort(reverse=True, key=lambda entry: (entry[0], entry[1]))
    return tuple(
        {
            "id": str(item["id"]),
            "language": str(item["language"]),
            "text": str(
                item.get("roman_text", item["text"]) if language == "Hindi" else item["text"]
            ),
        }
        for _, _, item in ranked[:limit]
    )


def _normal(value: str) -> str:
    return re.sub(r"[^\w]+", " ", value.casefold()).strip()


def _terms(value: str | None) -> set[str]:
    if not value:
        return set()
    normalized = _normal(value)
    terms = set(normalized.split())
    if normalized in _ALIASES:
        terms |= _ALIASES[normalized]
    return terms
