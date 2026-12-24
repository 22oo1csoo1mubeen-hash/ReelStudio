"""Private, deterministic aggregation and retrieval for creative reference knowledge."""

from __future__ import annotations

import hashlib
import json
import platform
import re
import sqlite3
import time
import tracemalloc
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.references.database import connect_database
from reelstudio.references.semantics import SemanticValidationError, validate_semantic_payload

KNOWLEDGE_SCHEMA_VERSION = 1
MIN_PROFILE_SUPPORT = 3
MAX_PROFILES = 150
CONFIDENCE_LEVELS = ("high", "medium", "low", "unknown")

# This allowlist deliberately excludes visible text, meaning, creator identity, and evidence prose.
FEATURE_ATTRIBUTES: dict[str, frozenset[str]] = {
    "content": frozenset(
        {
            "primary_category",
            "secondary_categories",
            "language",
            "script",
            "writing_style",
            "format",
            "audience",
            "relatability",
        }
    ),
    "emotion": frozenset({"primary", "secondary", "mood", "intensity", "progression"}),
    "background": frozenset(
        {
            "main_subject",
            "supporting_subjects",
            "environment",
            "scene",
            "setting",
            "lighting",
            "atmosphere",
            "content_relevance",
        }
    ),
    "aesthetic": frozenset(
        {
            "primary",
            "secondary",
            "cinematic_characteristics",
            "colour_treatment",
            "visual_style",
            "minimalism",
            "era_characteristics",
            "presentation",
        }
    ),
    "typography": frozenset(
        {
            "font_category",
            "serif_characteristics",
            "sans_serif_characteristics",
            "script_characteristics",
            "font_weight",
            "italic_characteristics",
            "alignment",
            "placement",
            "relative_size",
            "hierarchy",
            "selective_emphasis",
            "colour",
            "readability",
            "contrast",
            "shadow_or_outline",
            "spacing",
        }
    ),
    "composition": frozenset(
        {
            "subject_placement",
            "text_placement",
            "negative_space",
            "balance",
            "foreground_background",
            "visual_hierarchy",
            "text_subject_separation",
            "style",
            "readability",
        }
    ),
    "motion": frozenset(
        {
            "background_type",
            "camera_movement",
            "subject_movement",
            "text_animation",
            "scene_transitions",
            "intensity",
            "pacing",
            "emotional_relationship",
        }
    ),
}

_ALIASES = {
    ("content", "language", "en"): "english",
    ("content", "language", "eng"): "english",
    ("emotion", "primary", "melancholy"): "melancholic",
    ("emotion", "mood", "melancholy"): "melancholic",
    ("typography", "alignment", "center"): "centered",
    ("typography", "alignment", "center-aligned"): "centered",
    ("typography", "alignment", "left-aligned"): "left",
    ("typography", "alignment", "right-aligned"): "right",
}

_PROFILE_ANCHORS = (
    ("content", "primary_category"),
    ("emotion", "primary"),
    ("emotion", "mood"),
    ("aesthetic", "primary"),
    ("aesthetic", "visual_style"),
    ("background", "environment"),
    ("typography", "font_category"),
    ("composition", "negative_space"),
    ("motion", "pacing"),
)


class KnowledgeError(RuntimeError):
    """Raised when local knowledge cannot be built or retrieved safely."""


