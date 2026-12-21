"""Local retrieval and privacy-bounded Creative Knowledge Base context."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelstudio.knowledge.base import query_knowledge


@dataclass(frozen=True)
class KnowledgeContext:
    text: str
    result_count: int
    source: str = "creative_knowledge_base"
    private_derived: bool = True


def retrieve_context(
    project_root: Path, filters: dict[str, str], *, limit: int = 5
) -> KnowledgeContext:
    """Return concise generalized traits; remove reference IDs, prose evidence and quotes."""
    result = query_knowledge(project_root, filters, limit=limit)
    profiles = result.get("results", []) if isinstance(result, dict) else []
    generalized: list[dict[str, Any]] = []
    for match in profiles[:limit]:
        profile = match.get("profile", match) if isinstance(match, dict) else {}
        if not isinstance(profile, dict):
            continue
        traits: list[dict[str, Any]] = []
        for trait in profile.get("signature", []) + profile.get("shared_features", []):
            if not isinstance(trait, dict):
                continue
            dimension = trait.get("dimension")
            attribute = trait.get("attribute")
            value = trait.get("value", trait.get("canonical_value"))
            if all(isinstance(item, str) and item for item in (dimension, attribute, value)):
                traits.append({"dimension": dimension, "attribute": attribute, "pattern": value})
        if traits:
            support = profile.get("support_count")
            item: dict[str, Any] = {"patterns": traits[:12]}
            if isinstance(support, int) and support > 0:
                item["unique_reference_support"] = support
            generalized.append(item)
    return KnowledgeContext(
        "" if not generalized else json.dumps(generalized, ensure_ascii=False),
        len(generalized),
    )


def require_external_context_consent(
    context: KnowledgeContext | None, *, separately_authorized: bool
) -> str | None:
    """Fail closed before any private reference-derived context leaves the laptop."""
    if context is None:
        return None
    if context.private_derived and not separately_authorized:
        raise PermissionError(
            "External transmission of private Creative Knowledge Base context needs "
            "separate authorization"
        )
    return context.text
