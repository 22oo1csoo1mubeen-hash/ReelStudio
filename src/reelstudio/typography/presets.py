"""Flexible typography starting points and read-only Phase 3 evidence retrieval."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reelstudio.references.database import connect_database
from reelstudio.typography.spec import TextBlock, TypographySpec

PRESETS: dict[str, dict[str, Any]] = {
    "editorial": {
        "font_family": "Cormorant Garamond",
        "font_size": 104,
        "weight": 500,
        "line_height": 1.12,
        "align": "center",
    },
    "clear": {
        "font_family": "Inter",
        "font_size": 88,
        "weight": 550,
        "line_height": 1.2,
        "align": "center",
    },
    "handwritten-accent": {
        "font_family": "Caveat",
        "font_size": 112,
        "weight": 500,
        "line_height": 1.08,
        "align": "center",
    },
    "hindi-serif": {
        "font_family": "Noto Serif Devanagari",
        "font_size": 92,
        "weight": 500,
        "line_height": 1.38,
        "align": "center",
    },
    "hindi-sans": {
        "font_family": "Noto Sans Devanagari",
        "font_size": 82,
        "weight": 500,
        "line_height": 1.4,
        "align": "center",
    },
}


def make_spec(text: str, preset: str = "editorial", *, color: str = "#FFFFFF") -> TypographySpec:
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset {preset!r}; choose from {', '.join(PRESETS)}.")
    values = {**PRESETS[preset], "text": text, "color": color}
    return TypographySpec((TextBlock(**values),))


def derive_typography_guidance(project_root: Path) -> dict[str, Any]:
    """Read aggregate typography terms and relationships without exposing source rows."""
    connection = connect_database(project_root)
    try:
        terms = [
            dict(row)
            for row in connection.execute(
                "SELECT attribute,canonical_value,support_count,confidence_counts_json "
                "FROM knowledge_terms WHERE dimension='typography' "
                "ORDER BY support_count DESC,attribute,canonical_value"
            ).fetchall()
        ]
        relationships = [
            dict(row)
            for row in connection.execute(
                "SELECT source_attribute,source_value,target_attribute,target_value,"
                "support_count,evidence_level FROM knowledge_relationship_patterns "
                "WHERE source_dimension='typography' OR target_dimension='typography' "
                "ORDER BY support_count DESC LIMIT 30"
            ).fetchall()
        ]
        return {
            "source": "local Phase 3 aggregate database; no network access",
            "terms": [
                {**item, "confidence_counts": json.loads(item.pop("confidence_counts_json"))}
                for item in terms
            ],
            "relationships": relationships,
            "limitations": (
                "Collection-specific descriptive support; not calibrated preference, causal "
                "evidence, or a fixed emotion-to-font rule."
            ),
        }
    finally:
        connection.close()


def presets() -> list[dict[str, Any]]:
    return [{"name": name, **settings} for name, settings in PRESETS.items()]
