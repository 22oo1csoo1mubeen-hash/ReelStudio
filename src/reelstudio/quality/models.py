"""Serializable contracts for independent quality checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

ResultStatus = Literal["pass", "warning", "review_required", "fail", "not_assessed"]
Stage = Literal["pre_render", "post_render"]
Applicability = Literal["required", "optional", "not_applicable", "unassessed"]


@dataclass(frozen=True)
class QualityEvidence:
    """Content, brief, composition, manifest and encoded-file association evidence."""

    evidence_id: str
    schema_version: int
    candidate_id: str
    brief_id: str
    rendered_asset_id: str
    text_sha256: str
    brief_sha256: str
    encoded_sha256: str
    composition_sha256: str
    render_manifest_sha256: str
    background_asset_id: str | None
    background_sha256: str | None
    measurement_timestamp: str
    captured_at: str
    typography: dict[str, Any]
    contrast: dict[str, Any]
    safe_area: dict[str, Any]
    background: dict[str, Any]
    motion: dict[str, Any]
    render_configuration: dict[str, Any]
    provenance: dict[str, Any]
    source_paths: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AssessmentInput:
    candidate_id: str
    text: str
    language: str | None = None
    category: str | None = None
    tone: str | None = None
    reading_seconds: float | None = None
    duration_seconds: float | None = None
    line_count: int | None = None
    background_description: str | None = None
    background_eligible: bool | None = None
    background_provenance: str | None = None
    text_background_fit: str | None = None
    typography: dict[str, Any] = field(default_factory=dict)
    contrast_ratio: float | None = None
    safe_area_ok: bool | None = None
    music_mood: str | None = None
    originality: dict[str, Any] | None = None
    production_use: str | None = None
    background_mode: str | None = None
    background_metrics: dict[str, Any] = field(default_factory=dict)
    text_visible_seconds: float | None = None
    music_recommendation: dict[str, Any] | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    originality_history_size: int | None = None
    source_authorization_known: bool | None = None


@dataclass(frozen=True)
class CheckResult:
    check_id: str
    dimension: str
    status: ResultStatus
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5
    recommendation: str | None = None
    critical: bool = False
    applicability: Applicability = "optional"
    feedback: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class QualityAssessment:
    assessment_id: str
    candidate_id: str
    rendered_asset_id: str | None
    stage: Stage
    version: str
    checks: tuple[CheckResult, ...]
    scores: dict[str, float | None]
    overall_score: float | None
    coverage: dict[str, Any]
    missing_evidence: tuple[str, ...]
    decision: ResultStatus
    creative_quality_status: ResultStatus
    technical_validity_status: ResultStatus
    originality_status: ResultStatus
    production_eligibility_status: ResultStatus
    evidence: dict[str, Any] = field(default_factory=dict)
    elapsed_seconds: float = 0.0
    assessed_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )

    @property
    def critical_failures(self) -> tuple[CheckResult, ...]:
        return tuple(check for check in self.checks if check.critical and check.status == "fail")

    @property
    def warnings(self) -> tuple[CheckResult, ...]:
        return tuple(
            check for check in self.checks if check.status in {"warning", "review_required"}
        )

    @property
    def feedback_items(self) -> tuple[dict[str, Any], ...]:
        return tuple(check.feedback for check in self.checks if check.feedback)

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["critical_failures"] = [asdict(item) for item in self.critical_failures]
        result["warnings"] = [asdict(item) for item in self.warnings]
        result["feedback_items"] = list(self.feedback_items)
        return result
