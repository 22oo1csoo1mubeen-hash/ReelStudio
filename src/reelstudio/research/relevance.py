"""Conservative deterministic relevance tags, with source-specific limits."""

from __future__ import annotations

import re

_TERMS = {
    "love": (
        "love",
        "relationship",
        "couple",
        "romance",
        "pyaar",
        "mohabbat",
        "\u092a\u094d\u092f\u093e\u0930",
        "\u092a\u094d\u0930\u0947\u092e",
        "\u0930\u093f\u0936\u094d\u0924\u093e",
    ),
    "heartbreak": (
        "heartbreak",
        "breakup",
        "moving on",
        "ex partner",
        "\u091c\u0941\u0926\u093e\u0908",
        "\u0926\u093f\u0932 \u091f\u0942\u091f\u0928\u093e",
        "\u092c\u093f\u091b\u0921\u093c\u0928\u093e",
    ),
    "friendship": (
        "friendship",
        "friend",
        "dosti",
        "\u0926\u094b\u0938\u094d\u0924\u0940",
        "\u092f\u093e\u0930",
        "\u0926\u094b\u0938\u094d\u0924",
        "college friends",
        "bestie",
    ),
    "nostalgia": (
        "nostalgia",
        "school memories",
        "childhood",
        "bachpan",
        "\u092c\u091a\u092a\u0928",
        "\u092a\u0941\u0930\u093e\u0928\u0947 \u0926\u093f\u0928",
        "\u0938\u094d\u0915\u0942\u0932 \u0915\u0940 \u092f\u093e\u0926\u0947\u0902",
    ),
    "motivation": (
        "motivation",
        "student motivation",
        "exam motivation",
        "mehnat",
        "keep going",
        "hard work",
        "\u092e\u0947\u0939\u0928\u0924",
        "\u092a\u0930\u0940\u0915\u094d\u0937\u093e",
        "\u0932\u0915\u094d\u0937\u094d\u092f",
    ),
    "life": (
        "life lesson",
        "young adult",
        "zindagi",
        "\u091c\u093c\u093f\u0902\u0926\u0917\u0940",
        "\u091c\u093f\u0902\u0926\u0917\u0940",
        "\u091c\u0940\u0935\u0928",
        "life observation",
    ),
    "humor": (
        "humor",
        "humour",
        "comedy",
        "funny",
        "relatable humor",
        "relatable humour",
        "\u092e\u091c\u093c\u093e\u0915",
        "\u0939\u093e\u0938\u094d\u092f",
        "\u0939\u0901\u0938\u0940",
    ),
    "shayari": (
        "shayari",
        "poetry",
        "poem",
        "\u0936\u093e\u092f\u0930\u0940",
        "\u0915\u0935\u093f\u0924\u093e",
        "\u0915\u0935\u093f",
        "mohabbat",
    ),
    "pov": ("pov", "point of view", "relatable moment", "college life"),
}
_FORMAT_TERMS = {
    "serialized_story": ("microdrama", "mini-series", "serialised", "serialized"),
    "short_form": ("shorts", "short-form", "vertical video", "short video"),
    "pov": ("pov", "point of view"),
    "creator_interview": ("creator interview", "creator story", "creator stories"),
}
_SEARCH_INTEREST_TERMS = {
    "love": ("relationship", "long distance relationship", "romance", "pyaar", "mohabbat"),
    "heartbreak": ("heartbreak", "breakup", "moving on", "broken heart"),
    "friendship": ("friendship", "college friends", "student friends", "dosti"),
    "nostalgia": ("nostalgia", "childhood memories", "school memories", "bachpan"),
    "motivation": (
        "student motivation",
        "exam motivation",
        "student goals",
        "exam stress",
        "student life",
    ),
    "life": ("life lesson", "young adult life", "life observation", "zindagi"),
    "humor": ("relatable humor", "college humor", "memes", "funny", "jokes", "comedy"),
    "shayari": ("shayari", "poetry", "mohabbat", "kavita"),
    "pov": ("pov", "point of view"),
}


def classify_metadata(
    title: str,
    context: str,
    *,
    source_type: str,
    search_query: str | None = None,
) -> tuple[tuple[str, ...], str | None, str, str, tuple[str, ...]]:
    """Return categories, format, relevance, basis, and explicitly bounded observations."""
    haystack = _normalize(f"{title} {context}")
    categories = tuple(
        category
        for category, terms in _TERMS.items()
        if any(_contains(haystack, term) for term in terms)
    )
    content_format = next(
        (
            format_name
            for format_name, terms in _FORMAT_TERMS.items()
            if any(_contains(haystack, term) for term in terms)
        ),
        None,
    )
    if source_type == "adjacent_short_form_api":
        basis = (
            f"Returned for the YouTube Data API query: {search_query or 'unspecified'}; "
            "video content not analyzed."
        )
        return categories, None, "query_match_only", basis, ()
    if source_type == "search_interest":
        explicit_categories = tuple(
            category
            for category, terms in _SEARCH_INTEREST_TERMS.items()
            if any(_contains(haystack, term) for term in terms)
        )
        if explicit_categories:
            basis = (
                "Google Trends RSS query text matched a broad creative theme; "
                "this is search interest only."
            )
            observations = ("The item appeared in Google's India Trending Now search feed.",)
            return explicit_categories, content_format, "possible", basis, observations
        return (
            (),
            None,
            "unrelated",
            "No configured Reel-niche term matched the Google Search query.",
            (),
        )
    if categories or content_format:
        matched = ", ".join((*categories, *((content_format,) if content_format else ())))
        basis = (
            f"Publisher RSS title/summary mentions {matched}; audiovisual content was not analyzed."
        )
        observations = (
            f"Publisher metadata explicitly references {content_format.replace('_', ' ')} format."
            if content_format
            else "Publisher metadata matches a broad creative-theme vocabulary; no content copied.",
        )
        return categories, content_format, "possible", basis, observations
    return (
        (),
        None,
        "unrelated",
        "No configured Reel-niche or format term matched publisher metadata.",
        (),
    )


def _normalize(value: str) -> str:
    return " ".join(re.sub(r"[^\w\s-]+", " ", value.casefold()).split())


def _contains(text: str, term: str) -> bool:
    normalized = _normalize(term)
    if not normalized:
        return False
    if " " in normalized or any(ord(char) > 127 for char in normalized):
        return normalized in text
    return re.search(rf"(?<!\w){re.escape(normalized)}(?!\w)", text) is not None