def build_knowledge(project_root: Path, *, force: bool = False) -> dict[str, Any]:
    """Build an atomic snapshot from current, hash-matched complete semantic records."""
    connection = connect_database(project_root)
    try:
        sources = _load_sources(connection)
        fingerprint = _fingerprint(sources)
        current = connection.execute(
            "SELECT input_fingerprint, built_at FROM knowledge_meta WHERE singleton=1"
        ).fetchone()
        if current and current["input_fingerprint"] == fingerprint and not force:
            return {
                **knowledge_status(connection),
                "changed": False,
                "built_at": current["built_at"],
            }

        aggregates = _aggregate(sources)
        now = datetime.now(UTC).isoformat(timespec="seconds")
        # All derived tables and the active fingerprint switch in one transaction. A failed
        # insert or interrupted transaction leaves the last committed snapshot intact.
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            for table in (
                "knowledge_terms",
                "knowledge_profiles",
                "knowledge_relationship_patterns",
            ):
                connection.execute(f"DELETE FROM {table}")
            connection.executemany(
                """INSERT INTO knowledge_terms
                   (dimension,attribute,canonical_value,variants_json,support_reference_ids_json,
                    support_count,confidence_counts_json,human_confirmed_count)
                   VALUES (?,?,?,?,?,?,?,?)""",
                aggregates["terms"],
            )
            connection.executemany(
                """INSERT INTO knowledge_profiles
                   (profile_id,profile_type,signature_json,shared_features_json,
                    support_reference_ids_json,support_count,confidence_level,limitations_json)
                   VALUES (?,?,?,?,?,?,?,?)""",
                aggregates["profiles"],
            )
            connection.executemany(
                """INSERT INTO knowledge_relationship_patterns
                   (pattern_id,source_dimension,source_attribute,source_value,target_dimension,
                    target_attribute,target_value,support_reference_ids_json,support_count,
                    record_count,confidence_counts_json,evidence_level)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                aggregates["relationships"],
            )
            connection.execute(
                """INSERT INTO knowledge_meta
                   (singleton,input_fingerprint,built_at,source_reference_count,observation_count,
                    relationship_count,profile_count,term_count)
                   VALUES (1,?,?,?,?,?,?,?)
                   ON CONFLICT(singleton) DO UPDATE SET
                     input_fingerprint=excluded.input_fingerprint,built_at=excluded.built_at,
                     source_reference_count=excluded.source_reference_count,
                     observation_count=excluded.observation_count,
                     relationship_count=excluded.relationship_count,
                     profile_count=excluded.profile_count,term_count=excluded.term_count""",
                (
                    fingerprint,
                    now,
                    len(sources),
                    aggregates["observation_count"],
                    aggregates["relationship_count"],
                    len(aggregates["profiles"]),
                    len(aggregates["terms"]),
                ),
            )
        return {**knowledge_status(connection), "changed": True, "built_at": now}
    except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
        raise KnowledgeError(f"Could not build local creative knowledge: {exc}") from exc
    finally:
        connection.close()


def knowledge_status(connection: sqlite3.Connection) -> dict[str, Any]:
    row = connection.execute("SELECT * FROM knowledge_meta WHERE singleton=1").fetchone()
    if row is None:
        return {
            "built": False,
            "source_reference_count": 0,
            "observation_count": 0,
            "relationship_count": 0,
            "profile_count": 0,
            "term_count": 0,
        }
    return {
        "built": True,
        "input_fingerprint": row["input_fingerprint"],
        **{
            key: row[key]
            for key in (
                "built_at",
                "source_reference_count",
                "observation_count",
                "relationship_count",
                "profile_count",
                "term_count",
            )
        },
    }


def validate_knowledge(project_root: Path) -> dict[str, Any]:
    """Validate persisted snapshot structure and compare it to current source records read-only."""
    connection = connect_database(project_root)
    try:
        status = knowledge_status(connection)
        if not status["built"]:
            return {"valid": False, "reason": "not_built"}
        sources = _load_sources(connection)
        fingerprint_current = _fingerprint(sources) == status["input_fingerprint"]
        source_ids = {source["reference_id"] for source in sources}
        source_observations = sum(len(source["payload"]["observations"]) for source in sources)
        source_relationships = sum(len(source["payload"]["relationships"]) for source in sources)
        supported_ids: set[str] = set()
        for table in (
            "knowledge_terms",
            "knowledge_profiles",
            "knowledge_relationship_patterns",
        ):
            rows = connection.execute(f"SELECT support_reference_ids_json FROM {table}").fetchall()
            for row in rows:
                supported_ids.update(json.loads(row["support_reference_ids_json"]))
        checks = {
            "term_support_valid": connection.execute(
                "SELECT COUNT(*) FROM knowledge_terms WHERE support_count < 1 OR support_count != "
                "json_array_length(support_reference_ids_json)"
            ).fetchone()[0]
            == 0,
            "profile_support_valid": connection.execute(
                "SELECT COUNT(*) FROM knowledge_profiles "
                "WHERE support_count < 3 OR support_count != "
                "json_array_length(support_reference_ids_json)"
            ).fetchone()[0]
            == 0,
            "relationship_support_valid": connection.execute(
                "SELECT COUNT(*) FROM knowledge_relationship_patterns "
                "WHERE support_count < 1 OR support_count != "
                "json_array_length(support_reference_ids_json)"
            ).fetchone()[0]
            == 0,
            "foreign_key_integrity": not connection.execute("PRAGMA foreign_key_check").fetchall(),
            "relationship_record_coverage": connection.execute(
                "SELECT COALESCE(SUM(record_count),0) FROM knowledge_relationship_patterns"
            ).fetchone()[0]
            >= status["relationship_count"],
            "source_counts_match_snapshot": (
                len(sources) == status["source_reference_count"]
                and source_observations == status["observation_count"]
                and source_relationships == status["relationship_count"]
            ),
            "aggregate_counts_match_snapshot": (
                connection.execute("SELECT COUNT(*) FROM knowledge_terms").fetchone()[0]
                == status["term_count"]
                and connection.execute("SELECT COUNT(*) FROM knowledge_profiles").fetchone()[0]
                == status["profile_count"]
            ),
            "support_references_current": supported_ids <= source_ids,
        }
        return {
            "valid": fingerprint_current and all(checks.values()),
            "fingerprint_current": fingerprint_current,
            "source_reference_count": len(sources),
            "checks": checks,
            **status,
        }
    finally:
        connection.close()


def list_profiles(project_root: Path, *, limit: int = 50) -> list[dict[str, Any]]:
    connection = connect_database(project_root)
    try:
        rows = connection.execute(
            "SELECT * FROM knowledge_profiles ORDER BY support_count DESC, profile_id LIMIT ?",
            (limit,),
        ).fetchall()
        return [_profile_dict(row) for row in rows]
    finally:
        connection.close()


def inspect_profile(project_root: Path, profile_id: str) -> dict[str, Any] | None:
    connection = connect_database(project_root)
    try:
        row = connection.execute(
            "SELECT * FROM knowledge_profiles WHERE profile_id=?", (profile_id,)
        ).fetchone()
        return _profile_dict(row) if row else None
    finally:
        connection.close()


def query_knowledge(
    project_root: Path, filters: dict[str, str], *, limit: int = 10
) -> dict[str, Any]:
    filter_identity = {
        "category": ("content", "primary_category"),
        "emotion": ("emotion", "primary"),
        "language": ("content", "language"),
        "aesthetic": ("aesthetic", "primary"),
        "background": ("background", "environment"),
        "typography": ("typography", "font_category"),
        "composition": ("composition", "style"),
        "motion": ("motion", "pacing"),
    }
    normalized = {
        key: _canonical(*filter_identity[key], value)
        if key in filter_identity
        else _normalize_for_search(value)
        for key, value in filters.items()
        if value.strip()
    }
    connection = connect_database(project_root)
    try:
        if not knowledge_status(connection)["built"]:
            return {
                "status": "not_built",
                "message": "Run `reel knowledge build` first.",
                "results": [],
            }
        rows = connection.execute("SELECT * FROM knowledge_profiles").fetchall()
        ranked: list[tuple[float, dict[str, Any], list[str]]] = []
        filter_fields = {
            "category": {("content", "primary_category"), ("content", "secondary_categories")},
            "emotion": {("emotion", "primary"), ("emotion", "secondary"), ("emotion", "mood")},
            "language": {("content", "language")},
            "aesthetic": {
                ("aesthetic", "primary"),
                ("aesthetic", "secondary"),
                ("aesthetic", "visual_style"),
            },
            "background": {
                ("background", "environment"),
                ("background", "scene"),
                ("background", "setting"),
                ("background", "lighting"),
            },
            "typography": {
                ("typography", "font_category"),
                ("typography", "alignment"),
                ("typography", "placement"),
            },
            "composition": {
                ("composition", "negative_space"),
                ("composition", "style"),
                ("composition", "text_placement"),
            },
            "motion": {
                ("motion", "pacing"),
                ("motion", "camera_movement"),
                ("motion", "subject_movement"),
                ("motion", "background_type"),
            },
        }
        for row in rows:
            profile = _profile_dict(row)
            traits = profile["signature"] + profile["shared_features"]
            matched = [
                key
                for key, value in normalized.items()
                if any(
                    (item["dimension"], item["attribute"]) in filter_fields.get(key, set())
                    and (
                        value == _normalize_for_search(item["value"])
                        or value in _normalize_for_search(item["value"])
                    )
                    for item in traits
                )
            ]
            if not normalized or not matched:
                continue
            coverage = len(matched) / len(normalized)
            support = profile["support_count"]
            score = coverage * (1.0 + min(support, 20) / 20)
            ranked.append((score, profile, matched))
        ranked.sort(key=lambda item: (-item[0], -item[1]["support_count"], item[1]["profile_id"]))
        results = [
            {
                "profile": profile,
                "matched_filters": matched,
                "explanation": (
                    f"Matches {len(matched)} of {len(normalized)} requested traits; supported by "
                    f"{profile['support_count']} unique references."
                ),
            }
            for _, profile, matched in ranked[:limit]
        ]
        if results:
            return {
                "status": "matches",
                "filters": filters,
                "results": results,
                "alternatives": [item["profile"]["profile_id"] for item in results[1:4]],
            }
        suggestions = _suggest_terms(connection, tuple(normalized.values()))
        return {
            "status": "insufficient_evidence",
            "filters": filters,
            "results": [],
            "message": "No recurring profile supports these requested traits.",
            "supported_terms": suggestions,
        }
    finally:
        connection.close()


def query_reference_term_support(project_root: Path, filters: dict[str, str]) -> dict[str, Any]:
    """Return term-level unique-reference support without implying profile co-occurrence.

    Profiles are recurring joint patterns; the term table also contains valid, less
    frequent observations. This query exposes those separately and calculates joint
    support only by intersecting the local reference sets for all requested filters.
    """
    fields = {
        "category": (("content", "primary_category"), ("content", "secondary_categories")),
        "language": (("content", "language"),),
        "emotion": (("emotion", "primary"), ("emotion", "secondary"), ("emotion", "mood")),
        "background": (
            ("background", "environment"),
            ("background", "scene"),
            ("background", "setting"),
        ),
        "typography": (("typography", "font_category"), ("typography", "alignment")),
        "composition": (("composition", "text_placement"), ("composition", "negative_space")),
        "motion": (("motion", "background_type"), ("motion", "pacing")),
    }
    aliases = {
        "category": {
            "humor": {"humor", "humour"},
            "love": {"love", "romance", "romantic"},
            "heartbreak": {"heartbreak", "heartbroken", "breakup", "separation"},
            "friendship": {"friendship", "friends"},
            "nostalgia": {"nostalgia", "nostalgic"},
            "motivation": {"motivation", "motivational"},
            "pov": {"pov", "point of view"},
            "shayari": {"shayari"},
        },
        "language": {
            "english": {"english", "en", "eng"},
            "hindi": {"hindi", "hi"},
            "hinglish": {"hinglish", "roman hindi", "hindi english"},
        },
    }

    def tokens(value: str) -> tuple[str, ...]:
        return tuple(re.findall(r"[a-z0-9]+", value.casefold()))

    connection = connect_database(project_root)
    try:
        if not knowledge_status(connection)["built"]:
            return {"status": "not_built", "filters": {}, "joint_reference_ids": []}
        per_filter: dict[str, dict[str, Any]] = {}
        reference_sets: list[set[str]] = []
        for key, raw_value in filters.items():
            value = raw_value.strip()
            if not value or key not in fields:
                continue
            accepted = aliases.get(key, {}).get(value.casefold(), {value.casefold()})
            accepted_tokens = {tokens(item) for item in accepted}
            rows = connection.execute(
                "SELECT dimension,attribute,canonical_value,support_reference_ids_json "
                "FROM knowledge_terms"
            ).fetchall()
            matched_rows = []
            reference_ids: set[str] = set()
            for row in rows:
                if (row["dimension"], row["attribute"]) not in fields[key]:
                    continue
                observed_tokens = tokens(row["canonical_value"])
                if not any(
                    candidate == observed_tokens or set(candidate).issubset(set(observed_tokens))
                    for candidate in accepted_tokens
                ):
                    continue
                ids = set(json.loads(row["support_reference_ids_json"]))
                reference_ids.update(ids)
                matched_rows.append(
                    {
                        "dimension": row["dimension"],
                        "attribute": row["attribute"],
                        "observed_term": row["canonical_value"],
                        "unique_reference_support": len(ids),
                    }
                )
            reference_sets.append(reference_ids)
            per_filter[key] = {
                "requested": value,
                "unique_reference_support": len(reference_ids),
                "matched_terms": sorted(
                    matched_rows,
                    key=lambda item: (-item["unique_reference_support"], item["observed_term"]),
                ),
                "supporting_reference_ids": sorted(reference_ids),
            }
        joint = set.intersection(*reference_sets) if reference_sets else set()
        has_matches = any(item["matched_terms"] for item in per_filter.values())
        return {
            "status": "term_matches" if has_matches else "insufficient_evidence",
            "filters": per_filter,
            "joint_reference_support": len(joint),
            "joint_reference_ids": sorted(joint),
            "interpretation": (
                "Term support is descriptive. Joint support counts only references matched "
                "across every supplied filter; historical recurrence is not current popularity."
            ),
        }
    finally:
        connection.close()


def write_knowledge_report(project_root: Path) -> Path:
    """Write the aggregate report locally. It contains no source quotations or media."""
    import html

    connection = connect_database(project_root)
    try:
        status = knowledge_status(connection)
        if not status["built"]:
            raise KnowledgeError("Build the knowledge base before writing a report.")
        profiles = [
            _profile_dict(row)
            for row in connection.execute(
                "SELECT * FROM knowledge_profiles ORDER BY support_count DESC,profile_id LIMIT 50"
            )
        ]
        top_terms = connection.execute(
            "SELECT dimension,attribute,canonical_value,support_count FROM knowledge_terms "
            "ORDER BY support_count DESC,dimension,attribute,canonical_value LIMIT 100"
        ).fetchall()
        relationships = connection.execute(
            "SELECT source_dimension,source_attribute,target_dimension,target_attribute,"
            "support_count "
            "FROM knowledge_relationship_patterns ORDER BY support_count DESC LIMIT 50"
        ).fetchall()
    finally:
        connection.close()
    destination = project_root / "references" / "reports" / "creative-knowledge.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    escape = html.escape
    profile_rows = "".join(
        f"<tr><td>{escape(p['profile_id'])}</td><td>{escape(_format_signature(p['signature']))}</td>"
        f"<td>{p['support_count']}</td><td>{escape(p['confidence_level'])}</td></tr>"
        for p in profiles
    )
    term_rows = "".join(
        f"<tr><td>{escape(r['dimension'] + '.' + r['attribute'])}</td>"
        f"<td>{escape(r['canonical_value'])}</td>"
        f"<td>{r['support_count']}</td></tr>"
        for r in top_terms
    )
    relation_rows = "".join(
        f"<tr><td>{escape(r['source_dimension'] + '.' + r['source_attribute'])}</td>"
        f"<td>{escape(r['target_dimension'] + '.' + r['target_attribute'])}</td>"
        f"<td>{r['support_count']}</td></tr>"
        for r in relationships
    )
    destination.write_text(
        "<!doctype html><meta charset='utf-8'><title>ReelStudio Creative Knowledge</title>"
        "<h1>Creative Knowledge Base</h1>"
        "<p>Local aggregate; associations are not causal claims.</p>"
        f"<p>Built {escape(status['built_at'])}; {status['source_reference_count']} sources; "
        f"{status['observation_count']} observations; "
        f"{status['relationship_count']} source relationships; "
        f"{status['profile_count']} profiles; {status['term_count']} normalized terms.</p>"
        "<h2>Recurring profiles</h2><table>"
        "<tr><th>ID</th><th>Signature</th><th>References</th><th>Confidence</th></tr>"
        f"{profile_rows}</table><h2>Supported terms</h2><table>"
        "<tr><th>Field</th><th>Term</th><th>References</th></tr>"
        f"{term_rows}</table><h2>Relationship attribute pairs</h2><table>"
        "<tr><th>Source</th><th>Target</th><th>References</th></tr>"
        f"{relation_rows}</table>",
        encoding="utf-8",
    )
    return destination


def validate_source_corpus(project_root: Path) -> dict[str, Any]:
    """Audit local Phase 2 coverage and semantic payload quality without exposing source text."""
    connection = connect_database(project_root)
    try:
        sources = _load_sources(connection)
        media = connection.execute(
            """SELECT a.media_type,COUNT(DISTINCT a.reference_id) AS refs,
                      COUNT(l.location_id) AS files
               FROM reference_assets a JOIN reference_locations l USING(reference_id)
               WHERE a.inventory_status='ready' AND l.present=1 GROUP BY a.media_type"""
        ).fetchall()
        technical = connection.execute(
            """SELECT COUNT(DISTINCT a.reference_id) FROM reference_assets a
               JOIN reference_locations l USING(reference_id)
               JOIN reference_analyses r USING(reference_id)
               WHERE a.inventory_status='ready' AND l.present=1 AND r.technical_status='complete'"""
        ).fetchone()[0]
        complete_visual = connection.execute(
            """SELECT COUNT(DISTINCT a.reference_id) FROM reference_assets a
               JOIN reference_locations l USING(reference_id)
               JOIN reference_analyses r USING(reference_id)
               WHERE a.inventory_status='ready' AND l.present=1 AND r.visual_status='complete'"""
        ).fetchone()[0]
        annotations = connection.execute("SELECT COUNT(*) FROM reference_annotations").fetchone()[0]
        dimension_counts: Counter[str] = Counter()
        confidence_counts: Counter[str] = Counter()
        unknown_counts: Counter[str] = Counter()
        duplicates = missing_evidence = schema_errors = conflicting_fields = 0
        semantic_observation_count = relationship_count = 0
        relationship_signatures: set[tuple[str, str, str, str]] = set()
        for source in sources:
            payload = source["payload"]
            try:
                validate_semantic_payload({"schema_version": source["schema_version"], **payload})
            except (SemanticValidationError, TypeError, ValueError):
                schema_errors += 1
            seen: set[tuple[str, str, str]] = set()
            values_by_field: dict[tuple[str, str], set[str]] = defaultdict(set)
            semantic_observation_count += len(payload["observations"])
            relationship_count += len(payload["relationships"])
            for observation in payload["observations"]:
                dimension = observation.get("dimension", "unknown")
                attribute = observation.get("attribute", "unknown")
                dimension_counts[dimension] += 1
                confidence = observation.get("confidence", "unknown")
                confidence_counts[confidence] += 1
                if confidence == "unknown" or observation.get("value") is None:
                    unknown_counts[dimension] += 1
                if not observation.get("evidence"):
                    missing_evidence += 1
                encoded = _json(observation.get("value"))
                signature = (dimension, attribute, encoded)
                if signature in seen:
                    duplicates += 1
                seen.add(signature)
                if observation.get("value") is not None:
                    values_by_field[(dimension, attribute)].add(encoded)
            conflicting_fields += sum(len(values) > 1 for values in values_by_field.values())
            for relationship in payload["relationships"]:
                relationship_signatures.add(
                    (
                        relationship.get("source_dimension", ""),
                        relationship.get("source_attribute", ""),
                        relationship.get("target_dimension", ""),
                        relationship.get("target_attribute", ""),
                    )
                )
        media_counts = {
            row["media_type"]: {"unique_references": row["refs"], "present_files": row["files"]}
            for row in media
        }
        total_refs = sum(value["unique_references"] for value in media_counts.values())
        return {
            "unique_references": total_refs,
            "media": media_counts,
            "technical_complete": technical,
            "visual_complete": complete_visual,
            "semantic_complete_hash_matched": len(sources),
            "technical_coverage_percent": round(100 * technical / total_refs, 2)
            if total_refs
            else 0,
            "visual_coverage_percent": round(100 * complete_visual / total_refs, 2)
            if total_refs
            else 0,
            "semantic_coverage_percent": round(100 * len(sources) / total_refs, 2)
            if total_refs
            else 0,
            "semantic_observations": semantic_observation_count,
            "observations_by_dimension": dict(sorted(dimension_counts.items())),
            "confidence_counts": dict(sorted(confidence_counts.items())),
            "unknown_observations_by_dimension": dict(sorted(unknown_counts.items())),
            "missing_evidence_observations": missing_evidence,
            "duplicate_observations_within_reference": duplicates,
            "fields_with_multiple_values_within_reference": conflicting_fields,
            "relationship_records": relationship_count,
            "relationship_attribute_pair_types": len(relationship_signatures),
            "reference_annotations": annotations,
            "schema_validation_errors": schema_errors,
            "valid": bool(
                total_refs
                and technical == total_refs
                and len(sources) == total_refs
                and missing_evidence == 0
                and schema_errors == 0
            ),
        }
    finally:
        connection.close()


def run_benchmarks_and_write_report(project_root: Path) -> tuple[dict[str, Any], Path]:
    """Measure the local corpus build/retrieval/report and write a private consolidated report."""
    tracemalloc.start()
    started = time.perf_counter()
    build = build_knowledge(project_root, force=True)
    build_seconds = time.perf_counter() - started
    _, build_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    connection = connect_database(project_root)
    try:
        specs = _query_demonstrations(connection)
    finally:
        connection.close()
    query_results = []
    query_started = time.perf_counter()
    for filters in specs:
        result = query_knowledge(project_root, filters, limit=5)
        top = result.get("results", [])
        query_results.append(
            {
                "filters": filters,
                "status": result["status"],
                "result_count": len(top),
                "top_support_count": top[0]["profile"]["support_count"] if top else None,
                "top_signature": top[0]["profile"]["signature"] if top else None,
            }
        )
    query_seconds = time.perf_counter() - query_started
    report_started = time.perf_counter()
    write_knowledge_report(project_root)
    report_seconds = time.perf_counter() - report_started
    source_audit = validate_source_corpus(project_root)
    integrity = validate_knowledge(project_root)
    database_path = project_root / "data" / "references.sqlite3"
    benchmark = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "build_seconds": round(build_seconds, 4),
        "build_peak_traced_memory_bytes": build_peak_bytes,
        "ten_queries_total_seconds": round(query_seconds, 4),
        "mean_query_seconds": round(query_seconds / len(specs), 5) if specs else 0,
        "aggregate_report_seconds": round(report_seconds, 4),
        "database_size_bytes": database_path.stat().st_size if database_path.exists() else 0,
        "query_demonstrations": query_results,
        "source_audit": source_audit,
        "knowledge_validation": integrity,
        "knowledge_build": {
            key: build[key]
            for key in (
                "source_reference_count",
                "observation_count",
                "relationship_count",
                "profile_count",
                "term_count",
            )
        },
    }
    report_path = project_root / "references" / "reports" / "phase3-validation-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(benchmark, ensure_ascii=False, indent=2), encoding="utf-8")
    return benchmark, report_path


def _query_demonstrations(connection: sqlite3.Connection) -> list[dict[str, str]]:
    targets = (
        ("category", "content", "primary_category", 2),
        ("emotion", "emotion", "primary", 2),
        ("language", "content", "language", 1),
        ("aesthetic", "aesthetic", "primary", 1),
        ("background", "background", "environment", 1),
        ("typography", "typography", "font_category", 1),
        ("composition", "composition", "style", 1),
        ("motion", "motion", "pacing", 1),
    )
    result: list[dict[str, str]] = []
    for filter_name, dimension, attribute, count in targets:
        rows = connection.execute(
            "SELECT canonical_value FROM knowledge_terms WHERE dimension=? AND attribute=? "
            "ORDER BY support_count DESC,canonical_value LIMIT ?",
            (dimension, attribute, count),
        ).fetchall()
        result.extend({filter_name: row["canonical_value"]} for row in rows)
    while len(result) < 10:
        result.append({"emotion": f"unsupported demonstration {len(result) + 1}"})
    return result[:10]


def _load_sources(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        """SELECT s.reference_id,s.source_sha256,s.schema_version,s.prompt_version,
                  s.provider,s.model,
                  s.status,s.result_json,s.corrections_json,s.updated_at,a.sha256,
                  COALESCE(an.annotations_json,'{}') AS annotations_json
           FROM semantic_analyses s JOIN reference_assets a USING(reference_id)
           LEFT JOIN reference_annotations an USING(reference_id)
           WHERE s.status='complete' AND s.source_sha256=a.sha256 AND a.inventory_status='ready'
             AND EXISTS (SELECT 1 FROM reference_locations l
                         WHERE l.reference_id=s.reference_id AND l.present=1)
           ORDER BY s.reference_id"""
    ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        payload = json.loads(row["result_json"])
        if not isinstance(payload.get("observations"), list) or not isinstance(
            payload.get("relationships"), list
        ):
            continue
        result.append({key: row[key] for key in row.keys()} | {"payload": payload})
    return result


def _aggregate(sources: list[dict[str, Any]]) -> dict[str, Any]:
    term_refs: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    variants: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    term_conf: dict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    term_human: Counter[tuple[str, str, str]] = Counter()
    features_by_ref: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    feature_conf_by_ref: dict[str, dict[tuple[str, str, str], str]] = defaultdict(dict)
    human_features_by_ref: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    observation_count = relationship_count = 0
    relation_refs: dict[tuple[str, str, str, str, str, str], set[str]] = defaultdict(set)
    relation_counts: Counter[tuple[str, str, str, str, str, str]] = Counter()
    relation_conf: dict[tuple[str, str, str, str, str, str], Counter[str]] = defaultdict(Counter)
    relation_evidence: dict[tuple[str, str, str, str, str, str], set[str]] = defaultdict(set)

    for source in sources:
        reference_id = source["reference_id"]
        payload = source["payload"]
        observation_count += len(payload["observations"])
        values: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
        human_overrides = _extract_human_overrides(source)
        for observation in payload["observations"]:
            dimension, attribute = observation["dimension"], observation["attribute"]
            if (dimension, attribute) in human_overrides:
                continue
            raw_value = observation.get("value")
            if raw_value is None or observation.get("confidence") == "unknown":
                continue
            feature_allowed = (
                dimension in FEATURE_ATTRIBUTES and attribute in FEATURE_ATTRIBUTES[dimension]
            )
            for item in raw_value if isinstance(raw_value, list) else [raw_value]:
                if not isinstance(item, (str, int, float)):
                    continue
                canonical = (
                    _canonical(dimension, attribute, str(item)) if feature_allowed else "[withheld]"
                )
                if not canonical:
                    continue
                values[(dimension, attribute)].append((canonical, observation["confidence"]))
                if not feature_allowed:
                    continue
                key = (dimension, attribute, canonical)
                term_refs[key].add(reference_id)
                variants[key].add(str(item).strip())
                term_conf[key][observation["confidence"]] += 1
                features_by_ref[reference_id].add(key)
                feature_conf_by_ref[reference_id][key] = observation["confidence"]

        for (dimension, attribute), (canonical, variant) in human_overrides.items():
            key = (dimension, attribute, canonical)
            term_refs[key].add(reference_id)
            variants[key].add(variant)
            term_human[key] += 1
            features_by_ref[reference_id].add(key)
            human_features_by_ref[reference_id].add(key)
            values[(dimension, attribute)].append((canonical, "unknown"))

        for relation in payload["relationships"]:
            relationship_count += 1
            source_key = (relation["source_dimension"], relation["source_attribute"])
            target_key = (relation["target_dimension"], relation["target_attribute"])
            source_values = values.get(source_key, [])
            target_values = values.get(target_key, [])
            if not source_values or not target_values:
                continue
            # Relationship endpoints are structural labels, never description/evidence text.
            for (source_value, _), (target_value, _) in {
                (a, b) for a in source_values for b in target_values
            }:
                signature = (*source_key, source_value, *target_key, target_value)
                relation_refs[signature].add(reference_id)
                relation_counts[signature] += 1
                relation_conf[signature][relation["confidence"]] += 1
                level = "machine_observed"
                if source_value == "[withheld]" or target_value == "[withheld]":
                    level = "structured_relation_only"
                relation_evidence[signature].add(level)

    terms = []
    for (dimension, attribute, canonical), ref_ids in sorted(term_refs.items()):
        terms.append(
            (
                dimension,
                attribute,
                canonical,
                _json(sorted(variants[(dimension, attribute, canonical)])),
                _json(sorted(ref_ids)),
                len(ref_ids),
                _json(dict(term_conf[(dimension, attribute, canonical)])),
                term_human[(dimension, attribute, canonical)],
            )
        )

    profile_rows = _make_profiles(features_by_ref, feature_conf_by_ref, human_features_by_ref)
    relationship_rows = []
    for signature, ref_ids in sorted(relation_refs.items()):
        (
            source_dimension,
            source_attribute,
            source_value,
            target_dimension,
            target_attribute,
            target_value,
        ) = signature
        signature_id = _digest(signature)
        relationship_rows.append(
            (
                signature_id,
                source_dimension,
                source_attribute,
                source_value,
                target_dimension,
                target_attribute,
                target_value,
                _json(sorted(ref_ids)),
                len(ref_ids),
                relation_counts[signature],
                _json(dict(relation_conf[signature])),
                "machine_observed"
                if relation_evidence[signature] == {"machine_observed"}
                else "structured_relation_only",
            )
        )
    return {
        "terms": terms,
        "profiles": profile_rows,
        "relationships": relationship_rows,
        "observation_count": observation_count,
        "relationship_count": relationship_count,
    }


def _make_profiles(
    features_by_ref: dict[str, set[tuple[str, str, str]]],
    feature_conf_by_ref: dict[str, dict[tuple[str, str, str], str]],
    human_features_by_ref: dict[str, set[tuple[str, str, str]]],
) -> list[tuple[Any, ...]]:
    candidate_refs: dict[tuple[tuple[str, str, str], tuple[str, str, str]], set[str]] = defaultdict(
        set
    )
    anchors = set(_PROFILE_ANCHORS)
    for ref_id, features in features_by_ref.items():
        selected = [feature for feature in features if feature[:2] in anchors]
        for index, left in enumerate(selected):
            for right in selected[index + 1 :]:
                if left[0] != right[0]:
                    pair = tuple(sorted((left, right)))
                    candidate_refs[pair].add(ref_id)
    candidates = [
        (pair, ref_ids)
        for pair, ref_ids in candidate_refs.items()
        if len(ref_ids) >= MIN_PROFILE_SUPPORT
    ]
    candidates.sort(key=lambda item: (-len(item[1]), item[0]))
    result = []
    for pair, refs in candidates[:MAX_PROFILES]:
        pair_support = set(refs)
        common_features = Counter(
            feature for ref in pair_support for feature in features_by_ref[ref]
        )
        shared = [
            feature
            for feature, count in common_features.items()
            if count >= max(MIN_PROFILE_SUPPORT, (len(pair_support) + 1) // 2)
        ]
        shared.sort(key=lambda f: (-common_features[f], f))
        # First two entries are the profile signature; other common features explain variation.
        confidence_counts: Counter[str] = Counter()
        for ref_id in pair_support:
            for feature in pair:
                confidence = feature_conf_by_ref.get(ref_id, {}).get(feature)
                if confidence:
                    confidence_counts[confidence] += 1
        confidence = _confidence_level(confidence_counts)
        signature_json = _json([{"dimension": d, "attribute": a, "value": v} for d, a, v in pair])
        shared_json = _json(
            [
                {
                    "dimension": d,
                    "attribute": a,
                    "value": v,
                    "support_count": common_features[(d, a, v)],
                    "human_confirmed_count": sum(
                        (d, a, v) in human_features_by_ref.get(ref_id, set())
                        for ref_id in pair_support
                    ),
                }
                for d, a, v in shared
            ]
        )
        pid = "kp_" + _digest(pair)[:12]
        result.append(
            (
                pid,
                "recurring_combination",
                signature_json,
                shared_json,
                _json(sorted(pair_support)),
                len(pair_support),
                confidence,
                _json(
                    [
                        "Association in analyzed references; not a causal or effectiveness claim.",
                        "Model confidence is uncalibrated; source support is shown separately.",
                    ]
                ),
            )
        )
    return result


def _human_fields() -> tuple[tuple[str, str, str], ...]:
    return (
        ("category", "content", "primary_category"),
        ("language", "content", "language"),
        ("emotional_tone", "emotion", "primary"),
        ("writing_style", "content", "writing_style"),
        ("environment", "background", "environment"),
        ("atmosphere", "background", "atmosphere"),
        ("font_category", "typography", "font_category"),
        ("text_alignment", "typography", "alignment"),
        ("text_position", "typography", "placement"),
        ("motion_observation", "motion", "subject_movement"),
    )


def _extract_human_overrides(source: dict[str, Any]) -> dict[tuple[str, str], tuple[str, str]]:
    overrides: dict[tuple[str, str], tuple[str, str]] = {}
    for field in ("corrections_json", "annotations_json"):
        try:
            human = json.loads(source[field])
        except (TypeError, json.JSONDecodeError):
            continue
        entries = human.get("values", human) if isinstance(human, dict) else {}
        if not isinstance(entries, dict):
            continue
        for annotation_field, dimension, attribute in _human_fields():
            raw = entries.get(annotation_field)
            for item in raw if isinstance(raw, list) else [raw]:
                if isinstance(item, str) and item.strip():
                    canonical = _canonical(dimension, attribute, item)
                    if canonical:
                        # An explicit human value replaces the model value for its mapped field.
                        overrides[(dimension, attribute)] = (canonical, item.strip())
    return overrides


def _canonical(dimension: str, attribute: str, value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value.strip().lower())
    cleaned = re.sub(r"[\s_-]+", " ", cleaned)
    return _ALIASES.get((dimension, attribute, cleaned), cleaned)


def _normalize_for_search(value: str) -> str:
    return re.sub(r"[\s_-]+", " ", value.strip().lower())


def _confidence_level(counts: Counter[str]) -> str:
    total = sum(counts.values())
    if not total:
        return "unknown"
    # Report a qualitative label from model labels; this is not an accuracy probability.
    high_medium = counts["high"] + counts["medium"]
    if counts["high"] / total >= 0.7:
        return "high"
    if high_medium / total >= 0.5:
        return "medium"
    return "low"


def _fingerprint(sources: list[dict[str, Any]]) -> str:
    data = [
        {
            key: source[key]
            for key in (
                "reference_id",
                "sha256",
                "schema_version",
                "prompt_version",
                "provider",
                "model",
                "status",
                "result_json",
                "corrections_json",
                "annotations_json",
                "updated_at",
            )
        }
        for source in sources
    ]
    return hashlib.sha256(_json(data).encode("utf-8")).hexdigest()


def _profile_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "profile_id": row["profile_id"],
        "profile_type": row["profile_type"],
        "signature": json.loads(row["signature_json"]),
        "shared_features": json.loads(row["shared_features_json"]),
        "support_reference_ids": json.loads(row["support_reference_ids_json"]),
        "support_count": row["support_count"],
        "confidence_level": row["confidence_level"],
        "limitations": json.loads(row["limitations_json"]),
    }


def _suggest_terms(connection: sqlite3.Connection, values: tuple[str, ...]) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT dimension,attribute,canonical_value,support_count FROM knowledge_terms "
        "ORDER BY support_count DESC LIMIT 100"
    ).fetchall()
    ranked = []
    for row in rows:
        candidate = row["canonical_value"]
        if any(value in candidate or candidate in value for value in values):
            ranked.append(
                {
                    "dimension": row["dimension"],
                    "attribute": row["attribute"],
                    "value": candidate,
                    "support_count": row["support_count"],
                }
            )
    return ranked[:8]


def _flatten_terms(value: Any) -> list[str]:
    if isinstance(value, dict):
        result = []
        for item in value.values():
            result.extend(_flatten_terms(item))
        return result
    if isinstance(value, list):
        return [term for item in value for term in _flatten_terms(item)]
    if isinstance(value, str):
        return [value.lower()]
    return []


def _format_signature(signature: list[dict[str, str]]) -> str:
    return " + ".join(
        f"{item['dimension']}.{item['attribute']}={item['value']}" for item in signature
    )


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()
