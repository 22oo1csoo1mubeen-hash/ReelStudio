"""Read-only background guidance from the local Phase 3 Creative Knowledge Base."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reelstudio.references.database import connect_database


def background_guidance(project_root: Path, *, limit: int = 60) -> dict[str, Any]:
    """Return generalized background/composition/motion evidence without making a choice."""
    connection = connect_database(project_root)
    dimensions = ("background", "composition", "aesthetic", "motion")
    try:
        placeholders = ",".join("?" for _ in dimensions)
        terms = [
            dict(row)
            for row in connection.execute(
                "SELECT dimension,attribute,canonical_value,support_count,confidence_counts_json "
                f"FROM knowledge_terms WHERE dimension IN ({placeholders}) "
                "ORDER BY support_count DESC,dimension,attribute,canonical_value LIMIT ?",
                (*dimensions, limit),
            ).fetchall()
        ]
        relationships = [
            dict(row)
            for row in connection.execute(
                "SELECT source_dimension,source_attribute,source_value,target_dimension,"
                "target_attribute,target_value,support_count,evidence_level "
                "FROM knowledge_relationship_patterns "
                "WHERE source_dimension IN (?,?) OR target_dimension IN (?,?) "
                "ORDER BY support_count DESC LIMIT ?",
                ("background", "composition", "background", "composition", limit),
            ).fetchall()
        ]
    finally:
        connection.close()
    return {
        "source": "local Phase 3 aggregate; read-only; no source media or wording returned",
        "terms": terms,
        "relationships": relationships,
        "limitations": (
            "Support counts describe this private reference collection. "
            "They do not prove effectiveness, "
            "current popularity or causal relationships and are not automatic renderer choices."
        ),
    }
