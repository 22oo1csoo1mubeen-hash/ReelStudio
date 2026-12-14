"""Provider-neutral semantic analysis contracts and strict result validation."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

SEMANTIC_SCHEMA_VERSION = "1.0"
PROMPT_VERSION = "phase2b-2"
CONFIDENCE_LEVELS = frozenset({"high", "medium", "low", "unknown"})

DIMENSION_FIELDS: dict[str, frozenset[str]] = {
    "content": frozenset(
        {
            "primary_category",
            "secondary_categories",
            "language",
            "script",
            "meaning",
            "writing_style",
            "format",
            "text_length",
            "emotional_message",
            "audience",
            "relatability",
            "visible_text",
        }
    ),
    "emotion": frozenset({"primary", "secondary", "intensity", "mood", "progression"}),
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


class SemanticValidationError(ValueError):
    """Raised when provider output does not match the semantic contract."""


@dataclass(frozen=True)
class SemanticImage:
    data: bytes
    mime_type: str
    timestamp_ms: int | None = None
    label: str = "reference image"


@dataclass(frozen=True)
class SemanticAnalysisRequest:
    reference_id: str
    source_sha256: str
    media_type: str
    images: tuple[SemanticImage, ...]
    technical_observations: Mapping[str, object]
    visual_observations: Mapping[str, object]
    motion_observations: Mapping[str, object]
    manual_annotations: Mapping[str, object]
    prompt_version: str = PROMPT_VERSION


@dataclass(frozen=True)
class SemanticAnalysisResult:
    observations: tuple[Mapping[str, object], ...]
    relationships: tuple[Mapping[str, object], ...]
    provider: str
    model: str
    external_services_used: bool
    usage: Mapping[str, object]


class SemanticAnalyzer(Protocol):
    provider_name: str
    model_name: str
    external_services_used: bool

    def analyze(self, request: SemanticAnalysisRequest) -> SemanticAnalysisResult: ...


def validate_semantic_payload(value: object) -> dict[str, object]:
    """Validate provider JSON without treating model confidence as calibrated accuracy."""
    if not isinstance(value, Mapping):
        raise SemanticValidationError("Semantic response must be a JSON object")
    if value.get("schema_version") != SEMANTIC_SCHEMA_VERSION:
        raise SemanticValidationError("Unsupported semantic schema_version")
    raw_observations = value.get("observations")
    raw_relationships = value.get("relationships")
    if not isinstance(raw_observations, Sequence) or isinstance(raw_observations, (str, bytes)):
        raise SemanticValidationError("observations must be a list")
    if not isinstance(raw_relationships, Sequence) or isinstance(raw_relationships, (str, bytes)):
        raise SemanticValidationError("relationships must be a list")

    observations = [
        _validate_observation(item, f"observations[{index}]")
        for index, item in enumerate(raw_observations)
    ]
    relationships = [
        _validate_relationship(item, f"relationships[{index}]")
        for index, item in enumerate(raw_relationships)
    ]
    observed_values = {
        (item["dimension"], item["attribute"]) for item in observations if item["value"] is not None
    }
    for index, relationship in enumerate(relationships):
        source = (relationship["source_dimension"], relationship["source_attribute"])
        target = (relationship["target_dimension"], relationship["target_attribute"])
        if source not in observed_values or target not in observed_values:
            raise SemanticValidationError(
                f"relationships[{index}] must link two non-unknown observations"
            )
    try:
        # Ensure a plain, finite, local-JSON-safe structure before persistence.
        clean = json.loads(
            json.dumps(
                {
                    "schema_version": SEMANTIC_SCHEMA_VERSION,
                    "observations": observations,
                    "relationships": relationships,
                },
                ensure_ascii=False,
                allow_nan=False,
            )
        )
    except (TypeError, ValueError) as exc:
        raise SemanticValidationError(f"Semantic response is not valid JSON: {exc}") from exc
    return clean


def _validate_observation(item: object, path: str) -> dict[str, object]:
    if not isinstance(item, Mapping):
        raise SemanticValidationError(f"{path} must be an object")
    dimension = item.get("dimension")
    attribute = item.get("attribute")
    if not isinstance(dimension, str) or dimension not in DIMENSION_FIELDS:
        raise SemanticValidationError(f"{path}.dimension is unsupported")
    if not isinstance(attribute, str) or attribute not in DIMENSION_FIELDS[dimension]:
        raise SemanticValidationError(f"{path}.attribute is unsupported for {dimension}")
    if set(item) - {"dimension", "attribute", "value", "confidence", "evidence"}:
        raise SemanticValidationError(f"{path} contains unsupported fields")
    confidence = _confidence(item.get("confidence"), f"{path}.confidence")
    observation_value = item.get("value")
    if observation_value is not None:
        if isinstance(observation_value, bool):
            pass
        elif isinstance(observation_value, (int, float)):
            if not math.isfinite(observation_value):
                raise SemanticValidationError(f"{path}.value must be finite")
            if attribute == "intensity" and not 0 <= observation_value <= 1:
                raise SemanticValidationError(f"{path}.intensity must be between 0 and 1")
        elif isinstance(observation_value, str):
            if len(observation_value) > 4000:
                raise SemanticValidationError(f"{path}.value is too long")
        elif isinstance(observation_value, Sequence) and not isinstance(
            observation_value, (str, bytes)
        ):
            if len(observation_value) > 100 or any(
                not isinstance(part, str) or len(part) > 512 for part in observation_value
            ):
                raise SemanticValidationError(f"{path}.value must be a short string list")
            observation_value = list(observation_value)
        else:
            raise SemanticValidationError(f"{path}.value has an unsupported type")
    evidence = _validate_evidence(item.get("evidence"), f"{path}.evidence")
    if observation_value is not None and not evidence:
        raise SemanticValidationError(f"{path} requires evidence for a non-unknown value")
    return {
        "dimension": dimension,
        "attribute": attribute,
        "value": observation_value,
        "confidence": confidence,
        "evidence": evidence,
    }


def _validate_relationship(item: object, path: str) -> dict[str, object]:
    if not isinstance(item, Mapping):
        raise SemanticValidationError(f"{path} must be an object")
    if set(item) - {
        "source_dimension",
        "source_attribute",
        "target_dimension",
        "target_attribute",
        "description",
        "confidence",
        "evidence",
    }:
        raise SemanticValidationError(f"{path} contains unsupported fields")
    source_dimension = item.get("source_dimension")
    target_dimension = item.get("target_dimension")
    source_attribute = item.get("source_attribute")
    target_attribute = item.get("target_attribute")
    for dimension, attribute, label in (
        (source_dimension, source_attribute, "source"),
        (target_dimension, target_attribute, "target"),
    ):
        if not isinstance(dimension, str) or dimension not in DIMENSION_FIELDS:
            raise SemanticValidationError(f"{path}.{label}_dimension is unsupported")
        if not isinstance(attribute, str) or attribute not in DIMENSION_FIELDS[dimension]:
            raise SemanticValidationError(f"{path}.{label}_attribute is unsupported")
    description = item.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 1200:
        raise SemanticValidationError(f"{path}.description must be a short non-empty string")
    evidence = _validate_evidence(item.get("evidence"), f"{path}.evidence")
    if not evidence:
        raise SemanticValidationError(f"{path} requires supporting evidence")
    return {
        "source_dimension": source_dimension,
        "source_attribute": source_attribute,
        "target_dimension": target_dimension,
        "target_attribute": target_attribute,
        "description": description.strip(),
        "confidence": _confidence(item.get("confidence"), f"{path}.confidence"),
        "evidence": evidence,
    }


def _confidence(value: object, path: str) -> str:
    if not isinstance(value, str) or value not in CONFIDENCE_LEVELS:
        raise SemanticValidationError(f"{path} must be one of {sorted(CONFIDENCE_LEVELS)}")
    return value


def _validate_evidence(value: object, path: str) -> list[dict[str, object]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)) or len(value) > 30:
        raise SemanticValidationError(f"{path} must be a list of at most 30 evidence items")
    result: list[dict[str, object]] = []
    for index, evidence in enumerate(value):
        entry_path = f"{path}[{index}]"
        if not isinstance(evidence, Mapping) or set(evidence) - {
            "source",
            "timestamp_ms",
            "details",
        }:
            raise SemanticValidationError(f"{entry_path} must be an evidence object")
        source = evidence.get("source")
        details = evidence.get("details")
        timestamp = evidence.get("timestamp_ms")
        if not isinstance(source, str) or source not in {
            "image",
            "video_frame",
            "technical",
            "manual",
        }:
            raise SemanticValidationError(f"{entry_path}.source is unsupported")
        if not isinstance(details, str) or not details.strip() or len(details) > 1000:
            raise SemanticValidationError(f"{entry_path}.details must be a short explanation")
        if timestamp is not None and (
            isinstance(timestamp, bool) or not isinstance(timestamp, int) or timestamp < 0
        ):
            raise SemanticValidationError(f"{entry_path}.timestamp_ms must be null or non-negative")
        result.append({"source": source, "timestamp_ms": timestamp, "details": details.strip()})
    return result
