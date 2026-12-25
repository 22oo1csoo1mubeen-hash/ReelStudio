"""Typed, serializable contracts for candidate ranking and correction lineage."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

GateStatus = Literal["pass", "review_required", "fail", "ineligible"]
SelectionMode = Literal["evaluation", "production"]
ActionStatus = Literal["planned", "applied", "verified", "failed", "blocked"]


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class RankingPolicy:
    """Conservative weights. Missing dimensions add no score and remain visible as uncertainty."""

    content: float = 0.24
    visual: float = 0.28
    originality: float = 0.20
    music: float = 0.12
    owner_preference: float = 0.10
    research_support: float = 0.06
    diversity_pair: float = 0.08
    max_candidates: int = 20
    max_selected: int = 5
    version: str = "1.0"

    def __post_init__(self) -> None:
        values = self.dimension_weights
        if any(not math.isfinite(value) or value < 0 for value in values.values()):
            raise ValueError("Ranking weights must be finite and non-negative.")
        if not math.isclose(sum(values.values()), 1.0, abs_tol=1e-6):
            raise ValueError("Candidate dimension weights must sum to 1.0.")
        if not math.isfinite(self.diversity_pair) or not 0 <= self.diversity_pair <= 1:
            raise ValueError("Diversity pair bonus must be between 0 and 1.")
        if not self.version.strip():
            raise ValueError("Ranking policy version is required.")
        if not 1 <= self.max_candidates <= 20 or not 1 <= self.max_selected <= 5:
            raise ValueError("Ranking session limits exceed the supported local bounds.")

    @property
    def dimension_weights(self) -> dict[str, float]:
        return {
            "content": self.content,
            "visual": self.visual,
            "originality": self.originality,
            "music": self.music,
            "owner_preference": self.owner_preference,
            "research_support": self.research_support,
        }

    @classmethod
    def from_yaml(cls, path: Path) -> RankingPolicy:
        """Load only known ranking weights; reject silently ignored policy fields."""
        try:
            import yaml

            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Could not read ranking policy: {exc}") from exc
        if not isinstance(raw, dict) or set(raw) - {
            "version",
            "weights",
            "diversity_pair_bonus",
            "limits",
        }:
            raise ValueError("Ranking policy has an invalid shape.")
        weights = raw.get("weights")
        if not isinstance(weights, dict) or set(weights) != set(cls().dimension_weights):
            raise ValueError("Ranking policy must define every supported dimension exactly once.")
        limits = raw.get("limits", {})
        if not isinstance(limits, dict) or set(limits) - {
            "max_corrections_per_candidate",
            "max_rerenders_per_candidate",
            "max_candidates_per_session",
            "max_selected_per_session",
        }:
            raise ValueError("Ranking policy limits have an invalid shape.")
        return cls(
            **weights,
            diversity_pair=float(raw.get("diversity_pair_bonus", 0.08)),
            max_candidates=int(limits.get("max_candidates_per_session", 20)),
            max_selected=int(limits.get("max_selected_per_session", 5)),
            version=str(raw.get("version", "1.0")),
        )


@dataclass(frozen=True)
class CandidateRecord:
    """Snapshot of one immutable creative revision plus the evidence attached to it."""

    candidate_id: str
    revision_id: str
    text: str
    language: str
    script: str = "Latin"
    category: str = ""
    tone: str = ""
    writing_format: str = ""
    concept_id: str | None = None
    parent_revision_id: str | None = None
    lifecycle: str = "evaluated"
    quality_assessment: dict[str, Any] = field(default_factory=dict)
    originality: dict[str, Any] = field(default_factory=dict)
    background: dict[str, Any] = field(default_factory=dict)
    typography: dict[str, Any] = field(default_factory=dict)
    music_recommendation: dict[str, Any] = field(default_factory=dict)
    owner_preference: dict[str, Any] = field(default_factory=dict)
    research_support: dict[str, Any] = field(default_factory=dict)
    render: dict[str, Any] = field(default_factory=dict)
    source_authorized: bool | None = None
    privacy_restricted: bool = False
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if not self.candidate_id.strip() or not self.revision_id.strip():
            raise ValueError("Candidate and revision IDs are required.")
        if len(self.text) > 4000:
            raise ValueError("Candidate text exceeds 4,000 characters.")
        if self.lifecycle not in {
            "generated",
            "evaluated",
            "rejected",
            "selected",
            "exported",
            "published",
        }:
            raise ValueError("Candidate lifecycle state is unsupported.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> CandidateRecord:
        allowed = set(cls.__dataclass_fields__)
        if set(value) - allowed:
            raise ValueError("Candidate record contains unsupported fields.")
        data = dict(value)
        for name in (
            "quality_assessment",
            "originality",
            "background",
            "typography",
            "music_recommendation",
            "owner_preference",
            "research_support",
            "render",
        ):
            data[name] = data.get(name) or {}
        return cls(**data)


@dataclass(frozen=True)
class DimensionResult:
    """Evidence score in 0..100 and evidence confidence in 0..1."""

    name: str
    score: float | None
    weight: float
    confidence: float
    evidence: dict[str, Any] = field(default_factory=dict)
    limitation: str | None = None

    def __post_init__(self) -> None:
        if self.score is not None and (not math.isfinite(self.score) or not 0 <= self.score <= 100):
            raise ValueError("Dimension scores must be from 0 to 100.")
        if not math.isfinite(self.confidence) or not 0 <= self.confidence <= 1:
            raise ValueError("Dimension confidence must be from 0 to 1.")
        if not 0 <= self.weight <= 1:
            raise ValueError("Dimension weight must be from 0 to 1.")


@dataclass(frozen=True)
class GateOutcome:
    status: GateStatus
    production_eligible: bool
    reasons: tuple[str, ...] = ()
    uncertain: tuple[str, ...] = ()
    hard_failures: tuple[str, ...] = ()


@dataclass(frozen=True)
class RankedCandidate:
    candidate_id: str
    revision_id: str
    score: float
    score_upper_bound: float
    evidence_coverage: float
    confidence: float
    dimensions: tuple[DimensionResult, ...]
    gate: GateOutcome
    rank: int
    selected: bool = False
    selection_mode: SelectionMode = "evaluation"
    diversity_contribution: float = 0.0
    rationale: tuple[str, ...] = ()


@dataclass(frozen=True)
class PairEvaluation:
    first_revision_id: str
    second_revision_id: str
    diversity_score: float
    duplicate_blocked: bool
    rationale: tuple[str, ...]


@dataclass(frozen=True)
class RankingSession:
    session_id: str
    created_at: str
    mode: SelectionMode
    target_count: int
    policy: RankingPolicy
    candidate_records: tuple[CandidateRecord, ...]
    ranked_candidates: tuple[RankedCandidate, ...]
    selected_revision_ids: tuple[str, ...]
    pair_evaluations: tuple[PairEvaluation, ...]
    shortage_reason: str | None
    provider_usage: dict[str, Any] = field(default_factory=dict)
    correction_history: tuple[dict[str, Any], ...] = ()
    status: str = "completed"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class CorrectiveAction:
    action_id: str
    session_id: str
    candidate_id: str
    source_revision_id: str
    issue_id: str
    component: str
    severity: str
    evidence: dict[str, Any]
    correction_type: str
    changed_components: tuple[str, ...]
    preserved_components: tuple[str, ...]
    needs_new_content: bool = False
    needs_new_background: bool = False
    rerender_required: bool = False
    music_recommendation_required: bool = False
    external_inference_required: bool = False
    estimated_cost: float = 0.0
    expected_improvement: str = ""
    uncertainty: str = ""
    attempt: int = 1
    max_attempts: int = 3
    status: ActionStatus = "planned"
    result_revision_id: str | None = None
    verification: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.action_id or not self.issue_id or not self.candidate_id:
            raise ValueError("Corrective action identity is required.")
        if self.attempt < 1 or self.max_attempts < 1 or self.attempt > self.max_attempts:
            raise ValueError("Corrective attempt must remain within the configured limit.")
        if self.estimated_cost < 0 or not math.isfinite(self.estimated_cost):
            raise ValueError("Estimated operational cost must be finite and non-negative.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def latin_script_only(text: str) -> bool:
    """Return false for letters outside Latin; punctuation and emoji are allowed."""
    return not any(
        char.isalpha() and not re.match(r"[A-Za-z\u00c0-\u024f\u1e00-\u1eff]", char)
        for char in text
    )
