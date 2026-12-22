"""Aggregate-only writing structure retrieval from local semantic observations."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

_CATEGORY_TERMS = {
    "love": {"love", "romance", "romantic"},
    "romance": {"love", "romance", "romantic"},
    "heartbreak": {"heartbreak", "melancholic", "sadness"},
    "humor": {"humor", "humorous", "funny", "comedy"},
    "humour": {"humor", "humorous", "funny", "comedy"},
    "friendship": {"friendship", "friends"},
    "nostalgia": {"nostalgia", "memory", "memories"},
    "life": {"life", "reflective"},
    "motivation": {"motivation", "inspiring", "inspiration"},
    "shayari": {"shayari", "poetry", "poetic"},
    "pov": {"pov"},
}


def retrieve_sanitized_context(
    root: Path,
    *,
    category: str | None,
    emotional_tone: str | None,
    language: str | None,
    format: str | None = None,
) -> tuple[dict[str, object], ...]:
    """Return only structure labels with unique-reference counts; never source text or IDs."""
    evidence = _writing_evidence(root)
    category_key = _single(category)
    category_terms = _CATEGORY_TERMS.get(category_key, _terms(category))
    language_key = _single(language)
    scoped = [row for row in evidence if (not language_key or row["language"] == language_key)]
    category_scoped = [row for row in scoped if category_terms & row["themes"]]
    category_match = len(category_scoped) >= 3
    if category_match:
        scoped = category_scoped
    elif category_terms:
        # The source corpus lacks this category at the requested language level. Use
        # language-level structural counts only, and mark the context that way.
        pass
    requested_format = _terms(format)
    if requested_format:
        format_scoped = [
            row for row in scoped if requested_format & _terms(" ".join(row["structures"]))
        ]
        if len(format_scoped) >= 3:
            scoped = format_scoped
    counts: dict[str, set[str]] = defaultdict(set)
    for row in scoped:
        for label in row["structures"]:
            counts[label].add(row["reference_id"])
    if category_match and not any(len(ids) >= 3 for ids in counts.values()):
        category_match = False
        scoped = [row for row in evidence if not language_key or row["language"] == language_key]
        counts = defaultdict(set)
        for row in scoped:
            for label in row["structures"]:
                counts[label].add(row["reference_id"])
    prefix = "" if category_match or not category else "language-level "
    return tuple(
        {"dimension": "writing_structure", "trait": prefix + label, "support_count": len(ids)}
        for label, ids in sorted(counts.items(), key=lambda item: (-len(item[1]), item[0]))
        if len(ids) >= 3
    )[:5]


def format_sanitized_context(items: tuple[dict[str, object], ...]) -> str | None:
    if not items:
        return None
    lines = [
        "Writing structures observed by inspecting local visible-text shapes; each support count "
        "is a unique-reference count. The source wording and IDs are withheld:"
    ]
    lines.extend(f"- {item['trait']} (support {item['support_count']})" for item in items)
    lines.append(
        "Use as optional structure diversity guidance only. These counts do not establish "
        "audience preference, effectiveness, or current trends. Never reuse source wording."
    )
    return "\n".join(lines)


def write_reference_writing_audit(root: Path) -> Path:
    """Write the private reference-to-writing-profile map with no source quotations."""
    evidence = _writing_evidence(root)
    target = (
        root
        / "references"
        / "reports"
        / "content-generation"
        / "phase10-review"
        / "reference-writing-grounding.md"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    grouped: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in evidence:
        for label in row["structures"]:
            grouped[(row["language"], label)].add(row["reference_id"])
    lines = [
        "# Private reference writing-grounding audit",
        "",
        f"Semantic records with inspected visible text: {len(evidence)}.",
        "Visible text was inspected locally to count line shape, approximate length, POV/question "
        "openers and quotation markers. Exact text and media are not reproduced here.",
        "Reference IDs below are private local evidence pointers and must not be transmitted.",
        "",
        "## Derived writing structures and supporting references",
        "",
    ]
    for (language, label), ids in sorted(
        grouped.items(), key=lambda item: (item[0][0], -len(item[1]), item[0][1])
    ):
        lines.extend(
            [
                f"### {language}: {label}",
                "",
                f"Unique-reference support: {len(ids)}.",
                "Supporting reference IDs: " + ", ".join(sorted(ids)),
                "",
            ]
        )
    lines.extend(
        [
            "## Evidence limits",
            "",
            "The structured semantic `format` field is usually a media presentation label such as "
            "vertical video or quote graphic; it does not reliably describe writing form. The "
            "derived writing structures above come from private visible-text shape inspection. "
            "They identify line/length and a few simple markers, not literary quality. Category "
            "specific structural retrieval is used only when at least one matching semantic "
            "category or emotion observation exists; otherwise generation receives language-level "
            "structure counts with that limitation labeled. Single-reference counts are weak "
            "evidence and are excluded from generation guidance (minimum support three).",
            "",
        ]
    )
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def _writing_evidence(root: Path) -> list[dict[str, Any]]:
    path = root / "data" / "references.sqlite3"
    if not path.exists():
        return []
    with sqlite3.connect(path) as db:
        rows = db.execute(
            "SELECT reference_id,result_json FROM semantic_analyses WHERE status='complete'"
        ).fetchall()
    evidence = []
    for reference_id, payload in rows:
        try:
            observations = json.loads(payload).get("observations", [])
        except (TypeError, json.JSONDecodeError):
            continue
        texts: list[str] = []
        languages: list[str] = []
        themes: set[str] = set()
        for item in observations:
            dimension, attribute = item.get("dimension"), item.get("attribute")
            value = item.get("value")
            values = value if isinstance(value, list) else [value]
            if dimension == "content" and attribute == "visible_text":
                texts.extend(part for part in values if isinstance(part, str) and part.strip())
            elif dimension == "content" and attribute == "language":
                languages.extend(part.casefold() for part in values if isinstance(part, str))
            elif (dimension, attribute) in {
                ("content", "primary_category"),
                ("content", "secondary_categories"),
                ("emotion", "primary"),
                ("emotion", "secondary"),
                ("emotion", "mood"),
            }:
                for part in values:
                    if isinstance(part, str):
                        themes.update(_terms(part))
        if not texts:
            continue
        language = (
            "hinglish"
            if any("hinglish" in value for value in languages)
            else "hindi"
            if any("hindi" in value for value in languages)
            else "english"
        )
        merged = "\n".join(texts).strip()
        lines = [line.strip() for line in merged.splitlines() if line.strip()]
        word_count = len(re.findall(r"[\w\u0900-\u097f]+", merged, re.UNICODE))
        structures = {"one-line" if len(lines) <= 1 else "multiline"}
        structures.add("short" if word_count <= 12 else "medium" if word_count <= 30 else "long")
        if len(lines) == 2:
            structures.add("two-line")
        if re.match(r"(?i)^\s*pov\b", merged):
            structures.add("pov")
        if merged.rstrip().endswith(("?", "？")):
            structures.add("question")
        if any(mark in merged for mark in ('"', "'", "“", "”", "‘", "’")):
            structures.add("quoted-voice")
        evidence.append(
            {
                "reference_id": reference_id,
                "language": language,
                "themes": themes,
                "structures": structures,
            }
        )
    return evidence


def _terms(value: str | None) -> set[str]:
    if not value:
        return set()
    return set(re.sub(r"[^\w]+", " ", value.casefold()).strip().split())


def _single(value: str | None) -> str:
    return " ".join(value.casefold().split()) if value else ""
